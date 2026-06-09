import json
from decimal import Decimal

import pandas as pd


def safe_text(value):
    if value is None:
        return ''
    return str(value).strip()


def json_safe(value):
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(v) for v in value]
    return value


def json_dumps(value, ensure_ascii=True, separators=None):
    return json.dumps(json_safe(value), ensure_ascii=ensure_ascii, separators=separators)


def normalize_series_value(value):
    if pd.isna(value):
        return None
    return safe_text(value)
