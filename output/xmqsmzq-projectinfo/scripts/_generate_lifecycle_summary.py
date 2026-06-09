# -*- coding: utf-8 -*-
"""Generate lifecycle dataset summary HTML + Excel table structure for 3 models."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parents[1]

SRC_GGJY = "发改-公共资源交易中心"
SRC_ZDK = "发改-重大项目调度管理系统库"
DW_JDBC = "jdbc:postgresql://10.8.173.4:11001/Proj_Theme"
DW_MODEL_TABLES = "dwd.dwd_xmqsmzq_*"
SCHEMA_GGJY = "GGJY"
SCHEMA_ZDK = "ZDK_SC"

EXCEL_HEADERS = [
    "模型",
    "层级",
    "表英文名",
    "表中文名",
    "字段英文名",
    "字段中文名",
    "数据类型",
    "源系统",
    "源表",
    "源字段/取值规则",
]

# ods_tdld_* → real SRC table (never expose ods_tdld in Excel)
TDLD_TO_SRC = {
    "ods_tdld_dc_project": "DC_PROJECT",
    "ods_tdld_com_project_info": "COM_PROJECT_INFO",
    "ods_tdld_com_point_plan_task_project": "COM_POINT_PLAN_TASK_PROJECT",
    "ods_tdld_com_point_plan_task_project_adjust": "COM_POINT_PLAN_TASK_PROJECT_ADJUST",
    "ods_tdld_com_project_dispatch_impl_point": "COM_PROJECT_DISPATCH_IMPL_POINT",
    "ods_tdld_com_major_plan_task_project": "COM_MAJOR_PLAN_TASK_PROJECT",
    "ods_tdld_com_plan_task_project_funds": "COM_PLAN_TASK_PROJECT_FUNDS",
    "ods_tdld_dictionary_items": "DICTIONARY_ITEMS",
    "ods_tdld_com_project_dispatch_impl_major": "COM_PROJECT_DISPATCH_IMPL_MAJOR",
    "ods_tdld_com_project_dispatch_impl_history_point": "COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT",
    "ods_tdld_com_project_dispatch_impl_history_large": "COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE",
    "ods_tdld_com_project_dispatch_impl_history_major": "COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR",
    "ods_tdld_com_dispatch_task_issued": "COM_DISPATCH_TASK_ISSUED",
    "ods_tdld_com_dispatch_task_issued_project": "COM_DISPATCH_TASK_ISSUED_PROJECT",
}

BID_ODS: list[tuple[str, str, str]] = [
    ("cg_projectinfo", "ods_xmqsmzq_cg_projectinfo", "项目信息表"),
    ("cg_chubufabao", "ods_xmqsmzq_cg_chubufabao", "初步发包方案表"),
    ("cg_projectextendinfo", "ods_xmqsmzq_cg_projectextendinfo", "项目信息扩展表"),
    ("cg_zbprojectplan", "ods_xmqsmzq_cg_zbprojectplan", "招标项目计划"),
    ("cg_biaoduaninfo", "ods_xmqsmzq_cg_biaoduaninfo", "标段信息表"),
    ("cg_biaoduantype", "ods_xmqsmzq_cg_biaoduantype", "标段报名类型表"),
    ("cg_weituoinfo", "ods_xmqsmzq_cg_weituoinfo", "委托代理信息表"),
    ("cg_weituoandbd", "ods_xmqsmzq_cg_weituoandbd", "委托和标段对应"),
    ("cg_zhaobiaogginfo", "ods_xmqsmzq_cg_zhaobiaogginfo", "招标公告信息表"),
    ("cg_zhaobiaofilebeian", "ods_xmqsmzq_cg_zhaobiaofilebeian", "招标文件备案表"),
    ("cg_zbggandbd", "ods_xmqsmzq_cg_zbggandbd", "招标公告和标段对应"),
    ("cg_zbfileandbd", "ods_xmqsmzq_cg_zbfileandbd", "招标文件和标段对应"),
    ("cg_gzgonggao", "ods_xmqsmzq_cg_gzgonggao", "建设工程更正公告"),
    ("cg_yaoqinginfo", "ods_xmqsmzq_cg_yaoqinginfo", "邀请招标信息表"),
    ("cg_chengqing", "ods_xmqsmzq_cg_chengqing", "招标文件澄清备案表"),
    ("cg_zuigaoxianjia", "ods_xmqsmzq_cg_zuigaoxianjia", "最高限价备案表"),
    ("cg_zishenwj", "ods_xmqsmzq_cg_zishenwj", "资审文件表"),
    ("cg_zishengfileandbd", "ods_xmqsmzq_cg_zishengfileandbd", "资审文件和标段"),
    ("cg_toubiaodanwei", "ods_xmqsmzq_cg_toubiaodanwei", "投标单位表"),
    ("cg_tbbm_danwei_multi", "ods_xmqsmzq_cg_tbbm_danwei_multi", "联合体报名单位"),
    ("cg_kaipingbiaoresult", "ods_xmqsmzq_cg_kaipingbiaoresult", "开评标结果表"),
    ("cg_pingweibeian", "ods_xmqsmzq_cg_pingweibeian", "评委备案表"),
    ("cg_pwbeianandbd", "ods_xmqsmzq_cg_pwbeianandbd", "评委备案和标段对应"),
    ("cg_pingbiaopeople", "ods_xmqsmzq_cg_pingbiaopeople", "评标人员"),
    ("cg_candidatepub", "ods_xmqsmzq_cg_candidatepub", "中标候选人公示"),
    ("cg_zhongbiaogs", "ods_xmqsmzq_cg_zhongbiaogs", "中标公示"),
    ("cg_zbgsandbd", "ods_xmqsmzq_cg_zbgsandbd", "中标公示对应标段"),
    ("cg_zhongbiaodetail", "ods_xmqsmzq_cg_zhongbiaodetail", "中标单位明细"),
    ("cg_ggzhongbiaodetail", "ods_xmqsmzq_cg_ggzhongbiaodetail", "中标明细关联公告"),
    ("cg_zhongbiaotzs", "ods_xmqsmzq_cg_zhongbiaotzs", "中标通知书"),
    ("cg_tzszhongbiaodetail", "ods_xmqsmzq_cg_tzszhongbiaodetail", "明细关联通知书"),
    ("cg_zhongbiaojieguo", "ods_xmqsmzq_cg_zhongbiaojieguo", "中标结果"),
    ("cg_projectrights", "ods_xmqsmzq_cg_projectrights", "项目权限表"),
    ("cg_yichangbdhistory", "ods_xmqsmzq_cg_yichangbdhistory", "异常处理历史"),
    ("cg_jiansheyeji", "ods_xmqsmzq_cg_jiansheyeji", "建设单位业绩"),
    ("cg_dailipeople", "ods_xmqsmzq_cg_dailipeople", "委托代理人员"),
    ("huiyuan_xinyongpingjia", "ods_xmqsmzq_huiyuan_xinyongpingjia", "信用评价"),
    ("zhgl_attachinfo_huiyuan", "ods_xmqsmzq_zhgl_attachinfo_huiyuan", "附件关联表"),
    ("cg_caigoujh", "ods_xmqsmzq_cg_caigoujh", "采购计划表"),
    ("cg_caigouyugao", "ods_xmqsmzq_cg_caigouyugao", "采购预告表"),
    ("cg_caigouitem", "ods_xmqsmzq_cg_caigouitem", "采购清单"),
    ("standard_code_info/items", "ods_xmqsmzq_code_field_mapping", "代码字段映射码表"),
]

DISPATCH_ODS: list[tuple[str, str, str]] = [
    ("COM_POINT_PLAN_TASK_PROJECT", "ods_xmqsmzq_com_point_plan_task_project", "省重点项目表（重大项目-计划）"),
    ("COM_PROJECT_DISPATCH_IMPL_POINT", "ods_xmqsmzq_com_project_dispatch_impl_point", "省重点调度进展表（重大项目-当前）"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "ods_xmqsmzq_com_project_dispatch_impl_history_point", "省重点调度历史进展表（重大项目-历史）"),
    ("COM_MAJOR_PLAN_TASK_PROJECT", "ods_xmqsmzq_com_major_plan_task_project", "省大中型项目表（大中型-计划）"),
    ("COM_PROJECT_DISPATCH_IMPL_MAJOR", "ods_xmqsmzq_com_project_dispatch_impl_major", "调度主表（大中型-当前）"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE", "ods_xmqsmzq_com_project_dispatch_impl_history_large", "省大中型调度历史进展表（大中型-历史桥）"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR", "ods_xmqsmzq_com_project_dispatch_impl_history_major", "历史调度主表（大中型-历史明细）"),
    ("COM_DISPATCH_TASK_ISSUED", "ods_xmqsmzq_com_dispatch_task_issued", "调度任务下发表（共用）"),
    ("COM_DISPATCH_TASK_ISSUED_PROJECT", "ods_xmqsmzq_com_dispatch_task_issued_project", "调度项目下发表（共用桥表）"),
    ("standard_code_info/items", "ods_xmqsmzq_code_field_mapping", "代码字段映射码表"),
]

# cg alias in bid ETL → GGJY table
BID_ALIAS_SRC = {
    "a": "cg_biaoduaninfo",
    "b": "cg_projectinfo",
    "bd": "cg_biaoduaninfo",
    "t": "cg_toubiaodanwei",
    "cf": "cg_chubufabao",
    "pj": "cg_projectinfo",
    "gg": "cg_zhaobiaogginfo",
    "fl": "cg_zhaobiaofilebeian",
    "k": "cg_kaipingbiaoresult",
    "pw": "cg_pingweibeian",
    "ma": "cg_tbbm_danwei_multi",
    "cq": "cg_chengqing",
    "zd": "cg_zhongbiaodetail",
    "zs": "cg_zhongbiaogs",
    "tz": "cg_zhongbiaotzs",
    "tzd": "cg_tzszhongbiaodetail",
    "jg": "cg_zhongbiaojieguo",
    "m_ft": "standard_code_info/items",
    "m_zbfs": "standard_code_info/items",
    "m_zbt": "standard_code_info/items",
    "m_pjt": "standard_code_info/items",
    "m_sts": "standard_code_info/items",
    "m_fill": "standard_code_info/items",
    "m_apv": "standard_code_info/items",
}

SZDXM_ALIAS_SRC = {
    "d": "DC_PROJECT",
    "r": "COM_PROJECT_INFO",
    "p": "COM_POINT_PLAN_TASK_PROJECT",
    "a": "COM_POINT_PLAN_TASK_PROJECT_ADJUST",
    "di": "COM_PROJECT_DISPATCH_IMPL_POINT",
}

SDZXXM_ALIAS_SRC = {
    "t7": "COM_MAJOR_PLAN_TASK_PROJECT",
    "dp": "DC_PROJECT",
    "f": "COM_PLAN_TASK_PROJECT_FUNDS",
    "dcon": "DISPATCH_CONTACT",
    "t99": "COM_PROJECT_DISPATCH_IMPL_MAJOR",
    "t8": "COM_MAJOR_PLAN_TASK_PROJECT",
    "t5": "COM_MAJOR_PLAN_TASK_PROJECT",
    "d_region": "DICTIONARY_ITEMS",
    "d_place": "DICTIONARY_ITEMS",
    "d_construct": "DICTIONARY_ITEMS",
    "d_category": "DICTIONARY_ITEMS",
    "d_register": "DICTIONARY_ITEMS",
    "d_holding": "DICTIONARY_ITEMS",
    "d_industry": "DICTIONARY_ITEMS",
    "d_approval": "DICTIONARY_ITEMS",
}


def normalize_src_table(name: str) -> str:
    n = name.strip()
    low = n.lower()
    if low.startswith("ods_tdld_"):
        key = low
        if key in TDLD_TO_SRC:
            return TDLD_TO_SRC[key]
        return n.replace("ods_tdld_", "").upper()
    if low.startswith("cg_") or low.startswith("huiyuan_") or low.startswith("zhgl_"):
        return f"{SCHEMA_GGJY}.{n}"
    if n.startswith("standard_code"):
        return "standard_code_info / standard_code_items"
    if "." not in n and n.isupper():
        return f"{SCHEMA_ZDK}.{n}"
    if "." not in n:
        return f"{SCHEMA_GGJY}.{n}"
    return n


def expr_to_src_rule(expr: str, alias_map: dict[str, str]) -> tuple[str, str]:
    expr = expr.strip().strip("`")
    if expr.upper() == "CURRENT_TIMESTAMP":
        return "—", "CURRENT_TIMESTAMP（ETL 写入）"
    m = re.match(r"^([a-zA-Z_][\w]*)\.([a-zA-Z_][\w]*)$", expr)
    if m:
        alias, field = m.group(1), m.group(2)
        src_tbl = alias_map.get(alias, alias)
        return normalize_src_table(src_tbl), field.upper() if src_tbl.isupper() or "_" in src_tbl else field
    if "code_name" in expr or "code_mapping" in expr:
        return "standard_code_info / standard_code_items", "码表 JOIN → code_name"
    if "CASE" in expr.upper():
        refs = re.findall(r"([a-zA-Z_][\w]*)\.([a-zA-Z_][\w]*)", expr)
        if refs:
            a, f = refs[0]
            return normalize_src_table(alias_map.get(a, a)), f"{f}（含 CASE 换算）"
        return "—", expr[:120]
    refs = re.findall(r"([a-zA-Z_][\w]*)\.([a-zA-Z_][\w]*)", expr)
    if refs:
        parts = []
        for a, f in refs[:3]:
            parts.append(f"{normalize_src_table(alias_map.get(a, a))}.{f.upper()}")
        return parts[0].split(".")[0] if parts else "—", "；".join(parts) if len(parts) > 1 else parts[0].split(".")[-1]
    return "—", expr[:120]


def parse_ddl(path: Path) -> dict[str, dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    tables: dict[str, dict[str, Any]] = {}
    for m in re.finditer(
        r"CREATE TABLE IF NOT EXISTS\s+(\w+\.)?(\w+)\s*\((.*?)\);",
        text,
        re.DOTALL | re.IGNORECASE,
    ):
        schema = (m.group(1) or "").rstrip(".") or "public"
        tname = m.group(2)
        body = m.group(3)
        key = f"{schema}.{tname}" if schema not in ("public",) else tname
        cols: list[tuple[str, str]] = []
        for line in body.splitlines():
            line = line.strip().rstrip(",")
            if not line or line.upper().startswith(("PRIMARY", "CONSTRAINT", "UNIQUE", "CHECK", "FOREIGN")):
                continue
            cm = re.match(r"^(\w+)\s+(.+)$", line, re.I)
            if cm:
                cols.append((cm.group(1).lower(), cm.group(2).strip()))
        tables[key] = {"schema": schema, "name": tname, "columns": cols, "table_cn": "", "col_cn": {}}

    for m in re.finditer(
        r"COMMENT ON TABLE\s+(\w+\.)?(\w+)\s+IS\s+'([^']*)'",
        text,
        re.I,
    ):
        key = m.group(2)
        for tk in tables:
            if tk.endswith(key):
                tables[tk]["table_cn"] = m.group(3)

    for m in re.finditer(
        r"COMMENT ON COLUMN\s+(\w+\.)?(\w+)\.(\w+)\s+IS\s+'([^']*)'",
        text,
        re.I,
    ):
        tname, col, comment = m.group(2), m.group(3).lower(), m.group(4)
        for tk, tv in tables.items():
            if tk.endswith(tname):
                tv["col_cn"][col] = comment
    return tables


def parse_dwd_audit_md(path: Path) -> dict[str, dict[str, tuple[str, str, str]]]:
    """dwd_table -> col -> (ddl_type, expr, infer_source)"""
    text = path.read_text(encoding="utf-8")
    out: dict[str, dict[str, tuple[str, str, str]]] = {}
    for line in text.splitlines():
        if not line.startswith("| dwd_"):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) < 5:
            continue
        tbl, col, expr, dtype, src = parts[0], parts[1], parts[2], parts[3], parts[4]
        out.setdefault(tbl, {})[col.lower()] = (dtype, expr, src)
    return out


def parse_tdld_select_block(
    sql: str,
    start_marker: str,
    end_marker: str,
    from_hint: str | None = None,
) -> list[tuple[str, str, str]]:
    """Return list of (col_en, expr, inline_comment) from the main SELECT (skip CTE inner SELECT)."""
    si = sql.find(start_marker)
    if si < 0:
        return []
    chunk = sql[si:]
    if end_marker:
        ei = chunk.find(end_marker, len(start_marker))
        if ei > 0:
            chunk = chunk[:ei]
    if from_hint:
        fm_from = re.search(from_hint, chunk, re.I)
    else:
        fm_from = re.search(
            r"\nFROM\s+(?:point_latest|ods_tdld_com_major_plan_task_project)\b",
            chunk,
            re.I,
        )
    if not fm_from:
        return []
    head = chunk[: fm_from.start()]
    # Main SELECT is the last top-level SELECT before the driver FROM (not inside CTE parentheses)
    sel_matches = list(re.finditer(r"(?m)^SELECT\b", head))
    if not sel_matches:
        return []
    fm = sel_matches[-1]
    sel_body = head[fm.end() :]
    rows: list[tuple[str, str, str]] = []
    buf = ""
    for line in sel_body.splitlines():
        line = line.strip()
        if not line or line.startswith("/*") or line.startswith("--"):
            continue
        buf += " " + line
        if not buf.rstrip().endswith(","):
            continue
        part = buf.strip().rstrip(",")
        buf = ""
        cm = re.search(r"/\*\s*(.+?)\s*\*/", part)
        note = cm.group(1) if cm else ""
        part = re.sub(r"/\*.*?\*/", "", part).strip()
        am = re.search(r"\s+AS\s+(\w+)\s*$", part, re.I)
        if not am:
            continue
        col = am.group(1).lower()
        expr = part[: am.start()].strip()
        rows.append((col, expr, note))
    if buf.strip():
        part = buf.strip().rstrip(",")
        am = re.search(r"\s+AS\s+(\w+)\s*$", part, re.I)
        if am:
            col = am.group(1).lower()
            expr = part[: am.start()].strip()
            cm = re.search(r"/\*\s*(.+?)\s*\*/", part)
            note = cm.group(1) if cm else ""
            rows.append((col, expr, note))
    return rows


def comment_src_hint(comment: str) -> tuple[str, str]:
    m = re.search(r"（([A-Z_][A-Z0-9_.]+(?:\.[A-Z_][A-Z0-9_]+)?)）", comment)
    if m:
        ref = m.group(1)
        if "." in ref:
            tbl, fld = ref.split(".", 1)
            return normalize_src_table(tbl), fld
        return normalize_src_table(ref), comment
    if "码表" in comment or "翻译" in comment:
        return "standard_code_info / standard_code_items", "码表 JOIN"
    if "固定值" in comment or "常量" in comment:
        return "—", comment
    if "ETL" in comment.upper() or "写入时间" in comment:
        return "—", "CURRENT_TIMESTAMP"
    return "", comment


def row(
    model: str,
    layer: str,
    table_en: str,
    table_cn: str,
    field_en: str,
    field_cn: str,
    dtype: str,
    src_system: str,
    src_table: str,
    src_rule: str,
) -> dict[str, str]:
    st = src_table
    if st and "ods_tdld" in st.lower():
        st = normalize_src_table(st)
    return {
        "模型": model,
        "层级": layer,
        "表英文名": table_en,
        "表中文名": table_cn,
        "字段英文名": field_en,
        "字段中文名": field_cn or field_en,
        "数据类型": dtype,
        "源系统": src_system,
        "源表": st,
        "源字段/取值规则": src_rule,
    }


def build_bid_ods_rows(probe_path: Path) -> list[dict[str, str]]:
    probe = json.loads(probe_path.read_text(encoding="utf-8"))
    fields_by_table: dict[str, list[dict]] = {}
    for f in probe.get("fields", []):
        tn = f["table_name"].lower()
        fields_by_table.setdefault(tn, []).append(f)
    table_cn_map = {t["table_name"].lower(): t.get("table_name_cn", "") for t in probe.get("table_level", [])}
    rows: list[dict[str, str]] = []
    for src, ods, cn in BID_ODS:
        if src.startswith("standard_code"):
            mapping = [
                ("field_name", "源字段英文名", "VARCHAR", src, "english_name"),
                ("context_field", "条件字段名", "VARCHAR", src, "context 字段"),
                ("context_value", "条件字段取值", "VARCHAR", src, "context 取值"),
                ("code_value", "代码原值", "VARCHAR", src, "code_value"),
                ("code_name", "代码中文名称", "TEXT", src, "code_name"),
                ("sort_order", "排序", "INTEGER", src, "sort_order"),
                ("is_enabled", "是否启用", "BOOLEAN", src, "is_enabled"),
                ("etl_time", "贴源写入时间", "TIMESTAMP", "—", "CURRENT_TIMESTAMP"),
            ]
            for fe, fc, dt, st, sr in mapping:
                rows.append(
                    row("招投中标", "ODS", ods, cn, fe, fc, dt, SRC_GGJY, st, sr)
                )
            continue
        src_fields = fields_by_table.get(src.lower(), [])
        src_cn = table_cn_map.get(src.lower(), cn)
        if not src_fields:
            rows.append(
                row(
                    "招投中标",
                    "ODS",
                    ods,
                    cn,
                    "—",
                    f"（源表 {SCHEMA_GGJY}.{src} 字段待探查补录）",
                    "—",
                    SRC_GGJY,
                    f"{SCHEMA_GGJY}.{src}",
                    "同源字段 1:1 贴源",
                )
            )
            continue
        seen = set()
        for f in sorted(src_fields, key=lambda x: x["field_name"]):
            fn = f["field_name"].lower()
            if fn in seen:
                continue
            seen.add(fn)
            rows.append(
                row(
                    "招投中标",
                    "ODS",
                    ods,
                    cn,
                    fn,
                    f.get("field_name_cn") or fn,
                    f.get("data_type", ""),
                    SRC_GGJY,
                    f"{SCHEMA_GGJY}.{src}",
                    f"{src.upper()}.{f['field_name'].upper()}（1:1 贴源）",
                )
            )
        rows.append(
            row(
                "招投中标",
                "ODS",
                ods,
                cn,
                "etl_time",
                "贴源写入时间",
                "TIMESTAMP",
                SRC_GGJY,
                f"{SCHEMA_GGJY}.{src}",
                "CURRENT_TIMESTAMP",
            )
        )
    return rows


def build_bid_dwd_rows(ddl_path: Path, audit_path: Path) -> list[dict[str, str]]:
    tables = parse_ddl(ddl_path)
    audit = parse_dwd_audit_md(audit_path)
    dwd_meta = {
        "dwd_xmqsmzq_xmbdjbxxb": "项目标段基本信息表",
        "dwd_xmqsmzq_zbggwjxxkb": "招标公告文件宽表",
        "dwd_xmqsmzq_kpbjgxxkb": "开评标结果宽表",
        "dwd_xmqsmzq_zbgsmxkb": "中标公示明细宽表",
        "dwd_xmqsmzq_zbtzsjgkb": "中标通知书结果宽表",
        "dwd_xmqsmzq_tbxxkb": "投标报名宽表",
    }
    rows: list[dict[str, str]] = []
    for tname, tcn in dwd_meta.items():
        ddl_tbl = tables.get(tname) or tables.get(f"dwd.{tname}")
        cols = ddl_tbl["columns"] if ddl_tbl else []
        aud = audit.get(tname, {})
        if not cols and aud:
            cols = [(c, aud[c][0]) for c in aud]
        for col_en, dtype in cols:
            col_en = col_en.lower()
            fc = (ddl_tbl or {}).get("col_cn", {}).get(col_en, "")
            if tname in aud and col_en in aud[tname]:
                _, expr, infer = aud[tname][col_en]
                src_tbl, src_rule = expr_to_src_rule(expr, BID_ALIAS_SRC)
                if infer == "mapping":
                    src_tbl = "standard_code_info / standard_code_items"
                    src_rule = f"{expr} → code_name"
                elif infer == "expr":
                    src_tbl, src_rule = "—", expr
                elif infer == "fallback":
                    src_rule = f"{expr}（聚合/回补）"
                rows.append(row("招投中标", "DWD", tname, tcn, col_en, fc, dtype.split()[0], SRC_GGJY, src_tbl, src_rule))
            else:
                hint_tbl, hint_rule = comment_src_hint(fc)
                rows.append(
                    row(
                        "招投中标",
                        "DWD",
                        tname,
                        tcn,
                        col_en,
                        fc,
                        dtype.split()[0],
                        SRC_GGJY,
                        hint_tbl or "—",
                        hint_rule or fc,
                    )
                )
    return rows


def build_dispatch_rows(ddl_path: Path) -> list[dict[str, str]]:
    tables = parse_ddl(ddl_path)
    rows: list[dict[str, str]] = []
    ods_src_map = {ods: src for src, ods, _ in DISPATCH_ODS}
    for src, ods, cn in DISPATCH_ODS:
        tbl = tables.get(ods) or tables.get(f"ods.{ods}")
        if not tbl:
            continue
        if src.startswith("standard_code"):
            for col_en, dtype in tbl["columns"]:
                fc = tbl["col_cn"].get(col_en, "")
                rows.append(
                    row("项目调度", "ODS", ods, cn, col_en, fc, dtype.split()[0], SRC_ZDK, src, fc or "standard_code 刷新")
                )
            continue
        for col_en, dtype in tbl["columns"]:
            fc = tbl["col_cn"].get(col_en, "")
            if col_en == "etl_time":
                sr = "CURRENT_TIMESTAMP"
            else:
                sr = f"{src}.{col_en.upper()}（1:1 贴源）"
            rows.append(
                row(
                    "项目调度",
                    "ODS",
                    ods,
                    cn,
                    col_en,
                    fc,
                    dtype.split()[0],
                    SRC_ZDK,
                    f"{SCHEMA_ZDK}.{src}",
                    sr,
                )
            )
    dwd_names = {
        "dwd_xmqsmzq_zdxmddxxkb": "重大项目（省重点）项目调度信息宽表",
        "dwd_xmqsmzq_dzxxmddxxkb": "大中型项目调度信息宽表",
    }
    for tname, tcn in dwd_names.items():
        tbl = tables.get(tname) or tables.get(f"dwd.{tname}")
        if not tbl:
            continue
        for col_en, dtype in tbl["columns"]:
            fc = tbl["col_cn"].get(col_en, "")
            hint_tbl, hint_rule = comment_src_hint(fc)
            if col_en.endswith("_desc"):
                hint_tbl = "standard_code_info / standard_code_items"
                hint_rule = hint_rule or "码表 JOIN → code_name"
            rows.append(
                row("项目调度", "DWD", tname, tcn, col_en, fc, dtype.split()[0], SRC_ZDK, hint_tbl or "—", hint_rule or fc)
            )
    return rows


def build_projectinfo_rows(fuma_json: Path, tdld_sql: Path) -> list[dict[str, str]]:
    data = json.loads(fuma_json.read_text(encoding="utf-8"))
    sql = tdld_sql.read_text(encoding="utf-8")
    rows: list[dict[str, str]] = []

    # xmtyfmxxb — 1:1 DC_PROJECT
    for f in data.get("dc_project_fields", []):
        fn = f["field_name"].lower()
        rows.append(
            row(
                "项目统一赋码",
                "DWD",
                "dwd_xmqsmzq_xmtyfmxxb",
                "项目统一赋码信息表",
                fn,
                f.get("field_name_cn") or f.get("description") or fn,
                f.get("data_type", ""),
                SRC_ZDK,
                f"{SCHEMA_ZDK}.DC_PROJECT",
                f"DC_PROJECT.{f['field_name']}（VIEW 1:1 贴源）",
            )
        )

    szdxm_fields = parse_tdld_select_block(
        sql,
        "dwd_tdld_szdxmxxkb",
        "-- dwd_tdld_tzxmjysspxx",
        from_hint=r"\nFROM\s+point_latest\b",
    )
    for col, expr, note in szdxm_fields:
        src_tbl, src_rule = expr_to_src_rule(expr, SZDXM_ALIAS_SRC)
        if note:
            src_rule = f"{src_rule}；{note}" if src_rule else note
        rows.append(
            row(
                "项目统一赋码",
                "DWD",
                "dwd_xmqsmzq_szdxmxxkb",
                "省重点项目信息宽表",
                col,
                note or col,
                "—",
                SRC_ZDK,
                src_tbl,
                src_rule,
            )
        )
    sdzxxm_fields = parse_tdld_select_block(
        sql,
        "dwd_tdld_sdzxxmxxkb",
        "-- dwd_tdld_tzxmjysspxx",
        from_hint=r"\nFROM\s+ods_tdld_com_major_plan_task_project\b",
    )
    for col, expr, note in sdzxxm_fields:
        src_tbl, src_rule = expr_to_src_rule(expr, SDZXXM_ALIAS_SRC)
        if note:
            src_rule = f"{src_rule}；{note}" if src_rule else note
        rows.append(
            row(
                "项目统一赋码",
                "DWD",
                "dwd_xmqsmzq_sdzxxmxxkb",
                "省大中型项目信息宽表",
                col,
                note or col,
                "—",
                SRC_ZDK,
                src_tbl,
                src_rule,
            )
        )
    return rows


def write_excel(all_rows: list[dict[str, str]], path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "模型数据表结构"
    header_fill = PatternFill("solid", fgColor="1E3A8A")
    header_font = Font(color="FFFFFF", bold=True)
    for c, h in enumerate(EXCEL_HEADERS, 1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r, rec in enumerate(all_rows, 2):
        for c, h in enumerate(EXCEL_HEADERS, 1):
            ws.cell(row=r, column=c, value=rec.get(h, ""))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(EXCEL_HEADERS))}{len(all_rows)+1}"
    widths = [14, 8, 42, 28, 28, 22, 18, 24, 36, 48]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for name in ("招投中标", "项目调度", "项目统一赋码"):
        sub = [x for x in all_rows if x["模型"] == name]
        if not sub:
            continue
        sh = wb.create_sheet(name[:31])
        for c, h in enumerate(EXCEL_HEADERS, 1):
            sh.cell(row=1, column=c, value=h).font = header_font
        for r, rec in enumerate(sub, 2):
            for c, h in enumerate(EXCEL_HEADERS, 1):
                sh.cell(row=r, column=c, value=rec.get(h, ""))
    wb.save(path)


def write_html(stats: dict[str, Any], path: Path) -> None:
    today = date.today().isoformat()
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>项目全生命周期数据集 — 汇总模型综合报告</title>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.0/dist/mermaid.min.js"></script>
<style>
:root{{--bg:#f1f5f9;--card:#fff;--text:#0f172a;--muted:#64748b;--border:#e2e8f0;--accent:#4338ca;--accent2:#0f766e}}
*{{box-sizing:border-box}}
body{{margin:0;font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--text);line-height:1.6}}
header{{background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;padding:2rem 2.5rem 1.75rem}}
header h1{{margin:0 0 .5rem;font-size:1.65rem;font-weight:700}}
header .meta{{margin:0;opacity:.92;font-size:.9rem;max-width:980px}}
.layout{{display:flex;max-width:1680px;margin:0 auto;gap:0}}
nav.toc{{width:240px;flex-shrink:0;position:sticky;top:0;height:100vh;overflow-y:auto;background:#fff;border-right:1px solid var(--border);padding:1rem .75rem;font-size:.78rem}}
nav.toc a{{display:block;padding:.35rem .5rem;color:#334155;text-decoration:none;border-radius:4px}}
nav.toc a:hover{{background:#f1f5f9;color:var(--accent)}}
nav.toc .grp{{font-weight:700;color:var(--muted);margin:.75rem .5rem .25rem;font-size:.7rem;text-transform:uppercase;letter-spacing:.04em}}
main{{flex:1;min-width:0;padding:1.5rem 2rem 3rem}}
section{{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:1.35rem 1.5rem;margin-bottom:1.25rem;box-shadow:0 1px 3px rgba(15,23,42,.05)}}
h2{{margin:0 0 .85rem;font-size:1.2rem;border-bottom:2px solid var(--border);padding-bottom:.45rem}}
h3{{margin:1.1rem 0 .5rem;font-size:1rem;color:#334155}}
.note,.warn,.ok{{padding:.7rem 1rem;font-size:.86rem;border-radius:0 8px 8px 0;margin:.65rem 0}}
.note{{background:#eff6ff;border-left:4px solid #3b82f6}}
.ok{{background:#f0fdf4;border-left:4px solid #10b981}}
.stats{{display:flex;flex-wrap:wrap;gap:.65rem;margin:.75rem 0}}
.stat{{background:#f8fafc;border:1px solid var(--border);border-radius:8px;padding:.55rem .9rem;font-size:.82rem;min-width:110px}}
.stat b{{display:block;font-size:1.25rem;color:var(--accent)}}
table{{width:100%;border-collapse:collapse;font-size:.8rem;margin:.5rem 0}}
th,td{{border:1px solid var(--border);padding:.4rem .55rem;text-align:left;vertical-align:top}}
th{{background:#f1f5f9;font-weight:600}}
tr:nth-child(even){{background:#fafbfc}}
code{{background:#f1f5f9;padding:.12em .35em;border-radius:3px;font-size:.78em;font-family:Consolas,monospace}}
.diagram-wrap{{overflow:auto;padding:.7rem;background:#fafbfc;border-radius:8px;border:1px solid var(--border);margin:.75rem 0}}
.file-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:.65rem;margin-top:.75rem}}
.file-card{{border:1px solid var(--border);border-radius:8px;padding:.75rem;font-size:.8rem;background:#fafbfc}}
.file-card a{{color:#1e40af;font-weight:600;text-decoration:none}}
.file-card .desc{{color:var(--muted);margin-top:.25rem;font-size:.75rem}}
.badge{{display:inline-block;padding:.12em .5em;border-radius:4px;font-size:.68rem;font-weight:600}}
.b-bid{{background:#dbeafe;color:#1e40af}}.b-disp{{background:#ffedd5;color:#9a3412}}.b-fuma{{background:#d1fae5;color:#065f46}}
.model-block{{margin:1rem 0 1.25rem;border:1px solid var(--border);border-radius:10px;overflow:hidden;background:#fafbfc}}
.model-block-head{{display:flex;align-items:center;flex-wrap:wrap;gap:.5rem .65rem;padding:.65rem 1rem;font-size:.88rem;font-weight:600;border-bottom:1px solid var(--border)}}
.model-block-bid .model-block-head{{background:#eff6ff;border-left:4px solid #1e40af}}
.model-block-disp .model-block-head{{background:#fff7ed;border-left:4px solid #c2410c}}
.model-block-fuma .model-block-head{{background:#ecfdf5;border-left:4px solid #047857}}
.model-block-ref .model-block-head{{background:#f8fafc;border-left:4px solid #64748b}}
.model-block-dir{{margin-left:auto;font-size:.75rem;color:var(--muted);font-weight:400;font-family:Consolas,monospace}}
.model-block .file-grid{{margin:0;padding:.85rem;background:#fff}}
.model-block-summary{{margin-top:.25rem}}
.dw-url{{font-family:Consolas,monospace;font-size:.82rem;word-break:break-all}}
footer{{text-align:center;color:var(--muted);font-size:.75rem;padding:1.5rem}}
</style>
</head>
<body>
<header>
  <h1>项目全生命周期数据集 — 汇总模型综合报告</h1>
  <p class="meta">
    覆盖模型：<strong>招投中标</strong> · <strong>项目调度</strong> · <strong>项目统一赋码</strong>（不含投贷联动独立模型）<br/>
    数据源：{SRC_GGJY}（GGJY）· {SRC_ZDK}（ZDK_SC）· 生成日期 {today}
  </p>
</header>
<div class="layout">
<nav class="toc">
  <div class="grp">概览</div>
  <a href="#overview">1. 整体现状</a>
  <a href="#models">2. 三模型一览</a>
  <a href="#dw-path" style="padding-left:1.1rem">2.2 数仓落库路径</a>
  <a href="#keys">3. 跨域关联键</a>
  <a href="#lineage">4. 全局血缘</a>
  <div class="grp">交付</div>
  <a href="#excel">5. Excel 表结构</a>
  <a href="#files">6. 子模型报告与产物</a>
</nav>
<main>
<section id="overview">
  <h2>1. 整体现状</h2>
  <div class="ok">本报告合并三子域模型交付物，形成项目全生命周期数据集统一视图；Excel 表结构清单中<strong>源表/源字段均追溯至 SRC 业务库</strong>（不出现 <code>ods_tdld_*</code> 作为源）。本目录可整体打包分发：<code>01-招投中标</code> · <code>02-项目调度</code> · <code>03-项目统一赋码</code> · <code>04-参考-投贷联动</code>，从本页链接均可离线打开。</div>
  <div class="stats">
    <div class="stat"><b>3</b> 业务模型</div>
    <div class="stat"><b>{stats['ods_tables']}</b> 张 ODS 表</div>
    <div class="stat"><b>{stats['dwd_tables']}</b> 张 DWD 宽表/视图</div>
    <div class="stat"><b>{stats['field_rows']:,}</b> 条字段明细（Excel）</div>
    <div class="stat"><b>2</b> 源系统</div>
  </div>
</section>
<section id="models">
  <h2>2. 三模型一览</h2>
  <table>
    <thead><tr><th>模型</th><th>生命周期</th><th>源系统</th><th>ODS</th><th>DWD</th><th>说明</th></tr></thead>
    <tbody>
      <tr>
        <td><span class="badge b-bid">招投中标</span></td>
        <td>立项审批 → 招投中标</td>
        <td>{SRC_GGJY}<br/><code>DS-20260413-0C11638D</code></td>
        <td>41 + 码表</td>
        <td>6 宽表</td>
        <td>CG 贴源 + 六阶段宽表（含投标报名 tbxxkb）</td>
      </tr>
      <tr>
        <td><span class="badge b-disp">项目调度</span></td>
        <td>建设实施 → 项目调度</td>
        <td>{SRC_ZDK}<br/><code>DS-20260403-B4160994</code></td>
        <td>9 + 码表</td>
        <td>2 宽表</td>
        <td>重大 + 大中型双主体；当前/历史合并</td>
      </tr>
      <tr>
        <td><span class="badge b-fuma">项目统一赋码</span></td>
        <td>前期谋划 → 统一赋码</td>
        <td>{SRC_ZDK}</td>
        <td>复用 tdld 贴源</td>
        <td>3 VIEW</td>
        <td>赋码主表 + 省重点/大中型项目宽表（复用 tdld 加工，对外 xmqsmzq 命名）</td>
      </tr>
    </tbody>
  </table>
  <h3>2.1 DWD 表清单</h3>
  <table>
    <thead><tr><th>模型</th><th>表英文名</th><th>中文名</th><th>颗粒度/驱动键</th></tr></thead>
    <tbody>
      <tr><td>招投中标</td><td><code>dwd_xmqsmzq_xmbdjbxxb</code></td><td>项目标段基本信息表</td><td>biaoduanguid</td></tr>
      <tr><td>招投中标</td><td><code>dwd_xmqsmzq_zbggwjxxkb</code></td><td>招标公告文件宽表</td><td>biaoduanguid</td></tr>
      <tr><td>招投中标</td><td><code>dwd_xmqsmzq_tbxxkb</code></td><td>投标报名宽表</td><td>biaoduanguid + danweiguid</td></tr>
      <tr><td>招投中标</td><td><code>dwd_xmqsmzq_kpbjgxxkb</code></td><td>开评标结果宽表</td><td>biaoduanguid</td></tr>
      <tr><td>招投中标</td><td><code>dwd_xmqsmzq_zbgsmxkb</code></td><td>中标公示明细宽表</td><td>biaoduanguid（最新明细）</td></tr>
      <tr><td>招投中标</td><td><code>dwd_xmqsmzq_zbtzsjgkb</code></td><td>中标通知书结果宽表</td><td>biaoduanguid + danweiguid</td></tr>
      <tr><td>项目调度</td><td><code>dwd_xmqsmzq_zdxmddxxkb</code></td><td>重大项目调度信息宽表</td><td>project_id + dispatch_period_no</td></tr>
      <tr><td>项目调度</td><td><code>dwd_xmqsmzq_dzxxmddxxkb</code></td><td>大中型项目调度信息宽表</td><td>project_id + dispatch_period_no</td></tr>
      <tr><td>项目统一赋码</td><td><code>dwd_xmqsmzq_xmtyfmxxb</code></td><td>项目统一赋码信息表</td><td>SEQ_ID / PROJECT_CODE</td></tr>
      <tr><td>项目统一赋码</td><td><code>dwd_xmqsmzq_szdxmxxkb</code></td><td>省重点项目信息宽表</td><td>储备项目 × 最新省重点记录</td></tr>
      <tr><td>项目统一赋码</td><td><code>dwd_xmqsmzq_sdzxxmxxkb</code></td><td>省大中型项目信息宽表</td><td>省大中型计划 × 赋码/资金/调度</td></tr>
    </tbody>
  </table>
  <h3 id="dw-path">2.2 数仓落库路径</h3>
  <p style="font-size:.88rem;margin:.35rem 0 .65rem">三模型 DWD 宽表/视图均落库于主题数仓 <strong>Proj_Theme</strong>，统一 schema 为 <code>dwd</code>，表名前缀 <code>dwd_xmqsmzq_</code>。</p>
  <table>
    <thead><tr><th>项</th><th>值</th></tr></thead>
    <tbody>
      <tr><td>数仓 URL（JDBC）</td><td class="dw-url"><code>{DW_JDBC}</code></td></tr>
      <tr><td>模型表（schema + 通配）</td><td><code>{DW_MODEL_TABLES}</code></td></tr>
      <tr><td>连接说明</td><td>PostgreSQL · 主机 <code>10.8.173.4</code> · 端口 <code>11001</code> · 数据库 <code>Proj_Theme</code></td></tr>
    </tbody>
  </table>
  <h3 style="margin-top:1rem">2.3 模型表全路径（11 张 DWD）</h3>
  <table>
    <thead><tr><th>模型</th><th>全路径（schema.table）</th><th>中文名</th></tr></thead>
    <tbody>
      <tr><td><span class="badge b-bid">招投中标</span></td><td><code>dwd.dwd_xmqsmzq_xmbdjbxxb</code></td><td>项目标段基本信息表</td></tr>
      <tr><td><span class="badge b-bid">招投中标</span></td><td><code>dwd.dwd_xmqsmzq_zbggwjxxkb</code></td><td>招标公告文件宽表</td></tr>
      <tr><td><span class="badge b-bid">招投中标</span></td><td><code>dwd.dwd_xmqsmzq_tbxxkb</code></td><td>投标报名宽表</td></tr>
      <tr><td><span class="badge b-bid">招投中标</span></td><td><code>dwd.dwd_xmqsmzq_kpbjgxxkb</code></td><td>开评标结果宽表</td></tr>
      <tr><td><span class="badge b-bid">招投中标</span></td><td><code>dwd.dwd_xmqsmzq_zbgsmxkb</code></td><td>中标公示明细宽表</td></tr>
      <tr><td><span class="badge b-bid">招投中标</span></td><td><code>dwd.dwd_xmqsmzq_zbtzsjgkb</code></td><td>中标通知书结果宽表</td></tr>
      <tr><td><span class="badge b-disp">项目调度</span></td><td><code>dwd.dwd_xmqsmzq_zdxmddxxkb</code></td><td>重大项目调度信息宽表</td></tr>
      <tr><td><span class="badge b-disp">项目调度</span></td><td><code>dwd.dwd_xmqsmzq_dzxxmddxxkb</code></td><td>大中型项目调度信息宽表</td></tr>
      <tr><td><span class="badge b-fuma">项目统一赋码</span></td><td><code>dwd.dwd_xmqsmzq_xmtyfmxxb</code></td><td>项目统一赋码信息表（VIEW）</td></tr>
      <tr><td><span class="badge b-fuma">项目统一赋码</span></td><td><code>dwd.dwd_xmqsmzq_szdxmxxkb</code></td><td>省重点项目信息宽表（VIEW）</td></tr>
      <tr><td><span class="badge b-fuma">项目统一赋码</span></td><td><code>dwd.dwd_xmqsmzq_sdzxxmxxkb</code></td><td>省大中型项目信息宽表（VIEW）</td></tr>
    </tbody>
  </table>
  <div class="note">ODS 贴源表位于 <code>ods.ods_xmqsmzq_*</code>（同库）；本汇总以 DWD 模型表为对外服务层。赋码三表为 VIEW，查询路径仍为 <code>dwd.dwd_xmqsmzq_*</code>。</div>
</section>
<section id="keys">
  <h2>3. 跨域关联键</h2>
  <table>
    <thead><tr><th>关联键</th><th>招投中标</th><th>项目调度</th><th>项目统一赋码</th></tr></thead>
    <tbody>
      <tr><td><code>project_code</code></td><td>cg_projectinfo.investprojectcode</td><td>计划表 PROJECT_CODE</td><td>DC_PROJECT.PROJECT_CODE</td></tr>
      <tr><td><code>source_project_id</code></td><td>—</td><td>储备库 ID</td><td>宽表 SOURCE_PROJECT_ID ↔ 储备 BASE_PROJECT_ID</td></tr>
      <tr><td><code>biaoduanguid</code></td><td>标段主键（六张宽表）</td><td>—</td><td>—</td></tr>
      <tr><td><code>project_id</code></td><td>—</td><td>计划表 ID（重大/大中型）</td><td>宽表 project_id（计划侧）</td></tr>
    </tbody>
  </table>
</section>
<section id="lineage">
  <h2>4. 全局血缘（逻辑分层）</h2>
  <div class="diagram-wrap">
    <pre class="mermaid">
flowchart TB
  subgraph GGJY["发改-公共资源交易中心 GGJY"]
    CG["cg_* 招投中标源表"]
  end
  subgraph ZDK["发改-重大项目调度 ZDK_SC"]
    COM["COM_* 调度/计划源表"]
    DC["DC_PROJECT 赋码源表"]
  end
  subgraph ODS["ods.ods_xmqsmzq_*"]
    O1["招投 41 张贴源"]
    O2["调度 9 张贴源"]
    OM["码表 mapping"]
  end
  subgraph DWD["dwd.dwd_xmqsmzq_*"]
    B["招投 6 宽表"]
    D["调度 2 宽表"]
    F["赋码 3 VIEW"]
  end
  CG --> O1 --> B
  COM --> O2 --> D
  DC --> F
  COM --> F
  OM --> B
  OM --> D
    </pre>
  </div>
  <div class="note">赋码三表对外命名 <code>dwd_xmqsmzq_*</code>，底层复用投贷联动加工结果；Excel 源字段列仍追溯 <code>ZDK_SC.*</code> 真实业务表。</div>
</section>
<section id="excel">
  <h2>5. Excel 模型数据表结构</h2>
  <p>文件：<a href="./项目全生命周期数据集-模型数据表结构.xlsx"><code>项目全生命周期数据集-模型数据表结构.xlsx</code></a></p>
  <table>
    <thead><tr><th>列名</th><th>说明</th></tr></thead>
    <tbody>
      <tr><td>模型</td><td>招投中标 / 项目调度 / 项目统一赋码</td></tr>
      <tr><td>层级</td><td>ODS 或 DWD</td></tr>
      <tr><td>表英文名 / 表中文名</td><td>目标库表</td></tr>
      <tr><td>字段英文名 / 字段中文名 / 数据类型</td><td>列级元数据</td></tr>
      <tr><td>源系统 / 源表 / 源字段/取值规则</td><td>追溯 SRC（禁止 ods_tdld_* 作为源表）</td></tr>
    </tbody>
  </table>
  <p>各模型字段行数：招投中标 {stats['bid_rows']:,} · 项目调度 {stats['dispatch_rows']:,} · 项目统一赋码 {stats['fuma_rows']:,}</p>
</section>
<section id="files">
  <h2>6. 子模型报告与产物</h2>
  <p style="font-size:.86rem;color:var(--muted);margin:0 0 .85rem">按三个子模型分类展示；点击文件名可在本机离线打开（需与汇总报告位于同一打包目录）。</p>

  <div class="model-block model-block-bid">
    <div class="model-block-head">
      <span class="badge b-bid">招投中标</span>
      <span>立项审批 → 招投中标 · 6 张 DWD 宽表</span>
      <span class="model-block-dir">01-招投中标/</span>
    </div>
    <div class="file-grid">
      <div class="file-card"><a href="01-招投中标/项目全生命周期数据集-招投中标模型-综合报告.html">综合报告</a><div class="desc">6 DWD + 41 ODS + 加工 SQL · HTML</div></div>
      <div class="file-card"><a href="01-招投中标/项目全生命周期-招投中标模型-物理模型设计.md">物理模型设计</a><div class="desc">ODS/DWD 清单、字段域、加工约束</div></div>
      <div class="file-card"><a href="01-招投中标/项目全生命周期-招投中标模型-DWD物理模型DDL.sql">DWD 物理模型 DDL</a><div class="desc">6 张宽表 CREATE TABLE</div></div>
      <div class="file-card"><a href="01-招投中标/项目全生命周期-招投中标模型-加工规则.sql">加工规则 SQL</a><div class="desc">ODS 贴源 + 码表 + DWD INSERT</div></div>
      <div class="file-card"><a href="01-招投中标/项目全生命周期-招投中标模型-ER与血缘.html">ER 与血缘</a><div class="desc">ODS→DWD 交互图</div></div>
      <div class="file-card"><a href="01-招投中标/公共资源交易中心-招投中标关键表ER分析.html">源库关键表 ER 分析</a><div class="desc">GGJY 源表 P0/P1/P2</div></div>
    </div>
  </div>

  <div class="model-block model-block-disp">
    <div class="model-block-head">
      <span class="badge b-disp">项目调度</span>
      <span>建设实施 → 项目调度 · 2 张 DWD 宽表</span>
      <span class="model-block-dir">02-项目调度/</span>
    </div>
    <div class="file-grid">
      <div class="file-card"><a href="02-项目调度/项目全生命周期数据集-项目调度模型-综合报告.html">综合报告</a><div class="desc">重大 + 大中型双主体 · HTML</div></div>
      <div class="file-card"><a href="02-项目调度/项目全生命周期-项目调度模型-物理模型设计.md">物理模型设计</a><div class="desc">ODS 9 张 + DWD 2 张</div></div>
      <div class="file-card"><a href="02-项目调度/项目全生命周期-项目调度模型-物理模型DDL.sql">ODS + DWD 物理模型 DDL</a><div class="desc">码表 + 贴源 + 宽表</div></div>
      <div class="file-card"><a href="02-项目调度/项目全生命周期-项目调度模型-加工规则.sql">加工规则 SQL</a><div class="desc">§1 贴源 · §2 DWD · §3 校验</div></div>
      <div class="file-card"><a href="02-项目调度/项目全生命周期-项目调度模型-ER与血缘.html">ER 与血缘</a><div class="desc">SRC/ODS/DWD 交互图</div></div>
      <div class="file-card"><a href="02-项目调度/项目全生命周期-项目调度模型-模型表数据抽取更新策略.md">抽取更新策略</a><div class="desc">SRC 复核 + ODS/DWD 加载策略</div></div>
    </div>
  </div>

  <div class="model-block model-block-fuma">
    <div class="model-block-head">
      <span class="badge b-fuma">项目统一赋码</span>
      <span>前期谋划 → 统一赋码 · 3 张 DWD VIEW</span>
      <span class="model-block-dir">03-项目统一赋码/</span>
    </div>
    <div class="file-grid">
      <div class="file-card"><a href="03-项目统一赋码/项目全生命周期数据集-项目统一赋码模型-综合报告.html">综合报告</a><div class="desc">赋码主表 + 省重点/大中型宽表 · HTML</div></div>
      <div class="file-card"><a href="03-项目统一赋码/项目统一赋码-数据源表清单分析.md">源表探查分析</a><div class="desc">DC_PROJECT 等赋码相关表清单</div></div>
      <div class="file-card"><a href="03-项目统一赋码/data/fuma_tables_detail.json">fuma_tables_detail.json</a><div class="desc">DC_PROJECT 字段质量明细</div></div>
    </div>
  </div>

  <div class="model-block model-block-ref model-block-summary">
    <div class="model-block-head">
      <span>汇总与参考</span>
      <span style="font-weight:400;color:var(--muted)">跨模型 Excel · 赋码宽表复用参考</span>
    </div>
    <div class="file-grid">
      <div class="file-card"><a href="./项目全生命周期数据集-模型数据表结构.xlsx">模型数据表结构（Excel）</a><div class="desc">三模型全量字段清单 · {stats['field_rows']:,} 行</div></div>
      <div class="file-card"><a href="04-参考-投贷联动/投贷联动数据集-ER与血缘图谱.html">投贷联动 ER 与血缘（HTML）</a><div class="desc">szdxmxxkb / sdzxxmxxkb 加工参考</div></div>
      <div class="file-card"><a href="04-参考-投贷联动/投贷联动数据集-ER与血缘图谱.md">投贷联动 ER 与血缘（Markdown）</a><div class="desc">同上 · 文本版</div></div>
    </div>
  </div>
</section>
</main>
</div>
<footer>项目全生命周期数据集 · 汇总报告 · {today}</footer>
<script>mermaid.initialize({{startOnLoad:true, theme:'neutral'}});</script>
</body>
</html>"""
    path.write_text(html, encoding="utf-8")


