"""table_registry 解析辅助：稀疏 OCR 增强、表格加载、失败提示。"""

import json
from typing import Any, Dict, List, Optional, Tuple

from app.doc_parse_ocr import ocr_pdf_scanned
from app.doc_table_extract import (
    extract_tables,
    extract_raw_tables_pdfplumber,
    row_looks_like_data_dictionary_header,
    _row_cells,
)
from app.doc_table_llm_extract import extract_tables_llm, enrich_table_rows_from_ocr_kv
from app.doc_table_structured_sync import sync_table_results
from app.doc_template_presets import get_extraction_mode, get_table_extract_strategy
from app.doc_extract_engine import extract_fields
from app.models import DocParseFile, DocParseTable, DocTemplate, db


def _pdf_page_count(file_path: str) -> int:
    try:
        import fitz
        with fitz.open(file_path) as doc:
            return max(1, len(doc))
    except Exception:
        return 1


def boost_ocr_if_sparse(
    file_path: str,
    ocr_text: str,
    *,
    cfg=None,
    ocr_max_pages: Optional[int] = None,
) -> Tuple[str, Dict[str, Any]]:
    """扫描件或文本层过薄时，对 table_registry 文档补跑 OCR。"""
    meta: Dict[str, Any] = {'boosted': False}
    if not file_path or not str(file_path).lower().endswith('.pdf'):
        return ocr_text or '', meta
    pages = _pdf_page_count(file_path)
    min_cpp = 200
    if cfg is not None:
        try:
            min_cpp = int(cfg.get('DOC_TABLE_MIN_CHARS_PER_PAGE') or 200)
        except (TypeError, ValueError):
            min_cpp = 200
    cur_len = len(ocr_text or '')
    chars_per_page = cur_len / max(pages, 1)
    meta['chars_per_page'] = round(chars_per_page, 1)
    meta['page_count'] = pages
    if chars_per_page >= min_cpp:
        return ocr_text or '', meta
    enabled = True
    if cfg is not None:
        enabled = str(cfg.get('DOC_PARSE_OCR_ENABLED', True)).strip().lower() in {
            '1', 'true', 'yes', 'on',
        }
    if not enabled:
        meta['skip_reason'] = 'ocr_disabled'
        return ocr_text or '', meta
    max_p = ocr_max_pages
    if max_p is None and cfg is not None:
        try:
            max_p = int(cfg.get('DOC_PARSE_PDF_MAX_PAGES') or 200)
        except (TypeError, ValueError):
            max_p = 200
    ocr2, err = ocr_pdf_scanned(
        file_path,
        max_pages=max_p or 200,
        ocr_enabled=True,
        tessdata_prefix=str(cfg.get('TESSDATA_PREFIX') or '') if cfg else '',
    )
    meta['ocr_error'] = (err or '')[:200]
    if ocr2 and len(ocr2) > cur_len:
        meta['boosted'] = True
        meta['prev_len'] = cur_len
        meta['new_len'] = len(ocr2)
        return ocr2, meta
    return ocr_text or '', meta


def enrich_table_extract_meta(
    meta: Dict[str, Any],
    *,
    ocr_text: str = '',
    raw_tables: Optional[List] = None,
) -> Dict[str, Any]:
    """在 extract_tables 的 meta 上补充失败原因与用户提示。"""
    meta = dict(meta or {})
    raw_tables = list(raw_tables or [])
    dict_hdr = 0
    catalog_like = 0
    for raw in raw_tables[:40]:
        cells = raw.get('cells') or []
        if not cells:
            continue
        row0 = _row_cells(cells[0])
        if row_looks_like_data_dictionary_header(row0):
            dict_hdr += 1
            continue
        joined = ' '.join(row0)
        if ('标准名称' in joined or '标准编号' in joined) and (
            '一级' in joined or '类别' in joined or '序号' in joined
        ):
            catalog_like += 1
    meta['dict_header_table_candidates'] = dict_hdr
    meta['catalog_like_table_candidates'] = catalog_like
    parsed = int(meta.get('parsed_table_count') or meta.get('appendix_table_count') or 0)
    if parsed > 0:
        return meta
    ocr = ocr_text or ''
    has_de_kw = ('数据元' in ocr and ('标识符' in ocr or '数据元名称' in ocr))
    meta['ocr_has_data_element_keywords'] = bool(has_de_kw)
    if catalog_like and not dict_hdr:
        meta['failure_reason'] = 'catalog_tables_only'
        meta['user_hint'] = (
            '检测到「标准目录/清单」类表格（如一级、类别、标准名称），'
            '不是「序号、标识符、数据元名称」附录数据元表。'
            '请确认是否应使用「标准附录数据元表」模板，或更换为含 DB36 类附录的 PDF。'
        )
    elif not raw_tables:
        meta['failure_reason'] = 'no_pdf_tables'
        meta['user_hint'] = (
            'PDF 中未识别到可抽取的矢量表格（常见于扫描版）。'
            '若确为数据元附录标准，请上传带可选中文字层的 PDF，或确认 OCR 已启用。'
        )
    elif dict_hdr == 0 and not has_de_kw:
        meta['failure_reason'] = 'no_data_element_content'
        meta['user_hint'] = (
            '全文未识别到「表X.X …数据元」附录标题及「序号、标识符」表头。'
            '当前文件可能不是数据元注册类标准附录，请核对模板类型与文件内容。'
        )
    else:
        meta['failure_reason'] = 'no_matching_tables'
        meta['user_hint'] = (
            '存在表格但未匹配到数据元字典表头（需同时含「序号」与「标识符/数据元名称」）。'
            '请检查附录是否为规范要求的数据元表格式。'
        )
    return meta


