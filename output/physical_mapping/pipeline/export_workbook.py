import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def _write_sheet(wb, title, rows):
    ws = wb.create_sheet(title)
    if not rows:
        ws.append(["无数据"])
        return
    headers = list(rows[0].keys())
    ws.append(headers)
    thin = Side(style="thin", color="D9E2F3")
    for cell in ws[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    for r in rows:
        ws.append([r.get(h, "") for h in headers])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
    for i, h in enumerate(headers, 1):
        width = min(46, max(12, len(str(h)) + 4))
        if any(k in str(h) for k in ["说明", "理由", "依据", "报告", "注释"]):
            width = 42
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def build_scoring_doc_rows(weights, stage_cfg):
    rows = []
    for k, v in (weights.get("table_score") or {}).items():
        rows.append({"类别": "表级权重", "项": k, "值": v})
    for k, v in (weights.get("primary_table") or {}).items():
        rows.append({"类别": "主表裁定", "项": k, "值": v})
    for k, v in (weights.get("field_score") or {}).items():
        rows.append({"类别": "字段级权重", "项": k, "值": v})
    for k, v in (weights.get("distinct") or {}).items():
        rows.append({"类别": "关系distinct", "项": k, "值": v})
    rows.append({
        "类别": "关系数据说明",
        "项": "数据源",
        "值": "datasource_fields_distinct_values；PK侧全量(per_field_limit=0)，FK可采样",
    })
    for stage, cfg in (stage_cfg.get("stage_keywords") or {}).items():
        rows.append({"类别": "阶段映射", "项": stage, "值": json.dumps(cfg, ensure_ascii=False)[:200]})
    return rows


def export_workbook(output_path: Path, outputs: dict, weights, stage_cfg):
    wb = Workbook()
    default = wb.active
    wb.remove(default)
    _write_sheet(wb, "物理模型字段映射", outputs["field_mapping"])
    _write_sheet(wb, "逻辑表候选物理表Top3", outputs["table_candidates"])
    _write_sheet(wb, "字段候选Top3", outputs["field_candidates"])
    _write_sheet(wb, "模型变更建议", outputs.get("model_changes") or [])
    _write_sheet(wb, "现场关系分析", outputs["relationships"])
    _write_sheet(wb, "待复核与风险项", outputs["issues"])
    _write_sheet(wb, "评分口径说明", build_scoring_doc_rows(weights, stage_cfg))
    if outputs.get("primary_meta_rows"):
        _write_sheet(wb, "实体主表裁定", outputs["primary_meta_rows"])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)


def write_summary_and_issues(
    output_dir: Path,
    field_mapping,
    table_candidates,
    issues,
    hubs,
    catalog,
    primary_meta=None,
    model_change_rows=None,
    version_label="v2",
):
    total_fields = len(field_mapping)
    mapped_ok = sum(
        1 for r in field_mapping
        if r.get("推荐映射类型") not in ("待补采字段",) and r.get("模型变更状态") != "删除-待确认"
    )
    high_conf = sum(1 for r in field_mapping if float(r.get("综合置信度") or 0) >= 78)
    on_primary = sum(
        1 for r in field_mapping
        if r.get("推荐物理表名") and r.get("实体主表") and r.get("推荐物理表名") == r.get("实体主表")
    )
    delete_n = sum(1 for r in field_mapping if r.get("模型变更状态") == "删除-待确认")
    supplement_n = sum(1 for r in field_mapping if r.get("模型变更状态") == "补充-待确认")
    if model_change_rows:
        delete_n = max(delete_n, sum(1 for r in model_change_rows if r.get("变更类型") == "删除-待确认" or r.get("模型变更状态") == "删除-待确认"))
        supplement_n = max(supplement_n, sum(1 for r in model_change_rows if r.get("变更类型") == "补充-待确认" or r.get("模型变更状态") == "补充-待确认"))

    summary = {
        "version": version_label,
        "logical_field_count": total_fields,
        "field_mapped_non_pending_ratio": round(mapped_ok / total_fields, 4) if total_fields else 0,
        "field_high_confidence_ratio": round(high_conf / total_fields, 4) if total_fields else 0,
        "primary_table_concentration_ratio": round(on_primary / total_fields, 4) if total_fields else 0,
        "delete_pending_count": delete_n,
        "supplement_pending_count": supplement_n,
        "issue_count": len(issues),
        "p0_issue_count": sum(1 for i in issues if i.get("优先级") == "P0"),
        "physical_table_count": catalog.get("table_count"),
        "hub_tables": hubs,
        "primary_meta_count": len(primary_meta) if isinstance(primary_meta, dict) else 0,
    }
    fname = "物理模型映射-质量摘要.json" if version_label == "v2" else f"物理模型映射-质量摘要-{version_label}.json"
    (output_dir / fname).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    if issues:
        import csv

        path = output_dir / "物理模型映射-待复核清单.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(issues[0].keys()), extrasaction="ignore")
            w.writeheader()
            w.writerows(issues)
    return summary
