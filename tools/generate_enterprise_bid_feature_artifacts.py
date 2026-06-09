import argparse
import hashlib
import json
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


LEVEL_ORDER = ["dwd", "dws", "ads"]
LEVEL_COLORS = {"dwd": "2F80ED", "dws": "27AE60", "ads": "F2994A"}
CATEGORY_COLORS = {
    "基础数据表": "8ECAE6",
    "业务数据表": "90BE6D",
    "分析数据表": "F9C74F",
    "统计数据表": "F8961E",
}


def clean(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


def normalize_pg_type(field_name, field_cn, pg_type):
    t = clean(pg_type).lower()
    if t and t not in {"nan", "none"}:
        t = t.replace("string", "varchar")
        t = re.sub(r"\s+", "", t)
        if t == "varchar":
            return "varchar(200)"
        if t in {"decimal", "numeric"}:
            return "numeric(18,4)"
        if t in {"datetime"}:
            return "timestamp"
        return t

    name = f"{field_name} {field_cn}".lower()
    if any(k in name for k in ["amount", "price", "fee", "rate", "score", "ratio", "金额", "价格", "费用", "比例", "得分", "偏离度", "率"]):
        return "numeric(18,4)"
    if any(k in name for k in ["count", "num", "total", "数量", "次数", "家数", "个数"]):
        return "integer"
    if any(k in name for k in ["date", "time", "日期", "时间"]):
        return "timestamp"
    if any(k in name for k in ["flag", "is_", "是否"]):
        return "boolean"
    if any(k in name for k in ["desc", "remark", "reason", "content", "说明", "描述", "原因", "备注"]):
        return "text"
    if any(k in name for k in ["id", "code", "no", "编号", "代码", "标识"]):
        return "varchar(100)"
    return "varchar(200)"


def load_concept(path):
    df = pd.read_excel(path)
    df = df.iloc[:, :8].copy()
    df.columns = ["level", "category", "table_code", "table_cn", "field_code", "field_cn", "pg_type", "source_table"]
    for col in df.columns:
        df[col] = df[col].map(clean)
    df = df[df["table_code"] != ""].copy()
    df["pg_type"] = df.apply(lambda r: normalize_pg_type(r["field_code"], r["field_cn"], r["pg_type"]), axis=1)
    df["source_table"] = df["source_table"].replace("", "概念模型未提供")
    return df


def level_key(level):
    return LEVEL_ORDER.index(level) if level in LEVEL_ORDER else len(LEVEL_ORDER)


def stable_key(*parts):
    raw = "|".join(parts).encode("utf-8")
    return "tbl_" + hashlib.sha1(raw).hexdigest()[:16]


def build_model(df):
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
            "source_table": r["source_table"],
        })
    rows.sort(key=lambda r: (level_key(r["level"]), r["category"], r["table_code"], r["field_code"]))
    return rows


