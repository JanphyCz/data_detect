"""模板类型复核规则：强化文件名、OCR 标题与抽取 doc_title 的权重。"""

import re
from typing import Any, Dict, List, Optional, Tuple

from app.doc_template_matcher import get_match_config
from app.doc_template_presets import template_display_label

# 易混淆模板对的互斥关键词（出现 A 侧信号时不应改判为 B）
_TEMPLATE_CONFLICTS = (
    {
        'keep_codes': ('project_proposal_reply',),
        'keep_signals': ('项目建议书', '建议书批复', '建议书的批复'),
        'reject_labels': ('立项批复', '立项', '项目立项'),
        'reject_codes': ('project_approval',),
    },
    {
        'keep_codes': ('project_approval',),
        'keep_signals': ('立项批复', '立项的批复'),
        'reject_labels': ('项目建议书', '建议书批复'),
        'reject_codes': ('project_proposal_reply',),
    },
)


def _safe_str(value) -> str:
    if value is None:
        return ''
    return str(value).strip()


def _ocr_header(ocr_text: str, header_chars: int = 2500) -> str:
    ocr = ocr_text or ''
    n = max(500, min(len(ocr), int(header_chars or 2500)))
    return ocr[:n]


def _extract_doc_title_from_fields(extracted: dict) -> str:
    if not isinstance(extracted, dict):
        return ''
    fields = extracted.get('fields') if isinstance(extracted.get('fields'), dict) else {}
    grouped = extracted.get('fields_grouped') or {}
    if isinstance(grouped, dict):
        for part in (grouped.get('common') or {}, grouped.get('specific') or {}):
            if isinstance(part, dict) and part.get('doc_title'):
                return _safe_str(part.get('doc_title'))
    return _safe_str(fields.get('doc_title'))


def _first_title_line(ocr_header: str) -> str:
    """取 OCR 头部最可能的公文标题行（前若干非空行拼接）。"""
    lines = []
    for line in (ocr_header or '').splitlines():
        t = _safe_str(line)
        if not t or len(t) < 4:
            continue
        if re.match(r'^第\s*\d+\s*页', t):
            continue
        lines.append(t)
        if len(lines) >= 3:
            break
    return ' '.join(lines)[:240]


def score_template_against_text(
    template_dict: dict,
    *,
    filename: str = '',
    ocr_header: str = '',
    doc_title: str = '',
) -> Dict[str, Any]:
    """按 match_config 对单模板打分（越高越匹配）。"""
    mc = get_match_config(template_dict) or {}
    score = 0.0
    hits: List[str] = []
    fn = filename or ''
    head = ocr_header or ''
    title = doc_title or ''
    combined = f'{fn}\n{title}\n{head}'

    def _add(delta: float, tag: str):
        nonlocal score
        score += delta
        if tag:
            hits.append(tag)

    for kw in mc.get('positive') or mc.get('positive_keywords') or []:
        kw_text = _safe_str(kw)
        if not kw_text:
            continue
        if kw_text in fn:
            _add(4.0, f'filename+:{kw_text}')
        if kw_text in title:
            _add(4.5, f'doc_title+:{kw_text}')
        if kw_text in head:
            _add(3.0, f'header+:{kw_text}')

    for pat in mc.get('title_patterns') or []:
        try:
            if re.search(pat, title, re.IGNORECASE):
                _add(5.5, f'title_pattern_doc_title:{pat[:40]}')
            elif re.search(pat, head[:1200], re.IGNORECASE):
                _add(5.0, f'title_pattern_header:{pat[:40]}')
            elif re.search(pat, fn, re.IGNORECASE):
                _add(4.0, f'title_pattern_filename:{pat[:40]}')
        except re.error:
            continue

    for kw in mc.get('negative') or mc.get('negative_keywords') or []:
        kw_text = _safe_str(kw)
        if not kw_text:
            continue
        if kw_text in fn or kw_text in title:
            _add(-8.0, f'neg_filename_title:{kw_text}')
        elif kw_text in head[:1500]:
            _add(-5.0, f'neg_header:{kw_text}')

    try:
        score += float(mc.get('priority') or 0) * 0.05
    except (TypeError, ValueError):
        pass

    label = template_display_label(template_dict)
    return {
        'template_id': template_dict.get('template_id'),
        'template_code': template_dict.get('template_code'),
        'template_type': label,
        'score': round(score, 3),
        'hits': hits,
    }


def rank_templates_for_document(
    catalog: List[dict],
    *,
    filename: str = '',
    ocr_text: str = '',
    extracted: Optional[dict] = None,
    header_chars: int = 2500,
) -> List[Dict[str, Any]]:
    header = _ocr_header(ocr_text, header_chars)
    doc_title = _extract_doc_title_from_fields(extracted or {})
    if not doc_title:
        doc_title = _first_title_line(header)
    ranked = []
    for item in catalog or []:
        tpl = dict(item)
        if tpl.get('extraction_rules') is None and item.get('template_id'):
            pass
        ranked.append(
            score_template_against_text(
                tpl,
                filename=filename,
                ocr_header=header,
                doc_title=doc_title,
            )
        )
    ranked.sort(key=lambda x: (-x['score'], x.get('template_type') or ''))
    return ranked


def _find_catalog_item(catalog: List[dict], *, template_id: str = '', type_label: str = '') -> Optional[dict]:
    tid = _safe_str(template_id)
    label = _safe_str(type_label)
    for item in catalog or []:
        if tid and item.get('template_id') == tid:
            return item
        if label and (
            _safe_str(item.get('category')) == label
            or _safe_str(item.get('template_name')) == label
            or template_display_label(item) == label
        ):
            return item
    return None


