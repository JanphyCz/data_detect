"""字段抽取引擎 v2：多策略链、区域限定、后处理。"""

import re
from typing import Any, Dict, List, Optional, Tuple

from app.doc_template_presets import group_extracted_fields, normalize_template_schema


def _safe_str(value) -> str:
    if value is None:
        return ''
    return str(value).strip()


def _regions(ocr_text: str, header_chars: int = 2500) -> Dict[str, str]:
    text = ocr_text or ''
    hl = max(400, min(len(text), int(header_chars or 2500)))
    return {'header': text[:hl], 'full': text}


def _collapse_ws(s: str) -> str:
    return re.sub(r'\s+', ' ', (s or '')).strip()


def _normalize_date(s: str) -> str:
    m = re.search(r'(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日', s or '')
    if m:
        return f'{m.group(1)}年{int(m.group(2))}月{int(m.group(3))}日'
    return _collapse_ws(s)


def _extract_number(s: str) -> str:
    m = re.search(r'([\d.,]+)', s or '')
    return m.group(1) if m else _collapse_ws(s)


def _post_process(value: str, steps: Optional[List[str]]) -> str:
    v = value or ''
    for step in steps or []:
        name = str(step).strip().lower()
        if name == 'strip':
            v = v.strip()
        elif name == 'collapse_ws':
            v = _collapse_ws(v)
        elif name == 'normalize_date':
            v = _normalize_date(v)
        elif name == 'extract_number':
            v = _extract_number(v)
    return v


def _extract_regex(text: str, pattern: str) -> str:
    if not pattern or not text:
        return ''
    try:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        if not match:
            return ''
        if match.lastindex:
            return _safe_str(match.group(1))
        return _safe_str(match.group(0))
    except Exception:
        return ''


def _extract_anchor(
    text: str,
    anchors: List[str],
    *,
    anchor_after: Optional[str] = None,
    max_len: int = 500,
    stop_at: Optional[List[str]] = None,
) -> str:
    if not text:
        return ''
    anchor_list = anchors if isinstance(anchors, list) else [anchors]
    for anchor in anchor_list:
        a = _safe_str(anchor)
        if not a:
            continue
        idx = text.find(a)
        if idx < 0:
            continue
        start = idx + len(a)
        while start < len(text) and text[start] in ' ：: \t':
            start += 1
        if anchor_after:
            end = text.find(anchor_after, start)
            if end < 0:
                end = min(len(text), start + max_len)
        else:
            end = min(len(text), start + max_len)
            if stop_at:
                for stop in stop_at:
                    si = text.find(stop, start)
                    if si >= 0:
                        end = min(end, si)
        chunk = text[start:end]
        line = chunk.split('\n', 1)[0].strip()
        if line:
            return _safe_str(line)
        return _safe_str(chunk)
    return ''


def _extract_anchor_line(text: str, anchors: List[str]) -> str:
    if not text:
        return ''
    for anchor in anchors if isinstance(anchors, list) else [anchors]:
        a = _safe_str(anchor)
        if not a:
            continue
        idx = text.find(a)
        if idx < 0:
            continue
        rest = text[idx + len(a):]
        while rest and rest[0] in ' ：: \t':
            rest = rest[1:]
        line = rest.split('\n', 1)[0].strip()
        if line:
            return line
    return ''


def _extract_near_keyword(text: str, keyword: str, *, max_len: int = 120) -> str:
    kw = _safe_str(keyword)
    if not kw or kw not in text:
        return ''
    start = text.find(kw) + len(kw)
    return _safe_str(text[start:start + max_len])


def _legacy_rule_to_strategies(rule: dict) -> List[dict]:
    if not isinstance(rule, dict):
        return []
    if rule.get('strategies'):
        return list(rule['strategies'])
    strategies = []
    if rule.get('regex'):
        region = rule.get('region') or 'full'
        strategies.append({'type': 'regex', 'pattern': rule['regex'], 'region': region})
    anchors = rule.get('anchors') or rule.get('anchor_before')
    if anchors:
        strategies.append({
            'type': 'anchor',
            'anchors': anchors if isinstance(anchors, list) else [anchors],
            'anchor_after': rule.get('anchor_after'),
            'max_len': int(rule.get('max_len') or 300),
            'region': rule.get('region') or 'full',
            'stop_at': rule.get('stop_at'),
        })
    return strategies


