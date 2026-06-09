# -*- coding: utf-8 -*-
"""DEPRECATED: uses code_field_enum_values (Top~1000). Use _analyze_point_join_dfdv.py instead."""
import json
from pathlib import Path

import psycopg2

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parents[1] / "config" / "point_join_overlap.json"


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


def fetch_enums(cur, table, field, limit=50000):
    cur.execute(
        """
        SELECT upper(trim(ev.enum_value)) AS v
        FROM code_field_enum_values ev
        JOIN code_field_probe_results cr ON cr.id = ev.result_id
        WHERE upper(cr.table_name) = upper(%s)
          AND upper(cr.field_name) = upper(%s)
          AND ev.enum_value IS NOT NULL
          AND trim(ev.enum_value) <> ''
        LIMIT %s
        """,
        (table, field, limit),
    )
    return {r[0] for r in cur.fetchall()}


def main():
    pairs = [
        ("COM_POINT_PLAN_TASK_PROJECT", "ID"),
        ("COM_POINT_PLAN_TASK_PROJECT", "SOURCE_PROJECT_ID"),
        ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "PROJECT_ID"),
        ("COM_PROJECT_DISPATCH_IMPL_POINT", "PROJECT_ID"),
        ("COM_PROJECT_DISPATCH_IMPL_POINT", "SOURCE_ID"),
        ("COM_DISPATCH_TASK_ISSUED_PROJECT", "SOURCE_ID"),
    ]
    conn = psycopg2.connect(**load_db())
    cur = conn.cursor()
    sets = {}
    for t, f in pairs:
        key = f"{t}.{f}"
        sets[key] = fetch_enums(cur, t, f)
        print(key, "enum_size", len(sets[key]))

    def rate(a, b):
        if not a or not b:
            return {"intersection": 0, "a": len(a), "b": len(b), "match_rate_a": 0, "match_rate_b": 0}
        inter = a & b
        return {
            "intersection": len(inter),
            "a": len(a),
            "b": len(b),
            "match_rate_a": round(len(inter) / len(a), 4),
            "match_rate_b": round(len(inter) / len(b), 4),
            "sample_intersection": list(inter)[:5],
        }

    out = {
        "enum_sizes": {k: len(v) for k, v in sets.items()},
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
            "current_via_plan_id_on_impl": rate(
                sets["COM_POINT_PLAN_TASK_PROJECT.ID"],
                sets["COM_PROJECT_DISPATCH_IMPL_POINT.SOURCE_ID"],
            ),
            "issued_vs_impl_reserve": rate(
                sets["COM_PROJECT_DISPATCH_IMPL_POINT.PROJECT_ID"],
                sets["COM_DISPATCH_TASK_ISSUED_PROJECT.SOURCE_ID"],
            ),
            "issued_vs_impl_source_plan": rate(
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
