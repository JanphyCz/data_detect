# -*- coding: utf-8 -*-
"""Process tables from 系统与表-待语义注释处理.xlsx and append result sheet."""
import importlib.util
import json
import sys
from copy import copy
from pathlib import Path

import pandas as pd
import psycopg2
import psycopg2.extras
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
XLSX_IN = ROOT / "output" / "table_field_comments" / "系统与表-待语义注释处理.xlsx"
OUT_JSON = ROOT / "output" / "table_field_comments" / "_semantic_export_pending.json"
RESULT_SHEET = "字段语义注释"

SYSTEM_MAP = {
    "江西省重大建设项目管理调度平台": "重大项目调度",
    "投资平台归档系统": "投资平台归档",
    "投资平台全生命周期": "投资项目全生命周期",
    "投资项目审核备子系统": "投资项目审核备",
    "投资项目信息管理系统": "投资项目信息管理",
}

EXTRA_FIELD_RULES = {
    "project_code": "项目代码/项目统一编码，投资项目全生命周期主键关联字段",
    "projectcode": "项目代码/项目统一编码，投资项目全生命周期主键关联字段",
    "project_id": "项目ID，关联项目主数据",
    "projectid": "项目ID，关联项目主数据",
    "project_name": "项目名称",
    "projectname": "项目名称",
    "area_id": "行政区划/地区ID，关联地区维度表",
    "areacode": "行政区划代码，标识项目所属地区",
    "area_code": "行政区划代码，标识项目所属地区",
    "dept_id": "部门/单位ID，关联组织机构",
    "department_id": "部门ID，关联组织机构",
    "departmentcode": "部门编码",
    "create_time": "记录创建时间",
    "createtime": "记录创建时间",
    "update_time": "记录更新时间",
    "updatetime": "记录更新时间",
    "create_by": "创建人",
    "createby": "创建人",
    "update_by": "更新人",
    "updateby": "更新人",
    "del_flag": "逻辑删除标志（如 0 正常、1 删除）",
    "delflag": "逻辑删除标志",
    "is_deleted": "逻辑删除标志",
    "status": "业务状态代码",
    "plan_id": "计划任务ID，关联计划/调度任务",
    "task_id": "任务ID，关联计划或调度任务",
    "dispatch_id": "调度记录ID",
    "fund_id": "资金ID，关联资金安排/支付信息",
    "fund_amount": "资金金额",
    "invest_amount": "投资金额",
    "total_invest": "总投资额",
    "year_plan_invest": "年度计划投资",
    "complete_invest": "完成投资",
    "progress_rate": "进度比例/完成率",
    "start_date": "开工/开始日期",
    "end_date": "竣工/结束日期",
    "record_no": "备案编号",
    "approve_no": "批复文号",
    "approve_date": "批复日期",
    "apply_id": "申请ID，关联业务申请主表",
    "business_id": "业务ID，关联业务主表",
    "file_id": "文件ID，关联附件/文档",
    "file_name": "文件名称",
    "file_path": "文件路径/存储路径",
    "remark": "备注说明",
    "sort_no": "排序号",
    "sortno": "排序号",
    "version": "版本号，用于乐观锁或历史版本控制",
    "tenant_id": "租户ID，多租户数据隔离",
    "org_code": "组织机构代码/统一社会信用代码",
    "credit_code": "统一社会信用代码",
    "legal_person": "法定代表人",
    "contact_name": "联系人姓名",
    "contact_phone": "联系人电话（敏感信息，需脱敏）",
    "contact_tel": "联系电话（敏感信息，需脱敏）",
    "unit_name": "单位名称",
    "enterprise_name": "企业名称",
    "industry_code": "行业代码，宜关联国民经济行业分类码表",
    "industry_name": "行业名称",
    "build_nature": "建设性质代码",
    "project_type": "项目类型代码",
    "projecttype": "项目类型代码",
    "project_level": "项目级别代码",
    "warning_level": "预警等级",
    "warning_type": "预警类型",
    "problem_type": "问题类型",
    "feedback_status": "反馈/处置状态",
    "audit_status": "审核状态代码",
    "auditstatus": "审核状态代码",
    "review_result": "审核/复核结果",
    "promotion_status": "推进状态",
    "tendering_no": "招标编号",
    "bid_no": "投标/中标编号",
    "bid_amount": "中标金额",
    "budget_amount": "预算金额",
    "pay_amount": "支付金额",
    "pay_date": "支付日期",
    "inspection_date": "检查/督查日期",
    "meeting_date": "会议日期",
    "release_date": "发布日期",
    "record_date": "备案日期",
    "codetable": "代码表标识/分类归属标识，用于标识记录所属标准代码表名称，支撑多码表合一存储",
}