def table_extract_failure_hint(file_row, tables_payload: Optional[dict] = None) -> str:
    """生成复核/解析失败时的可读说明。"""
    payload = tables_payload
    if payload is None and file_row.extracted_tables_json:
        try:
            payload = json.loads(file_row.extracted_tables_json)
        except Exception:
            payload = {}
    meta = (payload or {}).get('meta') or {}
    hint = str(meta.get('user_hint') or '').strip()
    if hint:
        return hint
    reason = str(meta.get('failure_reason') or '').strip()
    if reason == 'catalog_tables_only':
        return (
            '解析已完成，但未识别到附录数据元表：文档内容为标准目录/清单类表格。'
        )
    if reason == 'no_pdf_tables':
        return '解析已完成，但 PDF 无矢量表格且 OCR 中无数据元表特征。'
    if reason == 'llm_no_elements':
        return 'LLM 未能从 OCR 中识别到数据元条目，请检查 OCR 质量或文档是否含数据元描述。'
    return '解析已完成，但未抽取到任何附录数据元表行，请核对文件与模板类型后重新解析。'


def run_table_registry_extract(
    file_row,
    tpl: dict,
    *,
    cfg=None,
    header_chars: int = 2500,
    tables_raw=None,
    llm_call_fn=None,
) -> Tuple[dict, dict, str]:
    """
    执行 table_registry 抽取（含稀疏 OCR 增强）。
    返回 (tables_payload, extracted_fields_wrapper, ocr_text)。
    """
    path = file_row.storage_path or ''
    ocr_text = file_row.ocr_text or ''
    ocr_max = None
    if cfg is not None:
        try:
            ocr_max = int(cfg.get('DOC_PARSE_PDF_MAX_PAGES') or 200)
        except (TypeError, ValueError):
            ocr_max = 200
    ocr_text, boost_meta = boost_ocr_if_sparse(
        path, ocr_text, cfg=cfg, ocr_max_pages=ocr_max,
    )
    if boost_meta.get('boosted'):
        file_row.ocr_text = ocr_text

    strategy = get_table_extract_strategy(tpl, cfg)
    tables_payload: dict

    col_cfg_early = None
    if strategy in ('llm', 'hybrid', 'rule'):
        from app.doc_template_presets import get_table_column_config
        col_cfg_early = get_table_column_config(tpl)

    if strategy == 'llm':
        tables_payload = extract_tables_llm(
            ocr_text, tpl, cfg=cfg, llm_call_fn=llm_call_fn,
        )
        meta = dict(tables_payload.get('meta') or {})
        if boost_meta.get('boosted'):
            meta['ocr_sparse_boost'] = boost_meta
        tables_payload['meta'] = meta
    elif strategy == 'hybrid':
        tables_payload = extract_tables(
            file_path=path,
            ocr_text=ocr_text,
            tables_raw=tables_raw,
            template=tpl,
            cfg=cfg,
        )
        row_count = sum(
            int(t.get('row_count') or 0) for t in (tables_payload.get('tables') or [])
        )
        if row_count == 0 and llm_call_fn:
            try:
                tables_payload = extract_tables_llm(
                    ocr_text, tpl, cfg=cfg, llm_call_fn=llm_call_fn,
                )
            except Exception as llm_exc:
                meta = tables_payload.get('meta') or {}
                meta['llm_fallback_error'] = str(llm_exc)[:300]
                tables_payload['meta'] = meta
        meta = tables_payload.get('meta') or {}
        raw_for_meta = list(tables_raw or [])
        if not raw_for_meta and path and row_count == 0:
            max_pages = 200
            if cfg:
                try:
                    max_pages = int(cfg.get('DOC_PARSE_PDF_MAX_PAGES') or 200)
                except (TypeError, ValueError):
                    pass
            raw_for_meta = extract_raw_tables_pdfplumber(path, max_pages=max_pages)
        meta = enrich_table_extract_meta(meta, ocr_text=ocr_text, raw_tables=raw_for_meta)
        meta['extract_strategy'] = 'hybrid'
        if boost_meta.get('boosted'):
            meta['ocr_sparse_boost'] = boost_meta
        tables_payload['meta'] = meta
    else:
        tables_payload = extract_tables(
            file_path=path,
            ocr_text=ocr_text,
            tables_raw=tables_raw,
            template=tpl,
            cfg=cfg,
        )
        meta = tables_payload.get('meta') or {}
        raw_for_meta = list(tables_raw or [])
        if not raw_for_meta and path:
            max_pages = 200
            if cfg:
                try:
                    max_pages = int(cfg.get('DOC_PARSE_PDF_MAX_PAGES') or 200)
                except (TypeError, ValueError):
                    pass
            raw_for_meta = extract_raw_tables_pdfplumber(path, max_pages=max_pages)
        meta = enrich_table_extract_meta(meta, ocr_text=ocr_text, raw_tables=raw_for_meta)
        meta['extract_strategy'] = 'rule'
        if boost_meta.get('boosted'):
            meta['ocr_sparse_boost'] = boost_meta
        tables_payload['meta'] = meta

    if strategy != 'llm' and col_cfg_early:
        enrich_table_rows_from_ocr_kv(
            tables_payload.get('tables') or [],
            ocr_text,
            canonical=col_cfg_early['canonical'],
            aliases=col_cfg_early.get('aliases'),
        )

    common = extract_fields(ocr_text, tpl, header_chars=header_chars)
    tables_list = tables_payload.get('tables') or []
    extracted = {
        'extraction_mode': 'table_registry',
        'fields': common.get('fields') or {},
        'fields_grouped': common.get('fields_grouped') or {},
        'field_details': common.get('field_details') or [],
        'tables_summary': [
            {
                'table_id': t.get('table_id'),
                'title': t.get('title'),
                'row_count': t.get('row_count'),
            }
            for t in tables_list
        ],
        'schema_version': 3,
        'template_id': tpl.get('template_id'),
        'extract_engine': tables_payload.get('extract_engine') or 'table_v1',
    }
    if strategy == 'llm':
        extracted['extract_engine'] = 'llm_v1'
    return tables_payload, extracted, ocr_text


