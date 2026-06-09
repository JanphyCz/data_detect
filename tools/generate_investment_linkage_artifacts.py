import argparse
import hashlib
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


LEVEL_ORDER = ["ods", "dwd"]
LEVEL_DESC = {
    "ods": "ODS（原始层）",
    "dwd": "DWD（明细层）",
}
LEVEL_COLORS = {
    "ods": "2F80ED",
    "dwd": "27AE60",
}
CATEGORY_COLORS = {
    "基础数据表": "8ECAE6",
    "业务数据表": "90BE6D",
}


def clean(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


def normalize_pg_type(field_name, field_cn, pg_type):
    t = clean(pg_type).lower()
    if t:
        t = t.replace("string", "varchar")
        t = re.sub(r"\s+", "", t)
        if t in {"decimal", "numeric"}:
            return "numeric(18,4)"
        if t == "varchar":
            return "varchar(200)"
        if t == "datetime":
            return "timestamp"
        return t

    text = f"{field_name} {field_cn}".lower()
    if any(k in text for k in ["amount", "price", "fee", "rate", "score", "ratio", "金额", "价格", "费用", "比例", "得分", "率"]):
        return "numeric(18,4)"
    if any(k in text for k in ["count", "num", "total", "数量", "次数", "家数", "个数"]):
        return "integer"
    if any(k in text for k in ["date", "time", "日期", "时间"]):
        return "timestamp"
    if any(k in text for k in ["flag", "is_", "是否"]):
        return "boolean"
    if any(k in text for k in ["desc", "remark", "reason", "content", "说明", "描述", "原因", "备注"]):
        return "text"
    if any(k in text for k in ["id", "code", "no", "编号", "代码", "标识"]):
        return "varchar(100)"
    return "varchar(200)"


def load_concept(path):
    df = pd.read_excel(path)
    df = df.iloc[:, :9].copy()
    df.columns = ["level", "category", "table_code", "table_cn", "field_code", "field_cn", "pg_type", "source_system", "source_table"]
    for col in df.columns:
        df[col] = df[col].map(clean)
    df = df[df["table_code"] != ""].copy()
    df["pg_type"] = df.apply(lambda r: normalize_pg_type(r["field_code"], r["field_cn"], r["pg_type"]), axis=1)
    df["source_system"] = df["source_system"].replace("", "概念模型未提供")
    df["source_table"] = df["source_table"].replace("", "概念模型未提供")
    return df


def level_key(level):
    return LEVEL_ORDER.index(level) if level in LEVEL_ORDER else len(LEVEL_ORDER)


def stable_key(*parts):
    raw = "|".join(parts).encode("utf-8")
    return "tbl_" + hashlib.sha1(raw).hexdigest()[:16]


def build_rows(df):
    rows = []
    for r in df.to_dict("records"):
        rows.append({
            "level": r["level"],
            "category": r["category"],
            "table_code": r["table_code"],
            "table_cn": r["table_cn"],
            "field_code": r["field_code"],
            "field_cn": r["field_cn"],
            "pg_type": r["pg_type"],
            "source_system": r["source_system"],
            "source_table": r["source_table"],
        })
    rows.sort(key=lambda r: (level_key(r["level"]), r["category"], r["table_code"], r["field_code"]))
    return rows


def group_rows(rows):
    tree = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for r in rows:
        tree[r["level"]][r["category"]][(r["table_code"], r["table_cn"])].append(r)
    return tree


def write_excel(rows, out_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "逻辑模型表结构"
    headers = ["层级", "模型数据表分类", "信息表（英文）", "信息表（中文）", "字段名称", "字段中文注释", "字段类型与长度", "源系统", "源表"]
    ws.append(headers)
    thin = Side(style="thin", color="D9E2F3")
    for cell in ws[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    for r in rows:
        ws.append([r["level"], r["category"], r["table_code"], r["table_cn"], r["field_code"], r["field_cn"], r["pg_type"], r["source_system"], r["source_table"]])
    for row in ws.iter_rows(min_row=2):
        level = row[0].value
        row[0].fill = PatternFill("solid", fgColor=LEVEL_COLORS.get(level, "BDBDBD"))
        row[0].font = Font(color="FFFFFF", bold=True)
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    widths = [10, 18, 34, 30, 36, 30, 18, 26, 34]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    ws2 = wb.create_sheet("表清单")
    ws2.append(["层级", "模型数据表分类", "信息表（英文）", "信息表（中文）", "字段数", "源系统数", "源表数"])
    summary = defaultdict(lambda: {"fields": 0, "systems": set(), "sources": set()})
    for r in rows:
        key = (r["level"], r["category"], r["table_code"], r["table_cn"])
        summary[key]["fields"] += 1
        summary[key]["systems"].add(r["source_system"])
        summary[key]["sources"].add(r["source_table"])
    for key in sorted(summary.keys(), key=lambda k: (level_key(k[0]), k[1], k[2])):
        ws2.append([key[0], key[1], key[2], key[3], summary[key]["fields"], len(summary[key]["systems"]), len(summary[key]["sources"])])
    for cell in ws2[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="5B9BD5")
    for i, w in enumerate([10, 18, 34, 30, 10, 10, 10], 1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    ws3 = wb.create_sheet("模型分层摘要")
    ws3.append(["层级", "模型数据表分类", "表数", "字段数"])
    grouped = defaultdict(lambda: {"tables": set(), "fields": 0})
    for r in rows:
        grouped[(r["level"], r["category"])]["tables"].add(r["table_code"])
        grouped[(r["level"], r["category"])]["fields"] += 1
    for key in sorted(grouped.keys(), key=lambda k: (level_key(k[0]), k[1])):
        ws3.append([key[0], key[1], len(grouped[key]["tables"]), grouped[key]["fields"]])
    for cell in ws3[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="70AD47")
    for i, w in enumerate([10, 18, 10, 10], 1):
        ws3.column_dimensions[get_column_letter(i)].width = w

    wb.save(out_path)


def write_xmind(rows, out_path):
    tree = group_rows(rows)
    content = [
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
        '<xmap-content xmlns="urn:xmind:xmap:xmlns:content:2.0" version="2.0">',
        '<sheet id="sheet-1"><title>投贷联动场景逻辑模型</title>',
        '<topic id="root"><title>投贷联动场景逻辑模型</title><children><topics type="attached">',
    ]
    idx = 0
    for level in sorted(tree.keys(), key=level_key):
        idx += 1
        content.append(f'<topic id="level-{idx}"><title>{xml_escape(LEVEL_DESC.get(level, level.upper()))}</title><children><topics type="attached">')
        for category, tables in sorted(tree[level].items()):
            idx += 1
            content.append(f'<topic id="cat-{idx}"><title>{xml_escape(category)}</title><children><topics type="attached">')
            for (table_code, table_cn), fields in sorted(tables.items()):
                idx += 1
                content.append(f'<topic id="table-{idx}"><title>{xml_escape(table_cn)} / {xml_escape(table_code)}（{len(fields)}字段）</title><children><topics type="attached">')
                for f in fields[:12]:
                    idx += 1
                    content.append(f'<topic id="field-{idx}"><title>{xml_escape(f["field_code"])} / {xml_escape(f["field_cn"])} / {xml_escape(f["pg_type"])}</title></topic>')
                if len(fields) > 12:
                    idx += 1
                    content.append(f'<topic id="more-{idx}"><title>其余 {len(fields) - 12} 个字段见Excel</title></topic>')
                content.append('</topics></children></topic>')
            content.append('</topics></children></topic>')
        content.append('</topics></children></topic>')
    content.append('</topics></children></topic></sheet></xmap-content>')
    manifest_xml = '<?xml version="1.0" encoding="UTF-8"?><manifest xmlns="urn:xmind:xmap:xmlns:manifest:1.0"><file-entry full-path="content.xml" media-type="text/xml"/><file-entry full-path="META-INF/manifest.xml" media-type="text/xml"/></manifest>'
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content.xml", "\n".join(content))
        zf.writestr("META-INF/manifest.xml", manifest_xml)
        zf.writestr("manifest.json", '{"file-entries":{"content.xml":{},"META-INF/manifest.xml":{}}}')


def write_er_mmd(rows, out_path):
    tables = defaultdict(list)
    for r in rows:
        tables[(r["table_code"], r["table_cn"], r["level"], r["category"])].append(r)
    lines = ["erDiagram"]
    lines.append('    INVESTMENT_LINK_MASTER ||--o{ ODS_TZXM_PROJECT_INFO : "project_code"')
    for (code, cn, level, category), fields in sorted(tables.items()):
        if code != "ods_tzxm_project_info":
            lines.append(f'    INVESTMENT_LINK_MASTER ||--o{{ {code.upper()} : "project_code"')
    lines.append("")
    lines.append("    INVESTMENT_LINK_MASTER {")
    lines.append("        varchar(100) project_code PK")
    lines.append("        varchar(200) project_name")
    lines.append("        varchar(200) source_system")
    lines.append("    }")
    for (code, cn, level, category), fields in sorted(tables.items()):
        lines.append(f"    {code.upper()} {{")
        seen = set()
        for f in fields:
            if f["field_code"] in seen:
                continue
            seen.add(f["field_code"])
            t = f["pg_type"].replace(" ", "_")
            comment = f["field_cn"].replace('"', "'")
            lines.append(f'        {t} {f["field_code"]} "{comment}"')
            if len(seen) >= 18:
                lines.append('        text more_fields "其余字段见Excel"')
                break
        lines.append("    }")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def write_er_svg(rows, out_path, include_category=True):
    tree = group_rows(rows)
    levels = sorted(tree.keys(), key=level_key)
    col_w = 410
    left_pad = 40
    top_pad = 170
    level_h = 48
    cat_h = 36
    table_h = 46
    cat_gap = 18
    width = left_pad * 2 + col_w * len(levels)
    master_y = 58
    master_w = 360
    master_x = width / 2 - master_w / 2
    master_cx = master_x + master_w / 2
    master_bottom = master_y + 68
    max_units = 0
    for level in levels:
        units = 0
        for cat, tables in tree[level].items():
            units += cat_h + 10 + len(tables) * (table_h + 10) + cat_gap
        max_units = max(max_units, units)
    height = top_pad + level_h + max_units + 80
    title = "投贷联动场景 ER 总览（含分类）" if include_category else "投贷联动场景 ER 总览"
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#52606d"/></marker></defs>',
        '<rect width="100%" height="100%" fill="#f7f9fc"/>',
        f'<text x="40" y="36" font-family="Microsoft YaHei, Arial" font-size="22" font-weight="700" fill="#102a43">{xml_escape(title)}</text>',
        f'<rect x="{master_x}" y="{master_y}" width="{master_w}" height="68" rx="8" fill="#102a43"/>',
        f'<text x="{master_cx}" y="{master_y + 30}" text-anchor="middle" font-family="Microsoft YaHei, Arial" font-size="16" font-weight="700" fill="white">INVESTMENT_LINK_MASTER</text>',
        f'<text x="{master_cx}" y="{master_y + 54}" text-anchor="middle" font-family="Microsoft YaHei, Arial" font-size="12" fill="#d9e2ec">投贷联动主数据 / project_code</text>',
    ]

    table_positions = []
    layout = []
    for i, level in enumerate(levels):
        x = left_pad + i * col_w
        level_w = col_w - 34
        y = top_pad + level_h + 18
        level_items = []
        for category, tables in sorted(tree[level].items()):
            cat_y = y
            y = cat_y + cat_h + 10
            table_items = []
            for (code, cn), fields in sorted(tables.items()):
                table_x = x + 20
                table_w = level_w - 40
                table_y = y
                table_items.append((code, cn, fields, table_x, table_y, table_w))
                table_positions.append((table_x + table_w / 2, table_y, level))
                y += table_h + 10
            level_items.append((category, cat_y, table_items))
            y += cat_gap
        layout.append((level, x, level_items))

    # Only master-to-table lines.
    for tx, ty, level in table_positions:
        color = "#" + LEVEL_COLORS.get(level, "9fb3c8")
        svg.append(f'<path d="M {master_cx} {master_bottom} C {master_cx} {master_bottom + 24}, {tx} {master_bottom + 24}, {tx} {ty}" fill="none" stroke="{color}" stroke-width="0.75" stroke-opacity="0.42"/>')

    for level, x, level_items in layout:
        color = LEVEL_COLORS.get(level, "777777")
        level_y = top_pad
        level_w = col_w - 34
        display = LEVEL_DESC.get(level, level.upper())
        svg.append(f'<rect x="{x}" y="{level_y}" width="{level_w}" height="{level_h}" rx="8" fill="#{color}"/>')
        svg.append(f'<text x="{x + 16}" y="{level_y + 30}" font-family="Microsoft YaHei, Arial" font-size="17" font-weight="700" fill="white">{xml_escape(display)}</text>')
        for category, cat_y, table_items in level_items:
            if include_category:
                svg.append(f'<rect x="{x}" y="{cat_y}" width="{level_w}" height="{cat_h}" rx="7" fill="#eef5ff" stroke="#{color}" stroke-width="1.2"/>')
                svg.append(f'<text x="{x + 12}" y="{cat_y + 23}" font-family="Microsoft YaHei, Arial" font-size="14" font-weight="700" fill="#243b53">分类：{xml_escape(category)}（{len(table_items)}表）</text>')
            for code, cn, fields, table_x, table_y, table_w in table_items:
                svg.append(f'<rect x="{table_x}" y="{table_y}" width="{table_w}" height="{table_h}" rx="6" fill="white" stroke="#bcccdc"/>')
                svg.append(f'<text x="{table_x + 12}" y="{table_y + 18}" font-family="Microsoft YaHei, Arial" font-size="12" font-weight="700" fill="#243b53">{xml_escape(cn[:24])}</text>')
                svg.append(f'<text x="{table_x + 12}" y="{table_y + 36}" font-family="Consolas, Arial" font-size="10.5" fill="#52606d">{xml_escape(code[:42])}</text>')
    svg.append('</svg>')
    out_path.write_text("\n".join(svg), encoding="utf-8")


def write_business_html(rows, out_path):
    tree = group_rows(rows)
    table_meta = {}
    for level, categories in tree.items():
        for category, tables in categories.items():
            for (table_code, table_cn), fields in tables.items():
                key = stable_key(level, category, table_code, table_cn)
                table_meta[key] = {
                    "level": LEVEL_DESC.get(level, level.upper()),
                    "category": category,
                    "table_code": table_code,
                    "table_cn": table_cn,
                    "fields": fields,
                }
    cards = []
    for level in sorted(tree.keys(), key=level_key):
        categories = tree[level]
        level_tables = sum(len(tables) for tables in categories.values())
        level_fields = sum(len(fields) for tables in categories.values() for fields in tables.values())
        display = LEVEL_DESC.get(level, level.upper())
        cards.append(f'<section class="stage" style="--stage-color: #{LEVEL_COLORS.get(level, "777777")}">')
        cards.append(f'<div class="stage-head"><div><h2>{xml_escape(display)}</h2><p>{level_tables} 张逻辑信息表，{level_fields} 个字段</p></div><span>{xml_escape(display)}</span></div>')
        cards.append('<div class="lanes">')
        for category, tables in sorted(categories.items()):
            cards.append(f'<div class="lane"><h3>{xml_escape(category)}</h3><div class="table-chips">')
            for (table_code, table_cn), fields in sorted(tables.items()):
                key = stable_key(level, category, table_code, table_cn)
                cards.append(f'<button type="button" class="table-chip" data-table-key="{key}" title="查看表结构">{xml_escape(table_cn)}<span>{len(fields)}</span></button>')
            cards.append('</div></div>')
        cards.append('</div></section>')

    model_json = json.dumps(table_meta, ensure_ascii=False, default=str).replace("</", "<\\/")
    level_count = len(set(r["level"] for r in rows))
    category_count = len(set((r["level"], r["category"]) for r in rows))
    table_count = len(set(r["table_code"] for r in rows))
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>投贷联动场景-业务管理视图</title>
<style>
body {{ margin:0; font-family:"Microsoft YaHei", Arial, sans-serif; background:#f6f8fb; color:#1f2933; }}
header {{ background:#102a43; color:white; padding:28px 36px; }}
header h1 {{ margin:0 0 10px; font-size:28px; letter-spacing:0; }}
header p {{ margin:0; color:#d9e2ec; max-width:1120px; line-height:1.7; }}
main {{ padding:26px 36px 40px; }}
.summary {{ display:grid; grid-template-columns:repeat(4,minmax(160px,1fr)); gap:14px; margin-bottom:24px; }}
.metric {{ background:white; border:1px solid #d9e2ec; border-radius:8px; padding:16px; }}
.metric b {{ display:block; font-size:26px; margin-bottom:4px; }}
.metric span {{ color:#52606d; }}
.stage {{ background:white; border-left:8px solid var(--stage-color); border-radius:8px; padding:18px; margin:18px 0; box-shadow:0 1px 3px rgba(16,42,67,.08); }}
.stage-head {{ display:flex; justify-content:space-between; gap:18px; align-items:flex-start; border-bottom:1px solid #e4e7eb; padding-bottom:12px; margin-bottom:14px; }}
.stage-head h2 {{ margin:0 0 6px; font-size:22px; }}
.stage-head p {{ margin:0; color:#52606d; }}
.stage-head span {{ background:var(--stage-color); color:white; border-radius:999px; padding:6px 12px; white-space:nowrap; }}
.lanes {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:12px; }}
.lane {{ border:1px solid #e4e7eb; border-radius:8px; padding:12px; background:#fbfcfe; }}
.lane h3 {{ margin:0 0 10px; font-size:16px; color:#243b53; }}
.table-chips {{ display:flex; flex-wrap:wrap; gap:7px; }}
.table-chip {{ border:1px solid #bcccdc; background:#f8fbff; color:#243b53; border-radius:6px; padding:6px 8px; font:inherit; font-size:13px; cursor:pointer; text-align:left; }}
.table-chip:hover {{ background:#eaf4ff; border-color:#2f80ed; }}
.table-chip span {{ display:inline-block; margin-left:6px; color:#52606d; font-size:11px; }}
.modal-backdrop {{ position:fixed; inset:0; background:rgba(16,42,67,.42); display:none; align-items:center; justify-content:center; padding:28px; z-index:50; }}
.modal-backdrop.open {{ display:flex; }}
.modal {{ width:min(1120px,96vw); max-height:88vh; background:white; border-radius:8px; box-shadow:0 18px 48px rgba(16,42,67,.28); display:flex; flex-direction:column; overflow:hidden; }}
.modal-head {{ padding:16px 18px; background:#102a43; color:white; display:flex; justify-content:space-between; gap:16px; align-items:flex-start; }}
.modal-head h2 {{ margin:0 0 6px; font-size:20px; }}
.modal-head p {{ margin:0; color:#d9e2ec; line-height:1.5; }}
.modal-close {{ border:1px solid rgba(255,255,255,.35); background:transparent; color:white; border-radius:6px; font-size:20px; line-height:1; width:34px; height:34px; cursor:pointer; }}
.modal-body {{ padding:16px 18px 20px; overflow:auto; }}
.meta-grid {{ display:grid; grid-template-columns:repeat(4,minmax(120px,1fr)); gap:10px; margin-bottom:14px; }}
.meta-item {{ border:1px solid #e4e7eb; border-radius:6px; padding:9px; background:#fbfcfe; }}
.meta-item b {{ display:block; color:#52606d; font-size:12px; margin-bottom:4px; }}
.structure-table {{ width:100%; border-collapse:collapse; font-size:13px; }}
.structure-table th, .structure-table td {{ border:1px solid #d9e2ec; padding:8px 9px; text-align:left; vertical-align:top; }}
.structure-table th {{ background:#f0f4f8; color:#243b53; position:sticky; top:0; }}
.structure-table td:nth-child(1), .structure-table td:nth-child(4), .structure-table td:nth-child(5) {{ font-family:Consolas, monospace; color:#102a43; }}
</style>
</head>
<body>
<header><h1>投贷联动场景业务管理视图</h1><p>按“层级 - 模型数据表分类 - 信息表”组织投贷联动场景数据资产，点击信息表可查看字段结构与源系统来源。</p></header>
<main>
<div class="summary">
<div class="metric"><b>{table_count}</b><span>逻辑信息表</span></div>
<div class="metric"><b>{len(rows)}</b><span>逻辑字段</span></div>
<div class="metric"><b>{level_count}</b><span>层级</span></div>
<div class="metric"><b>{category_count}</b><span>模型数据表分类</span></div>
</div>
{''.join(cards)}
</main>
<div class="modal-backdrop" id="tableModal" aria-hidden="true">
  <section class="modal" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
    <div class="modal-head">
      <div><h2 id="modalTitle">表结构</h2><p id="modalSubTitle"></p></div>
      <button class="modal-close" type="button" id="modalClose" aria-label="关闭">×</button>
    </div>
    <div class="modal-body">
      <div class="meta-grid" id="modalMeta"></div>
      <table class="structure-table">
        <thead><tr><th>字段名称</th><th>字段中文注释</th><th>字段类型与长度</th><th>源系统</th><th>源表</th></tr></thead>
        <tbody id="modalFields"></tbody>
      </table>
    </div>
  </section>
</div>
<script>
const TABLE_MODEL = {model_json};
const LABELS = {{ level: '层级', category: '模型数据表分类', fieldCount: '字段数', tableCode: '表英文名', unit: '个' }};
const modal = document.getElementById('tableModal');
const modalTitle = document.getElementById('modalTitle');
const modalSubTitle = document.getElementById('modalSubTitle');
const modalMeta = document.getElementById('modalMeta');
const modalFields = document.getElementById('modalFields');
const closeBtn = document.getElementById('modalClose');
function esc(value) {{
  const text = value == null ? '' : String(value);
  return text.replace(/[&<>"']/g, ch => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[ch]));
}}
function openTable(key) {{
  const item = TABLE_MODEL[key];
  if (!item) return;
  modalTitle.textContent = item.table_cn;
  modalSubTitle.textContent = item.table_code || '';
  modalMeta.innerHTML = [[LABELS.level, item.level], [LABELS.category, item.category], [LABELS.fieldCount, item.fields.length + ' ' + LABELS.unit], [LABELS.tableCode, item.table_code]].map(([k,v]) => `<div class="meta-item"><b>${{esc(k)}}</b><span>${{esc(v)}}</span></div>`).join('');
  modalFields.innerHTML = item.fields.map(f => `<tr><td>${{esc(f.field_code)}}</td><td>${{esc(f.field_cn)}}</td><td>${{esc(f.pg_type)}}</td><td>${{esc(f.source_system)}}</td><td>${{esc(f.source_table)}}</td></tr>`).join('');
  modal.classList.add('open');
  modal.setAttribute('aria-hidden', 'false');
}}
function closeModal() {{
  modal.classList.remove('open');
  modal.setAttribute('aria-hidden', 'true');
}}
document.querySelectorAll('.table-chip').forEach(btn => btn.addEventListener('click', () => openTable(btn.dataset.tableKey)));
closeBtn.addEventListener('click', closeModal);
modal.addEventListener('click', event => {{ if (event.target === modal) closeModal(); }});
document.addEventListener('keydown', event => {{ if (event.key === 'Escape') closeModal(); }});
</script>
</body>
</html>"""
    out_path.write_text(html, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--concept", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    df = load_concept(Path(args.concept))
    rows = build_rows(df)

    paths = {
        "excel": out_dir / "投贷联动场景-逻辑模型表结构.xlsx",
        "xmind": out_dir / "投贷联动场景-逻辑模型.xmind",
        "mmd": out_dir / "投贷联动场景-逻辑模型ER图.mmd",
        "svg": out_dir / "投贷联动场景-逻辑模型ER图.svg",
        "svg_cat": out_dir / "投贷联动场景-逻辑模型ER图-含分类.svg",
        "html": out_dir / "投贷联动场景-业务管理视图.md",
        "json": out_dir / "投贷联动场景-逻辑模型数据.json",
    }
    write_excel(rows, paths["excel"])
    write_xmind(rows, paths["xmind"])
    write_er_mmd(rows, paths["mmd"])
    write_er_svg(rows, paths["svg"], include_category=False)
    write_er_svg(rows, paths["svg_cat"], include_category=True)
    write_business_html(rows, paths["html"])
    paths["json"].write_text(json.dumps({"rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "rows": len(rows),
        "tables": len(set(r["table_code"] for r in rows)),
        "levels": sorted(set(r["level"] for r in rows), key=level_key),
        "categories": sorted(set(r["category"] for r in rows)),
        "outputs": [str(v) for v in paths.values()],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
