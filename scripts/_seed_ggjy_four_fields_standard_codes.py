#!/usr/bin/env python3
"""
将「四个字段取值字典」写入 data_detect.standard_code_info / standard_code_items，
供代码探查与 DWD 翻译统一引用。
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import yaml

ROOT = Path(__file__).resolve().parents[1]
RAW_JSON = ROOT / "output" / "AI_ASK" / "config" / "_four_fields_dict_raw.json"
XLSX_PATH = ROOT / "output" / "AI_ASK" / "四个字段取值字典.xlsx"
YAML_PATH = ROOT / "output" / "AI_ASK" / "config" / "four_fields_value_dict.yaml"

PJT_CODE_RE = re.compile(r"（([A-Z]+)）\s*$")

# projectjiaoyitype：xlsx 无中文，按公共资源平台通用释义登记（可后续在后台修正）
PROJECT_JIAOYI_LABELS = {
    "A": "工程建设项目招标投标",
    "M": "政府采购",
    "E": "产权交易",
    "F": "土地使用权出让",
    "K": "矿业权出让",
    "XE": "限额以下工程/小额项目",
    "W": "其他交易",
    "ZY": "资源类交易",
    "LY": "林业交易",
    "NY": "农村产权",
    "I": "机电产品国际招标",
    "YG": "医药采购",
    "LQ": "林权交易",
    "R": "其他",
}

TABLE_DEFS = {
    "zhaobiaofangshi": {
        "code_name": "招标方式",
        "english_name": "zhaobiaofangshi",
        "category": "公共资源交易中心-招投中标",
        "description": "来源：四个字段取值字典.xlsx + 探查补充码",
    },
    "zhaobiaotype": {
        "code_name": "招标类型",
        "english_name": "zhaobiaotype",
        "category": "公共资源交易中心-招投中标",
        "description": "INTEGER 1/2 标志 + Excel 字样码；来源：四个字段取值字典.xlsx",
    },
    "projectjiaoyitype": {
        "code_name": "项目交易类型",
        "english_name": "projectjiaoyitype",
        "category": "公共资源交易中心-招投中标",
        "description": "来源：四个字段取值字典.xlsx；A/M/E/LQ 投资估算单位为元",
    },
    "leibietype": {
        "code_name": "类别类型",
        "english_name": "leibietype",
        "category": "公共资源交易中心-招投中标",
        "description": "非固定枚举，仅登记说明项",
    },
    "fabaotype": {
        "code_name": "发包类型",
        "english_name": "fabaotype",
        "category": "公共资源交易中心-招投中标",
        "description": "来源：四个字段取值字典.xlsx sheet fabaotype；parent_code=projectjiaoyitype",
    },
    "bdfirsttype": {
        "code_name": "标段一级类型",
        "english_name": "bdfirsttype",
        "category": "公共资源交易中心-招投中标",
        "description": "来源：GGJY 库内探查枚举（cg_ggjy_enum_map）",
    },
    "bdsecondtype": {
        "code_name": "标段二级类型",
        "english_name": "bdsecondtype",
        "category": "公共资源交易中心-招投中标",
        "description": "来源：GGJY 库内探查高频枚举",
    },
}

# 探查高频码（无业务中文标签时保留占位说明）
BD_FIRST_TYPE_ITEMS = [
    ("01", "标段一级-01"),
    ("02", "标段一级-02"),
    ("03", "标段一级-03"),
    ("0210", "标段一级-0210"),
]
BD_SECOND_TYPE_ITEMS = [
    ("01", "二级-01"),
    ("A", "二级-A"),
    ("B", "二级-B"),
    ("C", "二级-C"),
    ("0203", "二级-0203"),
    ("0205", "二级-0205"),
    ("03", "二级-03"),
]


def load_env() -> dict:
    cfg = dict(host="127.0.0.1", port=5432, user="postgres", password="postgres", dbname="data_detect")
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k == "DB_URL":
                cfg["host"] = v
            elif k == "DB_PORT":
                cfg["port"] = int(v)
            elif k == "DB_ACCOUNT":
                cfg["user"] = v
            elif k == "DB_PASSWORD":
                cfg["password"] = v
            elif k == "DB_NAME":
                cfg["dbname"] = v
    return cfg


def new_table_id() -> str:
    return f"SCT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"


def parse_zhaobiaofangshi(rows: list) -> list[tuple[str, str]]:
    out = []
    for row in rows or []:
        if not row:
            continue
        code = row[3] if len(row) > 3 and row[3] is not None else None
        label = row[4] if len(row) > 4 and row[4] is not None else None
        if code is None or label is None:
            continue
        code, label = str(code).strip(), str(label).strip()
        if not code or not label or code in ("值", "序号"):
            continue
        out.append((code, label))
    out.extend([("C", "竞争性磋商"), ("E", "其他方式")])
    return dedupe(out)


def parse_zhaobiaotype(rows: list) -> list[tuple[str, str]]:
    out = [("1", "公开招标"), ("2", "邀请招标")]
    for row in rows or []:
        if not row or len(row) < 4:
            continue
        code = str(row[2]).strip() if row[2] is not None else ""
        label = str(row[3]).strip() if row[3] is not None else ""
        if not code or code in ("序号", "值"):
            continue
        if label:
            out.append((code, label))
    return dedupe(out)


def parse_projectjiaoyitype(rows: list) -> list[tuple[str, str]]:
    out = []
    for row in rows or []:
        if not row or len(row) < 3:
            continue
        code = row[2]
        if code is None:
            continue
        code = str(code).strip()
        if not code or code in ("序号", "值") or "投资估算" in code:
            continue
        label = PROJECT_JIAOYI_LABELS.get(code, "")
        out.append((code, label))
    out.append(("R", PROJECT_JIAOYI_LABELS["R"]))
    return dedupe(out)


def parse_leibietype(rows: list) -> list[tuple[str, str]]:
    return [("标段名称", "标段名称（透传，非标准码）")]


def parse_fabaotype(rows: list) -> list[tuple[str, str, str]]:
    """返回 (code_value, code_name, parent_code=projectjiaoyitype)。"""
    out: list[tuple[str, str, str]] = []
    current_pjt: str | None = None
    for row in rows or []:
        if not row:
            continue
        if row[0]:
            m = PJT_CODE_RE.search(str(row[0]).strip())
            if m:
                current_pjt = m.group(1)
        if not current_pjt:
            continue
        label = row[2] if len(row) > 2 and row[2] is not None else ""
        code = row[3] if len(row) > 3 and row[3] is not None else None
        if code is None:
            continue
        label = str(label).strip()
        if isinstance(code, (int, float)):
            code = str(int(code))
        else:
            code = str(code).strip()
        if not code or not label:
            continue
        out.append((code, label, current_pjt))
    return dedupe_triple(out)


def dedupe_triple(triples: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    seen: set[tuple[str, str, str]] = set()
    out: list[tuple[str, str, str]] = []
    for item in triples:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def load_raw_dict() -> dict:
    raw = json.loads(RAW_JSON.read_text(encoding="utf-8")) if RAW_JSON.exists() else {}
    if XLSX_PATH.exists():
        try:
            import openpyxl

            wb = openpyxl.load_workbook(XLSX_PATH, read_only=True, data_only=True)
            if "fabaotype" in wb.sheetnames:
                ws = wb["fabaotype"]
                raw["fabaotype"] = [list(row) for row in ws.iter_rows(values_only=True)]
            wb.close()
        except ImportError:
            pass
    return raw


def dedupe(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    seen = set()
    out = []
    for code, label in pairs:
        if code in seen:
            continue
        seen.add(code)
        out.append((code, label))
    return out


def build_items_from_raw(raw: dict) -> dict[str, list]:
    return {
        "zhaobiaofangshi": parse_zhaobiaofangshi(raw.get("zhaobiaofangshi")),
        "zhaobiaotype": parse_zhaobiaotype(raw.get("zhaobiaotype")),
        "projectjiaoyitype": parse_projectjiaoyitype(raw.get("projectjiaoyitype")),
        "leibietype": parse_leibietype(raw.get("leibietype")),
        "fabaotype": parse_fabaotype(raw.get("fabaotype")),
        "bdfirsttype": BD_FIRST_TYPE_ITEMS,
        "bdsecondtype": BD_SECOND_TYPE_ITEMS,
    }


def upsert_code_table(cur, field_key: str, items: list) -> str:
    meta = TABLE_DEFS[field_key]
    cur.execute(
        """
        SELECT code_table_id FROM standard_code_info
        WHERE is_enabled = TRUE
          AND (english_name = %s OR code_name = %s)
        ORDER BY updated_at DESC NULLS LAST
        LIMIT 1
        """,
        (meta["english_name"], meta["code_name"]),
    )
    row = cur.fetchone()
    if row:
        code_table_id = row[0]
        cur.execute(
            """
            UPDATE standard_code_info
            SET category = %s, description = %s, standard_status = %s, updated_at = CURRENT_TIMESTAMP
            WHERE code_table_id = %s
            """,
            (meta["category"], meta["description"], "企标", code_table_id),
        )
    else:
        code_table_id = new_table_id()
        cur.execute(
            """
            INSERT INTO standard_code_info (
                code_table_id, category, code_name, english_name, description,
                standard_status, item_count, creator, is_enabled
            ) VALUES (%s, %s, %s, %s, %s, %s, 0, %s, TRUE)
            """,
            (
                code_table_id,
                meta["category"],
                meta["code_name"],
                meta["english_name"],
                meta["description"],
                "企标",
                "seed_ggjy_four_fields",
            ),
        )

    cur.execute(
        "DELETE FROM standard_code_items WHERE code_table_id = %s",
        (code_table_id,),
    )
    for idx, item in enumerate(items):
        if len(item) >= 3:
            code, label, parent_code = item[0], item[1], item[2]
        else:
            code, label, parent_code = item[0], item[1], None
        cur.execute(
            """
            INSERT INTO standard_code_items (
                code_table_id, code_type, code_value, code_name,
                parent_code, code_description, sort_order, is_enabled
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
            """,
            (
                code_table_id,
                meta["code_name"],
                code,
                label or None,
                parent_code,
                None if label else "待补充中文名称",
                idx + 1,
            ),
        )
    cur.execute(
        "UPDATE standard_code_info SET item_count = %s, updated_at = CURRENT_TIMESTAMP WHERE code_table_id = %s",
        (len(items), code_table_id),
    )
    return code_table_id


def main() -> None:
    if not RAW_JSON.exists() and not XLSX_PATH.exists():
        raise SystemExit(f"Missing {RAW_JSON} or {XLSX_PATH}")

    raw = load_raw_dict()
    items_by_field = build_items_from_raw(raw)

    cfg = load_env()
    conn = psycopg2.connect(**cfg)
    conn.autocommit = False
    cur = conn.cursor()

    table_ids = {}
    try:
        for field_key, items in items_by_field.items():
            tid = upsert_code_table(cur, field_key, items)
            table_ids[field_key] = tid
            print(f"{field_key}: {len(items)} items -> {tid}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()

    # 回写 YAML 中的 standard_code 引用
    if YAML_PATH.exists():
        doc = yaml.safe_load(YAML_PATH.read_text(encoding="utf-8")) or {}
    else:
        doc = {"meta": {}}
    doc.setdefault("meta", {})["standard_code_seeded_at"] = datetime.now(timezone.utc).isoformat()
    doc["standard_code_table_ids"] = table_ids
    for field_key, tid in table_ids.items():
        if field_key in doc and isinstance(doc[field_key], dict):
            doc[field_key]["standard_code_table_id"] = tid
    YAML_PATH.write_text(yaml.dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print("Updated", YAML_PATH)


if __name__ == "__main__":
    main()
