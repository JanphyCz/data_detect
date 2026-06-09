# -*- coding: utf-8 -*-
"""Export field metadata for 发改-公共资源服务和监管平台 tables."""
import json
from pathlib import Path

import psycopg2
import psycopg2.extras

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ID = "DS-20260529-64C42D58"
SOURCE_NAME = "发改-公共资源服务和监管平台"

TABLES = [
    "zhgl_bzjback", "cg_ggzhongbiaodetail", "cg_caigouyugao", "cg_letterresult",
    "zhgl_bzjaccount", "zhgl_bzjinfo", "mtr_project", "mtr_project_qxcd", "mtr_yudingandbd",
    "cg_complaint", "cg_complaint_person", "cg_dailipeople", "cg_weituoandbd", "cg_weituoinfo",
    "cg_reconsiderinfo", "cg_yugonggao", "cg_objection", "yytz_danwei_huibi", "yytz_pingwei_huibi",
    "cg_tradingcertificate", "pingbiao_eval_baojiamark", "pingbiao_biaoduan", "cg_jiafapwname",
    "cg_tzsreason", "cg_pingbiao_toubiaoinfo", "cg_toubiaofileinfo", "sectiontenderdocfile",
    "cg_caigoujh", "cg_caigouitem", "cg_chubufabao", "cg_hetonginfo", "cg_hetong_payplan",
    "cg_leibie", "cg_projectinfo", "cg_shumianreport", "jqxt_projectinfo", "cg_kaipingbiao",
    "pingbiao_eval_lastmark", "pingbiao_kaibiaotoubiao", "cg_zfcginspection", "cg_question",
    "pingbiao_pw_mark", "pw_pingweipingjia", "cg_tzszhongbiaodetail", "cg_zhongbiaodetail",
    "cg_zhongbiaojieguo", "cg_zhongbiaotzs", "yytz_project", "cg_biaoduaninfo",
    "cg_biaoduaninfo_forest", "cg_zhaobiaogginfo", "cg_zhaobiaofilebeian", "cg_chengqing",
    "cg_zbprojectplan", "cg_zuigaoxianjia", "cg_candidatepub", "cg_winresultdetail",
    "cg_zbgsandbd", "cg_zhongbiaogs", "cg_zhongbiaoitemdetail", "yytz_project_zy", "cg_zixinginfo",
]

OUT_JSON = ROOT / "output" / "table_field_comments" / "_semantic_export_ggfwjg.json"

SQL = """
WITH target_tables AS (
  SELECT t.table_id, t.table_name, t.table_name_cn, t.row_count AS table_row_count
  FROM datasource_tables t
  WHERE t.source_id = %s AND lower(t.table_name) = ANY(%s)
)
SELECT
  tt.table_name,
  tt.table_name_cn,
  tt.table_row_count,
  f.field_name,
  COALESCE(NULLIF(TRIM(f.field_name_cn), ''), NULLIF(TRIM(f.description), '')) AS field_name_cn,
  f.data_type,
  f.is_primary_key,
  f.position,
  f.description,
  q.completeness_rate,
  q.sample_data,
  c.probe_result,
  c.result_sub_type,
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
  SELECT cr.probe_result, cr.result_sub_type, cr.enum_count, cr.enum_samples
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
JOIN datasource_tables t ON lower(t.table_name) = lower(cr.table_name) AND t.source_id = %s
WHERE lower(cr.table_name) = ANY(%s)
ORDER BY cr.table_name, cr.field_name, ev.value_frequency DESC NULLS LAST, ev.value_count DESC NULLS LAST, ev.id
"""


def load_db():
    cfg = dict(host="127.0.0.1", port=5432, dbname="data_detect", user="postgres", password="postgres")
    env = ROOT / ".env"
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
            elif k == "DB_ACCOUNT":
                cfg["user"] = v
            elif k == "DB_PASSWORD":
                cfg["password"] = v
            elif k == "DB_NAME":
                cfg["dbname"] = v
    return cfg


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
    names = [t.lower() for t in TABLES]
    conn = psycopg2.connect(**load_db())
    rows = []
    enum_map = {}
    missing = []
    with conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT lower(table_name) AS tn FROM datasource_tables WHERE source_id = %s AND lower(table_name) = ANY(%s)",
                (SOURCE_ID, names),
            )
            found = {r["tn"] for r in cur.fetchall()}
            missing = [t for t in TABLES if t.lower() not in found]

            cur.execute(SQL, (SOURCE_ID, names))
            rows = [dict(r) for r in cur.fetchall()]
            cur.execute(ENUM_SQL, (SOURCE_ID, names))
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

    payload = {
        "source_id": SOURCE_ID,
        "source_name": SOURCE_NAME,
        "tables_requested": TABLES,
        "missing_in_catalog": missing,
        "fields": rows,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"exported {len(rows)} fields from {len(found)} tables, missing={len(missing)} -> {OUT_JSON}")
    if missing:
        print("missing:", ", ".join(missing))


if __name__ == "__main__":
    main()
