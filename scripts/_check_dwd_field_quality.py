#!/usr/bin/env python3
"""Compare completeness_rate for DWD key fields across source tables."""
from __future__ import annotations

import json
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "AI_ASK" / "config" / "dwd_field_quality_compare.json"
SOURCE_ID = "DS-20260413-0C11638D"

# table -> fields to compare for project/bid keys
COMPARE = {
    "cg_kaipingbiaoresult": [
        "projectguid", "projectno", "projectname", "biaoduanguid",
        "auditstatus", "currentstepname", "pingbiaotype",
    ],
    "cg_biaoduaninfo": [
        "projectguid", "projectno", "projectname", "biaoduanguid", "biaoduanno", "biaoduanname",
        "fabaoguid", "kaibiaodate", "pingbiaodate", "statuscode",
    ],
    "cg_zhongbiaojieguo": [
        "projectguid", "projectno", "projectname", "biaoduanguid",
    ],
    "cg_zhaobiaogginfo": ["projectguid", "projectno", "projectname", "gonggaoguid"],
    "cg_toubiaodanwei": ["biaoduanguid", "danweiguid"],
    "cg_zhongbiaodetail": ["biaoduanguid", "danweiguid", "danweiname"],
    "cg_zhongbiaotzs": ["biaoduanguid", "danweiguid", "tongzhishuno"],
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


def main() -> None:
    cfg = load_env()
    conn = psycopg2.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        dbname=cfg["dbname"],
    )
    result: dict = {"by_table": {}, "recommendations": []}

    sql = """
        SELECT
            lower(t.table_name) AS table_name,
            lower(f.field_name) AS field_name,
            dq.completeness_rate,
            dq.total_count,
            dq.unique_count
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        LEFT JOIN LATERAL (
            SELECT completeness_rate, total_count, unique_count
            FROM data_quality_results dq
            WHERE dq.field_id = f.field_id
            ORDER BY dq.check_time DESC NULLS LAST
            LIMIT 1
        ) dq ON true
        WHERE t.source_id = %s
          AND lower(t.table_name) = %s
          AND lower(f.field_name) = ANY(%s)
    """

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        for table, fields in COMPARE.items():
            cur.execute(sql, (SOURCE_ID, table, fields))
            rows = [dict(r) for r in cur.fetchall()]
            result["by_table"][table] = rows

    conn.close()

    # project field pick: kaipingbiao vs biaoduan
    proj_fields = ["projectguid", "projectno", "projectname"]
    for pf in proj_fields:
        k_row = next(
            (r for r in result["by_table"].get("cg_kaipingbiaoresult", []) if r["field_name"] == pf),
            None,
        )
        b_row = next(
            (r for r in result["by_table"].get("cg_biaoduaninfo", []) if r["field_name"] == pf),
            None,
        )
        k_rate = (k_row or {}).get("completeness_rate") or 0
        b_rate = (b_row or {}).get("completeness_rate") or 0
        pick = "cg_biaoduaninfo" if b_rate >= k_rate else "cg_kaipingbiaoresult"
        result["recommendations"].append(
            {
                "field": pf,
                "kpb_rate": k_rate,
                "bd_rate": b_rate,
                "prefer": pick,
            }
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(OUT)
    for rec in result["recommendations"]:
        print(rec)


if __name__ == "__main__":
    main()
