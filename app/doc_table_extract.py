"""PDF 附录表格抽取：通用表头对齐 + 「表X.X …数据元」过滤。"""

import re
from typing import Any, Dict, List, Optional, Tuple

from app.doc_template_presets import (
    DEFAULT_TABLE_COLUMN_ALIASES,
    get_table_column_config,
    normalize_template_schema,
)

_TABLE_ID_RE = r'[A-Za-z]?\d*(?:\.\d+)*'
_APPENDIX_TITLE_RE = re.compile(
    rf'表\s*({_TABLE_ID_RE})\s*([^\n\r]{{0,80}}?数据元)',
    re.IGNORECASE,
)


def _safe_str(value) -> str:
    if value is None:
        return ''
    return str(value).strip()


def _normalize_cell(cell) -> str:
    if cell is None:
        return ''
    return re.sub(r'\s+', ' ', str(cell)).strip()


def _row_cells(row) -> List[str]:
    if not row:
        return []
    return [_normalize_cell(c) for c in row]


def row_looks_like_data_dictionary_header(row: List[str]) -> bool:
    text = ' '.join(row)
    if '序号' not in text:
        return False
    return '标识符' in text or '数据元名称' in text or '数据元' in text


def _match_canonical_header(cell: str, aliases: Dict[str, List[str]]) -> Optional[str]:
    c = _safe_str(cell).lower()
    if not c:
        return None
    for code, names in aliases.items():
        for name in names:
            n = _safe_str(name).lower()
            if not n:
                continue
            if c == n or n in c or c in n:
                return code
    return None


def map_header_to_canonical(header_row: List[str], canonical: List[str], aliases: Dict[str, List[str]]):
    mapping = {}
    labels = {}
    for idx, cell in enumerate(header_row):
        code = _match_canonical_header(cell, aliases)
        if code and code not in mapping:
            mapping[idx] = code
            labels[code] = _safe_str(cell) or code
    missing = [c for c in canonical if c not in mapping.values()]
    return mapping, labels, missing


def parse_table_rows(
    cells_matrix: List[List],
    *,
    canonical: List[str],
    aliases: Dict[str, List[str]],
) -> Tuple[List[Dict[str, str]], List[str], Dict[str, str]]:
    if not cells_matrix:
        return [], ['empty_table'], {}
    header_idx = None
    for i, row in enumerate(cells_matrix[:4]):
        if row_looks_like_data_dictionary_header(_row_cells(row)):
            header_idx = i
            break
    if header_idx is None:
        return [], ['no_header'], {}

    header_row = _row_cells(cells_matrix[header_idx])
    col_map, col_labels, missing = map_header_to_canonical(header_row, canonical, aliases)
    if len(col_map) < 3:
        return [], ['header_columns_insufficient'], col_labels

    rows = []
    for row in cells_matrix[header_idx + 1:]:
        cells = _row_cells(row)
        if not any(cells):
            continue
        joined = ''.join(cells)
        if '序号' in joined and '标识符' in joined:
            continue
        item = {code: '' for code in canonical}
        for idx, code in col_map.items():
            if idx < len(cells):
                item[code] = cells[idx]
        if not _safe_str(item.get('seq')) and not _safe_str(item.get('identifier')):
            if not any(_safe_str(v) for v in item.values()):
                continue
        rows.append(item)
    warns = []
    if missing:
        warns.append(f'missing_columns:{",".join(missing)}')
    return rows, warns, col_labels


def extract_appendix_titles(ocr_text: str, pattern: str) -> List[Dict[str, str]]:
    titles = []
    seen = set()
    pat = str(pattern or '').strip() or _APPENDIX_TITLE_RE.pattern
    if '(' not in pat:
        pat = _APPENDIX_TITLE_RE.pattern
    for m in re.finditer(pat, ocr_text or '', re.IGNORECASE | re.MULTILINE):
        if m.lastindex and m.lastindex >= 1:
            table_id = _safe_str(m.group(1))
            rest = _safe_str(m.group(2)) if m.lastindex >= 2 else ''
        else:
            full = _safe_str(m.group(0))
            table_id = _table_id_from_title(full)
            rest = full
        title = f'表{table_id} {rest}'.strip() if table_id else full
        key = table_id.lower()
        if key in seen:
            continue
        seen.add(key)
        titles.append({'table_id': table_id, 'title': title, 'pos': m.start()})
    return titles