def main() -> None:
    bid_probe = ROOT / "output" / "AI_ASK" / "_cg_bid_probe_export.json"
    bid_ddl = ROOT / "output" / "AI_ASK" / "项目全生命周期-招投中标模型-DWD物理模型DDL.sql"
    bid_audit = ROOT / "output" / "AI_ASK" / "config" / "dwd_ddl_type_audit.md"
    dispatch_ddl = ROOT / "output" / "xmqsmzq-dispatch" / "项目全生命周期-项目调度模型-物理模型DDL.sql"
    fuma_json = OUT_DIR / "03-项目统一赋码" / "data" / "fuma_tables_detail.json"
    tdld_sql = ROOT / "99_BACKUP" / "投贷联动数据集-加工规则.sql"

    bid_ods = build_bid_ods_rows(bid_probe)
    bid_dwd = build_bid_dwd_rows(bid_ddl, bid_audit)
    dispatch = build_dispatch_rows(dispatch_ddl)
    fuma = build_projectinfo_rows(fuma_json, tdld_sql)
    all_rows = bid_ods + bid_dwd + dispatch + fuma

    # sanity: no ods_tdld in src_table
    bad = [r for r in all_rows if "ods_tdld" in (r.get("源表") or "").lower()]
    if bad:
        raise RuntimeError(f"Found {len(bad)} rows with ods_tdld in 源表")

    xlsx_path = OUT_DIR / "项目全生命周期数据集-模型数据表结构.xlsx"
    html_path = OUT_DIR / "项目全生命周期数据集-汇总模型综合报告.html"
    write_excel(all_rows, xlsx_path)

    ods_tables = len({r["表英文名"] for r in all_rows if r["层级"] == "ODS"})
    dwd_tables = len({r["表英文名"] for r in all_rows if r["层级"] == "DWD"})
    stats = {
        "ods_tables": ods_tables,
        "dwd_tables": dwd_tables,
        "field_rows": len(all_rows),
        "bid_rows": len(bid_ods) + len(bid_dwd),
        "dispatch_rows": len(dispatch),
        "fuma_rows": len(fuma),
    }
    write_html(stats, html_path)
    print(f"Excel: {xlsx_path} ({len(all_rows)} rows)")
    print(f"HTML:  {html_path}")
    print(f"ODS tables: {ods_tables}, DWD tables: {dwd_tables}")


if __name__ == "__main__":
    main()
