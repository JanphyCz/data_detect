import json
import os
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import werkzeug
from flask import g, jsonify, request, send_file
from sqlalchemy import func, or_

from app.doc_extract_engine import extract_fields
from app.doc_field_reextract import reextract_file_fields
from app.doc_template_matcher import resolve_template
from app.doc_template_presets import get_extraction_mode, template_display_label
from app.doc_table_parse_support import run_table_registry_extract
from app.doc_table_structured_sync import sync_table_results
from app.doc_structured_export import build_summary_structured_xlsx, build_wide_structured_xlsx
from app.doc_structured_sync import sync_structured_field_results
from app.doc_structured_results import (
    get_structured_file_field_detail,
    query_structured_summary_files,
    query_structured_wide_files,
    summarize_structured_query,
)
from app.doc_parse_engine import (
    ALLOWED_EXTENSIONS,
    extract_zip_files,
    is_allowed_doc_file,
    normalize_extension,
    parse_single_file,
)
from app.models import (
    DocAiReviewResult,
    DocParseBatch,
    DocParseFile,
    DocParseTable,
    DocParseTableRow,
    DocTemplate,
    beijing_now,
    db,
)


class DocParseHandler:
    TASK_TYPE = 'doc_parse'

    _TRANSIENT_PARSE_ERROR_MARKERS = (
        'leptonica',
        'threads at once',
        'thread',
        'temporarily unavailable',
        'resource busy',
        'connection reset',
        'timed out',
        'timeout',
        'call was rejected',
        'rpc_e',
        'being used by another',
        'server busy',
        'try again',
    )

    def __init__(
        self,
        generate_id_fn,
        ensure_schema_fn,
        app_config,
        log_task_stage_fn,
        read_task_log_tail_fn,
        call_openai_chat_fn,
        request_task_stop_fn,
        clear_task_stop_fn,
        is_task_stop_requested_fn,
    ):
        self._generate_id = generate_id_fn
        self._ensure_schema = ensure_schema_fn
        self._cfg = app_config
        self._log_task_stage = log_task_stage_fn
        self._read_task_log_tail = read_task_log_tail_fn
        self._call_openai_chat = call_openai_chat_fn
        self._request_task_stop = request_task_stop_fn
        self._clear_task_stop = clear_task_stop_fn
        self._is_task_stop_requested = is_task_stop_requested_fn
        self._executor_lock = threading.Lock()

    def _creator(self):
        user = getattr(g, 'current_user', None)
        if user:
            return user.display_name or user.username
        return 'system'

    def _upload_root(self):
        root = self._cfg.get('DOC_PARSE_UPLOAD_ROOT') or os.path.join('uploads', 'doc_parse')
        os.makedirs(root, exist_ok=True)
        return root

    def _batch_dir(self, batch_id):
        path = os.path.join(self._upload_root(), batch_id)
        os.makedirs(path, exist_ok=True)
        return path

    def _agent_debug_log(self, location, message, data=None, hypothesis_id='', run_id='pre-fix'):
        # #region agent log
        try:
            root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            log_path = os.path.join(root, 'debug-7bcbb0.log')
            payload = {
                'sessionId': '7bcbb0',
                'runId': run_id,
                'hypothesisId': hypothesis_id,
                'location': location,
                'message': message,
                'data': data or {},
                'timestamp': int(time.time() * 1000),
            }
            with open(log_path, 'a', encoding='utf-8') as fp:
                fp.write(json.dumps(payload, ensure_ascii=False) + '\n')
        except Exception:
            pass
        # #endregion

    def _extract_original_filename(self, upload_file):
        """保留上传时的原始文件名（含中文），勿用 secure_filename。"""
        raw = getattr(upload_file, 'filename', None) or 'file'
        name = str(raw).replace('\\', '/').split('/')[-1].strip()
        return name or 'file'

    def _storage_basename(self, file_id, original_name):
        ext = normalize_extension(original_name) or 'bin'
        safe_ext = re.sub(r'[^0-9A-Za-z]+', '', ext) or 'bin'
        return f'{file_id}.{safe_ext}'

    def _resolve_storage_path(self, file_row):
        """解析磁盘路径：优先当前上传根目录，避免旧环境绝对路径导致无法打开。"""
        batch_dir = self._batch_dir(file_row.batch_id)
        ext = file_row.file_type or normalize_extension(file_row.original_name or '')
        candidates = []
        if file_row.file_id and ext:
            candidates.append(os.path.join(batch_dir, f'{file_row.file_id}.{ext}'))
        if file_row.storage_path:
            candidates.append(os.path.join(batch_dir, os.path.basename(file_row.storage_path)))
        if file_row.original_name:
            candidates.append(os.path.join(batch_dir, os.path.basename(file_row.original_name)))
        if file_row.storage_path:
            candidates.append(file_row.storage_path)
        seen = set()
        chosen = ''
        for path in candidates:
            if not path or path in seen:
                continue
            seen.add(path)
            if os.path.isfile(path):
                chosen = path
                break
        return chosen or file_row.storage_path

    def _max_file_bytes(self):
        mb = int(self._cfg.get('DOC_PARSE_MAX_FILE_MB') or 50)
        return mb * 1024 * 1024

    def _is_transient_parse_error(self, message):
        text = (message or '').lower()
        if not text:
            return False
        return any(marker in text for marker in self._TRANSIENT_PARSE_ERROR_MARKERS)

    def _parse_max_retries(self):
        return max(1, int(self._cfg.get('DOC_PARSE_MAX_RETRIES') or 3))

    def _parse_auto_retry_sweeps(self):
        return max(0, int(self._cfg.get('DOC_PARSE_AUTO_RETRY_SWEEP') or 2))

    def _parse_single_file_with_retries(self, parse_path, batch_id, file_id, **parse_kwargs):
        """对 Leptonica/超时等瞬时错误自动重试，避免依赖用户多次点「重试失败」。"""
        max_attempts = self._parse_max_retries()
        last_result = None
        last_error = ''

        for attempt in range(1, max_attempts + 1):
            parsed = parse_single_file(parse_path, **parse_kwargs)
            last_result = parsed
            err = (parsed.get('error') or '').strip()
            has_text = bool((parsed.get('ocr_text') or '').strip())

            if has_text or not err:
                if attempt > 1:
                    self._agent_debug_log(
                        'doc_parse_handlers.py:_parse_single_file_with_retries',
                        'parse succeeded after in-file retry',
                        {'file_id': file_id, 'attempt': attempt, 'engine': parsed.get('engine')},
                        hypothesis_id='H5',
                        runId='post-fix',
                    )
                    self._log_task_stage(
                        batch_id,
                        self.TASK_TYPE,
                        'FILE_PARSE_RETRY_OK',
                        f'file_id={file_id}, attempt={attempt}, engine={parsed.get("engine")}',
                    )
                return parsed

            last_error = err
            if not self._is_transient_parse_error(err) or attempt >= max_attempts:
                return parsed

            wait_sec = min(2.0, 0.5 * (2 ** (attempt - 1)))
            self._agent_debug_log(
                'doc_parse_handlers.py:_parse_single_file_with_retries',
                'transient parse error, will retry',
                {'file_id': file_id, 'attempt': attempt, 'wait_sec': wait_sec, 'error': err[:200]},
                hypothesis_id='H5',
                runId='post-fix',
            )
            self._log_task_stage(
                batch_id,
                self.TASK_TYPE,
                'FILE_PARSE_RETRY',
                f'file_id={file_id}, attempt={attempt}/{max_attempts}, wait={wait_sec}s, error={err[:300]}',
                'WARN',
            )
            time.sleep(wait_sec)

        return last_result

    def _auto_retry_transient_failures(self, batch_id, process_file_fn):
        """批次首轮并行结束后，对仍失败的瞬时错误文件串行再试（等同自动多次「重试失败」）。"""
        max_sweeps = self._parse_auto_retry_sweeps()
        for sweep in range(max_sweeps):
            if self._is_task_stop_requested(batch_id):
                break
            failed_rows = DocParseFile.query.filter_by(batch_id=batch_id, status='FAILED').all()
            retry_ids = [
                row.file_id for row in failed_rows
                if self._is_transient_parse_error(row.parse_error)
            ]
            if not retry_ids:
                break
            self._log_task_stage(
                batch_id,
                self.TASK_TYPE,
                'AUTO_RETRY_SWEEP',
                f'round={sweep + 1}/{max_sweeps}, files={len(retry_ids)}',
            )
            self._agent_debug_log(
                'doc_parse_handlers.py:_auto_retry_transient_failures',
                'auto retry sweep start',
                {'batch_id': batch_id, 'sweep': sweep + 1, 'file_count': len(retry_ids)},
                hypothesis_id='H5',
                runId='post-fix',
            )
            for file_id in retry_ids:
                if self._is_task_stop_requested(batch_id):
                    break
                process_file_fn(file_id)
            self._reconcile_stuck_files(batch_id)
            self._refresh_batch_counters(batch_id)

    def _upload_limits(self):
        max_file_mb = int(self._cfg.get('DOC_PARSE_MAX_FILE_MB') or 50)
        max_files = int(self._cfg.get('DOC_PARSE_MAX_FILES_PER_BATCH') or 100)
        max_review_files = int(self._cfg.get('DOC_AI_REVIEW_MAX_FILES_PER_BATCH') or max_files)
        max_request_mb = int(self._cfg.get('FLASK_MAX_CONTENT_LENGTH_MB') or 1024)
        return {
            'max_file_mb': max_file_mb,
            'max_files_per_batch': max_files,
            'max_review_files_per_batch': max_review_files,
            'max_request_mb': max_request_mb,
            'parse_max_workers': int(self._cfg.get('DOC_PARSE_MAX_WORKERS') or 8),
            'review_max_workers': int(self._cfg.get('DOC_AI_REVIEW_MAX_WORKERS') or 6),
            'review_timeout_sec': int(self._cfg.get('DOC_AI_REVIEW_TIMEOUT_SEC') or 600),
        }

    def get_upload_limits(self):
        return jsonify({'code': 200, 'message': 'success', 'data': self._upload_limits()})

    def _save_upload_file(self, batch_id, upload_file, file_id):
        original_name = self._extract_original_filename(upload_file)
        if not is_allowed_doc_file(original_name):
            raise ValueError(f'不支持的文件类型: {original_name}')
        batch_dir = self._batch_dir(batch_id)
        storage_path = os.path.join(batch_dir, self._storage_basename(file_id, original_name))
        upload_file.save(storage_path)
        size = os.path.getsize(storage_path)
        if size > self._max_file_bytes():
            os.remove(storage_path)
            raise ValueError(f'文件超过大小限制: {original_name}')
        secure_stripped = werkzeug.utils.secure_filename(original_name)
        self._agent_debug_log(
            'doc_parse_handlers.py:_save_upload_file',
            'upload filename saved',
            {
                'original_name': original_name,
                'secure_stripped': secure_stripped,
                'storage_basename': os.path.basename(storage_path),
                'names_differ': secure_stripped != original_name,
            },
            hypothesis_id='H3',
        )
        return original_name, storage_path, size

    def _register_file_row(self, batch_id, original_name, storage_path, file_size, file_id=None):
        row = DocParseFile(
            file_id=file_id or self._generate_id('DFIL'),
            batch_id=batch_id,
            original_name=original_name,
            storage_path=storage_path,
            file_type=normalize_extension(original_name),
            file_size=file_size,
            status='UPLOADED',
        )
        db.session.add(row)
        return row

    def _expand_zip_if_needed(self, batch_id, file_row):
        if file_row.file_type != 'zip':
            return [file_row]
        extract_dir = os.path.join(self._batch_dir(batch_id), f'extracted_{file_row.file_id}')
        paths = extract_zip_files(file_row.storage_path, extract_dir)
        if not paths:
            return [file_row]
        db.session.delete(file_row)
        rows = []
        for path in paths:
            name = os.path.basename(path)
            rows.append(self._register_file_row(batch_id, name, path, os.path.getsize(path)))
        return rows

    def create_batch(self):
        self._ensure_schema()
        payload = request.get_json(silent=True) or {}
        batch_name = (request.form.get('batch_name') or payload.get('batch_name') or '').strip()
        if not batch_name:
            batch_name = f"解析批次-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        template_id = (request.form.get('template_id') or '').strip() or None
        auto_match = str(request.form.get('auto_match_template', 'true')).lower() in ('1', 'true', 'yes', 'on')

        batch = DocParseBatch(
            batch_id=self._generate_id('DBAT'),
            batch_name=batch_name,
            status='PENDING',
            template_id=template_id,
            auto_match_template=auto_match,
            parse_engine='auto',
            creator=self._creator(),
        )
        db.session.add(batch)
        db.session.flush()

        files = [f for f in request.files.getlist('files') if f and f.filename]
        if not files:
            return jsonify({'code': 400, 'message': '请上传至少一个文件'}), 400

        limits = self._upload_limits()
        max_files = int(limits.get('max_files_per_batch') or 100)
        if len(files) > max_files:
            return jsonify({
                'code': 400,
                'message': f'单次最多上传 {max_files} 个文件（当前 {len(files)} 个），请分批上传',
            }), 400

        all_rows = []
        for upload in files:
            if not upload or not upload.filename:
                continue
            try:
                file_id = self._generate_id('DFIL')
                original_name, storage_path, size = self._save_upload_file(batch.batch_id, upload, file_id)
                row = self._register_file_row(
                    batch.batch_id, original_name, storage_path, size, file_id=file_id,
                )
                expanded = self._expand_zip_if_needed(batch.batch_id, row)
                all_rows.extend(expanded)
            except ValueError as exc:
                self._log_task_stage(batch.batch_id, self.TASK_TYPE, 'UPLOAD_SKIP', str(exc), 'WARN')

        if not all_rows:
            db.session.rollback()
            return jsonify({'code': 400, 'message': '没有有效的可解析文件'}), 400

        if len(all_rows) > max_files:
            db.session.rollback()
            return jsonify({
                'code': 400,
                'message': f'解压后文件总数 {len(all_rows)} 超过单次上限 {max_files}，请减少 zip 内文件或分批上传',
            }), 400

        batch.total_files = len(all_rows)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'created', 'data': batch.to_dict(include_files=True)})

    def _enrich_batch_list_items(self, rows):
        if not rows:
            return []
        batch_ids = [r.batch_id for r in rows]
        latest_map = {}
        if batch_ids:
            for batch_id, latest_ut in (
                db.session.query(
                    DocParseFile.batch_id,
                    func.max(DocParseFile.update_time),
                )
                .filter(DocParseFile.batch_id.in_(batch_ids))
                .group_by(DocParseFile.batch_id)
                .all()
            ):
                if latest_ut:
                    latest_map[batch_id] = latest_ut.strftime('%Y-%m-%d %H:%M:%S')
        items = []
        for row in rows:
            data = row.to_dict()
            data['latest_parse_time'] = latest_map.get(row.batch_id) or data.get('update_time') or ''
            items.append(data)
        return items

    def list_batches(self):
        page = request.args.get('page', 1, type=int)
        per_page = min(100, max(1, request.args.get('per_page', 30, type=int)))
        status = (request.args.get('status') or '').strip()
        keyword = (request.args.get('keyword') or request.args.get('q') or '').strip()
        query = DocParseBatch.query
        if status:
            query = query.filter(DocParseBatch.status == status.upper())
        if keyword:
            query = query.filter(
                or_(
                    DocParseBatch.batch_id.ilike(f'%{keyword}%'),
                    DocParseBatch.batch_name.ilike(f'%{keyword}%'),
                )
            )
        pagination = query.order_by(DocParseBatch.create_time.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        pages = max(1, pagination.pages or 1)
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': self._enrich_batch_list_items(pagination.items),
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pages,
            },
        })

    def delete_batch(self, batch_id):
        batch = DocParseBatch.query.get(batch_id)
        if not batch:
            return jsonify({'code': 404, 'message': 'Batch not found'}), 404
        if batch.status == 'RUNNING':
            return jsonify({'code': 400, 'message': '任务运行中，请先停止后再删除'}), 400
        batch_dir = self._batch_dir(batch_id)
        db.session.delete(batch)
        db.session.commit()
        if os.path.isdir(batch_dir):
            shutil.rmtree(batch_dir, ignore_errors=True)
        self._log_task_stage(batch_id, self.TASK_TYPE, 'BATCH_DELETED', 'batch removed', 'WARN')
        return jsonify({'code': 200, 'message': 'deleted'})

    def _enrich_batch_files_dict(self, batch_data):
        files = batch_data.get('files') or []
        if not files:
            return batch_data
        tpl_ids = {f.get('template_id') for f in files if f.get('template_id')}
        tpl_map = {}
        if tpl_ids:
            for row in DocTemplate.query.filter(DocTemplate.template_id.in_(list(tpl_ids))).all():
                tpl_map[row.template_id] = row.to_dict()
        for f in files:
            tpl = tpl_map.get(f.get('template_id')) or {}
            label = template_display_label(tpl) if tpl else '未匹配'
            f['template_name'] = tpl.get('template_name') or ''
            f['template_type'] = label
            f['template_category'] = tpl.get('category') or label
            meta = f.get('parse_meta') if isinstance(f.get('parse_meta'), dict) else {}
            f['need_template'] = bool(meta.get('need_template'))
            conf = f.get('template_match_confidence')
            if conf is not None and float(conf) < 0.75:
                f['template_match_hint'] = '低置信度'
            elif f['need_template']:
                f['template_match_hint'] = '待确认模板'
            else:
                f['template_match_hint'] = ''
        return batch_data

    def get_batch(self, batch_id):
        batch = DocParseBatch.query.get(batch_id)
        if not batch:
            return jsonify({'code': 404, 'message': 'Batch not found'}), 404
        if batch.status != 'RUNNING':
            stuck = DocParseFile.query.filter(
                DocParseFile.batch_id == batch_id,
                DocParseFile.status.in_(list(self._IN_PROGRESS_FILE_STATUSES)),
            ).count()
            if stuck:
                self._reconcile_stuck_files(batch_id)
                self._finalize_batch_status(batch_id)
                batch = DocParseBatch.query.get(batch_id)
        data = batch.to_dict(include_files=True)
        self._enrich_batch_files_dict(data)
        return jsonify({'code': 200, 'message': 'success', 'data': data})

    def get_batch_logs(self, batch_id):
        tail = self._read_task_log_tail(self.TASK_TYPE, batch_id, tail_lines=400)
        return jsonify({'code': 200, 'message': 'success', 'data': tail})

    def start_batch(self, batch_id, execute_async_fn):
        batch = DocParseBatch.query.get(batch_id)
        if not batch:
            return jsonify({'code': 404, 'message': 'Batch not found'}), 404
        if batch.status == 'RUNNING':
            return jsonify({'code': 400, 'message': 'Batch is already running'}), 400
        self._clear_task_stop(batch_id)
        batch.status = 'RUNNING'
        batch.start_time = beijing_now()
        batch.end_time = None
        batch.error_message = None
        db.session.commit()
        execute_async_fn(batch_id)
        return jsonify({'code': 200, 'message': 'started', 'data': batch.to_dict()})

    def stop_batch(self, batch_id):
        batch = DocParseBatch.query.get(batch_id)
        if not batch:
            return jsonify({'code': 404, 'message': 'Batch not found'}), 404
        self._request_task_stop(batch_id)
        batch.status = 'CANCELLED'
        batch.end_time = beijing_now()
        db.session.commit()
        return jsonify({'code': 200, 'message': 'stop requested', 'data': batch.to_dict()})

    def retry_batch(self, batch_id, execute_async_fn):
        batch = DocParseBatch.query.get(batch_id)
        if not batch:
            return jsonify({'code': 404, 'message': 'Batch not found'}), 404
        failed_files = DocParseFile.query.filter(
            DocParseFile.batch_id == batch_id,
            DocParseFile.status.in_(['FAILED', 'CANCELLED', 'PARSING', 'EXTRACTING']),
        ).all()
        for row in failed_files:
            row.status = 'UPLOADED'
            row.parse_error = None
        batch.status = 'RUNNING'
        batch.start_time = beijing_now()
        batch.end_time = None
        self._clear_task_stop(batch_id)
        db.session.commit()
        execute_async_fn(batch_id, retry_failed_only=True)
        return jsonify({'code': 200, 'message': 'retry started', 'data': batch.to_dict(include_files=True)})

    def _latest_reviews_by_file(self, file_ids):
        if not file_ids:
            return {}
        subq = (
            db.session.query(
                DocAiReviewResult.file_id,
                func.max(DocAiReviewResult.update_time).label('max_ut'),
            )
            .filter(DocAiReviewResult.file_id.in_(file_ids))
            .group_by(DocAiReviewResult.file_id)
            .subquery()
        )
        rows = (
            db.session.query(DocAiReviewResult)
            .join(
                subq,
                (DocAiReviewResult.file_id == subq.c.file_id)
                & (DocAiReviewResult.update_time == subq.c.max_ut),
            )
            .all()
        )
        return {r.file_id: r.to_dict() for r in rows}

    def _enrich_file_dict(self, row_dict, *, templates_by_id=None, latest_review=None):
        tpl_id = row_dict.get('template_id')
        tpl_name = ''
        if tpl_id and templates_by_id:
            tpl = templates_by_id.get(tpl_id) or {}
            tpl_name = tpl.get('template_name') or tpl.get('template_code') or ''
        row_dict['template_name'] = tpl_name
        if latest_review is not None:
            row_dict['latest_review'] = latest_review
        return row_dict

    def _files_base_query(self, batch_id=''):
        q = DocParseFile.query
        if batch_id:
            q = q.filter(DocParseFile.batch_id == batch_id)
        return q

    def _structured_filter_params(self):
        return {
            'batch_id': (request.args.get('batch_id') or '').strip(),
            'template_id': (request.args.get('template_id') or '').strip(),
            'template_category': (request.args.get('template_category') or '').strip(),
            'filename_keyword': (request.args.get('filename') or request.args.get('keyword') or '').strip(),
            'file_status': (request.args.get('status') or 'SUCCESS').strip(),
            'doc_number': (request.args.get('doc_number') or '').strip(),
            'project_code': (request.args.get('project_code') or '').strip(),
            'project_name': (request.args.get('project_name') or '').strip(),
            'approval_date': (request.args.get('approval_date') or '').strip(),
            'field_keyword': (request.args.get('field_keyword') or '').strip(),
            'field_code': (request.args.get('field_code') or '').strip(),
            'view_mode': (request.args.get('view_mode') or 'summary').strip().lower(),
        }

    def structured_fields_stats(self):
        params = self._structured_filter_params()
        params.pop('view_mode', None)
        stats = summarize_structured_query(
            db.session,
            latest_reviews_fn=self._latest_reviews_by_file,
            batch_id=params.get('batch_id') or '',
            template_id=params.get('template_id') or '',
            template_category=params.get('template_category') or '',
            filename_keyword=params.get('filename_keyword') or '',
            file_status=params.get('file_status') or '',
            doc_number=params.get('doc_number') or '',
            project_code=params.get('project_code') or '',
            project_name=params.get('project_name') or '',
            approval_date=params.get('approval_date') or '',
            field_keyword=params.get('field_keyword') or '',
        )
        return jsonify({'code': 200, 'message': 'success', 'data': stats})

    def list_structured_fields(self):
        page = request.args.get('page', 1, type=int)
        per_page = min(500, max(1, request.args.get('per_page', 50, type=int)))
        params = self._structured_filter_params()
        view_mode = params.pop('view_mode', 'summary') or 'summary'
        params.pop('field_code', None)
        query_kwargs = {
            'batch_id': params.get('batch_id') or '',
            'template_id': params.get('template_id') or '',
            'template_category': params.get('template_category') or '',
            'filename_keyword': params.get('filename_keyword') or '',
            'file_status': params.get('file_status') or '',
            'doc_number': params.get('doc_number') or '',
            'project_code': params.get('project_code') or '',
            'project_name': params.get('project_name') or '',
            'approval_date': params.get('approval_date') or '',
            'field_keyword': params.get('field_keyword') or '',
        }

        if view_mode == 'wide':
            template_id = query_kwargs.get('template_id') or ''
            if not template_id:
                return jsonify({'code': 400, 'message': '宽表模式需选择匹配模板'}), 400
            tpl_row = DocTemplate.query.get(template_id)
            if not tpl_row:
                return jsonify({'code': 404, 'message': '模板不存在'}), 404
            items, field_columns, field_column_groups, total, page, pages = query_structured_wide_files(
                db.session,
                template_dict=tpl_row.to_dict(),
                page=page,
                per_page=per_page,
                latest_reviews_fn=self._latest_reviews_by_file,
                **query_kwargs,
            )
            return jsonify({
                'code': 200,
                'message': 'success',
                'data': {
                    'view_mode': 'wide',
                    'items': items,
                    'field_columns': field_columns,
                    'field_column_groups': field_column_groups,
                    'template_name': tpl_row.template_name,
                    'total': total,
                    'page': page,
                    'per_page': per_page,
                    'pages': pages,
                },
            })

        items, total, page, pages = query_structured_summary_files(
            db.session,
            page=page,
            per_page=per_page,
            latest_reviews_fn=self._latest_reviews_by_file,
            **query_kwargs,
        )
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'view_mode': 'summary',
                'items': items,
                'total': total,
                'page': page,
                'per_page': per_page,
                'pages': pages,
            },
        })

    def get_structured_file_detail(self, file_id):
        detail = get_structured_file_field_detail(
            db.session,
            file_id,
            latest_reviews_fn=self._latest_reviews_by_file,
        )
        if not detail:
            return jsonify({'code': 404, 'message': 'File not found'}), 404
        return jsonify({'code': 200, 'message': 'success', 'data': detail})

    def export_structured_fields(self):
        params = self._structured_filter_params()
        view_mode = params.pop('view_mode', 'summary') or 'summary'
        params.pop('field_code', None)
        query_kwargs = {
            'batch_id': params.get('batch_id') or '',
            'template_id': params.get('template_id') or '',
            'template_category': params.get('template_category') or '',
            'filename_keyword': params.get('filename_keyword') or '',
            'file_status': params.get('file_status') or '',
            'doc_number': params.get('doc_number') or '',
            'project_code': params.get('project_code') or '',
            'project_name': params.get('project_name') or '',
            'approval_date': params.get('approval_date') or '',
            'field_keyword': params.get('field_keyword') or '',
        }
        template_id = query_kwargs.get('template_id') or ''

        if template_id:
            tpl_row = DocTemplate.query.get(template_id)
            if not tpl_row:
                return jsonify({'code': 404, 'message': '模板不存在'}), 404
            all_files, _, field_column_groups, total, _, _ = query_structured_wide_files(
                db.session,
                template_dict=tpl_row.to_dict(),
                page=1,
                per_page=100000,
                latest_reviews_fn=self._latest_reviews_by_file,
                **query_kwargs,
            )
            if not all_files:
                return jsonify({'code': 400, 'message': '没有可导出的字段记录'}), 400
            buffer = build_wide_structured_xlsx(all_files, field_column_groups, sheet_name='结构化结果')
            download_name = '结构化字段结果.xlsx'
        else:
            all_files, _, _, _ = query_structured_summary_files(
                db.session,
                page=1,
                per_page=100000,
                latest_reviews_fn=self._latest_reviews_by_file,
                **query_kwargs,
            )
            if not all_files:
                return jsonify({'code': 400, 'message': '没有可导出的字段记录'}), 400
            buffer = build_summary_structured_xlsx(all_files, sheet_name='结构化结果')
            download_name = '结构化结果摘要.xlsx'

        return send_file(
            buffer,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=download_name,
        )

    def files_stats(self):
        return self.structured_fields_stats()

    def list_files(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        batch_id = (request.args.get('batch_id') or '').strip()
        template_id = (request.args.get('template_id') or '').strip()
        status = (request.args.get('status') or '').strip()
        keyword = (request.args.get('keyword') or '').strip()
        include_review = str(request.args.get('include_review', '')).lower() in ('1', 'true', 'yes', 'on')

        query = DocParseFile.query
        if batch_id:
            query = query.filter(DocParseFile.batch_id == batch_id)
        if template_id:
            query = query.filter(DocParseFile.template_id == template_id)
        if status:
            query = query.filter(DocParseFile.status == status.upper())
        if keyword:
            query = query.filter(DocParseFile.original_name.ilike(f'%{keyword}%'))

        pagination = query.order_by(DocParseFile.update_time.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        items = [row.to_dict() for row in pagination.items]
        templates_by_id = {}
        tpl_ids = {i.get('template_id') for i in items if i.get('template_id')}
        if tpl_ids:
            for t in DocTemplate.query.filter(DocTemplate.template_id.in_(list(tpl_ids))).all():
                templates_by_id[t.template_id] = t.to_dict()
        reviews_map = self._latest_reviews_by_file([i['file_id'] for i in items]) if include_review else {}
        enriched = [
            self._enrich_file_dict(
                item,
                templates_by_id=templates_by_id,
                latest_review=reviews_map.get(item['file_id']) if include_review else None,
            )
            for item in items
        ]
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': enriched,
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })

    def download_file(self, file_id):
        row = DocParseFile.query.get(file_id)
        if not row:
            return jsonify({'code': 404, 'message': 'File not found'}), 404
        resolved = self._resolve_storage_path(row)
        if not resolved or not os.path.isfile(resolved):
            return jsonify({'code': 404, 'message': '文件不存在或已被删除'}), 404
        return send_file(
            resolved,
            as_attachment=False,
            download_name=row.original_name,
        )

    def get_file(self, file_id):
        row = DocParseFile.query.get(file_id)
        if not row:
            return jsonify({'code': 404, 'message': 'File not found'}), 404
        return jsonify({'code': 200, 'message': 'success', 'data': row.to_dict(include_ocr=True)})

    def list_file_tables(self, file_id):
        row = DocParseFile.query.get(file_id)
        if not row:
            return jsonify({'code': 404, 'message': 'File not found'}), 404
        tables = (
            DocParseTable.query.filter_by(file_id=file_id)
            .order_by(DocParseTable.table_id.asc())
            .all()
        )
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'file_id': file_id,
                'tables': [t.to_dict() for t in tables],
                'extracted_tables': json.loads(row.extracted_tables_json or '{}')
                if row.extracted_tables_json
                else {},
            },
        })

    def get_file_table_rows(self, file_id, table_id):
        row = DocParseFile.query.get(file_id)
        if not row:
            return jsonify({'code': 404, 'message': 'File not found'}), 404
        table_record_id = f'{file_id}:{table_id}'
        tbl = DocParseTable.query.get(table_record_id)
        if not tbl:
            return jsonify({'code': 404, 'message': 'Table not found'}), 404
        page = request.args.get('page', 1, type=int)
        per_page = min(500, max(1, request.args.get('per_page', 100, type=int)))
        query = DocParseTableRow.query.filter_by(table_record_id=table_record_id).order_by(
            DocParseTableRow.row_index.asc()
        )
        total = query.count()
        pages = max(1, (total + per_page - 1) // per_page)
        page = max(1, min(page, pages))
        rows = query.offset((page - 1) * per_page).limit(per_page).all()
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'table': tbl.to_dict(),
                'rows': [r.to_dict() for r in rows],
                'total': total,
                'page': page,
                'per_page': per_page,
                'pages': pages,
            },
        })

    def export_file_tables(self, file_id):
        from app.doc_table_export import build_tables_xlsx

        row = DocParseFile.query.get(file_id)
        if not row:
            return jsonify({'code': 404, 'message': 'File not found'}), 404
        tables = (
            DocParseTable.query.filter_by(file_id=file_id)
            .order_by(DocParseTable.table_id.asc())
            .all()
        )
        if not tables:
            return jsonify({'code': 400, 'message': '该文件无附录表格数据'}), 400
        buffer = build_tables_xlsx(file_id, tables)
        base = (row.original_name or 'tables').rsplit('.', 1)[0]
        return send_file(
            buffer,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=f'{base}_附录表格.xlsx',
        )

    def re_extract_file(self, file_id):
        """按当前 template_id 重新抽取字段（不重跑 OCR）。"""
        row = DocParseFile.query.get(file_id)
        if not row:
            return jsonify({'code': 404, 'message': 'File not found'}), 404
        if not row.template_id:
            return jsonify({'code': 400, 'message': '请先指定或匹配模板类型'}), 400
        try:
            reextract_file_fields(
                row,
                row.template_id,
                cfg=self._cfg,
                commit=True,
                llm_call_fn=self._call_openai_chat,
            )
        except ValueError as exc:
            return jsonify({'code': 400, 'message': str(exc)}), 400
        try:
            sync_structured_field_results(file_id)
        except Exception:
            db.session.rollback()
        return jsonify({'code': 200, 'message': 'success', 'data': row.to_dict(include_ocr=True)})

    def export_files(self):
        import io
        import pandas as pd

        batch_id = (request.args.get('batch_id') or '').strip()
        export_format = (request.args.get('format') or 'xlsx').strip().lower()
        query = DocParseFile.query.filter(DocParseFile.status == 'SUCCESS')
        if batch_id:
            query = query.filter(DocParseFile.batch_id == batch_id)
        rows = query.order_by(DocParseFile.create_time.desc()).all()

        records = []
        for row in rows:
            raw = json.loads(row.extracted_fields_json) if row.extracted_fields_json else {}
            fields = {}
            if isinstance(raw, dict):
                fields = raw.get('fields') or {}
                grouped = raw.get('fields_grouped') or {}
                if grouped:
                    for part in (grouped.get('common') or {}, grouped.get('specific') or {}):
                        if isinstance(part, dict):
                            fields.update(part)
                if not fields and 'fields' not in raw:
                    fields = {k: v for k, v in raw.items() if k not in ('field_details', 'fields_grouped', 'schema_version', 'template_id', 'template_code', 'template_name')}
            item = {
                'file_id': row.file_id,
                'batch_id': row.batch_id,
                'original_name': row.original_name,
                'template_id': row.template_id,
                'status': row.status,
            }
            if isinstance(fields, dict):
                for k, v in fields.items():
                    item[k] = v
            records.append(item)

        if not records:
            return jsonify({'code': 400, 'message': '没有可导出的成功记录'}), 400

        df = pd.DataFrame(records)
        buffer = io.BytesIO()
        if export_format == 'csv':
            df.to_csv(buffer, index=False, encoding='utf-8-sig')
            buffer.seek(0)
            return send_file(
                buffer,
                mimetype='text/csv',
                as_attachment=True,
                download_name=f'doc_parse_export_{batch_id or "all"}.csv',
            )
        df.to_excel(buffer, index=False)
        buffer.seek(0)
        return send_file(
            buffer,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=f'doc_parse_export_{batch_id or "all"}.xlsx',
        )

    def execute_batch_async(self, app, batch_id, retry_failed_only=False):
        def _run():
            self._run_batch(batch_id, retry_failed_only=retry_failed_only, flask_app=app)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()

    def _run_batch(self, batch_id, retry_failed_only=False, flask_app=None):
        outer_ctx = flask_app.app_context() if flask_app is not None else None
        if outer_ctx is not None:
            outer_ctx.push()
        try:
            self._run_batch_inner(batch_id, retry_failed_only=retry_failed_only, flask_app=flask_app)
        finally:
            if outer_ctx is not None:
                db.session.remove()
                outer_ctx.pop()

    _TERMINAL_FILE_STATUSES = frozenset({'SUCCESS', 'FAILED', 'CANCELLED'})
    _IN_PROGRESS_FILE_STATUSES = frozenset({'PARSING', 'EXTRACTING'})

    def _mark_file_failed(self, file_id, error_message, *, batch_id=None):
        file_row = DocParseFile.query.get(file_id)
        if not file_row:
            return
        file_row.status = 'FAILED'
        file_row.parse_error = (error_message or 'unknown error')[:2000]
        db.session.commit()
        if batch_id:
            self._log_task_stage(
                batch_id,
                self.TASK_TYPE,
                'FILE_FAILED',
                f'file_id={file_id}, name={file_row.original_name}, error={file_row.parse_error}',
                'ERROR',
            )

    def _reconcile_stuck_files(self, batch_id):
        """将线程异常退出后仍停留在 PARSING/EXTRACTING 的文件标记为失败。"""
        stuck = DocParseFile.query.filter(
            DocParseFile.batch_id == batch_id,
            DocParseFile.status.in_(list(self._IN_PROGRESS_FILE_STATUSES)),
        ).all()
        for row in stuck:
            prev_status = row.status
            row.status = 'FAILED'
            row.parse_error = row.parse_error or '解析任务异常结束，文件状态未更新（请重试该文件）'
            self._log_task_stage(
                batch_id,
                self.TASK_TYPE,
                'FILE_STUCK_RECONCILED',
                f'file={row.original_name}, was={prev_status}',
                'WARN',
            )
        if stuck:
            db.session.commit()
        return len(stuck)

    def _refresh_batch_counters(self, batch_id):
        batch = DocParseBatch.query.get(batch_id)
        if not batch:
            return None
        total = int(batch.total_files or 0) or DocParseFile.query.filter_by(batch_id=batch_id).count()
        success = DocParseFile.query.filter_by(batch_id=batch_id, status='SUCCESS').count()
        failed = DocParseFile.query.filter_by(batch_id=batch_id, status='FAILED').count()
        cancelled = DocParseFile.query.filter_by(batch_id=batch_id, status='CANCELLED').count()
        done = success + failed + cancelled
        batch.success_count = success
        batch.failed_count = failed
        if total > 0:
            batch.progress_pct = round(min(100.0, done * 100.0 / total), 2)
        db.session.commit()
        return batch

    def _finalize_batch_status(self, batch_id):
        batch = DocParseBatch.query.get(batch_id)
        if not batch:
            return
        self._reconcile_stuck_files(batch_id)
        batch = self._refresh_batch_counters(batch_id)
        success = int(batch.success_count or 0)
        failed = int(batch.failed_count or 0)
        if self._is_task_stop_requested(batch_id):
            batch.status = 'CANCELLED'
        elif success and failed:
            batch.status = 'PARTIAL_SUCCESS'
        elif failed and not success:
            batch.status = 'FAILED'
        elif success and not failed:
            batch.status = 'SUCCESS'
        else:
            batch.status = 'FAILED'
            batch.error_message = batch.error_message or '批次内没有成功解析的文件'
        batch.end_time = beijing_now()
        batch.progress_pct = 100.0
        db.session.commit()
        self._log_task_stage(
            batch_id,
            self.TASK_TYPE,
            'BATCH_DONE',
            f'status={batch.status}, success={batch.success_count}, failed={batch.failed_count}',
        )

    def _run_batch_inner(self, batch_id, retry_failed_only=False, flask_app=None):
        batch = DocParseBatch.query.get(batch_id)
        if not batch:
            return

        self._log_task_stage(batch_id, self.TASK_TYPE, 'BATCH_START', f'retry_failed_only={retry_failed_only}')

        if retry_failed_only:
            files = DocParseFile.query.filter(
                DocParseFile.batch_id == batch_id,
                DocParseFile.status.in_(['UPLOADED', 'FAILED', 'CANCELLED', 'PARSING', 'EXTRACTING']),
            ).all()
        else:
            files = DocParseFile.query.filter_by(batch_id=batch_id).all()

        file_ids = [f.file_id for f in files]
        batch_row = DocParseBatch.query.get(batch_id)
        forced_template_id = batch_row.template_id if batch_row and batch_row.template_id else None
        auto_match_template = bool(batch_row.auto_match_template) if batch_row else True
        templates = [t.to_dict() for t in DocTemplate.query.filter_by(status='ACTIVE').all()]
        max_workers = min(
            int(self._cfg.get('DOC_PARSE_FILE_CONCURRENCY_PER_BATCH') or 32),
            int(self._cfg.get('DOC_PARSE_MAX_WORKERS') or 8),
            max(1, len(file_ids)),
        )
        mineru_url = self._cfg.get('MINERU_SERVICE_URL', '')
        mineru_timeout = int(self._cfg.get('MINERU_TIMEOUT_SEC') or 300)
        pdf_engine = self._cfg.get('DOC_PARSE_PDF_ENGINE', 'auto')

        def _process_file(file_id):
            if flask_app is not None:
                ctx = flask_app.app_context()
                ctx.push()
            try:
                return _process_file_inner(file_id)
            except Exception as exc:
                db.session.rollback()
                try:
                    self._mark_file_failed(file_id, str(exc), batch_id=batch_id)
                except Exception:
                    db.session.rollback()
                return 'failed'
            finally:
                if flask_app is not None:
                    db.session.remove()
                    ctx.pop()

        def _process_file_inner(file_id):
            file_row = DocParseFile.query.get(file_id)
            if not file_row:
                return 'skipped'
            if self._is_task_stop_requested(batch_id):
                file_row.status = 'CANCELLED'
                db.session.commit()
                return 'cancelled'
            file_row.status = 'PARSING'
            file_row.parse_error = None
            db.session.commit()
            try:
                parse_path = self._resolve_storage_path(file_row)
                if not parse_path or not os.path.isfile(parse_path):
                    raise FileNotFoundError(
                        f'解析文件不存在: {file_row.storage_path}（请确认文件仍在当前环境上传目录）'
                    )
                if parse_path != file_row.storage_path:
                    file_row.storage_path = parse_path
                    db.session.commit()
                self._agent_debug_log(
                    'doc_parse_handlers.py:_process_file_inner',
                    'parse path resolved',
                    {
                        'file_id': file_id,
                        'original_name': file_row.original_name,
                        'parse_path': parse_path,
                        'path_exists': True,
                    },
                    hypothesis_id='H4',
                )
                name_l = (file_row.original_name or '').lower()
                likely_table_doc = any(
                    k in name_l
                    for k in ('数据元', 'db36', '1499', '固定污染源', '基础数据')
                )
                pdf_max_pages = int(self._cfg.get('DOC_PARSE_PDF_MAX_PAGES') or 200)
                ocr_max_pages = (
                    pdf_max_pages
                    if likely_table_doc
                    else int(self._cfg.get('DOC_PARSE_OCR_MAX_PAGES') or 50)
                )
                table_extract_on = str(
                    self._cfg.get('DOC_PARSE_TABLE_EXTRACT_ENABLED', True)
                ).strip().lower() in {'1', 'true', 'yes', 'on'}
                parse_kwargs = {
                    'mineru_url': mineru_url,
                    'mineru_timeout': mineru_timeout,
                    'pdf_engine': pdf_engine,
                    'ocr_enabled': bool(self._cfg.get('DOC_PARSE_OCR_ENABLED', True)),
                    'ocr_max_pages': ocr_max_pages,
                    'tessdata_prefix': str(self._cfg.get('TESSDATA_PREFIX') or ''),
                    'extract_tables_raw': bool(table_extract_on),
                    'image_auto_orient': bool(self._cfg.get('DOC_PARSE_IMAGE_AUTO_ORIENT', True)),
                    'image_orient_mode': str(
                        self._cfg.get('DOC_PARSE_IMAGE_ORIENT_MODE') or 'exif_then_probe'
                    ),
                    'image_orient_probe_min_chars': int(
                        self._cfg.get('DOC_PARSE_IMAGE_ORIENT_PROBE_MIN_CHARS') or 30
                    ),
                }
                parsed = self._parse_single_file_with_retries(
                    parse_path,
                    batch_id,
                    file_id,
                    **parse_kwargs,
                )
                self._log_task_stage(
                    batch_id,
                    self.TASK_TYPE,
                    'FILE_PARSED',
                    (
                        f"file={file_row.original_name}, engine={parsed.get('engine')}, "
                        f"ocr_len={len(parsed.get('ocr_text') or '')}, error={parsed.get('error') or ''}"
                    ),
                )
                if parsed.get('error') and not parsed.get('ocr_text'):
                    raise RuntimeError(parsed.get('error'))
                quality_hint = str(parsed.get('ocr_quality_hint') or '').strip()
                if quality_hint and len(parsed.get('ocr_text') or '') < 30:
                    raise RuntimeError(quality_hint)

                file_row = DocParseFile.query.get(file_id)
                file_row.status = 'EXTRACTING'
                ocr_text = parsed.get('ocr_text') or ''
                file_row.ocr_text = ocr_text
                file_row.layout_json = json.dumps(parsed.get('layout_blocks') or [], ensure_ascii=False)
                db.session.commit()

                resolved = resolve_template(
                    templates,
                    filename=file_row.original_name,
                    ocr_text=ocr_text,
                    forced_template_id=forced_template_id,
                    auto_match=auto_match_template,
                    cfg=self._cfg,
                    llm_call_fn=self._call_openai_chat,
                )
                match_meta = resolved.get('match_meta') or {}
                self._log_task_stage(
                    batch_id,
                    self.TASK_TYPE,
                    'TEMPLATE_MATCH',
                    (
                        f"file={file_row.original_name}, method={resolved.get('method')}, "
                        f"conf={resolved.get('confidence')}, need_template={resolved.get('need_template')}"
                    ),
                )

                file_row = DocParseFile.query.get(file_id)
                tpl = resolved.get('template')
                extraction_mode = get_extraction_mode(tpl) if tpl else 'form'
                table_extract_on = str(
                    self._cfg.get('DOC_PARSE_TABLE_EXTRACT_ENABLED', True)
                ).strip().lower() in {'1', 'true', 'yes', 'on'}

                if tpl and not resolved.get('need_template'):
                    file_row.template_id = tpl.get('template_id')
                    file_row.template_match_confidence = float(resolved.get('confidence') or 0)
                    header_chars = int(self._cfg.get('DOC_EXTRACT_HEADER_CHARS') or 2500)

                    if extraction_mode == 'table_registry' and table_extract_on:
                        file_row.ocr_text = ocr_text
                        try:
                            tables_payload, extracted, ocr_text = run_table_registry_extract(
                                file_row,
                                tpl,
                                cfg=self._cfg,
                                header_chars=header_chars,
                                tables_raw=parsed.get('tables_raw'),
                                llm_call_fn=self._call_openai_chat,
                            )
                        except ValueError as table_exc:
                            err_s = str(table_exc)
                            if '未能从 OCR' not in err_s and '数据元' not in err_s:
                                raise
                            form_templates = [
                                t for t in templates
                                if get_extraction_mode(t) != 'table_registry'
                            ]
                            resolved_fb = resolve_template(
                                form_templates,
                                filename=file_row.original_name,
                                ocr_text=ocr_text,
                                forced_template_id=forced_template_id,
                                auto_match=auto_match_template,
                                cfg=self._cfg,
                                llm_call_fn=self._call_openai_chat,
                            )
                            tpl_fb = resolved_fb.get('template')
                            if not tpl_fb:
                                raise
                            tpl = tpl_fb
                            extraction_mode = 'form'
                            match_meta = resolved_fb.get('match_meta') or match_meta
                            extracted = extract_fields(ocr_text, tpl_fb, header_chars=header_chars)
                            file_row.template_id = tpl_fb.get('template_id')
                            file_row.template_match_confidence = float(
                                resolved_fb.get('confidence') or 0
                            )
                            file_row.extracted_tables_json = None
                            tables_payload = None
                        else:
                            file_row.ocr_text = ocr_text
                            tables_list = tables_payload.get('tables') or []
                            tm = tables_payload.get('meta') or {}
                            self._agent_debug_log(
                                'doc_parse_handlers.py:table_registry_extract',
                                'table registry extract done',
                                {
                                    'file_id': file_id,
                                    'raw_candidates': tm.get('raw_table_candidates'),
                                    'parsed_table_count': len(
                                        [t for t in tables_list if int(t.get('row_count') or 0) > 0]
                                    ),
                                    'failure_reason': tm.get('failure_reason'),
                                    'ocr_sparse_boost': bool(
                                        (tm.get('ocr_sparse_boost') or {}).get('boosted')
                                    ),
                                },
                                hypothesis_id='H1',
                            )
                            file_row.extracted_tables_json = json.dumps(
                                tables_payload, ensure_ascii=False
                            )
                    else:
                        extracted = extract_fields(ocr_text, tpl, header_chars=header_chars)
                        file_row.extracted_tables_json = None
                else:
                    file_row.template_id = tpl.get('template_id') if tpl else None
                    file_row.template_match_confidence = float(resolved.get('confidence') or 0)
                    extracted = {
                        'fields': {},
                        'fields_grouped': {'common': {}, 'specific': {}},
                        'field_details': [],
                        'need_template': True,
                    }
                    file_row.extracted_tables_json = None

                parse_meta = {
                    'engine': parsed.get('engine'),
                    'duration_sec': parsed.get('duration_sec'),
                    'template_match': match_meta,
                    'need_template': bool(resolved.get('need_template')),
                    'extraction_mode': extraction_mode,
                    'page_count': parsed.get('page_count'),
                }
                if parsed.get('image_orientation'):
                    parse_meta['image_orientation'] = parsed.get('image_orientation')
                if parsed.get('ocr_quality_hint'):
                    parse_meta['ocr_quality_hint'] = parsed.get('ocr_quality_hint')
                if file_row.extracted_tables_json:
                    try:
                        tm = json.loads(file_row.extracted_tables_json).get('meta') or {}
                        parse_meta['table_extract'] = tm
                    except Exception:
                        pass

                file_row.extracted_fields_json = json.dumps(extracted, ensure_ascii=False)
                file_row.parse_meta_json = json.dumps(parse_meta, ensure_ascii=False)
                file_row.parse_duration_sec = float(parsed.get('duration_sec') or 0)
                file_row.status = 'SUCCESS'
                file_row.parse_error = None
                db.session.commit()

                if file_row.extracted_tables_json:
                    try:
                        n = sync_table_results(
                            file_id,
                            json.loads(file_row.extracted_tables_json),
                        )
                        self._agent_debug_log(
                            'doc_parse_handlers.py:sync_table_results',
                            'table sync',
                            {'file_id': file_id, 'upsert_rows': n},
                            hypothesis_id='H4',
                        )
                    except Exception as sync_exc:
                        db.session.rollback()
                        self._agent_debug_log(
                            'doc_parse_handlers.py:sync_table_results',
                            'table sync failed',
                            {'file_id': file_id, 'error': str(sync_exc)[:300]},
                            hypothesis_id='H4',
                        )

                try:
                    sync_structured_field_results(file_id)
                except Exception:
                    db.session.rollback()
                return 'success'
            except Exception as exc:
                db.session.rollback()
                file_row = DocParseFile.query.get(file_id)
                if file_row:
                    file_row.status = 'FAILED'
                    file_row.parse_error = str(exc)[:2000]
                    db.session.commit()
                return 'failed'

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(_process_file, fid): fid for fid in file_ids}
            for fut in as_completed(futures):
                fid = futures[fut]
                try:
                    fut.result()
                except Exception as exc:
                    db.session.rollback()
                    try:
                        self._mark_file_failed(fid, str(exc), batch_id=batch_id)
                    except Exception:
                        db.session.rollback()
                db.session.remove()
                self._refresh_batch_counters(batch_id)

        self._reconcile_stuck_files(batch_id)
        self._auto_retry_transient_failures(batch_id, _process_file)
        self._finalize_batch_status(batch_id)