def extract_raw_tables_pdfplumber(file_path: str, *, max_pages: int = 0) -> List[Dict[str, Any]]:
    try:
        import pdfplumber
    except Exception:
        return []
    raw = []
    try:
        with pdfplumber.open(file_path) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                if max_pages and page_idx >= max_pages:
                    break
                try:
                    tables = page.extract_tables() or []
                except Exception:
                    tables = []
                for tbl in tables:
                    if not tbl or len(tbl) < 2:
                        continue
                    raw.append({
                        'page': page_idx + 1,
                        'cells': tbl,
                        'method': 'pdfplumber',
                    })
    except Exception:
        return []
    return raw


def _table_id_from_title(title: str) -> str:
    m = re.search(rf'表\s*({_TABLE_ID_RE})', title or '', re.IGNORECASE)
    return m.group(1) if m else ''


def infer_table_title_from_ocr(ocr_text: str, rows: List[Dict[str, str]], *, lookback: int = 800) -> Tuple[str, str]:
    """根据表内标识符在 OCR 中的锚点向前查找「表X.X …数据元」标题。"""
    if not rows or not ocr_text:
        return '', ''
    keys = [_safe_str(r.get('identifier')) for r in rows[:8] if _safe_str(r.get('identifier'))]
    if not keys:
        return '', ''

    anchor_key = keys[0]
    for prefer in ('OUTTYPE', 'LONGITUDE', 'LATITUDE', 'POINTCODE'):
        if prefer in keys:
            anchor_key = prefer
            break

    search_from = 0
    while search_from < len(ocr_text):
        p_anchor = ocr_text.find(anchor_key, search_from)
        if p_anchor < 0:
            break
        p0 = ocr_text.rfind(keys[0], max(0, p_anchor - 2000), p_anchor)
        if p0 >= 0:
            ok = True
            last = p0
            for key in keys[1:4]:
                if key == keys[0]:
                    continue
                p1 = ocr_text.find(key, last + 1, p_anchor + 800)
                if p1 < 0:
                    ok = False
                    break
                last = p1
            if ok:
                snippet = ocr_text[max(0, p0 - lookback):p0]
                matches = list(_APPENDIX_TITLE_RE.finditer(snippet))
                if not matches:
                    matches = list(
                        re.finditer(
                            rf'表\s*({_TABLE_ID_RE})\s*([^\n\r]{{0,100}}?数据元)',
                            snippet,
                            re.IGNORECASE,
                        )
                    )
                m = None
                if matches:
                    prefer_gas = 'OUTTYPE' in keys
                    for cand in reversed(matches):
                        title_text = cand.group(0)
                        if prefer_gas and '废气' in title_text:
                            m = cand
                            break
                        if prefer_gas and '废水' in title_text:
                            continue
                    if m is None:
                        m = matches[-1]
                if m:
                    table_id = _safe_str(m.group(1))
                    rest = _safe_str(m.group(2)) if m.lastindex and m.lastindex >= 2 else ''
                    title = f'表{table_id} {rest}'.strip()
                    return table_id, title
        search_from = p_anchor + len(anchor_key)

    return '', ''


