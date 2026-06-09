#!/usr/bin/env python3
"""
合并 standard_code_items（优先）+ four_fields_value_dict.yaml →
  four_fields_value_dict.yaml（values）
  four_fields_merged_mappings.json

DWD 不再生成 VALUES CTE；加工 SQL 从 standard_code_* 刷新 ods_xmqsmzq_code_field_mapping。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor
import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "output" / "AI_ASK" / "config"
YAML_PATH = OUT_DIR / "four_fields_value_dict.yaml"
SQL_SNIPPET = OUT_DIR / "_four_fields_enum_sql_snippet.sql"
MERGED_JSON = OUT_DIR / "four_fields_merged_mappings.json"

FIELD_ENGLISH = [
    "zhaobiaofangshi",
    "zhaobiaotype",
    "projectjiaoyitype",
    "fabaotype",
    "leibietype",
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


def load_standard_codes(cur, english_name: str) -> list[dict]:
    cur.execute(
        """
        SELECT i.code_table_id, i.code_name AS table_name, i.english_name,
               it.code_value, it.code_name AS item_label, it.code_description,
               it.parent_code
        FROM standard_code_info i
        JOIN standard_code_items it ON it.code_table_id = i.code_table_id
        WHERE i.is_enabled AND it.is_enabled
          AND i.english_name = %s
        ORDER BY it.sort_order NULLS LAST, it.code_value
        """,
        (english_name,),
    )
    return [dict(r) for r in cur.fetchall()]


def flatten_yaml_field(doc: dict, key: str) -> list[tuple[str, str]]:
    block = doc.get(key) or {}
    pairs = []
    for group_key in ("groups", "db_flag", "excel_sheet_method_codes", "values", "probe_supplement"):
        chunk = block.get(group_key)
        if group_key == "groups" and isinstance(chunk, list):
            for g in chunk:
                for v in g.get("values") or []:
                    pairs.append((str(v.get("code", "")).strip(), str(v.get("label", "")).strip()))
        elif group_key == "values" and isinstance(chunk, list):
            for v in chunk:
                pairs.append((str(v.get("code", "")).strip(), str(v.get("label", "")).strip()))
        elif isinstance(chunk, dict) and "values" in chunk:
            for v in chunk["values"]:
                pairs.append((str(v.get("code", "")).strip(), str(v.get("label", "")).strip()))
    return pairs


def dedupe_pairs(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    merged = {}
    for code, label in pairs:
        if not code:
            continue
        if code not in merged or (label and not merged[code]):
            merged[code] = label
    return sorted(merged.items(), key=lambda x: x[0])


def sql_values(pairs: list[tuple[str, str]]) -> str:
    lines = []
    for code, label in pairs:
        esc_code = code.replace("'", "''")
        esc_label = (label or code).replace("'", "''")
        lines.append(f"        ('{esc_code}', '{esc_label}')")
    return ",\n".join(lines)


def main() -> None:
    cfg = load_env()
    conn = psycopg2.connect(**cfg)
    cur = conn.cursor(cursor_factory=RealDictCursor)

    yaml_doc = yaml.safe_load(YAML_PATH.read_text(encoding="utf-8")) if YAML_PATH.exists() else {}

    merged_all = {}
    sql_parts = [
        "-- 自动生成：scripts/_merge_four_fields_from_standard_code.py",
        "-- 优先 standard_code_items，回退 four_fields_value_dict.yaml",
        "",
    ]

    for field in FIELD_ENGLISH:
        std_rows = load_standard_codes(cur, field)
        if field == "fabaotype":
            values = [
                {
                    "code": str(r["code_value"]).strip(),
                    "label": str(r["item_label"] or "").strip(),
                    "projectjiaoyitype": str(r.get("parent_code") or "").strip(),
                }
                for r in std_rows
            ]
            merged_all[field] = {
                "source": "standard_code_items" if std_rows else "yaml_only",
                "standard_code_count": len(std_rows),
                "merged_count": len(values),
                "context_field": "projectjiaoyitype",
                "values": values,
            }
            continue
        std_pairs = [
            (str(r["code_value"]).strip(), str(r["item_label"] or "").strip())
            for r in std_rows
        ]
        yaml_pairs = flatten_yaml_field(yaml_doc, field)
        combined = dedupe_pairs(std_pairs + yaml_pairs)
        merged_all[field] = {
            "source": "standard_code_items" if std_rows else "yaml_only",
            "standard_code_count": len(std_rows),
            "merged_count": len(combined),
            "values": [{"code": c, "label": l} for c, l in combined],
        }
        cte = f"enum_{field}" if field != "projectjiaoyitype" else "enum_projectjiaoyitype"
        if field == "leibietype":
            continue
        pairs_with_label = [(c, l) for c, l in combined if l]
        if not pairs_with_label and field == "projectjiaoyitype":
            pairs_with_label = combined
        sql_parts.append(f"-- {cte}")
        sql_parts.append(f"{cte} AS (")
        sql_parts.append("    SELECT * FROM (VALUES")
        sql_parts.append(sql_values(pairs_with_label) if pairs_with_label else "        ('__NONE__', '__NONE__')")
        sql_parts.append("    ) AS t(code, item_desc)")
        sql_parts.append("),")
        sql_parts.append("")

    cur.close()
    conn.close()

    MERGED_JSON.write_text(json.dumps(merged_all, ensure_ascii=False, indent=2), encoding="utf-8")
    SQL_SNIPPET.write_text("\n".join(sql_parts).rstrip() + "\n", encoding="utf-8")

    if yaml_doc:
        yaml_doc.setdefault("meta", {})["merged_from_standard_code_at"] = datetime.now(timezone.utc).isoformat()
        for field, data in merged_all.items():
            if field not in yaml_doc or not isinstance(yaml_doc[field], dict):
                continue
            yaml_doc[field]["merged_values"] = data["values"]
            yaml_doc[field]["merge_source"] = data["source"]
        YAML_PATH.write_text(yaml.dump(yaml_doc, allow_unicode=True, sort_keys=False), encoding="utf-8")

    for field, data in merged_all.items():
        print(f"{field}: {data['merged_count']} ({data['source']})")
    print("Wrote", MERGED_JSON, SQL_SNIPPET)


if __name__ == "__main__":
    main()