def _tables_with_rows(file_id: str) -> List[DocParseTable]:
    return (
        DocParseTable.query.filter_by(file_id=file_id)
        .filter(DocParseTable.row_count > 0)
        .order_by(DocParseTable.table_id.asc())
        .all()
    )


def ensure_appendix_tables_for_review(
    file_row, tpl: dict, *, cfg=None, llm_call_fn=None,
) -> List[DocParseTable]:
    """
    复核前确保 doc_parse_table 有数据行：先读库，再 sync JSON，再按需重抽。
    """
    file_id = file_row.file_id
    tables = _tables_with_rows(file_id)
    if tables:
        return tables

    payload = None
    if file_row.extracted_tables_json:
        try:
            payload = json.loads(file_row.extracted_tables_json)
        except Exception:
            payload = None
    if payload and any(int(t.get('row_count') or 0) > 0 for t in (payload.get('tables') or [])):
        sync_table_results(file_id, payload)
        db.session.commit()
        tables = _tables_with_rows(file_id)
        if tables:
            return tables

    if not (file_row.storage_path or '').strip():
        return []

    tpl_row = tpl if tpl.get('template_id') else None
    if not tpl_row and file_row.template_id:
        tr = DocTemplate.query.get(file_row.template_id)
        tpl_row = tr.to_dict() if tr else tpl
    if get_extraction_mode(tpl_row or {}) != 'table_registry':
        return []

    header_chars = 2500
    if cfg is not None:
        try:
            header_chars = int(cfg.get('DOC_EXTRACT_HEADER_CHARS') or 2500)
        except (TypeError, ValueError):
            pass
    strategy = get_table_extract_strategy(tpl_row, cfg)
    if strategy == 'llm' and not llm_call_fn:
        return []

    tables_payload, extracted, _ocr = run_table_registry_extract(
        file_row,
        tpl_row,
        cfg=cfg,
        header_chars=header_chars,
        llm_call_fn=llm_call_fn,
    )
    file_row.extracted_tables_json = json.dumps(tables_payload, ensure_ascii=False)
    file_row.extracted_fields_json = json.dumps(extracted, ensure_ascii=False)
    meta = {}
    try:
        meta = json.loads(file_row.parse_meta_json or '{}')
    except Exception:
        meta = {}
    meta['table_extract'] = tables_payload.get('meta') or {}
    meta['table_reextract_on_review'] = True
    file_row.parse_meta_json = json.dumps(meta, ensure_ascii=False)
    db.session.commit()
    sync_table_results(file_id, tables_payload)
    db.session.commit()
    return _tables_with_rows(file_id)
