import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from flask import g, jsonify, request

from app.doc_field_format_normalize import apply_format_normalization_to_merged
from app.doc_table_llm_review import review_tables_with_llm
from app.doc_table_review import _ocr_excerpt, review_table_rows
from app.doc_field_reextract import (
    reextract_file_fields,
    template_correction_should_reextract,
)
from app.doc_table_parse_support import (
    ensure_appendix_tables_for_review,
    table_extract_failure_hint,
)
from app.doc_structured_results import _field_meta_map
from app.doc_structured_sync import sync_structured_field_results
from app.doc_template_presets import (
    get_extraction_mode,
    get_table_column_config,
    normalize_template_schema,
    template_display_label,
)
from app.doc_template_review_rules import (
    _extract_doc_title_from_fields,
    _first_title_line,
    _ocr_header,
    build_rule_template_review,
    rank_templates_for_document,
)
from app.llm_model_utils import should_disable_thinking_for_structured_json
from app.models import (
    DocAiReviewBatch,
    DocAiReviewResult,
    DocParseFile,
    DocParseTable,
    DocParseTableRow,
    DocTemplate,
    beijing_now,
    db,
)

_DEBUG_LOG_PATH = Path(__file__).resolve().parents[2] / 'debug-7bcbb0.log'

EMPTY_VALUE_MARKERS = frozenset({'', '-', '—', '无', 'n/a', 'null', 'none', '暂无', '未知'})

DEFAULT_REVIEW_SYSTEM_PROMPT = (
    '你是政务文档字段审核专家。必须对照 user 消息中的 ocr_text 与 fields，对每一个字段逐条审核。\n'
    '硬性规则（不得违反）：\n'
    '1) field_reviews 条数必须等于 fields 条数，每个 code 恰好一条，不得遗漏。\n'
    '2) value 为空/占位符时：在 ocr_text 中检索该字段 name 或 extraction_hint；'
    '若 OCR 中存在相关内容，则 is_reasonable=false、is_corrected=true、issue_type=missing_extract，'
    'field_status=WARN，并给出 corrected_value（从 OCR 摘录合理片段）。\n'
    '3) required=true 且 value 为空：field_status=FAIL，issue_type=missing_required。\n'
    '4) value 非空但与 OCR 明显矛盾、格式错误、张冠李戴：is_reasonable=false、is_corrected=true、'
    'issue_type=value_wrong，给出 corrected_value。\n'
    '5) confidence 低于 {min_confidence} 或无法确认：is_corrected=true 并说明 reason。\n'
    '6) 禁止在无问题时将全部字段标为通过；存在任一 missing/wrong 时 overall_status 不得为 PASS。\n'
    '7) corrected_fields 必须包含所有 is_corrected=true 的 code 与 corrected_value。\n'
    '8) 格式规范（纠正时须同时满足）：\n'
    '   - type=date 或名称含「日期」的字段：corrected_value 统一为 YYYY-MM-DD（如 2024-03-05）；\n'
    '   - type=decimal 或名称含「投资/金额/经费」等金额字段：corrected_value 为纯数值文本（不含单位），'
    '单位统一换算为万元（如 1.5亿元→15000）；字段语义上注明单位为万元。\n'
    '9) 必须审核 matched_template（匹配模板类型），证据优先级（从高到低，不得颠倒）：\n'
    '   (1) filename 中的明确类型词（如「项目建议书」「立项批复」「竣工验收」）；\n'
    '   (2) ocr_text 开头公文标题/「关于…批复」句式，以及 fields 中 doc_title（文件标题）抽取值；\n'
    '   (3) user 消息中的 template_rule_scores（规则打分，仅供参考）；\n'
    '   (4) 文号、发改、项目名称等泛化信息不得单独作为改判依据。\n'
    '   互斥：文件名或标题含「项目建议书」时，禁止改判为立项/立项批复/项目立项；'
    '   文件名或标题含「立项批复」且无「项目建议书」时，禁止改判为项目建议书批复。\n'
    '   仅当 filename 与 OCR 标题均不支持当前 matched_template 时，才 is_corrected=true，'
    '   并给出 corrected_template_type（中文类别名）与 corrected_template_id，reason 写明证据。\n'
    '仅输出 JSON：{"overall_status":"PASS|WARN|FAIL","overall_confidence":0.0-1.0,'
    '"template_review":{"original_template_type":"","corrected_template_type":"",'
    '"corrected_template_id":"","confidence":0.0,"is_reasonable":true/false,'
    '"is_corrected":true/false,"reason":"","evidence":"","field_status":"PASS|WARN|FAIL",'
    '"issue_type":"template_ok|template_wrong|template_uncertain"},'
    '"field_reviews":[{"code":"","confidence":0.0,"is_reasonable":true/false,'
    '"is_corrected":true/false,"corrected_value":"","reason":"","issue_type":"ok|missing_required|'
    'missing_extract|value_wrong|value_suspicious|low_confidence","field_status":"PASS|WARN|FAIL"}],'
    '"corrected_fields":{}}。'
)