def _dedupe_tables_by_base_id(tables: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """同一表号多段抽取时保留行数最多的一段。"""
    best: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for tbl in tables:
        tid = str(tbl.get('table_id') or '').strip()
        base = tid.split('_')[0] if tid else tid
        if not base:
            base = f'unknown_{len(order) + 1}'
        if base not in best:
            order.append(base)
            tbl['table_id'] = base
            best[base] = tbl
            continue
        prev = best[base]
        if int(tbl.get('row_count') or 0) > int(prev.get('row_count') or 0):
            tbl['table_id'] = base
            best[base] = tbl
    return [best[k] for k in order if k in best]


def _assign_table_metadata(
    parsed_tables: List[Dict[str, Any]],
    appendix_titles: List[Dict[str, str]],
) -> List[Dict[str, Any]]:
    if not parsed_tables:
        return []
    title_by_id = {t['table_id']: t for t in appendix_titles}
    used_ids = set()
    out = []
    for i, tbl in enumerate(parsed_tables):
        table_id = tbl.get('table_id') or ''
        title = tbl.get('title') or ''
        if not table_id and appendix_titles:
            if i < len(appendix_titles):
                table_id = appendix_titles[i]['table_id']
                title = appendix_titles[i]['title']
            else:
                table_id = f'unknown_{i + 1}'
                title = title or f'表{table_id}'
        if table_id in used_ids:
            table_id = f'{table_id}_{i + 1}'
        used_ids.add(table_id)
        meta = title_by_id.get(table_id) or {}
        out.append({
            **tbl,
            'table_id': table_id,
            'title': title or meta.get('title') or f'表{table_id}',
        })
    return out


def extract_tables(
    *,
    file_path: str = '',
    ocr_text: str = '',
    layout_blocks: Optional[List] = None,
    tables_raw: Optional[List] = None,
    template: Optional[dict] = None,
    cfg=None,
) -> Dict[str, Any]:
    """从 PDF 解析结果中抽取附录数据元表。"""
    template = template or {}
    col_cfg = get_table_column_config(template)
    canonical = col_cfg['canonical']
    aliases = col_cfg['aliases']
    profile = col_cfg['document_profile']
    pattern = str(profile.get('appendix_table_title_pattern') or '').strip()
    if not pattern:
        pattern = (
            str(cfg.get('DOC_TABLE_APPENDIX_TITLE_PATTERN'))
            if cfg and cfg.get('DOC_TABLE_APPENDIX_TITLE_PATTERN')
            else r'表\s*[A-Za-z]?\d+(?:\.\d+)*\s*.+?数据元'
        )

    max_pages = 0
    if cfg:
        try:
            max_pages = int(cfg.get('DOC_PARSE_PDF_MAX_PAGES') or 0)
        except (TypeError, ValueError):
            max_pages = 0

    appendix_titles = extract_appendix_titles(ocr_text, pattern)
    raw_tables = list(tables_raw or [])
    if not raw_tables and file_path:
        raw_tables = extract_raw_tables_pdfplumber(file_path, max_pages=max_pages or 200)

    parsed_candidates = []
    for raw in raw_tables:
        cells = raw.get('cells') or []
        rows, warns, col_labels = parse_table_rows(
            cells, canonical=canonical, aliases=aliases,
        )
        if not rows:
            continue
        tid, title = infer_table_title_from_ocr(ocr_text, rows)
        parsed_candidates.append({
            'table_id': tid,
            'title': title,
            'columns': canonical,
            'column_labels': col_labels,
            'rows': rows,
            'row_count': len(rows),
            'page_range': [raw.get('page'), raw.get('page')],
            'extract_method': raw.get('method') or 'pdfplumber',
            'quality': {'header_matched': True, 'warn': warns},
        })

    # 仅保留像数据元字典的表（有 identifier 列且多行，且首行多为 STANDENTERID 或规范标识符）
    filtered = []
    for tbl in parsed_candidates:
        sample = tbl['rows'][0] if tbl.get('rows') else {}
        ident = _safe_str(sample.get('identifier'))
        if not ident and not _safe_str(sample.get('name')):
            continue
        if ident and not re.match(r'^[A-Z][A-Z0-9_]{2,}$', ident):
            if len(tbl.get('rows') or []) < 3:
                continue
        if len(tbl.get('rows') or []) < 2:
            continue
        if not tbl.get('table_id'):
            tid, title = infer_table_title_from_ocr(ocr_text, tbl.get('rows') or [])
            if tid:
                tbl['table_id'] = tid
                tbl['title'] = title
        filtered.append(tbl)

    if profile.get('prefer_appendix_only') and appendix_titles:
        assigned = _assign_table_metadata(filtered, appendix_titles)
        if len(assigned) < len(appendix_titles):
            known_ids = {t['table_id'] for t in assigned}
            for t in appendix_titles:
                if t['table_id'] not in known_ids:
                    assigned.append({
                        'table_id': t['table_id'],
                        'title': t['title'],
                        'columns': canonical,
                        'column_labels': {c: aliases.get(c, [c])[0] for c in canonical},
                        'rows': [],
                        'row_count': 0,
                        'page_range': [],
                        'extract_method': 'title_only',
                        'quality': {'header_matched': False, 'warn': ['no_table_body']},
                    })
        tables = assigned
    else:
        tables = _assign_table_metadata(filtered, appendix_titles)

    for tbl in tables:
        if not tbl.get('table_id'):
            tbl['table_id'] = _table_id_from_title(tbl.get('title') or '')

    tables = _dedupe_tables_by_base_id(tables)

    return {
        'extract_engine': 'table_v1',
        'tables': tables,
        'meta': {
            'appendix_table_count': len(tables),
            'appendix_titles_found': len(appendix_titles),
            'raw_table_candidates': len(raw_tables),
            'parsed_table_count': len(tables),
        },
    }
