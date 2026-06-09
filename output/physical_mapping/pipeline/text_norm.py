import re
from difflib import SequenceMatcher


def clean(value):
    if value is None:
        return ""
    return str(value).strip()


def norm_text(value):
    text = clean(value).lower()
    text = text.replace("（", "(").replace("）", ")")
    return re.sub(r"\s+", " ", text)


def compact_text(value):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", norm_text(value))


def split_en_tokens(value):
    text = norm_text(value)
    text = re.sub(r"([a-z])([A-Z])", r"\1_\2", text)
    return {p for p in re.split(r"[^a-z0-9]+", text) if p}


def tokenize_cn_en(value):
    text = norm_text(value)
    tokens = set(split_en_tokens(text))
    for part in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        tokens.add(part)
        if len(part) >= 4:
            for i in range(len(part) - 1):
                tokens.add(part[i : i + 2])
    return tokens


def ratio(a, b):
    a, b = norm_text(a), norm_text(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def to_snake_from_cn(cn_name, fallback="entity"):
    try:
        from pypinyin import lazy_pinyin, Style

        parts = lazy_pinyin(clean(cn_name), style=Style.NORMAL)
        code = "_".join(p for p in parts if p)
        code = re.sub(r"[^a-z0-9_]+", "_", norm_text(code))
        return code.strip("_") or fallback
    except Exception:
        return fallback


def type_family(pg_or_db_type):
    t = norm_text(pg_or_db_type)
    if not t:
        return "unknown"
    if any(x in t for x in ["bool"]):
        return "bool"
    if any(x in t for x in ["int", "serial", "bigint", "smallint"]):
        return "int"
    if any(x in t for x in ["numeric", "decimal", "number", "float", "double", "real"]):
        return "num"
    if "timestamp" in t or ("time" in t and "varchar" not in t):
        return "time"
    if "date" in t:
        return "date"
    if any(x in t for x in ["char", "text", "string", "clob", "varchar"]):
        return "text"
    return "unknown"


def type_compat(logical_type, physical_type):
    lt, pt = type_family(logical_type), type_family(physical_type)
    if lt == "unknown" or pt == "unknown":
        return 0.5
    if lt == pt:
        return 1.0
    if lt in {"date", "time"} and pt in {"date", "time", "text"}:
        return 0.85
    if lt == "num" and pt == "text":
        return 0.55
    if lt == "text" and pt == "num":
        return 0.45
    if lt == "bool" and pt != "bool":
        return 0.3
    return 0.35
