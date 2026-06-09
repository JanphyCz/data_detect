# -*- coding: utf-8 -*-
"""Enum intersection via datasource_fields_distinct_values (full PK/FK distinct sets)."""
import json
from pathlib import Path

import psycopg2

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1] / "config" / "point_join_overlap_dfdv.json"
SOURCE_ID = "DS-20260403-B4160994"

PAIRS = [
    ("COM_POINT_PLAN_TASK_PROJECT", "ID"),
    ("COM_POINT_PLAN_TASK_PROJECT", "SOURCE_PROJECT_ID"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "PROJECT_ID"),
    ("COM_PROJECT_DISPATCH_IMPL_POINT", "PROJECT_ID"),
    ("COM_PROJECT_DISPATCH_IMPL_POINT", "SOURCE_ID"),
    ("COM_DISPATCH_TASK_ISSUED_PROJECT", "SOURCE_ID"),
]


def load_db():
    cfg = dict(host="127.0.0.1", port=5432, dbname="data_detect", user="postgres", password="postgres")
    for line in (PROJECT_ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if k == "DB_URL":
            cfg["host"] = v
        elif k == "DB_PORT":
            cfg["port"] = int(v)
        elif k == "DB_PASSWORD":
            cfg["password"] = v
        elif k == "DB_ACCOUNT":
            cfg["user"] = v
        elif k == "DB_NAME":
            cfg["dbname"] = v
    return cfg


def fetch_dfdv(cur, source_id, table, field):
    cur.execute(
        """
        SELECT upper(trim(dv.field_value)) AS v
        FROM datasource_fields_distinct_values dv
        JOIN datasource_fields df ON df.field_id = dv.field_id
        JOIN datasource_tables dt ON dt.table_id = df.table_id
        WHERE dt.source_id = %s
          AND upper(dt.table_name) = upper(%s)
          AND upper(df.field_name) = upper(%s)
          AND dv.field_value IS NOT NULL
          AND trim(dv.field_value) <> ''
        """,
        (source_id, table, field),
    )
    return {r[0] for r in cur.fetchall()}


def rate(a, b):
    if not a or not b:
        return {
            "intersection": 0,
            "a": len(a),
            "b": len(b),
            "match_rate_a": 0,
            "match_rate_b": 0,
            "sample_intersection": [],
        }
    inter = a & b
    return {
        "intersection": len(inter),
        "a": len(a),
        "b": len(b),
        "match_rate_a": round(len(inter) / len(a), 6),
        "match_rate_b": round(len(inter) / len(b), 6),
        "sample_intersection": list(inter)[:5],
    }


def main():
    conn = psycopg2.connect(**load_db())
    cur = conn.cursor()
    sets = {}
    for t, f in PAIRS:
        key = f"{t}.{f}"
        sets[key] = fetch_dfdv(cur, SOURCE_ID, t, f)
        print(key, "dfdv_size", len(sets[key]))

    out = {
        "evidence_source": "datasource_fields_distinct_values",
        "source_id": SOURCE_ID,
        "value_sizes": {k: len(v) for k, v in sets.items()},
        "join_hypothesis": {
            "history_sql_current": rate(
                sets["COM_POINT_PLAN_TASK_PROJECT.SOURCE_PROJECT_ID"],
                sets["COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT.PROJECT_ID"],
            ),
            "history_fix_plan_id": rate(
                sets["COM_POINT_PLAN_TASK_PROJECT.ID"],
                sets["COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT.PROJECT_ID"],
            ),
            "current_sql_reserve": rate(
                sets["COM_POINT_PLAN_TASK_PROJECT.SOURCE_PROJECT_ID"],
                sets["COM_PROJECT_DISPATCH_IMPL_POINT.PROJECT_ID"],
            ),
            "current_fix_plan_id": rate(
                sets["COM_POINT_PLAN_TASK_PROJECT.ID"],
                sets["COM_PROJECT_DISPATCH_IMPL_POINT.PROJECT_ID"],
            ),
            "current_impl_source_vs_plan_id": rate(
                sets["COM_POINT_PLAN_TASK_PROJECT.ID"],
                sets["COM_PROJECT_DISPATCH_IMPL_POINT.SOURCE_ID"],
            ),
            "issued_vs_impl_project_id": rate(
                sets["COM_PROJECT_DISPATCH_IMPL_POINT.PROJECT_ID"],
                sets["COM_DISPATCH_TASK_ISSUED_PROJECT.SOURCE_ID"],
            ),
            "issued_vs_impl_source_id": rate(
                sets["COM_PROJECT_DISPATCH_IMPL_POINT.SOURCE_ID"],
                sets["COM_DISPATCH_TASK_ISSUED_PROJECT.SOURCE_ID"],
            ),
            "issued_vs_plan_id": rate(
                sets["COM_POINT_PLAN_TASK_PROJECT.ID"],
                sets["COM_DISPATCH_TASK_ISSUED_PROJECT.SOURCE_ID"],
            ),
        },
    }
    conn.close()
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Wrote", OUT)
    for name, r in out["join_hypothesis"].items():
        print(name, r)


if __name__ == "__main__":
    main()
