"""附录表格 AI/规则复核。"""

import json
import re
from typing import Any, Dict, List, Tuple


def _safe_str(v) -> str:
    if v is None:
        return ''
    return str(v).strip()


def _ocr_excerpt(ocr_text: str, title: str, *, max_chars: int = 4000) -> str:
    text = ocr_text or ''
    if not title or title not in text:
        return text[:max_chars]
    pos = text.find(title)
    start = max(0, pos - 500)
    return text[start:start + max_chars]


def rule_review_table_row(
    row_cells: Dict[str, str],
    row_index: int,
    *,
    llm_relaxed: bool = False,
) -> Tuple[Dict[str, str], str, str, bool]:
    """
    规则复核单行。返回 (corrected_cells, status, reason, is_corrected)。
    llm_relaxed：段落式/LLM 抽取无固定标识符时放宽校验。
    """
    corrected = dict(row_cells or {})
    issues = []
    status = 'PASS'

    name = _safe_str(corrected.get('name'))
    ident = _safe_str(corrected.get('identifier'))
    if ident:
        up = ident.upper()
        if up != ident:
            corrected['identifier'] = up
        if not re.match(r'^[A-Z][A-Z0-9_]*$', corrected['identifier']):
            issues.append('标识符格式异常')
            status = 'WARN'
    elif llm_relaxed and name:
        pass
    elif llm_relaxed:
        issues.append('标识符与名称均为空')
        status = 'WARN'
    else:
        issues.append('标识符为空')
        status = 'FAIL'

    seq = _safe_str(corrected.get('seq')) or _safe_str(corrected.get('section'))
    if seq and not llm_relaxed and not re.match(r'^\d+$', seq):
        issues.append('序号非数字')
        status = 'WARN'
    elif seq and llm_relaxed and not re.match(r'^[\d.]+$', seq):
        issues.append('条号格式可疑')
        if status == 'PASS':
            status = 'WARN'
    if not name:
        issues.append('数据元名称为空')
        if status != 'FAIL':
            status = 'WARN'

    dtype = _safe_str(corrected.get('data_type'))
    fmt = _safe_str(corrected.get('format'))
    if dtype and '字符' in dtype and fmt and not re.search(r'an?\.\.', fmt, re.I):
        if fmt and not re.match(r'^[anc]\.\.', fmt, re.I):
            issues.append('字符型数据格式建议 an..n')
            status = 'WARN' if status == 'PASS' else status

    is_corrected = corrected != (row_cells or {})
    reason = '；'.join(issues) if issues else ''
    return corrected, status, reason, is_corrected or bool(issues)


def review_table_rows(
    rows: List[Dict[str, Any]],
    *,
    ocr_excerpt: str = '',
    extract_method: str = '',
) -> Dict[str, Any]:
    """批量规则复核表格行。"""
    llm_relaxed = str(extract_method or '').lower() in ('llm_v1', 'llm')
    reviewed = []
    statuses = []
    for item in rows:
        cells = item.get('cells') or item.get('extracted_cells') or {}
        if isinstance(cells, str):
            try:
                cells = json.loads(cells)
            except Exception:
                cells = {}
        idx = int(item.get('row_index') or 0)
        corrected, st, reason, is_corr = rule_review_table_row(
            cells, idx, llm_relaxed=llm_relaxed,
        )
        reviewed.append({
            'row_index': idx,
            'row_record_id': item.get('row_record_id'),
            'extracted_cells': cells,
            'corrected_cells': corrected,
            'review_status': st,
            'review_reason': reason,
            'is_corrected': is_corr,
        })
        statuses.append(st)

    if 'FAIL' in statuses:
        overall = 'FAIL'
    elif any(s == 'WARN' for s in statuses):
        overall = 'WARN'
    else:
        overall = 'PASS'
    return {
        'overall_status': overall,
        'row_reviews': reviewed,
        'reviewed_count': len(reviewed),
    }