def write_excel(rows, out_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "逻辑模型表结构"
    headers = ["层级", "模型数据表分类", "信息表（英文）", "信息表（中文）", "字段名称", "字段中文注释", "字段类型与长度", "源表"]
    ws.append(headers)
    thin = Side(style="thin", color="D9E2F3")
    for cell in ws[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    for r in rows:
        ws.append([r["level"], r["category"], r["table_code"], r["table_cn"], r["field_code"], r["field_cn"], r["pg_type"], r["source_table"]])
    for row in ws.iter_rows(min_row=2):
        level = row[0].value
        row[0].fill = PatternFill("solid", fgColor=LEVEL_COLORS.get(level, "BDBDBD"))
        row[0].font = Font(color="FFFFFF", bold=True)
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    widths = [10, 18, 34, 30, 38, 32, 18, 42]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    ws2 = wb.create_sheet("表清单")
    ws2.append(["层级", "模型数据表分类", "信息表（英文）", "信息表（中文）", "字段数", "源表数量"])
    table_groups = defaultdict(list)
    source_groups = defaultdict(set)
    for r in rows:
        key = (r["level"], r["category"], r["table_code"], r["table_cn"])
        table_groups[key].append(r)
        if r["source_table"] and r["source_table"] != "概念模型未提供":
            source_groups[key].add(r["source_table"])
    for key in sorted(table_groups.keys(), key=lambda k: (level_key(k[0]), k[1], k[2])):
        ws2.append([*key, len(table_groups[key]), len(source_groups[key])])
    for cell in ws2[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="5B9BD5")
    for i, w in enumerate([10, 18, 34, 30, 10, 12], 1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    ws3 = wb.create_sheet("模型分层摘要")
    ws3.append(["层级", "模型数据表分类", "表数", "字段数"])
    summary = defaultdict(lambda: {"tables": set(), "fields": 0})
    for r in rows:
        summary[(r["level"], r["category"])]["tables"].add(r["table_code"])
        summary[(r["level"], r["category"])]["fields"] += 1
    for key in sorted(summary.keys(), key=lambda k: (level_key(k[0]), k[1])):
        ws3.append([key[0], key[1], len(summary[key]["tables"]), summary[key]["fields"]])
    for cell in ws3[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="70AD47")
    for i, w in enumerate([10, 18, 10, 10], 1):
        ws3.column_dimensions[get_column_letter(i)].width = w
    wb.save(out_path)


def tree_from_rows(rows):
    tree = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for r in rows:
        tree[r["level"]][r["category"]][(r["table_code"], r["table_cn"])].append(r)
    return tree


def write_xmind(rows, out_path):
    tree = tree_from_rows(rows)
    content = [
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
        '<xmap-content xmlns="urn:xmind:xmap:xmlns:content:2.0" version="2.0">',
        '<sheet id="sheet-1"><title>企业招投标行为特征库逻辑模型</title>',
        '<topic id="root"><title>企业招投标行为特征库逻辑模型</title><children><topics type="attached">',
    ]
    idx = 0
    for level in sorted(tree.keys(), key=level_key):
        idx += 1
        content.append(f'<topic id="level-{idx}"><title>{xml_escape(level)}</title><children><topics type="attached">')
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
    lines.append('    ENTERPRISE_MASTER ||--o{ DWD_ZTBXWTZ_QYJBXXB : "enterprise_id"')
    for (code, cn, level, category), fields in sorted(tables.items()):
        entity = code.upper()
        if code != "dwd_ztbxwtz_qyjbxxb":
            lines.append(f'    ENTERPRISE_MASTER ||--o{{ {entity} : "enterprise_id"')
    lines.append("")
    lines.append("    ENTERPRISE_MASTER {")
    lines.append("        varchar(100) enterprise_id PK")
    lines.append("        varchar(100) enterprise_unified_social_credit_code")
    lines.append("        varchar(200) enterprise_name")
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
    tree = tree_from_rows(rows)
    levels = sorted(tree.keys(), key=level_key)
    col_w = 390
    left_pad = 40
    top_pad = 120
    level_h = 44
    cat_h = 34
    table_h = 46
    cat_gap = 18
    max_units = 0
    for level in levels:
        units = 0
        for category, tables in tree[level].items():
            units += (cat_h + 8 if include_category else 0) + len(tables) * (table_h + 8) + cat_gap
        max_units = max(max_units, units)
    width = left_pad * 2 + col_w * len(levels)
    height = top_pad + level_h + max_units + 70
    master_x = width / 2 - 170
    master_y = 24
    title = "企业招投标行为特征库 ER 总览（含分类）" if include_category else "企业招投标行为特征库 ER 总览"
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#f7f9fc"/>',
        f'<text x="40" y="34" font-family="Microsoft YaHei, Arial" font-size="22" font-weight="700" fill="#102a43">{xml_escape(title)}</text>',
        f'<rect x="{master_x}" y="{master_y}" width="340" height="64" rx="8" fill="#102a43"/>',
        f'<text x="{master_x + 170}" y="{master_y + 28}" text-anchor="middle" font-family="Microsoft YaHei, Arial" font-size="16" font-weight="700" fill="white">ENTERPRISE_MASTER</text>',
        f'<text x="{master_x + 170}" y="{master_y + 50}" text-anchor="middle" font-family="Microsoft YaHei, Arial" font-size="12" fill="#d9e2ec">企业主数据 / enterprise_id</text>',
    ]
    for i, level in enumerate(levels):
        x = left_pad + i * col_w
        color = LEVEL_COLORS.get(level, "777777")
        level_y = top_pad
        center_x = x + (col_w - 30) / 2
        svg.append(f'<line x1="{master_x + 170}" y1="{master_y + 64}" x2="{center_x}" y2="{level_y}" stroke="#bcccdc" stroke-width="1.2"/>')
        svg.append(f'<rect x="{x}" y="{level_y}" width="{col_w - 30}" height="{level_h}" rx="8" fill="#{color}"/>')
        svg.append(f'<text x="{x + 16}" y="{level_y + 28}" font-family="Microsoft YaHei, Arial" font-size="17" font-weight="700" fill="white">{xml_escape(level)}</text>')
        y = level_y + level_h + 16
        for category, tables in sorted(tree[level].items()):
            if include_category:
                svg.append(f'<rect x="{x}" y="{y}" width="{col_w - 30}" height="{cat_h}" rx="7" fill="#eef5ff" stroke="#{color}" stroke-width="1.4"/>')
                svg.append(f'<text x="{x + 12}" y="{y + 23}" font-family="Microsoft YaHei, Arial" font-size="14" font-weight="700" fill="#243b53">分类：{xml_escape(category)}（{len(tables)}表）</text>')
                y += cat_h + 8
            for (table_code, table_cn), fields in sorted(tables.items()):
                svg.append(f'<rect x="{x + 16}" y="{y}" width="{col_w - 62}" height="{table_h}" rx="6" fill="white" stroke="#d9e2ec"/>')
                svg.append(f'<text x="{x + 28}" y="{y + 18}" font-family="Microsoft YaHei, Arial" font-size="12" font-weight="700" fill="#243b53">{xml_escape(table_cn[:24])}</text>')
                svg.append(f'<text x="{x + 28}" y="{y + 36}" font-family="Consolas, Arial" font-size="10.5" fill="#52606d">{xml_escape(table_code[:42])}</text>')
                y += table_h + 8
            y += cat_gap
    svg.append("</svg>")
    out_path.write_text("\n".join(svg), encoding="utf-8")


def write_business_html(rows, out_path):
    tree = tree_from_rows(rows)
    table_meta = {}
    for level, categories in tree.items():
        for category, tables in categories.items():
            for (table_code, table_cn), fields in tables.items():
                key = stable_key(level, category, table_code, table_cn)
                table_meta[key] = {
                    "level": level,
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
        cards.append(f'<section class="stage" style="--stage-color: #{LEVEL_COLORS.get(level, "777777")}">')
        cards.append(f'<div class="stage-head"><div><h2>{xml_escape(level)}</h2><p>{level_tables} 张逻辑信息表，{level_fields} 个字段</p></div><span>{xml_escape(level)}</span></div>')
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
<title>企业招投标行为特征库-业务管理视图</title>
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
.stage-head h2 {{ margin:0 0 6px; font-size:22px; text-transform:uppercase; }}
.stage-head p {{ margin:0; color:#52606d; }}
.stage-head span {{ background:var(--stage-color); color:white; border-radius:999px; padding:6px 12px; white-space:nowrap; text-transform:uppercase; }}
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
.structure-table td:nth-child(1), .structure-table td:nth-child(4) {{ font-family:Consolas, monospace; color:#102a43; }}
@media (max-width:900px) {{ .summary {{ grid-template-columns:1fr 1fr; }} main, header {{ padding-left:18px; padding-right:18px; }} .meta-grid {{ grid-template-columns:1fr 1fr; }} }}
</style>
</head>
<body>
<header><h1>企业招投标行为特征库业务管理视图</h1><p>按“层级 - 模型数据表分类 - 信息表”组织企业招投标行为特征数据资产，点击信息表可查看具体 PostgreSQL 字段设计与源表来源。</p></header>
<main>
<div class="summary">
<div class="metric"><b>{table_count}</b><span>逻辑信息表</span></div>
<div class="metric"><b>{len(rows)}</b><span>逻辑字段</span></div>
<div class="metric"><b>{level_count}</b><span>层级</span></div>
<div class="metric"><b>{category_count}</b><span>模型数据表分类</span></div>
</div>
{''.join(cards)}
</main>
<div class="modal-backdrop" id="tableModal" aria-hidden="true"><section class="modal" role="dialog" aria-modal="true" aria-labelledby="modalTitle"><div class="modal-head"><div><h2 id="modalTitle">表结构</h2><p id="modalSubTitle"></p></div><button class="modal-close" type="button" id="modalClose" aria-label="关闭">×</button></div><div class="modal-body"><div class="meta-grid" id="modalMeta"></div><table class="structure-table"><thead><tr><th>字段名称</th><th>字段中文注释</th><th>字段类型与长度</th><th>源表</th></tr></thead><tbody id="modalFields"></tbody></table></div></section></div>
<script>
const TABLE_MODEL = {model_json};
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
  modalMeta.innerHTML = [['层级', item.level], ['模型数据表分类', item.category], ['字段数', item.fields.length + ' 个'], ['表英文名', item.table_code]].map(([k,v]) => `<div class="meta-item"><b>${{esc(k)}}</b><span>${{esc(v)}}</span></div>`).join('');
  modalFields.innerHTML = item.fields.map(f => `<tr><td>${{esc(f.field_code)}}</td><td>${{esc(f.field_cn)}}</td><td>${{esc(f.pg_type)}}</td><td>${{esc(f.source_table)}}</td></tr>`).join('');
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
</body></html>"""
    out_path.write_text(html, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--concept", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    df = load_concept(Path(args.concept))
    rows = build_model(df)
    paths = {
        "excel": out_dir / "企业招投标行为特征库-逻辑模型表结构.xlsx",
        "xmind": out_dir / "企业招投标行为特征库-逻辑模型.xmind",
        "mmd": out_dir / "企业招投标行为特征库-逻辑模型ER图.mmd",
        "svg": out_dir / "企业招投标行为特征库-逻辑模型ER图.svg",
        "svg_cat": out_dir / "企业招投标行为特征库-逻辑模型ER图-含分类.svg",
        "html": out_dir / "企业招投标行为特征库-业务管理视图.md",
        "json": out_dir / "企业招投标行为特征库-逻辑模型数据.json",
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
