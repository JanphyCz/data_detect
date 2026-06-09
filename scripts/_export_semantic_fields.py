# -*- coding: utf-8 -*-
"""Export field metadata + probe samples (psycopg2, UTF-8 JSON)."""
import json
import psycopg2
import psycopg2.extras

TABLES = [
    "zs_cpi_structure", "yj_warn_data", "wj_selecter_manage", "wj_question_manage",
    "wj_question", "wj_noanonymity", "wj_jgjc_pricerecord", "wj_jgjc_jldw_fl",
    "wj_jgjc_jczbml", "wj_jgjc_jcsp", "wj_jgjc_jcpz", "wj_jgjc_jcpl",
    "wj_jgjc_jcbggl", "wj_jgjc_gj_extend_field", "wj_jgjc_ggdj", "wj_jgjc_exeno",
    "wj_jgjc_collectiontask_shoplist",
    "screen_production_electric_set",
]

SQL = """
WITH target_tables AS (
  SELECT t.table_id, t.table_name, t.table_name_cn
  FROM datasource_tables t
  WHERE lower(t.table_name) = ANY(%s)
)
SELECT
  tt.table_name,
  tt.table_name_cn,
  f.field_name,
  COALESCE(NULLIF(TRIM(f.field_name_cn), ''), NULLIF(TRIM(f.description), '')) AS field_name_cn,
  f.data_type,
  f.is_primary_key,
  f.position,
  f.description,
  q.completeness_rate,
  q.sample_data,
  c.probe_result,
  c.enum_count,
  c.enum_samples
FROM target_tables tt
JOIN datasource_fields f ON f.table_id = tt.table_id
LEFT JOIN LATERAL (
  SELECT dq.completeness_rate, dq.sample_data
  FROM data_quality_results dq
  WHERE dq.field_id = f.field_id
  ORDER BY dq.check_time DESC NULLS LAST
  LIMIT 1
) q ON true
LEFT JOIN LATERAL (
  SELECT cr.id, cr.probe_result, cr.enum_count, cr.enum_samples
  FROM code_field_probe_results cr
  WHERE lower(cr.table_name) = lower(tt.table_name)
    AND lower(cr.field_name) = lower(f.field_name)
  ORDER BY cr.probed_at DESC NULLS LAST
  LIMIT 1
) c ON true
ORDER BY tt.table_name, f.position NULLS LAST, f.field_name
"""

ENUM_SQL = """
SELECT cr.table_name, cr.field_name, ev.enum_value
FROM code_field_probe_results cr
JOIN code_field_enum_values ev ON ev.result_id = cr.id
WHERE lower(cr.table_name) = ANY(%s)
ORDER BY cr.table_name, cr.field_name, ev.value_frequency DESC NULLS LAST, ev.value_count DESC NULLS LAST, ev.id
"""


def parse_json(val):
    if val is None:
        return []
    if isinstance(val, (list, dict)):
        return val if isinstance(val, list) else [val]
    s = str(val).strip()
    if not s:
        return []
    try:
        data = json.loads(s)
        return data if isinstance(data, list) else [data]
    except Exception:
        return [s]


def main():
    conn = psycopg2.connect(
        host="127.0.0.1", port=5432, dbname="data_detect",
        user="postgres", password="1q2w3e!@#",
    )
    names = [t.lower() for t in TABLES]
    rows = []
    enum_map = {}
    with conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(SQL, (names,))
            rows = [dict(r) for r in cur.fetchall()]
            cur.execute(ENUM_SQL, (names,))
            for r in cur.fetchall():
                key = (r["table_name"].lower(), r["field_name"].lower())
                enum_map.setdefault(key, []).append(r["enum_value"])

    for row in rows:
        row["sample_data"] = parse_json(row.pop("sample_data", None))
        row["enum_samples"] = parse_json(row.pop("enum_samples", None))
        key = (row["table_name"].lower(), row["field_name"].lower())
        enum_top = enum_map.get(key, [])
        if not row["sample_data"] and row["enum_samples"]:
            row["sample_data"] = row["enum_samples"][:6]
        elif enum_top:
            row["enum_top"] = [str(x) for x in enum_top[:6]]
        else:
            row["enum_top"] = row["sample_data"][:6] if row["sample_data"] else []
        if row.get("completeness_rate") is not None:
            row["completeness_rate"] = float(row["completeness_rate"])

    out = __file__.replace("scripts\\_export_semantic_fields.py", "output\\_semantic_export_17tables.json").replace(
        "scripts/_export_semantic_fields.py", "output/_semantic_export_17tables.json"
    )
    from pathlib import Path
    out_path = Path(__file__).resolve().parents[1] / "output" / "_semantic_export_17tables.json"
    out_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"exported {len(rows)} fields -> {out_path}")


if __name__ == "__main__":
    main()