def _has_conflict_signal(text: str, signals: Tuple[str, ...]) -> bool:
    blob = _safe_str(text)
    return any(s and s in blob for s in signals)


def build_rule_template_review(
    *,
    file_row,
    matched_tpl: dict,
    catalog: List[dict],
    extracted: dict,
    llm_template_review: Optional[dict] = None,
    header_chars: int = 2500,
    preserve_threshold: float = 6.0,
    margin_threshold: float = 3.0,
) -> Dict[str, Any]:
    """
    规则层模板审核：当文件名/OCR 标题强支持当前匹配时，抑制 LLM 误改模板类型。
    返回结构与 template_review 兼容，并含 rule_meta。
    """
    llm_tr = llm_template_review if isinstance(llm_template_review, dict) else {}
    original = template_display_label(matched_tpl)
    ocr_text = str(getattr(file_row, 'ocr_text', None) or '')
    filename = str(getattr(file_row, 'original_name', None) or '')
    header = _ocr_header(ocr_text, header_chars)
    doc_title = _extract_doc_title_from_fields(extracted)
    if not doc_title:
        doc_title = _first_title_line(header)

    ranked = rank_templates_for_document(
        catalog,
        filename=filename,
        ocr_text=ocr_text,
        extracted=extracted,
        header_chars=header_chars,
    )
    current_id = _safe_str(matched_tpl.get('template_id'))
    current_code = _safe_str(matched_tpl.get('template_code'))
    current_score = 0.0
    for r in ranked:
        if r.get('template_id') == current_id:
            current_score = float(r.get('score') or 0)
            break

    llm_corrected_label = _safe_str(
        llm_tr.get('corrected_template_type') or llm_tr.get('corrected_type')
    )
    llm_corrected_id = _safe_str(llm_tr.get('corrected_template_id'))
    corrected_item = _find_catalog_item(
        catalog, template_id=llm_corrected_id, type_label=llm_corrected_label,
    )
    corrected_score = 0.0
    if corrected_item:
        for r in ranked:
            if r.get('template_id') == corrected_item.get('template_id'):
                corrected_score = float(r.get('score') or 0)
                break

    top = ranked[0] if ranked else {}
    evidence_parts = [
        f'文件名：{filename[:120]}' if filename else '',
        f'OCR标题：{doc_title[:160]}' if doc_title else f'OCR头部：{header[:160]}',
    ]
    evidence_parts = [p for p in evidence_parts if p]

    is_corrected = bool(llm_tr.get('is_corrected'))
    corrected_label = llm_corrected_label or original
    reason = _safe_str(llm_tr.get('reason'))
    issue_type = _safe_str(llm_tr.get('issue_type')) or 'template_ok'
    field_status = _safe_str(llm_tr.get('field_status')) or 'PASS'
    preserve_by_rule = False

    # 规则优先：当前模板得分显著高于 LLM 建议的改判目标
    if is_corrected and corrected_item and current_score >= preserve_threshold:
        if current_score >= corrected_score + margin_threshold:
            preserve_by_rule = True
        elif top.get('template_id') == current_id and float(top.get('score') or 0) >= preserve_threshold:
            preserve_by_rule = True

    # 互斥对：如「项目建议书」 vs 「立项批复」
    signal_blob = f'{filename}\n{doc_title}\n{header[:800]}'
    if is_corrected and corrected_item and not preserve_by_rule:
        for pair in _TEMPLATE_CONFLICTS:
            if current_code not in pair['keep_codes']:
                continue
            if not _has_conflict_signal(signal_blob, pair['keep_signals']):
                continue
            rej_label = template_display_label(corrected_item)
            rej_code = _safe_str(corrected_item.get('template_code'))
            if rej_code in pair['reject_codes'] or any(
                lbl and lbl in rej_label for lbl in pair['reject_labels']
            ):
                preserve_by_rule = True
                reason = (
                    f'规则保护：文件名/OCR标题含「{"".join(pair["keep_signals"][:2])}」等特征，'
                    f'不应改判为「{rej_label}」'
                )
                break

    if preserve_by_rule:
        is_corrected = False
        corrected_label = original
        issue_type = 'template_ok'
        field_status = 'PASS'
        if not reason:
            reason = (
                f'规则审核：文件名与公文标题支持当前模板「{original}」'
                f'（规则分 {current_score:.1f}，建议改判分 {corrected_score:.1f}）'
            )

    return {
        'code': '_template_match',
        'name': '匹配模板类型',
        'original_template_type': original,
        'corrected_template_type': corrected_label if is_corrected else original,
        'corrected_template_id': (
            llm_corrected_id if is_corrected else _safe_str(matched_tpl.get('template_id'))
        ),
        'confidence': float(
            llm_tr.get('confidence') if llm_tr.get('confidence') is not None
            else getattr(file_row, 'template_match_confidence', None) or 0.85
        ),
        'is_reasonable': not is_corrected,
        'is_corrected': is_corrected,
        'corrected_value': corrected_label if is_corrected else original,
        'original_value': original,
        'reason': reason,
        'evidence': '；'.join(evidence_parts),
        'issue_type': issue_type,
        'field_status': field_status,
        'source': 'rule+llm' if llm_tr else 'rule',
        'rule_meta': {
            'ranked_top3': ranked[:3],
            'current_score': current_score,
            'corrected_score': corrected_score,
            'doc_title_used': doc_title,
            'preserve_by_rule': preserve_by_rule,
        },
    }
