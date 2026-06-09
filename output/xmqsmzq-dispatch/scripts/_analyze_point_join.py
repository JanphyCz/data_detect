# -*- coding: utf-8 -*-
"""Analyze POINT dispatch join keys from data_detect probe DB."""
import json
from pathlib import Path

import psycopg2
import psycopg2.extras

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parents[1]
SID = "DS-20260403-B4160994"
TABLES = [
    ("COM_POINT_PLAN_TASK_PROJECT", "cpp"),
    ("COM_PROJECT_DISPATCH_IMPL_POINT", "ip"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "hpt"),
    ("COM_DISPATCH_TASK_ISSUED_PROJECT", "ipp"),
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


def field_stats(cur, table, field):
    cur.execute(
        """
        SELECT dq.total_count, dq.unique_count, dq.completeness_rate,
               dq.sample_data, f.field_name_cn
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        JOIN LATERAL (
          SELECT total_count, unique_count, completeness_rate, sample_data
          FROM data_quality_results dq
          WHERE dq.field_id = f.field_id
          ORDER BY check_time DESC NULLS LAST LIMIT 1
        ) dq ON true
        WHERE t.source_id=%s AND upper(t.table_name)=upper(%s)
          AND upper(f.field_name)=upper(%s)
        """,
        (SID, table, field),
    )
    return cur.fetchone()


def enum_top(cur, table, field, n=15):
    cur.execute(
        """
        SELECT ev.enum_value, ev.value_count
        FROM code_field_enum_values ev
        JOIN code_field_probe_results cr ON cr.id = ev.result_id
        WHERE upper(cr.table_name)=upper(%s) AND upper(cr.field_name)=upper(%s)
        ORDER BY ev.value_count DESC NULLS LAST
        LIMIT %s
        """,
        (table, field, n),
    )
    return cur.fetchall()


def main():
    conn = psycopg2.connect(**load_db())
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    out = {"fields": {}, "enums": {}, "notes": []}

    key_fields = [
        ("COM_POINT_PLAN_TASK_PROJECT", "ID"),
        ("COM_POINT_PLAN_TASK_PROJECT", "SOURCE_PROJECT_ID"),
        ("COM_PROJECT_DISPATCH_IMPL_POINT", "PROJECT_ID"),
        ("COM_PROJECT_DISPATCH_IMPL_POINT", "SOURCE_ID"),
        ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "PROJECT_ID"),
        ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "SOURCE_ID"),
        ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "TASK_NUMBER"),
        ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "TASK_ISSUED_ID"),
        ("COM_DISPATCH_TASK_ISSUED_PROJECT", "SOURCE_ID"),
        ("COM_DISPATCH_TASK_ISSUED_PROJECT", "DISPATCH_TASK_ISSUED_ID"),
    ]
    for tn, fn in key_fields:
        r = field_stats(cur, tn, fn)
        if r:
            key = f"{tn}.{fn}"
            samp = r.get("sample_data")
            if isinstance(samp, str):
                try:
                    samp = json.loads(samp)
                except Exception:
                    pass
            out["fields"][key] = {
                "cn": r.get("field_name_cn"),
                "total": r.get("total_count"),
                "unique": r.get("unique_count"),
                "completeness": float(r.get("completeness_rate") or 0),
                "sample": samp[:8] if isinstance(samp, list) else samp,
            }
        if fn in ("TASK_NUMBER", "SOURCE_PROJECT_ID", "PROJECT_ID", "SOURCE_ID"):
            out["enums"][f"{tn}.{fn}"] = [
                {"v": r["enum_value"], "c": r["value_count"]} for r in enum_top(cur, tn, fn)
            ]

    # table row counts
    for tn, _ in TABLES:
        cur.execute(
            "SELECT row_count, table_name_cn FROM datasource_tables WHERE source_id=%s AND upper(table_name)=upper(%s)",
            (SID, tn),
        )
        r = cur.fetchone()
        if r:
            out.setdefault("row_counts", {})[tn] = dict(r)

    # Check HISTORY_POINT for TASK_NUMBER in field list
    cur.execute(
        """
        SELECT f.field_name, f.field_name_cn
        FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        WHERE t.source_id=%s AND upper(t.table_name)='COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT'
          AND upper(f.field_name) LIKE '%%TASK%%'
        """,
        (SID,),
    )
    out["history_point_task_fields"] = [dict(r) for r in cur.fetchall()]

    # IMPL_POINT has TASK_NUMBER?
    cur.execute(
        """
        SELECT f.field_name FROM datasource_tables t
        JOIN datasource_fields f ON f.table_id = t.table_id
        WHERE t.source_id=%s AND upper(t.table_name)='COM_PROJECT_DISPATCH_IMPL_POINT'
          AND upper(f.field_name)='TASK_NUMBER'
        """,
        (SID,),
    )
    out["impl_point_has_task_number"] = cur.fetchone() is not None

    conn.close()
    path = OUT_DIR / "config" / "point_join_analysis.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(path)
    for k, v in out["fields"].items():
        print(k, "total=", v["total"], "uniq=", v["unique"], "compl=", v["completeness"])


if __name__ == "__main__":
    main()