class DocReviewHandler:
    TASK_TYPE = 'doc_ai_review'

    def __init__(
        self,
        generate_id_fn,
        ensure_schema_fn,
        app_config,
        log_task_stage_fn,
        read_task_log_tail_fn,
        call_openai_chat_fn,
        clear_task_stop_fn,
        is_task_stop_requested_fn,
        request_task_stop_fn,
    ):
        self._generate_id = generate_id_fn
        self._ensure_schema = ensure_schema_fn
        self._cfg = app_config
        self._log_task_stage = log_task_stage_fn
        self._read_task_log_tail = read_task_log_tail_fn
        self._call_openai_chat = call_openai_chat_fn
        self._clear_task_stop = clear_task_stop_fn
        self._is_task_stop_requested = is_task_stop_requested_fn
        self._request_task_stop = request_task_stop_fn

    def _creator(self):
        user = getattr(g, 'current_user', None)
        if user:
            return user.display_name or user.username
        return 'system'

    def _debug_log(self, hypothesis_id, location, message, data=None, run_id='pre-fix'):
        # #region agent log
        try:
            payload = {
                'sessionId': '7bcbb0',
                'runId': run_id,
                'hypothesisId': hypothesis_id,
                'location': location,
                'message': message,
                'data': data or {},
                'timestamp': int(time.time() * 1000),
            }
            with open(_DEBUG_LOG_PATH, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(payload, ensure_ascii=False) + '\n')
        except Exception:
            pass
        # #endregion

    def _parse_llm_json(self, text):
        raw = str(text or '').strip()
        if not raw:
            return {}
        fenced = re.search(r'```(?:json)?\s*([\s\S]*?)```', raw, re.IGNORECASE)
        if fenced:
            raw = fenced.group(1).strip()
        try:
            return json.loads(raw)
        except Exception:
            pass
        for match in re.finditer(r'\{[\s\S]*?\}', raw):
            try:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, dict) and (
                    'field_reviews' in parsed or 'overall_status' in parsed
                ):
                    return parsed
            except Exception:
                continue
        match = re.search(r'\{[\s\S]*\}', raw)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:
                return {}
        return {}

    @staticmethod
    def _normalize_field_value(value):
        if value is None:
            return ''
        if isinstance(value, (list, dict)):
            try:
                return json.dumps(value, ensure_ascii=False)
            except Exception:
                return str(value)
        return str(value).strip()

    @classmethod
    def _is_empty_field_value(cls, value):
        text = cls._normalize_field_value(value)
        return not text or text.lower() in EMPTY_VALUE_MARKERS

    @staticmethod
    def _hint_keywords(name, rule):
        hints = []
        label = str(name or '').strip()
        if label and len(label) >= 2:
            hints.append(label)
        if isinstance(rule, dict):
            anchor = str(rule.get('anchor_before') or '').strip()
            if anchor and len(anchor) >= 2:
                hints.append(anchor)
        deduped = []
        seen = set()
        for item in hints:
            if item not in seen:
                seen.add(item)
                deduped.append(item)
        return deduped

    @classmethod
    def _ocr_has_field_hints(cls, ocr_text, hints):
        ocr = str(ocr_text or '')
        if not ocr:
            return False
        for hint in hints:
            if hint and hint in ocr:
                return True
        return False

    @classmethod
    def _try_ocr_candidate(cls, ocr_text, rule, *, max_len=240):
        ocr = str(ocr_text or '')
        if not ocr or not isinstance(rule, dict):
            return ''
        pattern = rule.get('regex')
        if pattern:
            try:
                match = re.search(pattern, ocr)
                if match:
                    return cls._normalize_field_value(
                        match.group(1) if match.lastindex else match.group(0)
                    )[:max_len]
            except Exception:
                pass
        anchor = str(rule.get('anchor_before') or '').strip()
        if anchor and anchor in ocr:
            start = ocr.find(anchor) + len(anchor)
            chunk = ocr[start:start + max_len]
            line = chunk.split('\n', 1)[0]
            line = re.sub(r'^[\s:：\-—]+', '', line).strip()
            max_rule = int(rule.get('max_len') or max_len)
            return line[:max_rule].strip()
        return ''

    def _build_rule_field_reviews(self, field_items, ocr_text, extraction_rules):
        rules_by_code = {}
        if isinstance(extraction_rules, dict):
            fields_rules = extraction_rules.get('fields')
            if isinstance(fields_rules, dict):
                rules_by_code = fields_rules

        reviews = []
        for item in field_items:
            if not isinstance(item, dict):
                continue
            code = item.get('code')
            if not code:
                continue
            value = item.get('value')
            name = item.get('name') or code
            required = bool(item.get('required'))
            rule = rules_by_code.get(code) or {}
            hints = self._hint_keywords(name, rule)
            empty = self._is_empty_field_value(value)
            ocr_has = self._ocr_has_field_hints(ocr_text, hints)
            candidate = self._try_ocr_candidate(ocr_text, rule) if empty and ocr_has else ''

            if not empty:
                if ocr_has and value not in str(ocr_text or ''):
                    candidate = self._try_ocr_candidate(ocr_text, rule)
                    if candidate and candidate != self._normalize_field_value(value):
                        reviews.append({
                            'code': code,
                            'name': name,
                            'confidence': 0.4,
                            'is_reasonable': False,
                            'is_corrected': True,
                            'corrected_value': candidate,
                            'reason': (
                                f'字段「{name}」取值「{self._normalize_field_value(value)[:40]}」'
                                f'与 OCR 中相关内容不一致'
                            ),
                            'issue_type': 'value_wrong',
                            'field_status': 'WARN',
                            'source': 'rule',
                        })
                continue

            if required:
                issue_type = 'missing_required'
                field_status = 'FAIL'
                confidence = 0.2
                reason = f'必填字段「{name}」抽取为空'
            elif ocr_has:
                issue_type = 'missing_extract'
                field_status = 'WARN'
                confidence = 0.45
                reason = f'字段「{name}」抽取为空，但 OCR 中存在「{"、".join(hints[:2])}」相关内容'
            else:
                continue

            review = {
                'code': code,
                'name': name,
                'confidence': confidence,
                'is_reasonable': False,
                'is_corrected': bool(candidate) or required or ocr_has,
                'corrected_value': candidate,
                'reason': reason,
                'issue_type': issue_type,
                'field_status': field_status,
                'source': 'rule',
            }
            if ocr_has and not candidate:
                review['reason'] = (
                    f'{reason}；请在 OCR 中人工核对并补全'
                )
            reviews.append(review)
        return reviews

    def _merge_review_results(self, field_items, llm_parsed, rule_reviews, min_conf):
        llm_list = llm_parsed.get('field_reviews') if isinstance(llm_parsed, dict) else []
        llm_map = {}
        for fr in llm_list or []:
            if isinstance(fr, dict) and fr.get('code'):
                llm_map[fr['code']] = fr

        rule_map = {fr['code']: fr for fr in rule_reviews if isinstance(fr, dict) and fr.get('code')}

        merged = []
        corrected_fields = dict(llm_parsed.get('corrected_fields') or {})

        for item in field_items:
            code = item.get('code')
            if not code:
                continue
            llm_fr = dict(llm_map.get(code) or {})
            rule_fr = rule_map.get(code) or {}
            value = item.get('value')
            empty = self._is_empty_field_value(value)

            fr = {
                'code': code,
                'name': item.get('name') or code,
                'confidence': float(llm_fr.get('confidence') or 0.5),
                'is_reasonable': bool(llm_fr.get('is_reasonable', True)),
                'is_corrected': bool(llm_fr.get('is_corrected')),
                'corrected_value': self._normalize_field_value(llm_fr.get('corrected_value')),
                'reason': str(llm_fr.get('reason') or '').strip(),
                'issue_type': str(llm_fr.get('issue_type') or 'ok').strip() or 'ok',
                'field_status': str(llm_fr.get('field_status') or 'PASS').upper(),
                'source': 'llm',
            }

            if rule_fr:
                fr['is_reasonable'] = False
                fr['is_corrected'] = True
                fr['issue_type'] = rule_fr.get('issue_type') or fr['issue_type']
                fr['field_status'] = str(rule_fr.get('field_status') or 'WARN').upper()
                fr['confidence'] = min(fr['confidence'], float(rule_fr.get('confidence') or 0.5))
                rule_reason = str(rule_fr.get('reason') or '').strip()
                if rule_reason:
                    fr['reason'] = rule_reason if not fr['reason'] else f'{rule_reason}；{fr["reason"]}'
                rule_corrected = self._normalize_field_value(rule_fr.get('corrected_value'))
                if rule_corrected:
                    fr['corrected_value'] = rule_corrected
                elif empty and not fr['corrected_value']:
                    fr['corrected_value'] = ''
                fr['source'] = 'rule+llm' if llm_fr else 'rule'

            if empty and fr['issue_type'] == 'ok':
                if bool(item.get('required')):
                    fr['issue_type'] = 'missing_required'
                    fr['field_status'] = 'FAIL'
                    fr['is_corrected'] = True
                    fr['is_reasonable'] = False
                elif fr.get('is_corrected'):
                    fr['issue_type'] = 'missing_extract'
                    if fr['field_status'] == 'PASS':
                        fr['field_status'] = 'WARN'

            conf = float(fr.get('confidence') or 0)
            if conf < min_conf and fr['issue_type'] == 'ok':
                fr['issue_type'] = 'low_confidence'
                fr['is_corrected'] = True
                fr['is_reasonable'] = False
                if fr['field_status'] == 'PASS':
                    fr['field_status'] = 'WARN'
                if not fr['reason']:
                    fr['reason'] = f'置信度 {conf:.2f} 低于阈值 {min_conf}'

            if fr['is_corrected'] and fr['corrected_value']:
                corrected_fields[code] = fr['corrected_value']
            elif fr['is_corrected'] and empty:
                corrected_fields.setdefault(code, fr.get('corrected_value') or '')

            if not fr['is_reasonable'] or fr['is_corrected']:
                if fr['field_status'] == 'PASS':
                    fr['field_status'] = 'WARN'
            if fr['issue_type'] in ('missing_required',) and empty:
                fr['field_status'] = 'FAIL'
                fr['is_corrected'] = True
                fr['is_reasonable'] = False

            merged.append(fr)

        overall_status, overall_confidence = self._compute_overall_from_reviews(merged)
        rank = {'PASS': 0, 'WARN': 1, 'FAIL': 2}
        llm_overall = str(llm_parsed.get('overall_status') or '').upper()
        if llm_overall in rank:
            overall_status = max(overall_status, llm_overall, key=lambda s: rank.get(s, 0))
        try:
            llm_conf = float(llm_parsed.get('overall_confidence'))
            if overall_status != 'PASS':
                overall_confidence = min(overall_confidence, llm_conf)
            else:
                overall_confidence = llm_conf
        except (TypeError, ValueError):
            pass

        return {
            'overall_status': overall_status,
            'overall_confidence': overall_confidence,
            'field_reviews': merged,
            'corrected_fields': corrected_fields,
        }

    @staticmethod
    def _compute_overall_from_reviews(field_reviews):
        if not field_reviews:
            return 'WARN', 0.0
        statuses = [str(fr.get('field_status') or 'PASS').upper() for fr in field_reviews]
        confidences = [float(fr.get('confidence') or 0) for fr in field_reviews]
        if 'FAIL' in statuses:
            overall = 'FAIL'
        elif any(
            not fr.get('is_reasonable', True) or fr.get('is_corrected')
            for fr in field_reviews
        ):
            overall = 'WARN'
        elif 'WARN' in statuses:
            overall = 'WARN'
        else:
            overall = 'PASS'
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return overall, round(avg_conf, 4)

    def create_review_batch(self, execute_async_fn):
        payload = request.get_json(silent=True) or {}
        review_name = str(payload.get('review_name') or '').strip() or f"AI复核-{beijing_now().strftime('%Y%m%d%H%M%S')}"
        source_batch_id = str(payload.get('source_batch_id') or '').strip() or None
        file_ids = payload.get('file_ids') or []

        query = DocParseFile.query.filter(DocParseFile.status == 'SUCCESS')
        if file_ids:
            query = query.filter(DocParseFile.file_id.in_(file_ids))
        elif source_batch_id:
            query = query.filter(DocParseFile.batch_id == source_batch_id)
        else:
            return jsonify({'code': 400, 'message': '请指定 source_batch_id 或 file_ids'}), 400

        files = query.all()
        if not files:
            return jsonify({'code': 400, 'message': '没有可复核的已成功解析文件'}), 400

        max_review_files = int(self._cfg.get('DOC_AI_REVIEW_MAX_FILES_PER_BATCH') or 100)
        if len(files) > max_review_files:
            return jsonify({
                'code': 400,
                'message': (
                    f'单次 AI 复核最多 {max_review_files} 个文件（当前 {len(files)} 个），'
                    '请缩小批次或指定 file_ids 分批复核'
                ),
            }), 400

        batch = DocAiReviewBatch(
            review_batch_id=self._generate_id('DRVB'),
            review_name=review_name,
            source_batch_id=source_batch_id,
            status='PENDING',
            total_files=len(files),
            file_ids_json=json.dumps([f.file_id for f in files], ensure_ascii=False),
            llm_model=str(self._cfg.get('TABLE_TYPE_AI_MODEL') or self._cfg.get('DOC_AI_REVIEW_MODEL') or ''),
            creator=self._creator(),
        )
        db.session.add(batch)
        db.session.commit()
        execute_async_fn(batch.review_batch_id)
        return jsonify({'code': 200, 'message': 'created', 'data': batch.to_dict()})

    def list_review_batches(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        status = (request.args.get('status') or '').strip()
        keyword = (request.args.get('keyword') or '').strip()
        source_batch_id = (request.args.get('source_batch_id') or '').strip()
        query = DocAiReviewBatch.query
        if status:
            query = query.filter(DocAiReviewBatch.status == status.upper())
        if source_batch_id:
            query = query.filter(DocAiReviewBatch.source_batch_id == source_batch_id)
        if keyword:
            query = query.filter(
                db.or_(
                    DocAiReviewBatch.review_name.ilike(f'%{keyword}%'),
                    DocAiReviewBatch.review_batch_id.ilike(f'%{keyword}%'),
                )
            )
        pagination = query.order_by(DocAiReviewBatch.create_time.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': [row.to_dict() for row in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })

    def _active_templates_catalog(self):
        catalog = []
        for row in DocTemplate.query.filter_by(status='ACTIVE').order_by(DocTemplate.template_name.asc()).all():
            catalog.append({
                'template_id': row.template_id,
                'template_code': row.template_code,
                'template_name': row.template_name,
                'category': row.category or row.template_name,
            })
        return catalog

    def _resolve_template_type_label(self, catalog, *, template_id='', type_label=''):
        label = str(type_label or '').strip()
        if label:
            return label
        tid = str(template_id or '').strip()
        if tid:
            for item in catalog:
                if item.get('template_id') == tid:
                    return template_display_label(item)
        return ''

    def _full_templates_catalog(self):
        return [row.to_dict() for row in DocTemplate.query.filter_by(status='ACTIVE').all()]

    def _build_template_review(self, llm_parsed, file_row, matched_tpl, catalog, extracted):
        tr = llm_parsed.get('template_review') if isinstance(llm_parsed, dict) else {}
        if not isinstance(tr, dict):
            tr = {}
        full_catalog = self._full_templates_catalog()
        header_chars = int(self._cfg.get('DOC_AI_REVIEW_OCR_HEADER_CHARS') or 2500)
        try:
            preserve_score = float(self._cfg.get('DOC_AI_REVIEW_TEMPLATE_PRESERVE_SCORE') or 6.0)
        except (TypeError, ValueError):
            preserve_score = 6.0
        try:
            margin = float(self._cfg.get('DOC_AI_REVIEW_TEMPLATE_MARGIN') or 3.0)
        except (TypeError, ValueError):
            margin = 3.0

        review = build_rule_template_review(
            file_row=file_row,
            matched_tpl=matched_tpl,
            catalog=full_catalog,
            extracted=extracted if isinstance(extracted, dict) else {},
            llm_template_review=tr,
            header_chars=header_chars,
            preserve_threshold=preserve_score,
            margin_threshold=margin,
        )

        match_conf = float(file_row.template_match_confidence or 0)
        if match_conf < 0.35 and not review.get('is_corrected'):
            review['is_corrected'] = True
            review['field_status'] = 'WARN'
            review['issue_type'] = 'template_uncertain'
            if not review.get('reason'):
                review['reason'] = f'自动匹配置信度较低（{match_conf:.0%}），建议人工核对模板类型'
            review['corrected_value'] = review.get('corrected_template_type') or review.get('original_template_type')

        return review

    def _apply_template_correction_after_review(self, file_row, template_review, extracted, tpl):
        """
        模板类型被纠正时：更新 template_id 并按新模板重抽字段。
        返回 (extracted, tpl, template_corrected, correction_note)。
        """
        if not template_correction_should_reextract(template_review, file_row, self._cfg):
            return extracted, tpl, False, ''

        cid = str(template_review.get('corrected_template_id') or '').strip()
        tpl_row = DocTemplate.query.get(cid)
        if not tpl_row:
            template_review['field_status'] = 'FAIL'
            template_review['issue_type'] = template_review.get('issue_type') or 'template_wrong'
            prev_reason = str(template_review.get('reason') or '').strip()
            template_review['reason'] = (
                f'{prev_reason}；纠正模板不存在({cid})'.strip('；')
                if prev_reason
                else f'纠正模板不存在({cid})'
            )
            return extracted, tpl, False, 'template_not_found'

        original_tid = str(file_row.template_id or '').strip()
        try:
            extracted = reextract_file_fields(
                file_row,
                cid,
                reason=str(template_review.get('reason') or ''),
                cfg=self._cfg,
                original_template_id=original_tid,
                after_review=True,
                commit=False,
                llm_call_fn=self._call_openai_chat,
            )
        except ValueError as exc:
            template_review['field_status'] = 'WARN'
            prev_reason = str(template_review.get('reason') or '').strip()
            template_review['reason'] = (
                f'{prev_reason}；重抽失败: {exc}'.strip('；')
                if prev_reason
                else f'重抽失败: {exc}'
            )
            return extracted, tpl, False, str(exc)

        tpl = tpl_row.to_dict()
        if not tpl.get('template_id'):
            tpl['template_id'] = cid
        return extracted, tpl, True, ''

    def _format_normalize_enabled(self):
        val = self._cfg.get('DOC_AI_REVIEW_FORMAT_NORMALIZE', True)
        if val is None:
            return True
        return str(val).strip().lower() in {'1', 'true', 'yes', 'on'}

    def _merge_field_review_phase(self, file_row, tpl, extracted, parsed, min_conf):
        """字段级复核 merge（规则预填 + LLM）。"""
        field_items = self._compact_field_items(extracted, tpl)
        ocr_full = self._review_ocr_text(file_row)
        extraction_rules = tpl.get('extraction_rules') or {}
        rule_reviews = self._build_rule_field_reviews(field_items, ocr_full, extraction_rules)
        merged = self._merge_review_results(field_items, parsed, rule_reviews, min_conf)
        if self._format_normalize_enabled():
            merged = apply_format_normalization_to_merged(merged, field_items)
        return merged, rule_reviews, field_items

    def _template_review_as_field_row(self, template_review):
        if not isinstance(template_review, dict):
            return None
        return {
            'code': template_review.get('code') or '_template_match',
            'name': template_review.get('name') or '匹配模板类型',
            'confidence': template_review.get('confidence'),
            'is_reasonable': template_review.get('is_reasonable'),
            'is_corrected': template_review.get('is_corrected'),
            'corrected_value': template_review.get('corrected_template_type') or template_review.get('corrected_value'),
            'reason': template_review.get('reason'),
            'issue_type': template_review.get('issue_type'),
            'field_status': template_review.get('field_status'),
            'evidence': template_review.get('evidence'),
            'is_template_review': True,
        }

    def _field_label_map_for_file(self, file_row):
        if not file_row or not file_row.template_id:
            return {}
        tpl = DocTemplate.query.get(file_row.template_id)
        if not tpl:
            return {}
        meta_map = _field_meta_map(tpl.to_dict().get('field_schema'))
        return {
            code: (meta.get('field_name') or code)
            for code, meta in meta_map.items()
        }

    def _enrich_review_batch_results(self, batch_data):
        results = batch_data.get('results') or []
        if not results:
            return batch_data
        file_ids = [r.get('file_id') for r in results if r.get('file_id')]
        files_by_id = {}
        if file_ids:
            rows = DocParseFile.query.filter(DocParseFile.file_id.in_(file_ids)).all()
            files_by_id = {f.file_id: f for f in rows}
        for result in results:
            label_map = self._field_label_map_for_file(files_by_id.get(result.get('file_id')))
            enriched = []
            tpl_fr = self._template_review_as_field_row(result.get('template_review'))
            if tpl_fr:
                enriched.append(tpl_fr)
            for fr in result.get('field_reviews') or []:
                if fr.get('code') == '_template_match':
                    continue
                if not isinstance(fr, dict):
                    continue
                item = dict(fr)
                code = item.get('code')
                if not str(code or '').startswith('table:'):
                    item['name'] = label_map.get(code) or item.get('name') or code
                enriched.append(item)
            llm_raw = result.get('llm_raw') or {}
            if (
                not any(str(fr.get('code') or '').startswith('table:') for fr in enriched)
                and isinstance(llm_raw, dict)
                and llm_raw.get('table_reviews')
            ):
                file_row = files_by_id.get(result.get('file_id'))
                tpl = None
                if file_row and file_row.template_id:
                    tpl_row = DocTemplate.query.get(file_row.template_id)
                    tpl = tpl_row.to_dict() if tpl_row else None
                enriched.extend(
                    self._build_table_field_reviews_for_ui(llm_raw.get('table_reviews'), tpl)
                )
            result['field_reviews'] = enriched
        return batch_data

    def get_review_batch(self, review_batch_id):
        batch = DocAiReviewBatch.query.get(review_batch_id)
        if not batch:
            return jsonify({'code': 404, 'message': 'Review batch not found'}), 404
        data = batch.to_dict(include_results=True)
        self._enrich_review_batch_results(data)
        return jsonify({'code': 200, 'message': 'success', 'data': data})

    def get_review_logs(self, review_batch_id):
        tail = self._read_task_log_tail(self.TASK_TYPE, review_batch_id, tail_lines=400)
        return jsonify({'code': 200, 'message': 'success', 'data': tail})

    def delete_review_batch(self, review_batch_id):
        batch = DocAiReviewBatch.query.get(review_batch_id)
        if not batch:
            return jsonify({'code': 404, 'message': 'Review batch not found'}), 404
        if batch.status == 'RUNNING':
            return jsonify({'code': 400, 'message': '任务运行中，请先停止后再删除'}), 400
        db.session.delete(batch)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'deleted'})

    def retry_review_batch(self, review_batch_id, execute_async_fn):
        batch = DocAiReviewBatch.query.get(review_batch_id)
        if not batch:
            return jsonify({'code': 404, 'message': 'Review batch not found'}), 404
        if batch.status == 'RUNNING':
            return jsonify({'code': 400, 'message': '任务正在运行'}), 400
        DocAiReviewResult.query.filter_by(review_batch_id=review_batch_id).delete()
        batch.status = 'PENDING'
        batch.start_time = None
        batch.end_time = None
        batch.progress_pct = 0.0
        batch.success_count = 0
        batch.failed_count = 0
        batch.error_message = None
        self._clear_task_stop(review_batch_id)
        db.session.commit()
        execute_async_fn(review_batch_id)
        return jsonify({'code': 200, 'message': 'retry started', 'data': batch.to_dict()})

    def stop_review_batch(self, review_batch_id):
        batch = DocAiReviewBatch.query.get(review_batch_id)
        if not batch:
            return jsonify({'code': 404, 'message': 'Review batch not found'}), 404
        self._request_task_stop(review_batch_id)
        batch.status = 'CANCELLED'
        batch.end_time = beijing_now()
        db.session.commit()
        return jsonify({'code': 200, 'message': 'stop requested', 'data': batch.to_dict()})

    def backfill_template_correction_reextract(self):
        """
        扫描「复核已纠正模板但文件行未更新」的记录，按纠正模板重抽并可选用新模板重跑字段复核。
        """
        body = request.get_json(silent=True) or {}
        review_batch_id = str(body.get('review_batch_id') or request.args.get('review_batch_id') or '').strip()
        rerun_field_review = str(body.get('rerun_field_review', 'true')).strip().lower() in {
            '1', 'true', 'yes', 'on',
        }
        try:
            limit = max(1, min(500, int(body.get('limit') or request.args.get('limit') or 200)))
        except (TypeError, ValueError):
            limit = 200

        query = DocAiReviewResult.query.filter(DocAiReviewResult.review_error.is_(None))
        if review_batch_id:
            query = query.filter_by(review_batch_id=review_batch_id)
        rows = query.order_by(DocAiReviewResult.update_time.desc()).all()

        seen_files = set()
        targets = []
        for row in rows:
            fid = row.file_id
            if fid in seen_files:
                continue
            seen_files.add(fid)
            tr = {}
            try:
                tr = json.loads(row.template_review_json or '{}')
            except Exception:
                tr = {}
            if not isinstance(tr, dict) or not tr.get('is_corrected'):
                continue
            cid = str(tr.get('corrected_template_id') or '').strip()
            if not cid:
                continue
            file_row = DocParseFile.query.get(fid)
            if not file_row:
                continue
            if cid == str(file_row.template_id or '').strip():
                continue
            targets.append((row, file_row, tr))
            if len(targets) >= limit:
                break

        min_conf = float(self._cfg.get('DOC_AI_REVIEW_MIN_CONFIDENCE', 0.75))
        stats = {
            'scanned': len(seen_files),
            'targets': len(targets),
            'reextracted': 0,
            'field_review_rerun': 0,
            'skipped': 0,
            'failed': 0,
            'details': [],
        }

        for result_row, file_row, template_review in targets:
            file_id = file_row.file_id
            detail = {'file_id': file_id, 'file_name': file_row.original_name, 'status': 'ok'}
            try:
                extracted = (
                    json.loads(file_row.extracted_fields_json)
                    if file_row.extracted_fields_json
                    else {}
                )
                tpl = None
                if file_row.template_id:
                    tpl_row = DocTemplate.query.get(file_row.template_id)
                    tpl = tpl_row.to_dict() if tpl_row else None
                tpl = tpl or {'template_name': '未知', 'field_schema': [], 'review_prompt': ''}

                extracted, tpl, corrected, note = self._apply_template_correction_after_review(
                    file_row, template_review, extracted, tpl
                )
                if not corrected:
                    stats['skipped'] += 1
                    detail['status'] = 'skipped'
                    detail['note'] = note or 'reextract_not_applied'
                    stats['details'].append(detail)
                    continue

                stats['reextracted'] += 1
                llm_raw = {}
                try:
                    llm_raw = json.loads(result_row.llm_raw_json or '{}')
                except Exception:
                    llm_raw = {}
                if not isinstance(llm_raw, dict):
                    llm_raw = {}
                llm_raw['backfill_template_corrected'] = True
                llm_raw['backfill_correction_note'] = note

                merged = None
                rule_reviews = []
                if rerun_field_review:
                    messages = self._build_review_prompt(file_row, tpl, extracted)
                    llm_text = self._call_llm_for_review(
                        messages,
                        review_batch_id=result_row.review_batch_id,
                        file_id=file_id,
                    )
                    parsed_fields = self._parse_llm_json(llm_text)
                    if not parsed_fields.get('field_reviews') and not parsed_fields.get('overall_status'):
                        raise RuntimeError('字段复核返回无效 JSON')
                    merged, rule_reviews, _ = self._merge_field_review_phase(
                        file_row, tpl, extracted, parsed_fields, min_conf
                    )
                    llm_raw['llm_backfill_phase2'] = parsed_fields
                    stats['field_review_rerun'] += 1

                field_reviews = []
                corrected_fields = {}
                overall_status = str(result_row.overall_status or 'WARN').upper()
                overall_confidence = float(result_row.overall_confidence or 0)

                if merged:
                    field_reviews = merged.get('field_reviews') or []
                    field_reviews = [fr for fr in field_reviews if fr.get('code') != '_template_match']
                    corrected_fields = merged.get('corrected_fields') or {}
                    overall_status = str(merged.get('overall_status') or overall_status).upper()
                    overall_confidence = float(merged.get('overall_confidence') or overall_confidence)

                tpl_field_row = self._template_review_as_field_row(template_review)
                if tpl_field_row:
                    field_reviews.insert(0, tpl_field_row)

                tpl_status = str(template_review.get('field_status') or 'PASS').upper()
                rank = {'PASS': 0, 'WARN': 1, 'FAIL': 2}
                if rank.get(tpl_status, 0) > rank.get(overall_status, 0):
                    overall_status = tpl_status

                result_row.overall_status = overall_status
                result_row.overall_confidence = overall_confidence
                result_row.field_reviews_json = json.dumps(field_reviews, ensure_ascii=False)
                result_row.corrected_fields_json = json.dumps(corrected_fields, ensure_ascii=False)
                result_row.original_fields_json = json.dumps(
                    extracted.get('fields') if isinstance(extracted, dict) else {},
                    ensure_ascii=False,
                )
                result_row.template_review_json = json.dumps(template_review, ensure_ascii=False)
                if merged:
                    llm_raw['merged_backfill'] = merged
                    llm_raw['rule_prefill_backfill'] = rule_reviews
                result_row.llm_raw_json = json.dumps(llm_raw, ensure_ascii=False)

                db.session.commit()
                try:
                    sync_structured_field_results(
                        file_id,
                        review_dict=result_row.to_dict(),
                        review_batch_id=result_row.review_batch_id,
                    )
                except Exception:
                    db.session.rollback()
                detail['status'] = 'reextracted'
                detail['template_id'] = file_row.template_id
            except Exception as exc:
                db.session.rollback()
                stats['failed'] += 1
                detail['status'] = 'failed'
                detail['error'] = str(exc)[:500]
            stats['details'].append(detail)

        return jsonify({'code': 200, 'message': 'success', 'data': stats})

    def _build_table_field_reviews_for_ui(self, all_table_reviews, tpl):
        """将附录表行复核结果展平为字段级 field_reviews，供复核详情页展示。"""
        col_cfg = get_table_column_config(tpl or {})
        canonical = col_cfg.get('canonical') or []
        aliases = col_cfg.get('aliases') or {}

        def _label(code):
            names = aliases.get(code) or []
            return str(names[0]).strip() if names else code

        rows_out = []
        for tbl in all_table_reviews or []:
            tbl_id = str(tbl.get('table_id') or '')
            tbl_title = str(tbl.get('title') or tbl_id)
            for rr in tbl.get('row_reviews') or []:
                if not isinstance(rr, dict):
                    continue
                extracted = rr.get('extracted_cells') or {}
                corrected = rr.get('corrected_cells') or {}
                if isinstance(extracted, str):
                    try:
                        extracted = json.loads(extracted)
                    except Exception:
                        extracted = {}
                if isinstance(corrected, str):
                    try:
                        corrected = json.loads(corrected)
                    except Exception:
                        corrected = {}
                row_idx = int(rr.get('row_index') or 0)
                row_st = str(rr.get('review_status') or 'PASS').upper()
                row_reason = str(rr.get('review_reason') or '').strip()
                cell_reviews = rr.get('cell_reviews') if isinstance(rr.get('cell_reviews'), dict) else {}
                for col in canonical:
                    ext = str(extracted.get(col) or '').strip()
                    corr = str(corrected.get(col) or '').strip()
                    cr = cell_reviews.get(col) if isinstance(cell_reviews, dict) else None
                    if isinstance(cr, dict):
                        ext = str(cr.get('extracted') or ext).strip()
                        corr = str(cr.get('corrected') if cr.get('corrected') is not None else corr).strip()
                        cell_corr = bool(cr.get('is_corrected'))
                        col_st = str(cr.get('field_status') or row_st).upper()
                        col_reason = str(cr.get('reason') or row_reason).strip()
                        issue_type = str(cr.get('issue_type') or 'ok').strip()
                    else:
                        cell_corr = bool(rr.get('is_corrected')) and corr and corr != ext
                        col_st = row_st
                        col_reason = row_reason
                        issue_type = 'table_cell_review' if row_st in ('WARN', 'FAIL') else 'ok'
                    if not ext and not corr:
                        continue
                    code = f'table:{tbl_id}:{row_idx}:{col}'
                    rows_out.append({
                        'code': code,
                        'name': f'{tbl_title} 第{row_idx + 1}行 {_label(col)}',
                        'original_value': ext,
                        'corrected_value': corr if cell_corr else ext,
                        'field_status': col_st,
                        'is_corrected': cell_corr,
                        'is_reasonable': col_st == 'PASS',
                        'reason': col_reason,
                        'issue_type': issue_type,
                        'confidence': None,
                    })
        return rows_out

    def _table_llm_review_enabled(self):
        return str(self._cfg.get('DOC_AI_REVIEW_TABLE_LLM_ENABLED', True)).strip().lower() in {
            '1', 'true', 'yes', 'on',
        }

    def _table_rule_fallback_enabled(self):
        return str(self._cfg.get('DOC_AI_REVIEW_TABLE_RULE_FALLBACK', True)).strip().lower() in {
            '1', 'true', 'yes', 'on',
        }

    def _apply_table_row_reviews(self, tables, row_reviews_by_id):
        """将 row_reviews 写回 ORM，返回 all_table_reviews 与统计。"""
        overall_rank = {'PASS': 0, 'WARN': 1, 'FAIL': 2}
        overall_status = 'PASS'
        total_corrected = 0
        all_table_reviews = []

        for tbl in tables:
            rows_orm = (
                DocParseTableRow.query.filter_by(table_record_id=tbl.table_record_id)
                .order_by(DocParseTableRow.row_index.asc())
                .all()
            )
            tbl_status = 'PASS'
            row_reviews_out = []
            for row_orm in rows_orm:
                rr = row_reviews_by_id.get(row_orm.row_record_id)
                if not rr:
                    continue
                corrected = rr.get('corrected_cells') or {}
                row_orm.corrected_cells_json = json.dumps(corrected, ensure_ascii=False)
                row_orm.is_corrected = bool(rr.get('is_corrected'))
                row_orm.review_status = rr.get('review_status') or ''
                row_orm.review_reason = rr.get('review_reason') or ''
                if row_orm.is_corrected:
                    total_corrected += 1
                row_st = str(rr.get('review_status') or 'PASS').upper()
                if overall_rank.get(row_st, 0) > overall_rank.get(tbl_status, 0):
                    tbl_status = row_st
                row_reviews_out.append(rr)

            tbl.review_status = tbl_status
            if overall_rank.get(tbl_status, 0) > overall_rank.get(overall_status, 0):
                overall_status = tbl_status
            all_table_reviews.append({
                'table_id': tbl.table_id,
                'title': tbl.title,
                'review_status': tbl_status,
                'row_count': len(rows_orm),
                'row_reviews': row_reviews_out,
            })
        return all_table_reviews, overall_status, total_corrected

    def _review_tables_rules(self, file_row, tables):
        """按表规则复核（LLM 失败时的回退）。"""
        ocr_text = file_row.ocr_text or ''
        all_table_reviews = []
        overall_rank = {'PASS': 0, 'WARN': 1, 'FAIL': 2}
        overall_status = 'PASS'
        row_reviews_by_id = {}

        for tbl in tables:
            rows_orm = (
                DocParseTableRow.query.filter_by(table_record_id=tbl.table_record_id)
                .order_by(DocParseTableRow.row_index.asc())
                .all()
            )
            row_items = [r.to_dict() for r in rows_orm]
            excerpt = _ocr_excerpt(ocr_text, tbl.title or '')
            batch_result = review_table_rows(
                row_items,
                ocr_excerpt=excerpt,
                extract_method=tbl.extract_method or '',
            )
            tbl_status = batch_result.get('overall_status') or 'PASS'
            if overall_rank.get(tbl_status, 0) > overall_rank.get(overall_status, 0):
                overall_status = tbl_status
            tbl.review_status = tbl_status
            row_reviews_out = []
            for rr, row_orm in zip(batch_result.get('row_reviews') or [], rows_orm):
                rr = dict(rr)
                rr['row_record_id'] = row_orm.row_record_id
                rr['table_id'] = tbl.table_id
                row_reviews_by_id[row_orm.row_record_id] = rr
                row_reviews_out.append(rr)
            all_table_reviews.append({
                'table_id': tbl.table_id,
                'title': tbl.title,
                'review_status': tbl_status,
                'row_count': len(rows_orm),
                'row_reviews': row_reviews_out,
            })
        return row_reviews_by_id, all_table_reviews, overall_status, 'rule_v1'

    def _review_tables_one_inner(self, file_id, file_row, tpl, review_batch_id):
        """table_registry 模式：单文件单次 LLM 基于 OCR 复核全部附录行；失败时可回退规则复核。"""
        self._debug_log(
            'H2',
            'doc_review_handlers.py:_review_tables_one_inner',
            'review tables entry',
            {
                'file_id': file_id,
                'parse_status': file_row.status,
                'has_tables_json': bool(file_row.extracted_tables_json),
            },
        )
        tables = ensure_appendix_tables_for_review(
            file_row, tpl, cfg=self._cfg, llm_call_fn=self._call_openai_chat,
        )
        self._debug_log(
            'H2',
            'doc_review_handlers.py:_review_tables_one_inner',
            'tables loaded',
            {'file_id': file_id, 'table_count': len(tables)},
        )
        if not tables:
            hint = table_extract_failure_hint(file_row)
            raise RuntimeError(
                f'未找到附录表格数据（解析状态={file_row.status or "未知"}）。{hint}'
            )

        review_engine = 'rule_v1'
        llm_batch = None
        llm_error = ''
        if self._table_llm_review_enabled():
            try:
                ocr_for_review = self._review_ocr_text(file_row)
                llm_batch = review_tables_with_llm(
                    ocr_for_review,
                    tables,
                    tpl,
                    cfg=self._cfg,
                    llm_call_fn=self._call_openai_chat,
                )
                review_engine = llm_batch.get('review_engine') or 'llm_v1'
            except Exception as exc:
                llm_error = str(exc)[:500]
                if not self._table_rule_fallback_enabled():
                    raise RuntimeError(f'附录表 LLM 复核失败：{llm_error}') from exc

        if llm_batch:
            row_reviews_by_id = {
                rr['row_record_id']: rr
                for rr in (llm_batch.get('row_reviews') or [])
                if rr.get('row_record_id')
            }
            all_table_reviews, overall_status, total_corrected = self._apply_table_row_reviews(
                tables, row_reviews_by_id,
            )
            overall_confidence = float(llm_batch.get('overall_confidence') or 0.85)
            summary = str(llm_batch.get('summary') or '').strip()
            review_reason = summary or f'LLM 单次复核完成，纠正 {total_corrected} 行'
        else:
            row_reviews_by_id, all_table_reviews, overall_status, review_engine = (
                self._review_tables_rules(file_row, tables)
            )
            all_table_reviews, overall_status, total_corrected = self._apply_table_row_reviews(
                tables, row_reviews_by_id,
            )
            overall_confidence = 0.85 if overall_status == 'PASS' else 0.6
            review_reason = f'表格规则复核完成，表数={len(tables)}'
            if llm_error:
                review_reason = f'{review_reason}（LLM 未用：{llm_error}）'

        field_reviews = [
            {
                'code': '_table_review_summary',
                'name': '附录表格复核',
                'field_status': overall_status,
                'is_corrected': total_corrected > 0,
                'original_value': f'共 {len(tables)} 表',
                'corrected_value': f'共 {len(tables)} 表，纠正 {total_corrected} 行',
                'reason': review_reason,
                'issue_type': 'table_review',
            }
        ]
        field_reviews.extend(self._build_table_field_reviews_for_ui(all_table_reviews, tpl))

        llm_raw = {
            'review_type': 'table_registry',
            'review_engine': review_engine,
            'table_reviews': all_table_reviews,
        }
        if llm_batch:
            llm_raw['llm_summary'] = llm_batch.get('summary')
            llm_raw['duration_sec'] = llm_batch.get('duration_sec')
        if llm_error:
            llm_raw['llm_error'] = llm_error

        result = DocAiReviewResult(
            result_id=self._generate_id('DRVR'),
            file_id=file_id,
            review_batch_id=review_batch_id,
            overall_status=overall_status,
            overall_confidence=overall_confidence,
            field_reviews_json=json.dumps(field_reviews, ensure_ascii=False),
            corrected_fields_json=json.dumps({}, ensure_ascii=False),
            original_fields_json=json.dumps(
                json.loads(file_row.extracted_fields_json or '{}').get('fields') or {},
                ensure_ascii=False,
            ),
            template_review_json=json.dumps(
                {'extraction_mode': 'table_registry', 'is_corrected': False},
                ensure_ascii=False,
            ),
            llm_raw_json=json.dumps(llm_raw, ensure_ascii=False),
        )
        db.session.add(result)
        db.session.commit()
        try:
            sync_structured_field_results(
                file_id,
                review_dict=result.to_dict(),
                review_batch_id=review_batch_id,
            )
        except Exception:
            db.session.rollback()
        return 'success'

    def execute_review_async(self, app, review_batch_id):
        def _run():
            self._run_review(review_batch_id, flask_app=app)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()

    def _review_ocr_text(self, file_row):
        """复核用 OCR 全文；仅当 DOC_AI_REVIEW_OCR_MAX_CHARS>0 时启用可选上限。"""
        raw = str(file_row.ocr_text or '')
        try:
            max_chars = int(self._cfg.get('DOC_AI_REVIEW_OCR_MAX_CHARS') or 0)
        except (TypeError, ValueError):
            max_chars = 0
        if max_chars > 0:
            return raw[:max_chars]
        return raw

    def _compact_field_items(self, extracted, template_dict):
        fields = extracted.get('fields') if isinstance(extracted, dict) else {}
        if not isinstance(fields, dict):
            fields = {}
        schema = normalize_template_schema(template_dict.get('field_schema'))
        label_map = {}
        group_map = {}
        meta_by_code = {}
        for item in schema.get('fields') or []:
            if not isinstance(item, dict) or not item.get('code'):
                continue
            code = item['code']
            label_map[code] = item.get('name') or item.get('label') or code
            group_map[code] = item.get('group') or ''
            meta_by_code[code] = item
        for detail in extracted.get('field_details') or []:
            if not isinstance(detail, dict) or not detail.get('code'):
                continue
            code = detail['code']
            label_map.setdefault(code, detail.get('name') or code)
        items = []
        for code, value in fields.items():
            meta = meta_by_code.get(code) or {}
            items.append({
                'code': code,
                'name': label_map.get(code, code),
                'group': group_map.get(code, ''),
                'type': meta.get('type') or 'string',
                'required': bool(meta.get('required')),
                'value': value if value is not None else '',
            })
        return items

    def _build_review_prompt(self, file_row, template_dict, extracted):
        min_conf = float(self._cfg.get('DOC_AI_REVIEW_MIN_CONFIDENCE', 0.75))
        custom_prompt = str(template_dict.get('review_prompt') or '').strip()
        system_content = custom_prompt or DEFAULT_REVIEW_SYSTEM_PROMPT
        system_content = system_content.replace('{min_confidence}', str(min_conf))
        if custom_prompt and '{min_confidence}' not in custom_prompt and 'confidence' not in custom_prompt.lower():
            system_content = (
                f'{system_content}\n\n审核阈值：confidence 低于 {min_conf} 时必须 is_corrected=true。'
            )

        ocr_text = self._review_ocr_text(file_row)
        field_items = self._compact_field_items(extracted, template_dict)
        extraction_rules = template_dict.get('extraction_rules') or {}
        rules_by_code = {}
        if isinstance(extraction_rules, dict):
            rules_by_code = extraction_rules.get('fields') or {}
        fields_payload = []
        for item in field_items:
            rule = rules_by_code.get(item['code']) if isinstance(rules_by_code, dict) else {}
            hints = self._hint_keywords(item.get('name'), rule)
            fields_payload.append({
                **item,
                'extraction_hint': ' / '.join(hints) if hints else item.get('name'),
            })

        catalog = self._active_templates_catalog()
        full_catalog = self._full_templates_catalog()
        ocr_header = _ocr_header(ocr_text, header_chars=int(self._cfg.get('DOC_AI_REVIEW_OCR_HEADER_CHARS') or 2500))
        doc_title = _extract_doc_title_from_fields(extracted)
        if not doc_title:
            doc_title = _first_title_line(ocr_header)
        template_rule_scores = rank_templates_for_document(
            full_catalog,
            filename=file_row.original_name or '',
            ocr_text=ocr_text,
            extracted=extracted,
            header_chars=int(self._cfg.get('DOC_AI_REVIEW_OCR_HEADER_CHARS') or 2500),
        )
        user_payload = {
            'filename': file_row.original_name,
            'document_title_signals': {
                'extracted_doc_title': doc_title,
                'ocr_header_excerpt': ocr_header[:800],
                'hint': '改判模板类型时必须优先核对 filename 与上述标题证据，勿仅凭项目名称/文号推断。',
            },
            'matched_template': {
                'template_id': template_dict.get('template_id') or file_row.template_id,
                'template_name': template_dict.get('template_name'),
                'template_code': template_dict.get('template_code'),
                'template_type': template_display_label(template_dict),
                'match_confidence': float(file_row.template_match_confidence or 0),
            },
            'template_rule_scores': template_rule_scores[:5],
            'available_templates': catalog,
            'min_confidence': min_conf,
            'field_count': len(fields_payload),
            'fields': fields_payload,
            'ocr_text': ocr_text,
            'ocr_char_count': len(ocr_text),
            'instructions': (
                '请基于完整 ocr_text 审核 matched_template 与全部 fields。'
                '模板类型：filename 与 document_title_signals 权重最高；'
                '「项目建议书」与「立项批复」是不同类别，不得混淆。'
                '无充分证据时保持 matched_template 不变（is_corrected=false）。'
                '字段缺失/错误须 is_corrected=true；field_reviews 数量必须等于 field_count。'
            ),
        }
        user_content = json.dumps(user_payload, ensure_ascii=False)
        self._debug_log(
            'B',
            'doc_review_handlers._build_review_prompt',
            'compact prompt built',
            {
                'file_id': file_row.file_id,
                'sys_len': len(system_content),
                'user_len': len(user_content),
                'field_count': len(field_items),
            },
        )
        return [
            {'role': 'system', 'content': system_content},
            {'role': 'user', 'content': user_content},
        ]

    def _call_llm_for_review(self, messages, *, review_batch_id='', file_id=''):
        timeout_sec = int(self._cfg.get('DOC_AI_REVIEW_TIMEOUT_SEC') or 300)
        max_retries = max(1, int(self._cfg.get('DOC_AI_REVIEW_MAX_RETRIES') or 2))
        max_tokens = int(self._cfg.get('DOC_AI_REVIEW_MAX_TOKENS') or 4096)
        review_model = str(self._cfg.get('TABLE_TYPE_AI_MODEL') or '').strip() or str(
            self._cfg.get('DOC_AI_REVIEW_MODEL') or ''
        )
        temperature = float(self._cfg.get('TABLE_TYPE_AI_TEMPERATURE', 0))
        extra_payload = {'max_tokens': max_tokens}
        if review_model:
            extra_payload['model'] = review_model
        if should_disable_thinking_for_structured_json(review_model):
            extra_payload['thinking'] = {'type': 'disabled'}
        last_err = ''
        for attempt in range(1, max_retries + 1):
            started = time.time()
            self._debug_log(
                'A',
                'doc_review_handlers._call_llm_for_review',
                'llm attempt start',
                {
                    'review_batch_id': review_batch_id,
                    'file_id': file_id,
                    'attempt': attempt,
                    'timeout_sec': timeout_sec,
                },
            )
            try:
                llm_text, raw_json = self._call_openai_chat(
                    messages,
                    timeout_sec=timeout_sec,
                    temperature=temperature,
                    extra_payload=extra_payload,
                )
                if not str(llm_text or '').strip():
                    choices = raw_json.get('choices') if isinstance(raw_json, dict) else []
                    if choices and isinstance(choices[0], dict):
                        msg = choices[0].get('message') or {}
                        llm_text = str(msg.get('reasoning_content') or '')
                elapsed = round(time.time() - started, 2)
                self._debug_log(
                    'A',
                    'doc_review_handlers._call_llm_for_review',
                    'llm attempt ok',
                    {'attempt': attempt, 'elapsed_sec': elapsed, 'out_len': len(llm_text or '')},
                    run_id='post-fix',
                )
                return llm_text
            except Exception as exc:
                last_err = str(exc)
                elapsed = round(time.time() - started, 2)
                self._debug_log(
                    'A',
                    'doc_review_handlers._call_llm_for_review',
                    'llm attempt failed',
                    {'attempt': attempt, 'elapsed_sec': elapsed, 'error': last_err[:300]},
                )
                self._log_task_stage(
                    review_batch_id,
                    self.TASK_TYPE,
                    'LLM_RETRY',
                    f'file={file_id}, attempt={attempt}/{max_retries}, err={last_err[:200]}',
                    'WARN',
                )
                if attempt >= max_retries:
                    break
                time.sleep(min(5, attempt * 2))
        raise RuntimeError(last_err or 'AI request failed')

    def _run_review(self, review_batch_id, flask_app=None):
        outer_ctx = flask_app.app_context() if flask_app is not None else None
        if outer_ctx is not None:
            outer_ctx.push()
        try:
            self._run_review_inner(review_batch_id, flask_app=flask_app)
        finally:
            if outer_ctx is not None:
                db.session.remove()
                outer_ctx.pop()

    def _refresh_review_counters(self, review_batch_id):
        batch = DocAiReviewBatch.query.get(review_batch_id)
        if not batch:
            return None
        total = int(batch.total_files or 0) or 1
        success = DocAiReviewResult.query.filter_by(
            review_batch_id=review_batch_id,
        ).filter(DocAiReviewResult.review_error.is_(None)).count()
        failed = DocAiReviewResult.query.filter_by(
            review_batch_id=review_batch_id,
        ).filter(DocAiReviewResult.review_error.isnot(None)).count()
        batch.success_count = success
        batch.failed_count = failed
        batch.progress_pct = round(min(100.0, (success + failed) * 100.0 / total), 2)
        db.session.commit()
        return batch

    def _run_review_inner(self, review_batch_id, flask_app=None):
        batch = DocAiReviewBatch.query.get(review_batch_id)
        if not batch:
            return
        self._clear_task_stop(review_batch_id)
        batch.status = 'RUNNING'
        batch.start_time = beijing_now()
        batch.end_time = None
        db.session.commit()
        self._log_task_stage(review_batch_id, self.TASK_TYPE, 'REVIEW_START', batch.review_name or '')

        file_ids = json.loads(batch.file_ids_json) if batch.file_ids_json else []
        max_workers = max(1, int(self._cfg.get('DOC_AI_REVIEW_MAX_WORKERS') or 4))

        def _review_one(file_id):
            if flask_app is not None:
                ctx = flask_app.app_context()
                ctx.push()
            try:
                return _review_one_inner(file_id)
            except Exception as exc:
                db.session.rollback()
                try:
                    _save_failed_result(file_id, str(exc))
                except Exception:
                    db.session.rollback()
                return 'failed'
            finally:
                if flask_app is not None:
                    db.session.remove()
                    ctx.pop()

        def _save_failed_result(file_id, err_msg):
            result = DocAiReviewResult(
                result_id=self._generate_id('DRVR'),
                file_id=file_id,
                review_batch_id=review_batch_id,
                overall_status='FAIL',
                overall_confidence=0,
                review_error=str(err_msg)[:2000],
            )
            db.session.add(result)
            db.session.commit()

        def _review_one_inner(file_id):
            if self._is_task_stop_requested(review_batch_id):
                return 'cancelled'
            file_row = DocParseFile.query.get(file_id)
            if not file_row:
                return 'skipped'
            extracted = json.loads(file_row.extracted_fields_json) if file_row.extracted_fields_json else {}
            tpl = None
            if file_row.template_id:
                tpl_row = DocTemplate.query.get(file_row.template_id)
                tpl = tpl_row.to_dict() if tpl_row else None
            tpl = tpl or {'template_name': '未知', 'field_schema': [], 'review_prompt': ''}
            if file_row.template_id and not tpl.get('template_id'):
                tpl['template_id'] = file_row.template_id

            if get_extraction_mode(tpl) == 'table_registry':
                table_review_on = str(
                    self._cfg.get('DOC_AI_REVIEW_TABLE_ENABLED', True)
                ).strip().lower() in {'1', 'true', 'yes', 'on'}
                if table_review_on:
                    return self._review_tables_one_inner(file_id, file_row, tpl, review_batch_id)

            # 阶段 1：模板类型 + 字段复核（同次 LLM，字段结果在模板纠正时丢弃）
            messages = self._build_review_prompt(file_row, tpl, extracted)
            llm_text = self._call_llm_for_review(
                messages,
                review_batch_id=review_batch_id,
                file_id=file_id,
            )
            parsed_phase1 = self._parse_llm_json(llm_text)
            if not parsed_phase1.get('field_reviews') and not parsed_phase1.get('overall_status'):
                raise RuntimeError('AI 返回内容无法解析为有效 JSON，请检查模板 Prompt 或更换模型')

            catalog = self._active_templates_catalog()
            template_review = self._build_template_review(
                parsed_phase1, file_row, tpl, catalog, extracted
            )
            extracted, tpl, template_corrected, correction_note = (
                self._apply_template_correction_after_review(
                    file_row, template_review, extracted, tpl
                )
            )

            min_conf = float(self._cfg.get('DOC_AI_REVIEW_MIN_CONFIDENCE', 0.75))

            # 阶段 2：在生效模板与抽取结果上执行字段级 AI 复核
            if template_corrected:
                messages2 = self._build_review_prompt(file_row, tpl, extracted)
                llm_text2 = self._call_llm_for_review(
                    messages2,
                    review_batch_id=review_batch_id,
                    file_id=file_id,
                )
                parsed_fields = self._parse_llm_json(llm_text2)
                if not parsed_fields.get('field_reviews') and not parsed_fields.get('overall_status'):
                    raise RuntimeError(
                        '模板纠正后字段复核返回无效 JSON，请检查模板 Prompt 或更换模型'
                    )
                parsed_for_merge = parsed_fields
                llm_phase2 = parsed_fields
            else:
                parsed_for_merge = parsed_phase1
                llm_phase2 = None

            merged, rule_reviews, _field_items = self._merge_field_review_phase(
                file_row, tpl, extracted, parsed_for_merge, min_conf
            )

            field_reviews = merged.get('field_reviews') or []
            field_reviews = [fr for fr in field_reviews if fr.get('code') != '_template_match']
            tpl_field_row = self._template_review_as_field_row(template_review)
            if tpl_field_row:
                field_reviews.insert(0, tpl_field_row)
            corrected_fields = merged.get('corrected_fields') or {}
            original_fields = extracted.get('fields') if isinstance(extracted, dict) else {}

            overall_status = str(merged.get('overall_status') or 'WARN').upper()
            tpl_status = str(template_review.get('field_status') or 'PASS').upper()
            rank = {'PASS': 0, 'WARN': 1, 'FAIL': 2}
            if rank.get(tpl_status, 0) > rank.get(overall_status, 0):
                overall_status = tpl_status

            llm_raw_payload = {
                'llm_phase1': parsed_phase1,
                'merged': merged,
                'rule_prefill': rule_reviews,
                'template_review': template_review,
                'template_corrected': template_corrected,
                'correction_note': correction_note,
            }
            if llm_phase2 is not None:
                llm_raw_payload['llm_phase2'] = llm_phase2
            else:
                llm_raw_payload['llm'] = parsed_phase1

            result = DocAiReviewResult(
                result_id=self._generate_id('DRVR'),
                file_id=file_id,
                review_batch_id=review_batch_id,
                overall_status=overall_status,
                overall_confidence=float(merged.get('overall_confidence') or 0),
                field_reviews_json=json.dumps(field_reviews, ensure_ascii=False),
                corrected_fields_json=json.dumps(corrected_fields, ensure_ascii=False),
                original_fields_json=json.dumps(original_fields, ensure_ascii=False),
                template_review_json=json.dumps(template_review, ensure_ascii=False),
                llm_raw_json=json.dumps(llm_raw_payload, ensure_ascii=False),
            )
            db.session.add(result)
            db.session.commit()
            try:
                review_payload = result.to_dict()
                sync_structured_field_results(
                    file_id,
                    review_dict=review_payload,
                    review_batch_id=review_batch_id,
                )
            except Exception:
                db.session.rollback()
            return 'success'

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(_review_one, fid): fid for fid in file_ids}
            for fut in as_completed(futures):
                try:
                    fut.result()
                except Exception as exc:
                    db.session.rollback()
                    try:
                        _save_failed_result(futures[fut], str(exc))
                    except Exception:
                        db.session.rollback()
                self._refresh_review_counters(review_batch_id)

        batch = DocAiReviewBatch.query.get(review_batch_id)
        success = int(batch.success_count or 0)
        failed = int(batch.failed_count or 0)
        if self._is_task_stop_requested(review_batch_id):
            batch.status = 'CANCELLED'
        elif failed and success:
            batch.status = 'PARTIAL_SUCCESS'
        elif failed and not success:
            batch.status = 'FAILED'
        else:
            batch.status = 'SUCCESS'
        batch.end_time = beijing_now()
        batch.progress_pct = 100.0
        db.session.commit()
        self._log_task_stage(
            review_batch_id,
            self.TASK_TYPE,
            'REVIEW_DONE',
            f'status={batch.status}, success={success}, failed={failed}',
        )
