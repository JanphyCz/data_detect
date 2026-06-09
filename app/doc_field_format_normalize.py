"""复核阶段：日期/金额等特殊字段的格式统一。"""

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional, Tuple

# 金额类字段 code 关键词（补充 schema type=decimal）
_AMOUNT_CODE_HINTS = (
    'investment',
    'invest',
    'amount',
    'fund',
    'budget',
    'cost',
    'price',
)
_AMOUNT_NAME_HINTS = re.compile(
    r'投资|金额|经费|预算|概算|估算|总投资|投资额|资金(?!来源)',
)

_DATE_TYPES = frozenset({'date'})
_DECIMAL_TYPES = frozenset({'decimal', 'number', 'float', 'money', 'currency'})


def _safe_str(value) -> str:
    if value is None:
        return ''
    return str(value).strip()


def _is_empty(value) -> bool:
    t = _safe_str(value).lower()
    return not t or t in {'-', '—', '无', 'n/a', 'null', 'none', '暂无', '未知'}


def field_value_type(meta: Optional[Dict[str, Any]], code: str = '', name: str = '') -> str:
    """推断字段值类型：date / decimal / string。"""
    if not isinstance(meta, dict):
        meta = {}
    ftype = _safe_str(meta.get('type')).lower()
    if ftype in _DATE_TYPES:
        return 'date'
    if ftype in _DECIMAL_TYPES:
        return 'decimal'
    code_l = _safe_str(code).lower()
    name_s = _safe_str(name)
    if any(h in code_l for h in _AMOUNT_CODE_HINTS):
        return 'decimal'
    if _AMOUNT_NAME_HINTS.search(name_s):
        return 'decimal'
    if re.search(r'日期|时间', name_s) and '工期' not in name_s:
        return 'date'
    return 'string'


def normalize_date_to_iso(text: str) -> Tuple[str, bool, str]:
    """
    将日期文本统一为 YYYY-MM-DD。
    返回 (normalized, changed, note)。
    """
    raw = _safe_str(text)
    if _is_empty(raw):
        return raw, False, ''

    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw):
        return raw, False, ''

    m = re.search(r'(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日', raw)
    if m:
        iso = f'{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'
        return iso, iso != raw, '日期格式统一为 YYYY-MM-DD'

    m = re.search(r'(\d{4})[./\-](\d{1,2})[./\-](\d{1,2})', raw)
    if m:
        iso = f'{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'
        return iso, iso != raw, '日期格式统一为 YYYY-MM-DD'

    m = re.fullmatch(r'(\d{4})(\d{2})(\d{2})', raw.replace(' ', ''))
    if m:
        iso = f'{m.group(1)}-{m.group(2)}-{m.group(3)}'
        return iso, iso != raw, '日期格式统一为 YYYY-MM-DD'

    return raw, False, ''


def _parse_decimal_number(text: str) -> Optional[Decimal]:
    raw = _safe_str(text)
    if not raw:
        return None
    m = re.search(r'([\d,，.．]+)', raw)
    if not m:
        return None
    num_s = m.group(1).replace(',', '').replace('，', '').replace('．', '.')
    if num_s.count('.') > 1:
        parts = num_s.split('.')
        num_s = parts[0] + '.' + ''.join(parts[1:])
    try:
        return Decimal(num_s)
    except InvalidOperation:
        return None


def _detect_amount_multiplier(text: str, *, default_wan: bool = True) -> Decimal:
    """根据原文单位返回「万元」换算乘数（数值 * 乘数 = 万元）。"""
    raw = _safe_str(text)
    if re.search(r'亿\s*美?元|亿元', raw):
        return Decimal('10000')
    if re.search(r'万\s*美?元|万元', raw):
        return Decimal('1')
    if re.search(r'千\s*美?元|千元', raw):
        return Decimal('0.1')
    if re.search(r'百\s*美?元|百元', raw):
        return Decimal('0.01')
    if re.search(r'美?元', raw) and '万' not in raw and '亿' not in raw:
        return Decimal('0.0001')
    if default_wan:
        return Decimal('1')
    return Decimal('0.0001')


def _decimal_to_plain_str(value: Decimal) -> str:
    """数值转纯文本，不使用科学计数法，尽量保留小数位。"""
    normalized = value.normalize()
    tup = normalized.as_tuple()
    if tup.exponent >= 0:
        return format(normalized, 'f')
    places = max(0, -tup.exponent)
    fmt = f'{{0:.{places}f}}'
    return fmt.format(normalized)


