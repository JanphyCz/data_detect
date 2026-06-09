"""模板驱动字段抽取与模板自动匹配（抽取 v2、匹配见 doc_template_matcher）。"""

import json
import re

from app.doc_field_extract import extract_fields
from app.doc_template_matcher import match_template, resolve_template


def _safe_str(value):
    if value is None:
        return ''
    return str(value).strip()


def _extract_by_regex(ocr_text, pattern):
    if not pattern:
        return ''
    try:
        match = re.search(pattern, ocr_text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        if not match:
            return ''
        if match.lastindex:
            return _safe_str(match.group(1))
        return _safe_str(match.group(0))
    except Exception:
        return ''


def _extract_by_anchor(ocr_text, anchor_before, anchor_after=None, max_len=500):
    if not anchor_before:
        return ''
    idx = ocr_text.find(anchor_before)
    if idx < 0:
        return ''
    start = idx + len(anchor_before)
    if anchor_after:
        end = ocr_text.find(anchor_after, start)
        if end < 0:
            end = min(len(ocr_text), start + max_len)
        return _safe_str(ocr_text[start:end])
    return _safe_str(ocr_text[start:start + max_len])


# extract_fields 已由 extract_fields_v2 别名提供（见模块顶部）
