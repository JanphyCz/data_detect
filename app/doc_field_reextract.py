"""按指定模板对已有 OCR 文本重新抽取字段（解析/复核共用）。"""

import json

from app.doc_extract_engine import extract_fields
from app.doc_table_parse_support import run_table_registry_extract
from app.doc_table_structured_sync import sync_table_results
from app.doc_template_presets import get_extraction_mode
from app.models import DocParseFile, DocTemplate, db


def _cfg_bool(cfg, key, default=True):
    if cfg is None:
        return default
    val = cfg.get(key) if hasattr(cfg, 'get') else getattr(cfg, key, default)
    if val is None:
        return default
    return str(val).strip().lower() in {'1', 'true', 'yes', 'on'}


def _load_parse_meta(file_row):
    try:
        meta = json.loads(file_row.parse_meta_json or '{}')
        return meta if isinstance(meta, dict) else {}
    except Exception:
        return {}


def reextract_file_fields(
    file_row,
    template_id,
    *,
    reason='',
    cfg=None,
    original_template_id=None,
    after_review=False,
    commit=True,
    llm_call_fn=None,
):
    """
    按 template_id 对 file_row 重抽字段并更新行内 JSON。

    返回 extracted dict。调用方负责在 commit=False 时于同事务内继续写入。
    """
    if not isinstance(file_row, DocParseFile):
        raise ValueError('file_row 无效')
    tid = str(template_id or '').strip()
    if not tid:
        raise ValueError('template_id 不能为空')
    ocr_text = (file_row.ocr_text or '').strip()
    if not ocr_text:
        raise ValueError('无 OCR 文本，无法重抽')

    tpl_row = DocTemplate.query.get(tid)
    if not tpl_row:
        raise ValueError(f'模板不存在: {tid}')

    header_chars = 2500
    if cfg is not None:
        try:
            header_chars = int(cfg.get('DOC_EXTRACT_HEADER_CHARS') or 2500)
        except (TypeError, ValueError):
            header_chars = 2500

    tpl = tpl_row.to_dict()
    extraction_mode = get_extraction_mode(tpl)
    if extraction_mode == 'table_registry':
        if not (file_row.storage_path or '').strip():
            raise ValueError('无存储路径，无法重抽附录表格')
        tables_payload, extracted, ocr_text = run_table_registry_extract(
            file_row,
            tpl,
            cfg=cfg,
            header_chars=header_chars,
            llm_call_fn=llm_call_fn,
        )
        file_row.ocr_text = ocr_text
        file_row.extracted_tables_json = json.dumps(tables_payload, ensure_ascii=False)
        meta_te = tables_payload.get('meta') or {}
    else:
        extracted = extract_fields(ocr_text, tpl, header_chars=header_chars)
        file_row.extracted_tables_json = None
        meta_te = None

    prev_tid = str(original_template_id or file_row.template_id or '').strip()
    meta = _load_parse_meta(file_row)
    if after_review:
        meta['template_corrected_by_review'] = True
        meta['re_extracted_after_review'] = True
        if prev_tid:
            meta['original_template_id'] = prev_tid
        if reason:
            meta['template_correction_reason'] = str(reason)[:500]
    else:
        meta['re_extracted'] = True

    file_row.template_id = tid
    file_row.extracted_fields_json = json.dumps(extracted, ensure_ascii=False)
    if meta_te is not None:
        meta['table_extract'] = meta_te
    file_row.parse_meta_json = json.dumps(meta, ensure_ascii=False)
    file_row.status = 'SUCCESS'
    file_row.parse_error = None

    if commit:
        db.session.commit()
    else:
        db.session.flush()

    if extraction_mode == 'table_registry' and file_row.extracted_tables_json:
        try:
            sync_table_results(
                file_row.file_id,
                json.loads(file_row.extracted_tables_json),
            )
            if commit:
                db.session.commit()
        except Exception:
            if commit:
                db.session.rollback()

    return extracted


def template_correction_should_reextract(template_review, file_row, cfg=None):
    """判断是否应在复核后按纠正模板重抽。"""
    if not _cfg_bool(cfg, 'DOC_AI_REVIEW_REEXTRACT_ON_TEMPLATE_CORRECT', True):
        return False
    if not isinstance(template_review, dict):
        return False
    if not template_review.get('is_corrected'):
        return False
    cid = str(template_review.get('corrected_template_id') or '').strip()
    if not cid:
        return False
    current = str(file_row.template_id or '').strip()
    if cid == current:
        return False
    min_conf = 0.0
    if cfg is not None:
        try:
            min_conf = float(cfg.get('DOC_AI_REVIEW_TEMPLATE_CORRECT_MIN_CONF') or 0)
        except (TypeError, ValueError):
            min_conf = 0.0
    if min_conf > 0:
        try:
            tr_conf = float(template_review.get('confidence') or 0)
        except (TypeError, ValueError):
            tr_conf = 0.0
        if tr_conf < min_conf:
            return False
    if not (file_row.ocr_text or '').strip():
        return False
    return True
