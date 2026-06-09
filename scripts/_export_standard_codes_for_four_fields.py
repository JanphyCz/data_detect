#!/usr/bin/env python3
"""Export standard_code_info/items for four CG fields."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "output" / "AI_ASK" / "config"

FIELD_PATTERNS = {
    "zhaobiaofangshi": ["%招标方式%", "%zhaobiaofangshi%", "%ZhaoBiaoFangShi%"],
    "zhaobiaotype": ["%招标类型%", "%zhaobiaotype%", "%ZhaoBiaoType%"],
    "projectjiaoyitype": [
        "%项目交易%",
        "%projectjiaoyitype%",
        "%交易类型%",
        "%交易分类%",
        "%工程交易%",
    ],
    "leibietype": ["%类别类型%", "%leibietype%", "%leibie%"],
}


def load_env() -> dict:
    cfg = {
        "host": "127.0.0.1",
        "port": 5432,
        "user": "postgres",
        "password": "postgres",
        "dbname": "data_detect",
    }
    env_path = ROOT / ".env"
    if not env_path.exists():
        return cfg
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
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


def match_tables(cur, patterns: list[str]) -> list[dict]:
    conds = []
    params = []
    for p in patterns:
        conds.append(
            "(code_name ILIKE %s OR english_name ILIKE %s OR COALESCE(description,'') ILIKE %s)"
        )
        params.extend([p, p, p])
    sql = f"""
        SELECT code_table_id, category, code_name, english_name, description, item_count
        FROM standard_code_info
        WHERE is_enabled = TRUE AND ({' OR '.join(conds)})
        ORDER BY item_count DESC NULLS LAST
    """
    cur.execute(sql, params)
    return list(cur.fetchall())


def main() -> None:
    cfg = load_env()
    conn = psycopg2.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        dbname=cfg["dbname"],
    )
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT code_table_id, category, code_name, english_name, item_count
        FROM standard_code_info WHERE is_enabled = TRUE ORDER BY code_name
        """
    )
    all_tables = list(cur.fetchall())

    matched: dict[str, list] = {}
    for key, patterns in FIELD_PATTERNS.items():
        matched[key] = match_tables(cur, patterns)

    table_ids = list(
        {r["code_table_id"] for rows in matched.values() for r in rows}
    )
    items_by_table: dict[str, list] = {}
    if table_ids:
        cur.execute(
            """
            SELECT code_table_id, code_type, code_value, code_name,
                   parent_code, code_description, sort_order
            FROM standard_code_items
            WHERE is_enabled = TRUE AND code_table_id = ANY(%s)
            ORDER BY code_table_id, sort_order NULLS LAST, code_value
            """,
            (table_ids,),
        )
        for row in cur.fetchall():
            items_by_table.setdefault(row["code_table_id"], []).append(dict(row))

    export_data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "total_code_tables": len(all_tables),
        "matched_by_field": {},
        "tables": [],
    }
    for field_key, tables in matched.items():
        export_data["matched_by_field"][field_key] = [
            {
                "code_table_id": t["code_table_id"],
                "code_name": t["code_name"],
                "english_name": t["english_name"],
                "item_count": t["item_count"],
                "items_loaded": len(items_by_table.get(t["code_table_id"], [])),
            }
            for t in tables
        ]

    info_by_id = {t["code_table_id"]: t for t in all_tables}
    for tid in table_ids:
        info = info_by_id.get(tid) or next(
            (t for rows in matched.values() for t in rows if t["code_table_id"] == tid),
            None,
        )
        export_data["tables"].append(
            {**(dict(info) if info else {"code_table_id": tid}), "items": items_by_table.get(tid, [])}
        )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_json = OUT_DIR / "standard_code_four_fields_export.json"
    out_json.write_text(json.dumps(export_data, ensure_ascii=False, indent=2), encoding="utf-8")

    merged = {}
    for field_key, tables in matched.items():
        if not tables:
            continue
        primary = tables[0]
        tid = primary["code_table_id"]
        items = items_by_table.get(tid, [])
        merged[field_key] = {
            "source": {
                "code_table_id": tid,
                "code_name": primary["code_name"],
                "english_name": primary.get("english_name"),
            },
            "alternate_tables": [
                {"code_table_id": t["code_table_id"], "code_name": t["code_name"]}
                for t in tables[1:]
            ],
            "values": [
                {
                    "code": str(it["code_value"] or "").strip(),
                    "label": str(it["code_name"] or "").strip(),
                    "parent_code": it.get("parent_code"),
                    "code_type": it.get("code_type"),
                }
                for it in items
                if str(it.get("code_value") or "").strip()
            ],
        }

    merged_path = OUT_DIR / "standard_code_four_fields_merged.json"
    merged_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Wrote {out_json}")
    print(f"Wrote {merged_path}")
    for k, v in merged.items():
        print(f"  {k}: {len(v['values'])} items <- {v['source']['code_name']}")
    print(f"All code tables: {len(all_tables)}")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