def _run_strategy(region_text: str, strategy: dict) -> Tuple[str, str]:
    stype = str(strategy.get('type') or '').lower()
    if stype == 'regex' or strategy.get('pattern'):
        return _extract_regex(region_text, strategy.get('pattern') or strategy.get('regex')), 'regex'
    if stype == 'anchor_line':
        anchors = strategy.get('anchors') or strategy.get('anchor_before') or []
        return _extract_anchor_line(region_text, anchors), 'anchor_line'
    if stype in ('anchor', 'near_keyword'):
        anchors = strategy.get('anchors') or strategy.get('anchor_before')
        if stype == 'near_keyword' and isinstance(anchors, str):
            return _extract_near_keyword(
                region_text, anchors, max_len=int(strategy.get('max_len') or 120),
            ), 'near_keyword'
        return _extract_anchor(
            region_text,
            anchors if isinstance(anchors, list) else [anchors],
            anchor_after=strategy.get('anchor_after'),
            max_len=int(strategy.get('max_len') or 400),
            stop_at=strategy.get('stop_at'),
        ), 'anchor'
    return '', 'none'


def _extract_field_value(ocr_text: str, rule: dict, *, header_chars: int = 2500) -> Dict[str, Any]:
    regs = _regions(ocr_text, header_chars)
    strategies = _legacy_rule_to_strategies(rule)
    must_not = rule.get('must_not_contain') or []
    post_steps = rule.get('post_process') or []

    for idx, strategy in enumerate(strategies):
        region_key = str(strategy.get('region') or 'full').lower()
        region_text = regs.get(region_key) or regs['full']
        raw, method = _run_strategy(region_text, strategy)
        if not raw:
            continue
        value = _post_process(raw, post_steps)
        if must_not and any(_safe_str(m) and m in value for m in must_not):
            continue
        if value:
            return {
                'value': value,
                'method': method,
                'strategy_index': idx,
                'region': region_key,
                'raw_value': raw,
            }
    return {'value': '', 'method': 'none', 'strategy_index': -1, 'region': '', 'raw_value': ''}


def extract_fields(ocr_text: str, template: dict, *, header_chars: int = 2500) -> dict:
    schema_norm = normalize_template_schema(template.get('field_schema'))
    field_schema = schema_norm.get('fields') or []
    rules = template.get('extraction_rules') or {}
    field_rules = rules.get('fields') if isinstance(rules, dict) else {}
    if not isinstance(field_rules, dict):
        field_rules = {}

    extracted = {}
    details = []

    for field_def in field_schema:
        if not isinstance(field_def, dict):
            continue
        code = _safe_str(field_def.get('code') or field_def.get('field_code'))
        if not code:
            continue
        rule = field_rules.get(code) or {}
        hit = _extract_field_value(ocr_text, rule, header_chars=header_chars)
        value = hit.get('value') or ''
        extracted[code] = value
        details.append({
            'code': code,
            'name': field_def.get('name') or field_def.get('field_name'),
            'value': value,
            'method': hit.get('method') or 'none',
            'strategy_index': hit.get('strategy_index'),
            'region': hit.get('region'),
            'raw_value': hit.get('raw_value'),
            'required': bool(field_def.get('required')),
        })

    grouped = group_extracted_fields(extracted, schema_norm)
    return {
        'fields': extracted,
        'fields_grouped': grouped,
        'field_details': details,
        'schema_version': schema_norm.get('schema_version', 1),
        'template_id': template.get('template_id'),
        'template_code': template.get('template_code'),
        'template_name': template.get('template_name') or schema_norm.get('label'),
        'extract_engine': 'v2',
    }
