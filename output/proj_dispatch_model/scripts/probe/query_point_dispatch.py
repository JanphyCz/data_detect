# -*- coding: utf-8 -*-
"""Export point/large dispatch table metadata to JSON."""
import json
import sys
from pathlib import Path

import psycopg2
import psycopg2.extras

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _paths import POINT_DISPATCH_PROBE_JSON, PROJECT_ROOT  # noqa: E402

SID = "DS-20260403-B4160994"
TABLES = [
    "COM_POINT_PLAN_TASK_PROJECT",
    "COM_PROJECT_DISPATCH_IMPL_POINT",
    "COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT",
    "COM_PROJECT_DISPATCH_IMPL_LARGE",
    "COM_PROJECT_DISPATCH_IMPL_HISTORY",
]


def load_db():
    cfg = dict(host="127.0.0.1", port=5432, dbname="data_detect", user="postgres", password="postgres")
    env = PROJECT_ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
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


def main():
    conn = psycopg2.connect(**load_db())
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    out = {"tables": []}
    for tn in TABLES:
        cur.execute(
            """
            SELECT t.table_name, t.table_name_cn, t.row_count, t.description
            FROM datasource_tables t
            WHERE t.source_id=%s AND upper(t.table_name)=upper(%s)
            """,
            (SID, tn),
        )
        trow = cur.fetchone()
        if not trow:
            out["tables"].append({"table_name": tn, "missing": True})
            continue
        cur.execute(
            """
            SELECT f.field_name, f.field_name_cn, f.description,
                   q.uniqueness_rate, q.unique_count, q.duplicate_count, q.total_count,
                   c.result_sub_type, c.probe_result
            FROM datasource_fields f
            JOIN datasource_tables t ON t.table_id = f.table_id
            LEFT JOIN LATERAL (
              SELECT uniqueness_rate, unique_count, duplicate_count, total_count
              FROM data_quality_results dq WHERE dq.field_id = f.field_id
              ORDER BY check_time DESC NULLS LAST LIMIT 1
            ) q ON true
            LEFT JOIN LATERAL (
              SELECT result_sub_type, probe_result
              FROM code_field_probe_results cr
              WHERE upper(cr.table_name)=upper(t.table_name)
                AND upper(cr.field_name)=upper(f.field_name)
              ORDER BY probed_at DESC NULLS LAST LIMIT 1
            ) c ON true
            WHERE t.source_id=%s AND upper(t.table_name)=upper(%s)
            ORDER BY f.position NULLS LAST, f.field_name
            """,
            (SID, tn),
        )
        fields = [dict(r) for r in cur.fetchall()]
        out["tables"].append({**dict(trow), "fields": fields})
    conn.close()
    POINT_DISPATCH_PROBE_JSON.parent.mkdir(parents=True, exist_ok=True)
    POINT_DISPATCH_PROBE_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(POINT_DISPATCH_PROBE_JSON)


if __name__ == "__main__":
    main()