def ensure_wan_yuan_field_name(name: str) -> str:
    """字段名称注明单位为万元。"""
    label = _safe_str(name)
    if not label:
        return '金额（万元）'
    if '（万元）' in label or '(万元)' in label:
        return label
    for suffix in ('（亿元）', '(亿元)', '（元）', '(元)', '（千元）', '(千元)'):
        if suffix in label:
            label = label.replace(suffix, '')
    label = label.rstrip('：:').strip()
    return f'{label}（万元）'


def normalize_amount_to_wan_yuan(
    text: str,
    *,
    field_name: str = '',
    default_unit_wan: bool = True,
) -> Tuple[str, bool, str, str]:
    """
    金额统一为万元数值文本。
    返回 (normalized_value, changed, note, display_field_name)。
    """
    raw = _safe_str(text)
    display_name = ensure_wan_yuan_field_name(field_name)
    if _is_empty(raw):
        return raw, False, '', display_name

    num = _parse_decimal_number(raw)
    if num is None:
        return raw, False, '', display_name

    label_implies_wan = '万元' in _safe_str(field_name) or '（万元）' in _safe_str(field_name)
    mult = _detect_amount_multiplier(raw, default_wan=label_implies_wan or default_unit_wan)
    if label_implies_wan and mult == Decimal('0.0001') and not re.search(r'美?元|亿|万|千', raw):
        mult = Decimal('1')

    wan = num * mult
    normalized = _decimal_to_plain_str(wan)
    changed = normalized != raw
    note = ''
    if changed:
        unit_hint = ''
        if mult == Decimal('10000'):
            unit_hint = '由亿元换算'
        elif mult == Decimal('0.0001'):
            unit_hint = '由元换算'
        elif mult == Decimal('0.1'):
            unit_hint = '由千元换算'
        note = f'金额统一为万元数值{("（" + unit_hint + "）") if unit_hint else ""}'
    return normalized, changed, note, display_name


def normalize_field_review_value(
    value: str,
    *,
    value_type: str,
    field_name: str = '',
    field_code: str = '',
) -> Tuple[str, bool, str, str]:
    """按字段类型规范化单个值。返回 (value, changed, note, field_name)。"""
    vtype = _safe_str(value_type).lower()
    if vtype == 'date':
        norm, changed, note = normalize_date_to_iso(value)
        return norm, changed, note, _safe_str(field_name)
    if vtype == 'decimal':
        return normalize_amount_to_wan_yuan(value, field_name=field_name)
    return _safe_str(value), False, '', _safe_str(field_name)


def apply_format_normalization_to_merged(
    merged: Dict[str, Any],
    field_items: list,
) -> Dict[str, Any]:
    """
    对 merge 后的 field_reviews / corrected_fields 应用日期与金额格式纠正。
    """
    if not isinstance(merged, dict):
        return merged

    item_map = {}
    type_map = {}
    name_map = {}
    value_map = {}
    for item in field_items or []:
        if not isinstance(item, dict) or not item.get('code'):
            continue
        code = item['code']
        item_map[code] = item
        name_map[code] = item.get('name') or code
        type_map[code] = field_value_type(
            {'type': item.get('type')},
            code=code,
            name=name_map[code],
        )
        value_map[code] = item.get('value')

    reviews = merged.get('field_reviews') or []
    corrected_fields = dict(merged.get('corrected_fields') or {})

    for fr in reviews:
        if not isinstance(fr, dict):
            continue
        code = fr.get('code')
        if not code or code == '_template_match':
            continue
        vtype = type_map.get(code) or field_value_type(
            {}, code=code, name=fr.get('name') or name_map.get(code, '')
        )
        if vtype not in ('date', 'decimal'):
            continue

        current = _safe_str(fr.get('corrected_value'))
        if not current:
            current = _safe_str(value_map.get(code))
        if _is_empty(current):
            continue

        norm, changed, note, display_name = normalize_field_review_value(
            current,
            value_type=vtype,
            field_name=fr.get('name') or name_map.get(code, ''),
            field_code=code,
        )
        if not changed and vtype == 'decimal':
            display_name = ensure_wan_yuan_field_name(fr.get('name') or name_map.get(code, ''))
            if display_name != (fr.get('name') or ''):
                fr['name'] = display_name
            continue

        if not changed:
            continue

        fr['corrected_value'] = norm
        fr['is_corrected'] = True
        fr['format_normalized'] = True
        if vtype == 'decimal' and display_name:
            fr['name'] = display_name
        prev_reason = _safe_str(fr.get('reason'))
        fr['reason'] = f'{prev_reason}；{note}'.strip('；') if prev_reason else note
        if fr.get('issue_type') == 'ok':
            fr['issue_type'] = 'format_normalized'
        if fr.get('field_status') == 'PASS':
            fr['field_status'] = 'WARN'
        corrected_fields[code] = norm

    merged['field_reviews'] = reviews
    merged['corrected_fields'] = corrected_fields
    return merged