SQL = """
WITH target AS (
  SELECT * FROM unnest(%s::text[], %s::text[]) AS t(source_id, table_name)
)
SELECT
  tg.source_id,
  ds.source_name,
  tt.table_name,
  tt.table_name_cn,
  tt.row_count AS table_row_count,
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
FROM target tg
JOIN data_sources ds ON ds.source_id = tg.source_id
JOIN datasource_tables tt ON tt.source_id = tg.source_id AND lower(tt.table_name) = lower(tg.table_name)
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
ORDER BY tg.source_id, tt.table_name, f.position NULLS LAST, f.field_name
"""

ENUM_SQL = """
WITH target AS (
  SELECT * FROM unnest(%s::text[], %s::text[]) AS t(source_id, table_name)
)
SELECT cr.table_name, cr.field_name, ev.enum_value
FROM target tg
JOIN datasource_tables t ON t.source_id = tg.source_id AND lower(t.table_name) = lower(tg.table_name)
JOIN code_field_probe_results cr ON lower(cr.table_name) = lower(t.table_name)
JOIN code_field_enum_values ev ON ev.result_id = cr.id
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


def load_engine():
    path = ROOT / "scripts" / "_build_ggfwjg_semantic.py"
    spec = importlib.util.spec_from_file_location("semantic_engine", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GLOBAL_FIELD_RULES.update(EXTRA_FIELD_RULES)
    return mod


def read_pending_pairs():
    df = pd.read_excel(XLSX_IN, sheet_name=0)
    cols = list(df.columns)
    sys_col, tbl_col = cols[0], cols[1]
    pairs = []
    for i, row in df.iterrows():
        system = str(row[sys_col]).strip()
        table = str(row[tbl_col]).strip()
        if system and table and system != "nan" and table != "nan":
            pairs.append({"order": i, "system_name": system, "table_excel": table})
    return pairs


def resolve_sources(cur, pairs):
    cur.execute("SELECT source_id, source_name FROM data_sources ORDER BY source_name")
    sources = cur.fetchall()
    resolved = []
    missing = []
    for p in pairs:
        hint = SYSTEM_MAP.get(p["system_name"], p["system_name"])
        src = None
        for s in sources:
            if hint in s["source_name"] or p["system_name"] in s["source_name"]:
                src = s
                break
        if not src:
            missing.append({**p, "reason": "source not found"})
            continue
        cur.execute(
            "SELECT table_name, table_name_cn FROM datasource_tables WHERE source_id=%s AND upper(table_name)=upper(%s)",
            (src["source_id"], p["table_excel"]),
        )
        hit = cur.fetchone()
        if not hit:
            missing.append({**p, "source_id": src["source_id"], "reason": "table not found"})
            continue
        resolved.append({
            **p,
            "source_id": src["source_id"],
            "source_name": src["source_name"],
            "table_name": hit["table_name"],
            "table_name_cn": hit["table_name_cn"] or "",
        })
    return resolved, missing


def export_fields(resolved):
    source_ids = [r["source_id"] for r in resolved]
    table_names = [r["table_name"] for r in resolved]
    conn = psycopg2.connect(**load_db())
    rows = []
    enum_map = {}
    with conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(SQL, (source_ids, table_names))
            rows = [dict(r) for r in cur.fetchall()]
            cur.execute(ENUM_SQL, (source_ids, table_names))
            for r in cur.fetchall():
                key = (r["table_name"].lower(), r["field_name"].lower())
                enum_map.setdefault(key, []).append(r["enum_value"])
    conn.close()

    # attach system_name from resolved map
    key_meta = {}
    for r in resolved:
        key_meta[(r["source_id"], r["table_name"].lower())] = r

    for row in rows:
        meta = key_meta.get((row["source_id"], row["table_name"].lower()), {})
        row["system_name"] = meta.get("system_name", "")
        row["table_order"] = meta.get("order", 9999)
        row["sample_data"] = parse_json(row.pop("sample_data", None))
        row["enum_samples"] = parse_json(row.pop("enum_samples", None))
        ek = (row["table_name"].lower(), row["field_name"].lower())
        enum_top = enum_map.get(ek, [])
        if not row["sample_data"] and row["enum_samples"]:
            row["sample_data"] = row["enum_samples"][:6]
        elif enum_top:
            row["enum_top"] = [str(x) for x in enum_top[:6]]
        else:
            row["enum_top"] = row["sample_data"][:6] if row["sample_data"] else []
        if row.get("completeness_rate") is not None:
            row["completeness_rate"] = float(row["completeness_rate"])

    return rows


def build_results(rows, engine):
    enum_hints = engine.load_enum_hints()
    table_desc = {}
    for r in rows:
        key = (r["source_id"], r["table_name"])
        if key not in table_desc:
            cn = (r.get("table_name_cn") or "").strip()
            table_desc[key] = cn or r["table_name"]

    rows.sort(key=lambda r: (
        r.get("table_order", 9999),
        r["table_name"],
        int(r.get("position") or 0),
        r["field_name"],
    ))

    out = []
    for i, r in enumerate(rows, 1):
        tkey = (r["source_id"], r["table_name"])
        comment = engine.build_comment(r, {r["table_name"]: table_desc[tkey]}, enum_hints)
        out.append({
            "序号": i,
            "系统名称": r.get("system_name") or "",
            "数据源": r.get("source_name") or "",
            "表名": r["table_name"],
            "表中文名": table_desc[tkey],
            "字段名": r["field_name"],
            "字段中文名": r.get("field_name_cn") or "",
            "字段语义注释": comment,
        })
    return out


def append_sheet_to_excel(result_rows):
    df_new = pd.DataFrame(result_rows)
    wb = load_workbook(XLSX_IN)
    if RESULT_SHEET in wb.sheetnames:
        del wb[RESULT_SHEET]
    wb.save(XLSX_IN)

    with pd.ExcelWriter(XLSX_IN, engine="openpyxl", mode="a", if_sheet_exists="replace") as writer:
        df_new.to_excel(writer, sheet_name=RESULT_SHEET, index=False)
        ws = writer.sheets[RESULT_SHEET]
        widths = {"A": 8, "B": 28, "C": 24, "D": 28, "E": 18, "F": 22, "G": 18, "H": 90}
        for col, w in widths.items():
            ws.column_dimensions[col].width = w


def main():
    engine = load_engine()
    pairs = read_pending_pairs()
    conn = psycopg2.connect(**load_db())
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        resolved, missing = resolve_sources(cur, pairs)
    conn.close()

    if missing:
        miss_path = ROOT / "output" / "table_field_comments" / "_pending_missing.json"
        miss_path.write_text(json.dumps(missing, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"warning: {len(missing)} unresolved pairs -> {miss_path}")

    print(f"exporting {len(resolved)} tables ...")
    rows = export_fields(resolved)
    payload = {
        "input_file": str(XLSX_IN),
        "tables_requested": len(pairs),
        "tables_resolved": len(resolved),
        "missing": missing,
        "field_count": len(rows),
        "fields": rows,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"exported {len(rows)} fields -> {OUT_JSON}")

    result_rows = build_results(rows, engine)
    append_sheet_to_excel(result_rows)
    print(f"appended sheet '{RESULT_SHEET}' with {len(result_rows)} rows -> {XLSX_IN}")


if __name__ == "__main__":
    main()
