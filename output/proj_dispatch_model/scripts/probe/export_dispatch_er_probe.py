# -*- coding: utf-8 -*-
"""Export logical PK/FK and cross-table relation metrics for sql-3 dispatch tables."""
import json
import os
import sys
from pathlib import Path

import psycopg2
import psycopg2.extras

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _paths import DISPATCH_ER_PROBE_JSON, PROJECT_ROOT  # noqa: E402

SOURCE_ID = "DS-20260403-B4160994"
TABLES = [
    "COM_MAJOR_PLAN_TASK_PROJECT",
    "COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE",
    "COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR",
    "COM_PROJECT_DISPATCH_IMPL_MAJOR",
    "COM_DISPATCH_TASK_ISSUED",
    "COM_DISPATCH_TASK_ISSUED_PROJECT",
]

OUT = DISPATCH_ER_PROBE_JSON

FIELD_SQL = """
WITH target_tables AS (
  SELECT t.table_id, t.table_name, t.table_name_cn, t.row_count
  FROM datasource_tables t
  WHERE t.source_id = %s
    AND upper(t.table_name) = ANY(%s)
)
SELECT
  tt.table_id,
  tt.table_name,
  tt.table_name_cn,
  tt.row_count AS table_row_count,
  f.field_id,
  f.field_name,
  COALESCE(NULLIF(TRIM(f.field_name_cn), ''), NULLIF(TRIM(f.description), '')) AS field_name_cn,
  f.data_type,
  f.is_primary_key AS physical_pk_flag,
  q.total_count,
  q.unique_count,
  q.duplicate_count,
  q.uniqueness_rate,
  q.completeness_rate,
  c.probe_result,
  c.result_sub_type,
  c.distinct_count AS code_distinct_count,
  c.total_count AS code_total_count,
  c.judgment_details
FROM target_tables tt
JOIN datasource_fields f ON f.table_id = tt.table_id
LEFT JOIN LATERAL (
  SELECT dq.total_count, dq.unique_count, dq.duplicate_count,
         dq.uniqueness_rate, dq.completeness_rate
  FROM data_quality_results dq
  WHERE dq.field_id = f.field_id
  ORDER BY dq.check_time DESC NULLS LAST
  LIMIT 1
) q ON true
LEFT JOIN LATERAL (
  SELECT cr.probe_result, cr.result_sub_type, cr.distinct_count, cr.total_count,
         cr.judgment_details
  FROM code_field_probe_results cr
  WHERE upper(cr.table_name) = upper(tt.table_name)
    AND upper(cr.field_name) = upper(f.field_name)
  ORDER BY cr.probed_at DESC NULLS LAST
  LIMIT 1
) c ON true
ORDER BY tt.table_name, f.position NULLS LAST, f.field_name
"""

TABLE_LEVEL_SQL = """
SELECT table_id, table_name, table_name_cn, row_count,
       physical_primary_keys, logical_primary_keys,
       logical_foreign_key_count, analysis_report_json
FROM table_level_probe_results
WHERE source_id = %s
  AND upper(table_name) = ANY(%s)
"""

RELATION_SQL = """
SELECT tr.relation_id, tr.relation_type, tr.confidence,
       st.table_name AS source_table, tr.source_field,
       tt.table_name AS target_table, tr.target_field
FROM table_relations tr
JOIN datasource_tables st ON st.table_id = tr.source_table_id
JOIN datasource_tables tt ON tt.table_id = tr.target_table_id
WHERE tr.source_id = %s
  AND (
    upper(st.table_name) = ANY(%s) OR upper(tt.table_name) = ANY(%s)
  )
ORDER BY tr.confidence DESC NULLS LAST
"""


def load_db_config():
    env_path = PROJECT_ROOT / ".env"
    cfg = {
        "host": os.getenv("DB_URL", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "user": os.getenv("DB_ACCOUNT", "postgres"),
        "password": os.getenv("DB_PASSWORD", "postgres"),
        "dbname": os.getenv("DB_NAME", "data_detect"),
    }
    if env_path.exists():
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
            elif k == "POSTGRES_HOST_PORT" and k not in os.environ:
                pass
    return cfg


def parse_json(val):
    if val is None:
        return None
    if isinstance(val, (dict, list)):
        return val
    s = str(val).strip()
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        return s


def summarize_table(fields):
    logical_pk = []
    logical_fk = []
    physical_pk = []
    for f in fields:
        if f.get("physical_pk_flag"):
            physical_pk.append(f["field_name"])
        st = (f.get("result_sub_type") or "").upper()
        if st == "LOGICAL_PRIMARY_KEY_FIELD":
            logical_pk.append(f["field_name"])
        elif st == "LOGICAL_FOREIGN_KEY_FIELD":
            logical_fk.append(f["field_name"])
    return {
        "physical_pk_fields": physical_pk,
        "logical_pk_fields": logical_pk,
        "logical_fk_fields": logical_fk,
    }


def main():
    cfg = load_db_config()
    upper_tables = [t.upper() for t in TABLES]
    conn = psycopg2.connect(**cfg)
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(FIELD_SQL, (SOURCE_ID, upper_tables))
            field_rows = [dict(r) for r in cur.fetchall()]
            for r in field_rows:
                r["judgment_details"] = parse_json(r.get("judgment_details"))

            cur.execute(TABLE_LEVEL_SQL, (SOURCE_ID, upper_tables))
            table_rows = [dict(r) for r in cur.fetchall()]
            for r in table_rows:
                r["physical_primary_keys"] = parse_json(r.get("physical_primary_keys")) or []
                r["logical_primary_keys"] = parse_json(r.get("logical_primary_keys")) or []
                r["analysis_report_json"] = parse_json(r.get("analysis_report_json"))

            cur.execute(RELATION_SQL, (SOURCE_ID, upper_tables, upper_tables))
            relation_rows = [dict(r) for r in cur.fetchall()]

        by_table = {}
        for r in field_rows:
            tn = r["table_name"]
            by_table.setdefault(tn, []).append(r)

        payload = {
            "source_id": SOURCE_ID,
            "source_name": "发改-重大项目调度管理系统库",
            "tables": TABLES,
            "table_level": table_rows,
            "table_summaries": {
                tn: summarize_table(fs) for tn, fs in by_table.items()
            },
            "fields": field_rows,
            "table_relations": relation_rows,
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote {OUT} ({len(field_rows)} fields, {len(relation_rows)} relations)")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
