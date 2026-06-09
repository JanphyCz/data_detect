"""Generate MVP HTML test report from backend DB and local artifacts."""
from __future__ import annotations

import html
import json
import math
import re
import shutil
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DOC_PARSE = ROOT / "uploads" / "doc_parse"
REPORT_DIR = DOC_PARSE / "mvp_report"
ARTIFACTS = REPORT_DIR / "artifacts"
MD_FILE = DOC_PARSE / "项目全生命周期数据集-非结构化数据-投资项目系统.md"
MVP_DATE = "2026-06-04"
MVP_KEYWORDS = ("测试01", "测试-01")

LIFECYCLE_CODES = [
    "project_filing_notice",
    "feasibility_study_approval",
    "preliminary_design_approval",
    "land_preapproval_location",
    "land_use_planning_permit",
    "construction_planning_permit",
    "construction_drawing_approval",
    "fire_design_review",
    "civil_defense_review",
    "energy_saving_review",
    "construction_permit",
    "completion_acceptance_filing",
    "project_initiation_approval",
]

CATEGORY_BY_CODE = {
    "project_filing_notice": "01_项目备案通知书",
    "feasibility_study_approval": "02_可行性研究报告",
    "preliminary_design_approval": "03_初步设计批复",
    "land_preapproval_location": "04_用地预审与选址意见书",
    "land_use_planning_permit": "05_用地规划许可证",
    "construction_planning_permit": "06_建设工程规划许可证",
    "construction_drawing_approval": "07_施工图设计审批",
    "fire_design_review": "08_建设工程消防设计审查",
    "civil_defense_review": "09_人防审核",
    "energy_saving_review": "10_节能审查",
    "construction_permit": "11_建筑工程施工许可证",
    "completion_acceptance_filing": "12_竣工验收备案表",
    "project_initiation_approval": "13_立项批复",
}

PARSED_FILE_IMPORT = ROOT / "output" / "parsed_file_import"
MAPPING_TABLE = "ods.ods_xmqsmzq_file_proj_mapping"

ODS_TABLE_SUFFIX = {
    "project_filing_notice": "xmbatzs",
    "feasibility_study_approval": "kxxyjbg",
    "preliminary_design_approval": "cbsjpf",
    "land_preapproval_location": "ydysyxzyjs",
    "land_use_planning_permit": "ydghxkz",
    "construction_planning_permit": "jsgcghxkz",
    "construction_drawing_approval": "sgtsjsp",
    "fire_design_review": "jsgcxfsjsc",
    "civil_defense_review": "rfsh",
    "energy_saving_review": "jnsc",
    "construction_permit": "jzgcsgxkz",
    "completion_acceptance_filing": "jgysbab",
    "project_initiation_approval": "lxpf",
}

ATTACHMENT_MATCH_HINTS = {
    "project_filing_notice": "备案通知书 / 项目备案",
    "feasibility_study_approval": "可行性研究 / 可研报告 / 可研批复",
    "preliminary_design_approval": "初步设计",
    "land_preapproval_location": "用地预审 / 选址意见书 / 预审与选址",
    "land_use_planning_permit": "用地规划许可证 / 建设用地规划许可证 / 地字第",
    "construction_planning_permit": "建设工程规划许可证 / 工程规划许可证 / 建字第",
    "construction_drawing_approval": "施工图设计 / 施工图…审批",
    "fire_design_review": "消防设计审查 / 消防设计",
    "civil_defense_review": "人防 / 防空地下室 / 易地建设 / 结建",
    "energy_saving_review": "节能审查 / 节能报告",
    "construction_permit": "建筑工程施工许可证 / 施工许可证",
    "completion_acceptance_filing": "竣工验收备案 / 竣工备案 / 结建义务",
    "project_initiation_approval": "立项…批复 / 立项的批复",
}

PIE_COLORS = [
    "#6366f1", "#8b5cf6", "#a855f7", "#d946ef", "#ec4899",
    "#f97316", "#eab308", "#84cc16", "#22c55e", "#14b8a6",
    "#06b6d4", "#3b82f6", "#64748b",
]

# 无编号名称 → 带编号名称（用于 DB 中的 template_type / category 反查）
_LABEL_BY_SHORT_NAME = {
    v.split("_", 1)[1]: v for v in CATEGORY_BY_CODE.values() if "_" in v
}


def tpl_label(code: str | None = None, name: str | None = None) -> str:
    """返回带 01_ 前缀的模板类型显示名。"""
    if code and code in CATEGORY_BY_CODE:
        return CATEGORY_BY_CODE[code]
    if name:
        if name in _LABEL_BY_SHORT_NAME:
            return _LABEL_BY_SHORT_NAME[name]
        for label in CATEGORY_BY_CODE.values():
            if name == label or name.endswith(label.split("_", 1)[-1]):
                return label
    return name or code or "未知"


def tpl_label_short(code: str | None = None, name: str | None = None, max_len: int = 16) -> str:
    return tpl_label(code, name)[:max_len]


def prefix_batch_name(batch_name: str | None) -> str:
    """为批次/复核任务名称中的模板类型补上编号前缀。"""
    if not batch_name:
        return batch_name or ""
    for label in CATEGORY_BY_CODE.values():
        short = label.split("_", 1)[1]
        if short in batch_name and label not in batch_name:
            return batch_name.replace(short, label, 1)
    return batch_name


def is_mvp_task(name: str | None) -> bool:
    if not name:
        return False
    return any(k in name for k in MVP_KEYWORDS)


def is_mvp_day(dt: datetime | None) -> bool:
    return bool(dt and dt.strftime("%Y-%m-%d") == MVP_DATE)


def parse_md_urls() -> dict[int, tuple[str, list[str]]]:
    content = MD_FILE.read_text(encoding="utf-8")
    out: dict[int, tuple[str, list[str]]] = {}
    idx = name = None
    urls: list[str] = []
    for line in content.splitlines():
        m = re.match(r"^(\d+)\.\s*(.+?)(?:-总计.*)?$", line.strip())
        if m:
            if idx is not None and name and urls:
                out[idx] = (name, urls)
            idx, name = int(m.group(1)), m.group(2).strip()
            urls = []
            continue
        um = re.search(r"https?://[^\s]+", line)
        if um and name:
            urls.append(um.group(0))
    if idx is not None and name and urls:
        out[idx] = (name, urls)
    return out


def rel_href(path: Path) -> str:
    try:
        return path.relative_to(REPORT_DIR).as_posix()
    except ValueError:
        return path.as_posix()


def link(path: Path | None, label: str | None = None) -> str:
    if not path or not path.exists():
        return f'<span class="muted">{html.escape(label or "（缺失）")}</span>'
    text = label or path.name
    return f'<a href="{html.escape(rel_href(path))}" target="_blank">{html.escape(text)}</a>'


def write_json(name: str, data) -> Path:
    p = ARTIFACTS / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def copy_if_exists(src: Path, dest_name: str) -> Path | None:
    if not src.exists():
        return None
    dest = ARTIFACTS / dest_name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest)
    else:
        shutil.copy2(src, dest)
    return dest


def count_fields(extracted: dict) -> tuple[int, int]:
    if not isinstance(extracted, dict):
        return 0, 0
    fields = extracted.get("fields") if "fields" in extracted else extracted
    if not isinstance(fields, dict):
        return 0, 0
    nonempty = sum(1 for v in fields.values() if v not in (None, "", [], {}))
    return len(fields), nonempty


def schema_field_rows(schema: dict) -> list[dict]:
    rows = []
    for group in ("common", "specific"):
        for code, meta in (schema.get(group) or {}).items():
            if not isinstance(meta, dict):
                continue
            aliases = meta.get("aliases") or meta.get("alias") or []
            if isinstance(aliases, str):
                aliases = [aliases]
            rows.append({
                "code": code,
                "label": meta.get("label") or code,
                "group": group,
                "type": meta.get("type") or "string",
                "required": bool(meta.get("required")),
                "aliases": aliases,
            })
    return rows


def bar_chart(items: list[tuple[str, float, str]], max_val: float | None = None, unit: str = "%") -> str:
    if not items:
        return '<p class="muted">暂无数据</p>'
    max_val = max_val or max(v for _, v, _ in items) or 1
    bars = []
    for label, val, color in items:
        pct = min(100, round(val / max_val * 100)) if max_val else 0
        display = f"{val:.0f}{unit}" if unit == "%" else (
            f"{'+' if val >= 0 else ''}{int(val)}{unit}" if unit else f"{int(val)}"
        )
        bars.append(
            f'<div class="bar-row"><span class="bar-label">{html.escape(label)}</span>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{pct}%;background:{color}"></div></div>'
            f'<span class="bar-val">{display}</span></div>'
        )
    return f'<div class="bar-chart">{"".join(bars)}</div>'


def _polar(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def _pie_slice(cx: float, cy: float, r: float, start_deg: float, end_deg: float) -> str:
    if end_deg - start_deg >= 359.999:
        return f"M {cx},{cy} m -{r},0 a {r},{r} 0 1,0 {2 * r},0 a {r},{r} 0 1,0 -{2 * r},0"
    x1, y1 = _polar(cx, cy, r, start_deg)
    x2, y2 = _polar(cx, cy, r, end_deg)
    large = 1 if (end_deg - start_deg) > 180 else 0
    return f"M {cx},{cy} L {x1},{y1} A {r},{r} 0 {large},1 {x2},{y2} Z"


def pie_chart(items: list[tuple[str, float, str]], size: int = 260) -> str:
    if not items:
        return '<p class="muted">暂无数据</p>'
    total = sum(v for _, v, _ in items)
    if total <= 0:
        return '<p class="muted">暂无数据</p>'

    cx = cy = size / 2
    r = size / 2 - 6
    paths: list[str] = []
    legend_items: list[str] = []
    angle = -90.0

    for idx, (label, val, _color) in enumerate(items):
        if val <= 0:
            continue
        color = PIE_COLORS[idx % len(PIE_COLORS)]
        sweep = val / total * 360.0
        if sweep >= 359.999:
            paths.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"/>')
        else:
            end = angle + sweep
            paths.append(
                f'<path d="{_pie_slice(cx, cy, r, angle, end)}" fill="{color}" '
                f'stroke="#fff" stroke-width="1"/>'
            )
            angle = end
        pct = val / total * 100
        legend_items.append(
            f'<div class="pie-legend-item">'
            f'<span class="pie-swatch" style="background:{color}"></span>'
            f'<span class="pie-legend-label">{html.escape(label)}</span>'
            f'<span class="pie-legend-val">{val:,.0f} ({pct:.1f}%)</span>'
            f"</div>"
        )

    svg = (
        f'<svg class="pie-svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
        f'{"".join(paths)}</svg>'
    )
    legend = f'<div class="pie-legend">{"".join(legend_items)}</div>'
    return f'<div class="pie-chart-wrap">{svg}{legend}</div>'


def ods_import_stats(ods_report: dict | None) -> dict | None:
    if not ods_report:
        return None
    templates = ods_report.get("templates") or []
    total_source = sum(int(t.get("source_rows") or 0) for t in templates)
    total_matched = sum(int(t.get("matched") or 0) for t in templates)
    total_skipped = sum(int(t.get("skipped_unmatched") or 0) for t in templates)
    if not total_source:
        return None
    partial_types = [
        t.get("category_label") or tpl_label(t.get("template_code"))
        for t in templates
        if int(t.get("skipped_unmatched") or 0) > 0
    ]
    return {
        "total_source": total_source,
        "total_matched": total_matched,
        "total_skipped": total_skipped,
        "match_rate": total_matched / total_source * 100,
        "partial_types": partial_types,
        "table_count": len(templates),
    }


def status_badge(status: str) -> str:
    s = (status or "").upper()
    cls = {"SUCCESS": "ok", "PARTIAL_SUCCESS": "warn", "FAILED": "fail", "PASS": "ok", "WARN": "warn", "FAIL": "fail"}.get(s, "neutral")
    return f'<span class="badge badge-{cls}">{html.escape(status or "-")}</span>'


def fetch_db():
    from app.main import app
    from app.models import (
        DocAiReviewBatch,
        DocAiReviewResult,
        DocParseBatch,
        DocParseFile,
        DocStructuredFieldResult,
        DocTemplate,
    )

    with app.app_context():
        templates = {
            t.template_code: t.to_dict()
            for t in DocTemplate.query.filter(DocTemplate.template_code.in_(LIFECYCLE_CODES)).all()
        }
        all_templates = {t.template_id: t.to_dict() for t in DocTemplate.query.all()}

        mvp_parse_batches = [
            b for b in DocParseBatch.query.all()
            if is_mvp_day(b.create_time) and is_mvp_task(b.batch_name)
        ]
        mvp_parse_batches.sort(key=lambda b: b.create_time or datetime.min)

        mvp_batch_ids = {b.batch_id for b in mvp_parse_batches}
        mvp_files: list[dict] = []
        files_by_template: dict[str, list] = defaultdict(list)
        file_ids: set[str] = set()

        for b in mvp_parse_batches:
            files = DocParseFile.query.filter_by(batch_id=b.batch_id).order_by(DocParseFile.create_time).all()
            for f in files:
                td = all_templates.get(f.template_id or "", {})
                fd = f.to_dict()
                fd["template_code"] = td.get("template_code", "")
                fd["template_name"] = tpl_label(code=td.get("template_code", ""), name=td.get("template_name") or td.get("category", ""))
                fd["batch_name"] = b.batch_name
                mvp_files.append(fd)
                file_ids.add(f.file_id)
                code = fd.get("template_code") or "unknown"
                if code in LIFECYCLE_CODES:
                    files_by_template[code].append(fd)

        mvp_review_batches_raw = [
            rb for rb in DocAiReviewBatch.query.all()
            if is_mvp_day(rb.create_time) and is_mvp_task(rb.review_name)
        ]
        mvp_review_batches_raw.sort(key=lambda rb: rb.create_time or datetime.min, reverse=True)
        seen_types: set[str] = set()
        mvp_review_batches = []
        for rb in mvp_review_batches_raw:
            key = rb.review_name or rb.review_batch_id
            if key in seen_types:
                continue
            seen_types.add(key)
            mvp_review_batches.append(rb)
        mvp_review_batches.sort(key=lambda rb: rb.create_time or datetime.min)

        review_data = []
        review_by_file: dict[str, dict] = {}
        for rb in mvp_review_batches:
            results = DocAiReviewResult.query.filter_by(review_batch_id=rb.review_batch_id).all()
            rdicts = [r.to_dict() for r in results]
            for r in rdicts:
                review_by_file[r["file_id"]] = r
            review_data.append({**rb.to_dict(), "results": rdicts})

        structured = []
        if file_ids:
            structured = [
                s.to_dict()
                for s in DocStructuredFieldResult.query.filter(
                    DocStructuredFieldResult.file_id.in_(file_ids)
                ).all()
            ]

        parse_batch_data = []
        for b in mvp_parse_batches:
            files = [f for f in mvp_files if f.get("batch_id") == b.batch_id]
            parse_batch_data.append({**b.to_dict(), "files": files})

        return {
            "templates": templates,
            "mvp_parse_batches": parse_batch_data,
            "mvp_review_batches": review_data,
            "files_by_template": dict(files_by_template),
            "review_by_file": review_by_file,
            "structured": structured,
            "mvp_file_ids": sorted(file_ids),
        }


def _field_nonempty(fields: dict) -> tuple[int, int]:
    if not isinstance(fields, dict):
        return 0, 0
    total = len(fields)
    nonempty = sum(1 for v in fields.values() if v not in (None, "", [], {}))
    return total, nonempty


def _file_post_label(business_reviews: list[dict]) -> str:
    if not business_reviews:
        return "部分待确认"
    statuses = [str(fr.get("field_status") or "PASS").upper() for fr in business_reviews]
    if "FAIL" in statuses:
        return "含待核对项"
    if "WARN" in statuses or any(fr.get("is_corrected") for fr in business_reviews):
        return "部分待确认"
    return "复核后可采"


def compute_review_stats(review_by_file: dict) -> dict:
    """Aggregate AI review stats with before/after correction and template match review."""
    field_status_map = {
        "PASS": "复核一致",
        "WARN": "待确认",
        "FAIL": "发现差异",
    }
    issue_type_map = {
        "ok": "取值正常",
        "template_ok": "模板匹配正常",
        "value_wrong": "取值疑似有误",
        "missing_required": "必填项缺失",
        "missing_extract": "规则未抽取到",
        "low_confidence": "置信度偏低",
        "format_normalized": "格式已规范化",
        "value_suspicious": "取值存疑",
        "template_wrong": "模板疑似不匹配",
        "none": "—",
    }

    business_field_status = defaultdict(int)
    business_issue_type = defaultdict(int)
    file_post_labels = defaultdict(int)
    post_confidences: list[float] = []
    post_conf_buckets = defaultdict(int)

    before_total = before_nonempty = 0
    after_total = after_nonempty = 0
    business_corrected = 0
    business_unchanged = 0
    corrected_value_count = 0

    tpl_status = defaultdict(int)
    tpl_issue = defaultdict(int)
    tpl_corrected = 0
    tpl_confidences: list[float] = []
    tpl_rows: list[dict] = []

    by_template_before_after: dict[str, dict] = defaultdict(
        lambda: {"before_n": 0, "before_t": 0, "after_n": 0, "after_t": 0, "corrected": 0, "files": 0}
    )

    for fid, r in review_by_file.items():
        orig = r.get("original_fields") or {}
        corr = r.get("corrected_fields") or {}
        bt, bn = _field_nonempty(orig)
        at, an = _field_nonempty(corr)
        before_total += bt
        before_nonempty += bn
        after_total += at
        after_nonempty += an
        if isinstance(corr, dict):
            corrected_value_count += sum(
                1 for v in corr.values() if v not in (None, "", [], {})
            )

        tr = r.get("template_review") or {}
        if isinstance(tr, dict) and tr:
            orig_tpl = tr.get("original_template_type") or tr.get("original_value") or ""
            corr_tpl = tr.get("corrected_template_type") or tr.get("corrected_value") or orig_tpl
            tpl_st = str(tr.get("field_status") or "PASS").upper()
            tpl_status[tpl_st] += 1
            tpl_issue[issue_type_map.get(tr.get("issue_type") or "none", tr.get("issue_type") or "—")] += 1
            if tr.get("is_corrected"):
                tpl_corrected += 1
            tc = tr.get("confidence")
            if tc is not None:
                tpl_confidences.append(float(tc))
            tpl_rows.append({
                "file_id": fid,
                "original": tpl_label(name=str(orig_tpl)),
                "corrected": tpl_label(name=str(corr_tpl)),
                "status": tpl_st,
                "confidence": float(tc) if tc is not None else None,
                "is_corrected": bool(tr.get("is_corrected")),
                "issue": issue_type_map.get(tr.get("issue_type") or "none", tr.get("issue_type") or "—"),
            })

        business_reviews = [
            item for item in (r.get("field_reviews") or [])
            if isinstance(item, dict) and item.get("code") != "_template_match"
        ]
        tpl_key = tpl_label(name=str((tr or {}).get("corrected_template_type") or (tr or {}).get("original_template_type") or "未知"))
        agg = by_template_before_after[tpl_key]
        agg["before_n"] += bn
        agg["before_t"] += bt
        agg["after_n"] += an
        agg["after_t"] += at
        agg["files"] += 1

        file_label = _file_post_label(business_reviews)
        file_post_labels[file_label] += 1

        biz_conf: list[float] = []
        for item in business_reviews:
            fs = str(item.get("field_status") or "unknown").upper()
            business_field_status[field_status_map.get(fs, fs)] += 1
            it = issue_type_map.get(item.get("issue_type") or "none", item.get("issue_type") or "—")
            business_issue_type[it] += 1
            if item.get("is_corrected"):
                business_corrected += 1
                agg["corrected"] += 1
            else:
                business_unchanged += 1
            c = item.get("confidence")
            if c is not None:
                biz_conf.append(float(c))

        if biz_conf:
            file_post_conf = sum(biz_conf) / len(biz_conf)
            post_confidences.append(file_post_conf)
            if file_post_conf >= 0.8:
                post_conf_buckets["≥80%"] += 1
            elif file_post_conf >= 0.6:
                post_conf_buckets["60%–80%"] += 1
            else:
                post_conf_buckets["<60%"] += 1

    before_rate = before_nonempty / before_total * 100 if before_total else 0
    after_rate = after_nonempty / after_total * 100 if after_total else 0

    tpl_compare = []
    for tpl_name, d in sorted(by_template_before_after.items()):
        br = d["before_n"] / d["before_t"] * 100 if d["before_t"] else 0
        ar = d["after_n"] / d["after_t"] * 100 if d["after_t"] else 0
        tpl_compare.append({
            "template": tpl_name,
            "files": d["files"],
            "before_rate": round(br, 1),
            "after_rate": round(ar, 1),
            "delta": round(ar - br, 1),
            "corrected": d["corrected"],
        })

    business_total = sum(business_field_status.values())

    return {
        "before_after": {
            "before_nonempty": before_nonempty,
            "before_total": before_total,
            "before_rate": round(before_rate, 1),
            "after_nonempty": after_nonempty,
            "after_total": after_total,
            "after_rate": round(after_rate, 1),
            "delta_rate": round(after_rate - before_rate, 1),
            "fields_corrected": business_corrected,
            "fields_unchanged": business_unchanged,
            "corrected_value_count": corrected_value_count,
        },
        "template_review": {
            "total": len(tpl_rows),
            "status": dict(tpl_status),
            "issue_type": dict(tpl_issue),
            "corrected": tpl_corrected,
            "avg_confidence": sum(tpl_confidences) / len(tpl_confidences) if tpl_confidences else 0,
            "rows": tpl_rows,
        },
        "business_field_status": dict(business_field_status),
        "business_issue_type": dict(business_issue_type),
        "business_field_total": business_total,
        "file_post_labels": dict(file_post_labels),
        "post_confidences": post_confidences,
        "post_conf_buckets": dict(post_conf_buckets),
        "avg_post_confidence": sum(post_confidences) / len(post_confidences) if post_confidences else 0,
        "by_template_compare": tpl_compare,
        # legacy keys for conclusion section
        "field_status": dict(business_field_status),
        "issue_type": dict(business_issue_type),
        "total_field_reviews": business_total,
        "corrected_field_count": business_corrected,
        "corrected_value_count": corrected_value_count,
        "file_labels": dict(file_post_labels),
        "conf_buckets": dict(post_conf_buckets),
        "avg_confidence": sum(post_confidences) / len(post_confidences) if post_confidences else 0,
    }


def copy_parsed_file_import_artifacts() -> dict[str, Path | None]:
    sql_dir = PARSED_FILE_IMPORT / "sql"
    artifacts: dict[str, Path | None] = {}
    for name in (
        "lifecycle_source_file_url_export.sql",
        "ods_xmqsmzq_file_proj_mapping.sql",
        "lifecycle_structured_field_export.sql",
        "ods_xmqsmzq_structured_template_tables.sql",
    ):
        artifacts[name] = copy_if_exists(sql_dir / name, f"parsed_file_import/sql/{name}")
    artifacts["import_script"] = copy_if_exists(
        PARSED_FILE_IMPORT / "import_lifecycle_structured_ods.py",
        "parsed_file_import/import_lifecycle_structured_ods.py",
    )
    artifacts["import_bat"] = copy_if_exists(
        PARSED_FILE_IMPORT / "import_to_ods.bat",
        "parsed_file_import/import_to_ods.bat",
    )
    return artifacts


def load_ods_import_report() -> dict | None:
    src = PARSED_FILE_IMPORT / "artifacts" / "ods_import_report.json"
    if not src.exists():
        return None
    copy_if_exists(src, "parsed_file_import/ods_import_report.json")
    try:
        return json.loads((ARTIFACTS / "parsed_file_import/ods_import_report.json").read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def build_source_mapping_section(ods_report: dict | None, artifacts: dict[str, Path | None]) -> str:
    url_sql = artifacts.get("lifecycle_source_file_url_export.sql")
    mapping_ddl = artifacts.get("ods_xmqsmzq_file_proj_mapping.sql")

    tpl_stats: dict[str, int] = {}
    if ods_report:
        for t in ods_report.get("templates") or []:
            code = t.get("template_code")
            if code:
                tpl_stats[code] = int(t.get("mapping_rows") or 0)
    total_mapping = sum(tpl_stats.values()) if tpl_stats else None

    rows = []
    chart_items: list[tuple[str, float, str]] = []
    for idx, code in enumerate(LIFECYCLE_CODES):
        label = tpl_label(code)
        hint = ATTACHMENT_MATCH_HINTS.get(code, "—")
        map_rows = tpl_stats.get(code)
        map_rows_str = f"{map_rows:,}" if map_rows is not None else "—"
        if map_rows is not None and map_rows > 0:
            color = PIE_COLORS[idx % len(PIE_COLORS)]
            chart_items.append((tpl_label_short(code), float(map_rows), color))
        rows.append(
            f"<tr><td>{html.escape(label)}</td>"
            f"<td><code>{html.escape(code)}</code></td>"
            f"<td>{html.escape(hint)}</td>"
            f"<td class='muted'>{map_rows_str}</td></tr>"
        )

    mapping_stat = (
        f'<div class="stat-card ok"><span>映射库记录（按 template_code 合计）</span>'
        f"<b>{total_mapping:,}</b></div>"
        if total_mapping is not None
        else ""
    )
    chart_block = (
        pie_chart(chart_items)
        if chart_items
        else '<p class="muted">映射库规模需先执行 URL 抽取 SQL 并写入映射表后可见（见 ODS 导入报告）。</p>'
    )

    return f"""
    <section id="source-mapping" class="section-card">
      <h2>1. 源文件 URL 获取与项目关系映射</h2>
      <p class="section-desc">从投资平台审批附件库（REGION_APPROVE_*）按 13 类模板规则抽取附件元数据，
      写入统一映射表 <code>{MAPPING_TABLE}</code>，建立「附件名称 ↔ 项目编码 / 审批事项」关联，供后续结构化结果入库挂接。</p>
      <div class="summary-grid">
        <div class="stat-card ok"><span>模板类型覆盖</span><b>13/13</b></div>
        <div class="stat-card"><span>附件匹配字段</span><b>ATTACHMENT_NAME</b></div>
        <div class="stat-card"><span>映射表</span><b>1 张</b></div>
        {mapping_stat}
      </div>
      <div class="two-col">
        <div>
          <h3>各类映射库规模（按 template_code）</h3>
          {chart_block}
        </div>
        <div class="callout">
          <h3>实现要点</h3>
          <p><strong>【文件来源：投资项目平台归档系统】</strong></p>
          <ul class="compact">
            <li><b>抽取 SQL</b>：13 段 UNION ALL 汇总查询，输出 file_category、template_code、PROJECT_CODE、FILE_PATH、ATTACHMENT_NAME、FILE_TYPE 等字段</li>
            <li><b>匹配规则</b>：仅按 <code>ATTACHMENT_NAME</code> 关键词匹配，<strong>不使用</strong> <code>DOC.APPROVAL_TITLE</code> 过滤</li>
            <li><b>下载地址</b>：FILE_TYPE=0 网盘 UUID；FILE_TYPE=1 电子证照 fileId，按类型拼接 HTTP 下载 URL</li>
            <li><b>映射 DDL</b>：统一表含 template_code、project_code、attachment_name、file_path 等，与解析结果按规范化文件名 + template_code 关联</li>
          </ul>
          <p>{link(url_sql, '13类源文件URL抽取SQL')} ·
          {link(mapping_ddl, '文件项目映射表DDL')}</p>
        </div>
      </div>
      <details open><summary>13 类附件名称匹配规则与映射规模</summary>
      <table class="compact-table"><thead><tr>
        <th>类型</th><th>template_code</th><th>ATTACHMENT_NAME 关键词</th><th>映射记录数</th>
      </tr></thead><tbody>{''.join(rows)}</tbody></table></details>
    </section>
    """


def build_ods_import_section(ods_report: dict | None, artifacts: dict[str, Path | None]) -> str:
    import_script = artifacts.get("import_script")
    import_bat = artifacts.get("import_bat")
    ddl_sql = artifacts.get("ods_xmqsmzq_structured_template_tables.sql")
    export_sql = artifacts.get("lifecycle_structured_field_export.sql")
    report_json = ARTIFACTS / "parsed_file_import/ods_import_report.json"

    if not ods_report:
        return f"""
    <section id="ods-import" class="section-card">
      <h2>7. 解析复核结构化结果导入 ODS 模型</h2>
      <p class="section-desc">将本地解析 + AI 复核后的结构化字段，关联映射表后写入 Proj_Theme 库 13 张 ODS 宽表。</p>
      <div class="callout warn-callout">
        <p>尚未检测到导入运行报告。可执行 {link(import_bat, 'import_to_ods.bat')} 或
        {link(import_script, 'import_lifecycle_structured_ods.py')}（<code>--mvp-only</code>）后重新生成本报告。</p>
        <p>{link(ddl_sql, 'ODS 表 DDL')} · {link(export_sql, '结构化字段导出 SQL')}</p>
      </div>
    </section>
    """

    meta = ods_report.get("meta") or {}
    templates = ods_report.get("templates") or []
    total_source = sum(int(t.get("source_rows") or 0) for t in templates)
    total_matched = sum(int(t.get("matched") or 0) for t in templates)
    total_skipped = sum(int(t.get("skipped_unmatched") or 0) for t in templates)
    match_rate = total_matched / total_source * 100 if total_source else 0
    target = meta.get("target") or "10.8.173.4:11001/Proj_Theme"
    finished = meta.get("finished_at") or "—"
    ddl_run = "是（首次建表，跳过结构比对）" if meta.get("ddl_run") else "否"
    truncate_run = "是" if meta.get("truncate_run") else "否"
    mvp_only = (meta.get("filters") or {}).get("mvp_only", True)

    rows = []
    chart_items: list[tuple[str, float, str]] = []
    skipped_rows = []
    for t in templates:
        code = t.get("template_code") or ""
        sr = int(t.get("source_rows") or 0)
        matched = int(t.get("matched") or 0)
        skipped = int(t.get("skipped_unmatched") or 0)
        rate = matched / sr * 100 if sr else 0
        color = "#22c55e" if skipped == 0 else "#eab308" if matched > 0 else "#ef4444"
        chart_items.append((tpl_label_short(code), rate, color))
        badge = (
            '<span class="badge badge-ok">全部匹配</span>'
            if skipped == 0
            else f'<span class="badge badge-warn">未匹配 {skipped}</span>'
        )
        rows.append(
            f"<tr><td>{html.escape(t.get('category_label') or tpl_label(code))}</td>"
            f"<td><code>{html.escape(t.get('table_name') or '')}</code></td>"
            f"<td>{sr}</td><td>{matched}</td><td>{skipped}</td>"
            f"<td>{rate:.0f}%</td><td>{badge}</td></tr>"
        )
        for sample in t.get("skipped_samples") or []:
            skipped_rows.append(
                f"<tr><td>{html.escape(t.get('category_label') or tpl_label(code))}</td>"
                f"<td>{html.escape(str(sample.get('file_name') or ''))}</td>"
                f"<td><code>{html.escape(str(sample.get('file_id') or ''))}</code></td></tr>"
            )

    ods_table_rows = []
    for code in LIFECYCLE_CODES:
        suffix = ODS_TABLE_SUFFIX.get(code, "")
        ods_table_rows.append(
            f"<tr><td>{html.escape(tpl_label(code))}</td>"
            f"<td><code>ods.ods_xmqsmzq_{html.escape(suffix)}</code></td></tr>"
        )

    skipped_block = ""
    if skipped_rows:
        skipped_block = f"""
      <details><summary>未匹配样例（{len(skipped_rows)} 条，文件名与映射库 attachment_name 未对上）</summary>
      <table class="compact-table"><thead><tr><th>类型</th><th>文件名</th><th>file_id</th></tr></thead>
      <tbody>{''.join(skipped_rows)}</tbody></table></details>
        """

    return f"""
    <section id="ods-import" class="section-card">
      <h2>7. 解析复核结构化结果导入 ODS 模型</h2>
      <p class="section-desc">读取本地 Flask 库解析 + 复核结构化字段，按规范化文件名与
      <code>{MAPPING_TABLE}</code> 关联，写入 Proj_Theme 库 13 张 ODS 宽表（含 map_* 映射列 + 业务字段列）。</p>
      <div class="summary-grid">
        <div class="stat-card"><span>源记录（MVP）</span><b>{total_source}</b></div>
        <div class="stat-card ok"><span>成功入库</span><b>{total_matched}</b></div>
        <div class="stat-card warn"><span>未匹配跳过</span><b>{total_skipped}</b></div>
        <div class="stat-card ok"><span>匹配率</span><b>{match_rate:.0f}%</b></div>
        <div class="stat-card"><span>目标库</span><b style="font-size:14px">{html.escape(str(target))}</b></div>
        <div class="stat-card"><span>完成时间</span><b style="font-size:14px">{html.escape(str(finished))}</b></div>
      </div>
      <div class="two-col">
        <div>
          <h3>各类 MVP 导入匹配率</h3>
          {bar_chart(chart_items)}
        </div>
        <div class="callout">
          <h3>导入流程与产物</h3>
          <ul class="compact">
            <li><b>数据源</b>：本地 <code>doc_structured_field_result</code>（已复核 MVP 批次）</li>
            <li><b>关联键</b>：规范化 original_name ↔ attachment_name + template_code</li>
            <li><b>交互流程</b>：是否首次建表 →（否则结构比对）→ 是否清空 → 批量 INSERT</li>
            <li><b>本次参数</b>：mvp_only={mvp_only} · 建表={ddl_run} · 清表={truncate_run}</li>
            <li><b>多匹配</b>：同名多条映射时取最新 exchange_time</li>
          </ul>
          <p>{link(import_bat, 'import_to_ods.bat')} ·
          {link(import_script, 'import_lifecycle_structured_ods.py')} ·
          {link(report_json if report_json.exists() else None, 'ods_import_report.json')}</p>
          <p>{link(ddl_sql, 'ODS 表 DDL')} · {link(export_sql, '字段导出 SQL')}</p>
        </div>
      </div>
      <details open><summary>13 类 ODS 表导入明细</summary>
      <table class="compact-table"><thead><tr>
        <th>类型</th><th>ODS 表</th><th>源行</th><th>入库</th><th>跳过</th><th>匹配率</th><th>状态</th>
      </tr></thead><tbody>{''.join(rows)}</tbody></table></details>
      <details><summary>13 张 ODS 目标表清单</summary>
      <table class="compact-table"><thead><tr><th>类型</th><th>表名</th></tr></thead>
      <tbody>{''.join(ods_table_rows)}</tbody></table></details>
      {skipped_block}
    </section>
    """


def build_download_section(md_urls: dict) -> str:
    log_copy = copy_if_exists(DOC_PARSE / "_download.log", "download/_download.log")

    rows = []
    total_ok = total_fail = 0
    chart_items = []
    colors = ["#22c55e", "#eab308", "#f97316", "#ef4444"]
    for idx in sorted(md_urls):
        name, urls = md_urls[idx]
        folder = DOC_PARSE / f"{idx:02d}_{name}"
        ok = len([f for f in folder.iterdir() if f.is_file()]) if folder.exists() else 0
        fail = max(0, len(urls) - ok)
        total_ok += ok
        total_fail += fail
        rate = ok / len(urls) * 100 if urls else 0
        color = colors[0] if rate == 100 else colors[1] if rate >= 50 else colors[3]
        chart_items.append((f"{idx:02d}_{name[:6]}", rate, color))
        folder_link = copy_if_exists(folder, f"download/{idx:02d}_{name}")
        display_name = f"{idx:02d}_{name}"
        rows.append(
            f"<tr><td>{idx:02d}</td><td>{html.escape(display_name)}</td>"
            f"<td>{len(urls)}</td><td>{ok}</td><td>{fail}</td>"
            f"<td>{link(folder_link, '样例')}</td></tr>"
        )

    return f"""
    <section id="download" class="section-card">
      <h2>2. 文件 URL 下载</h2>
      <div class="summary-grid">
        <div class="stat-card"><span>URL 总数</span><b>{total_ok + total_fail}</b></div>
        <div class="stat-card ok"><span>下载成功</span><b>{total_ok}</b></div>
        <div class="stat-card warn"><span>缺失/失败</span><b>{total_fail}</b></div>
        <div class="stat-card"><span>成功率</span><b>{total_ok / (total_ok + total_fail) * 100:.0f}%</b></div>
      </div>
      <div class="two-col">
        <div>
          <h3>各类下载完成率</h3>
          {bar_chart(chart_items)}
        </div>
        <div class="callout">
          <h3>范围说明与限制</h3>
          <ul class="compact">
            <li>本次仅进行<strong>极小范围</strong>的下载验证，且<strong>仅覆盖网盘接口方式</strong>（投资平台归档系统）；部分网盘接口由工改系统共享，访问需额外开通网络策略。</li>
            <li>公共资源交易相关附件需登录厂商文件管理服务器获取，<strong>不纳入本次测试范围</strong>。</li>
          </ul>
          <p>{link(log_copy, '下载日志')}</p>
        </div>
      </div>
      <details><summary>展开：13 类下载明细表</summary>
      <table class="compact-table"><thead><tr><th>#</th><th>类型</th><th>URL</th><th>成功</th><th>缺失</th><th>目录</th></tr></thead>
      <tbody>{''.join(rows)}</tbody></table></details>
    </section>
    """


def build_classification_section(db: dict) -> str:
    validation = copy_if_exists(DOC_PARSE / "analysis" / "template_validation_report.md", "classification/template_validation_report.md")
    covered = sum(1 for c in LIFECYCLE_CODES if db["files_by_template"].get(c))
    total_files = sum(len(db["files_by_template"].get(c, [])) for c in LIFECYCLE_CODES)

    rows = []
    chart_items = []
    for code in LIFECYCLE_CODES:
        files = db["files_by_template"].get(code, [])
        tpl = db["templates"].get(code, {})
        confidences = [f.get("template_match_confidence") for f in files if f.get("template_match_confidence") is not None]
        avg_conf = sum(confidences) / len(confidences) if confidences else None
        conf_pct = (avg_conf or 1) * 100
        chart_items.append((tpl_label_short(code), conf_pct, "#3b82f6"))
        rows.append(
            f"<tr><td>{html.escape(tpl_label(code))}</td>"
            f"<td>{len(files)}</td>"
            f"<td>{f'{avg_conf:.0%}' if avg_conf is not None else '自动'}</td></tr>"
        )

    return f"""
    <section id="classification" class="section-card">
      <h2>3. 文件模板类型分类</h2>
      <div class="summary-grid">
        <div class="stat-card ok"><span>模板类型覆盖</span><b>{covered}/13</b></div>
        <div class="stat-card"><span>MVP 归类文件</span><b>{total_files}</b></div>
        <div class="stat-card ok"><span>离线冒烟匹配</span><b>13/13</b></div>
      </div>
      <div class="two-col">
        <div>
          <h3>匹配置信度（MVP 批次）</h3>
          {bar_chart(chart_items, 100)}
        </div>
        <div class="callout">
          <h3>问题与处理</h3>
          <ul class="compact">
            <li>08_建设工程消防设计审查：子文书（受理凭证/审查意见书）→ doc_subtype + 差异化 keywords</li>
            <li>12_竣工验收备案表：子文书（备案表/结建义务通知书）→ 标题模式分流</li>
            <li>02_可行性研究报告：jpg 扫描件 OCR 曾失败 → 已修复，批次现 4/4 SUCCESS</li>
          </ul>
          <p>{link(validation, '离线匹配验证报告')}</p>
        </div>
      </div>
      <table class="compact-table"><thead><tr><th>模板类型</th><th>文件数</th><th>匹配置信度</th></tr></thead>
      <tbody>{''.join(rows)}</tbody></table>
    </section>
    """


def build_field_config_section(db: dict) -> str:
    field_md = copy_if_exists(DOC_PARSE / "匹配模板字段.md", "templates/匹配模板字段.md")
    gap = copy_if_exists(DOC_PARSE / "analysis" / "gap_matrix.md", "templates/gap_matrix.md")
    tpl_json = write_json("templates/lifecycle_templates_db.json", db["templates"])

    overview_rows = []
    field_blocks = []
    total_fields = 0
    for code in LIFECYCLE_CODES:
        tpl = db["templates"].get(code, {})
        schema = tpl.get("field_schema") or {}
        field_rows = schema_field_rows(schema)
        total_fields += len(field_rows)
        n_common = sum(1 for r in field_rows if r["group"] == "common")
        n_specific = sum(1 for r in field_rows if r["group"] == "specific")
        cat = tpl_label(code)
        overview_rows.append(
            f"<tr><td>{html.escape(cat)}</td><td>{n_common}</td><td>{n_specific}</td>"
            f"<td><b>{len(field_rows)}</b></td></tr>"
        )
        trs = []
        for fr in field_rows:
            alias = "、".join(fr["aliases"][:3]) if fr["aliases"] else "-"
            req = "是" if fr["required"] else ""
            trs.append(
                f"<tr><td><code>{html.escape(fr['code'])}</code></td>"
                f"<td>{html.escape(fr['label'])}</td>"
                f"<td>{html.escape(fr['group'])}</td>"
                f"<td>{html.escape(fr['type'])}</td>"
                f"<td>{req}</td>"
                f"<td>{html.escape(alias)}</td></tr>"
            )
        field_blocks.append(f"""
        <details class="field-panel">
          <summary>{html.escape(cat)} · {len(field_rows)} 字段（common {n_common} + specific {n_specific}）</summary>
          <table class="field-table"><thead>
            <tr><th>字段 code</th><th>显示名</th><th>分组</th><th>类型</th><th>必填</th><th>别名</th></tr>
          </thead><tbody>{''.join(trs)}</tbody></table>
        </details>
        """)

    return f"""
    <section id="field-config" class="section-card">
      <h2>4. 模板字段分析与配置</h2>
      <div class="summary-grid">
        <div class="stat-card ok"><span>生命周期模板</span><b>13</b></div>
        <div class="stat-card"><span>字段总数</span><b>{total_fields}</b></div>
        <div class="stat-card"><span>Schema 版本</span><b>v2</b></div>
      </div>
      <div class="callout">
        <p>13 套模板以 Schema v2（common + specific）预置并导入 <code>doc_template</code> 表。
        主要字段模板设计参考「<strong>项目全生命周期数据集</strong>」概念模型整理得出，并结合样例 OCR 分析补全；
        统一 template_code，对 08_建设工程消防设计审查、12_竣工验收备案表 等类型增加 doc_subtype 以区分子文书形态。</p>
        <p>{link(field_md, '匹配模板字段.md')} · {link(gap, 'gap_matrix.md')} · {link(tpl_json, 'DB 模板 JSON')}</p>
      </div>
      <h3>各模板字段概览</h3>
      <table class="compact-table"><thead>
        <tr><th>模板类型</th><th>common</th><th>specific</th><th>合计</th></tr>
      </thead><tbody>{''.join(overview_rows)}</tbody></table>
      <h3>各模板字段配置明细</h3>
      <div class="field-panels">{''.join(field_blocks)}</div>
    </section>
    """


def build_parse_section(db: dict) -> str:
    batches = db["mvp_parse_batches"]
    summary_by_code = []
    chart_items = []
    colors = ["#22c55e", "#84cc16", "#eab308", "#f97316", "#ef4444"]

    for code in LIFECYCLE_CODES:
        files = db["files_by_template"].get(code, [])
        tpl = db["templates"].get(code, {})
        if not files:
            summary_by_code.append({"code": code, "name": tpl_label(code), "files": 0, "success": 0, "avg_rate": 0})
            continue
        success = sum(1 for f in files if f.get("status") == "SUCCESS")
        rates = []
        for f in files:
            total, nonempty = count_fields(f.get("extracted_fields") or {})
            rates.append(nonempty / total * 100 if total else 0)
        avg_rate = sum(rates) / len(rates)
        summary_by_code.append({
            "code": code, "name": tpl_label(code),
            "files": len(files), "success": success, "avg_rate": round(avg_rate, 1),
        })
        color = colors[0] if avg_rate >= 70 else colors[2] if avg_rate >= 40 else colors[4]
        chart_items.append((tpl_label_short(code), avg_rate, color))

    write_json("parse/mvp_summary_by_template.json", summary_by_code)
    write_json("parse/mvp_batches.json", batches)

    total_files = sum(s["files"] for s in summary_by_code)
    total_success = sum(s["success"] for s in summary_by_code)
    batch_ok = sum(1 for b in batches if b.get("status") == "SUCCESS")
    batch_partial = sum(1 for b in batches if b.get("status") == "PARTIAL_SUCCESS")

    batch_rows = []
    for b in batches:
        batch_rows.append(
            f"<tr><td>{html.escape(prefix_batch_name(b.get('batch_name') or ''))}</td>"
            f"<td>{status_badge(b.get('status') or '')}</td>"
            f"<td>{b.get('success_count', 0)}/{b.get('total_files', 0)}</td></tr>"
        )

    return f"""
    <section id="parse" class="section-card">
      <h2>5. 文件解析</h2>
      <p class="section-desc">仅含 {MVP_DATE} 创建、批次名称含「测试01/测试-01」的 13 类 MVP 解析任务（最新 DB 数据）。</p>
      <div class="summary-grid">
        <div class="stat-card"><span>解析批次</span><b>{len(batches)}</b></div>
        <div class="stat-card ok"><span>全部成功批次</span><b>{batch_ok}</b></div>
        <div class="stat-card warn"><span>部分成功批次</span><b>{batch_partial}</b></div>
        <div class="stat-card ok"><span>文件解析成功</span><b>{total_success}/{total_files}</b></div>
      </div>
      <div class="two-col">
        <div>
          <h3>各类型平均字段填充率</h3>
          {bar_chart(chart_items, 100)}
        </div>
        <div class="callout">
          <h3>问题与处理</h3>
          <ul class="compact">
            <li><b>扫描件 OCR</b>：02_可行性研究报告等类型含 jpg/doc 扫描件，早期 OCR 失败 → 引擎配置优化后，该类型批次已 4/4 完成解析</li>
            <li><b>表格版式证照</b>：04_用地预审与选址意见书、08_建设工程消防设计审查等电子证照为表格排版，标签与填值分离 → 已补充许可证号等 regex 规则，字段填充率仍偏低</li>
            <li><b>样例获取受限</b>：05_用地规划许可证、09_人防审核等类型可下载样例仅各 1 份 → 按现有样例完成小范围验证</li>
            <li><b>源文件缺失</b>：06_建设工程规划许可证 2 份样例中 1 份未能从网盘下载 → 对应批次为部分成功（1/2）</li>
            <li><b>图片类附件</b>：部分批复以多张 jpg 存储，存在模糊、旋转、分页切割等情况，难以 OCR 还原完整正文；另有少量文件正文为空或仅含无效占位内容，无法支撑字段抽取</li>
          </ul>
        </div>
      </div>
      <table class="compact-table"><thead><tr><th>批次任务</th><th>状态</th><th>成功/总数</th></tr></thead>
      <tbody>{''.join(batch_rows)}</tbody></table>
      <details><summary>展开：各类型解析汇总</summary>
      <table class="compact-table"><thead><tr><th>模板类型</th><th>文件数</th><th>成功</th><th>平均填充率</th></tr></thead>
      <tbody>{''.join(f"<tr><td>{html.escape(s['name'])}</td><td>{s['files']}</td><td>{s['success']}</td><td>{s['avg_rate']}%</td></tr>" for s in summary_by_code if s['files'])}</tbody></table></details>
    </section>
    """


def build_review_section(db: dict) -> str:
    batches = db["mvp_review_batches"]
    review_by_file = db["review_by_file"]
    stats = compute_review_stats(review_by_file)
    ba = stats["before_after"]
    tr = stats["template_review"]

    write_json("review/mvp_batches.json", batches)
    write_json("review/mvp_summary.json", stats)

    batch_rows = []
    for rb in batches:
        batch_rows.append(
            f"<tr><td>{html.escape(prefix_batch_name(rb.get('review_name') or ''))}</td>"
            f"<td>{status_badge(rb.get('status') or '')}</td>"
            f"<td>{rb.get('success_count', 0)}/{rb.get('total_files', 0)}</td>"
            f"<td>{html.escape(rb.get('llm_model') or '')}</td></tr>"
        )

    llm = batches[0].get("llm_model", "-") if batches else "-"
    avg_post_conf = stats["avg_post_confidence"]

    before_after_chart = bar_chart(
        [("规则解析后", ba["before_rate"], "#94a3b8"), ("AI 复核后", ba["after_rate"], "#22c55e")],
        100,
    )

    file_pills = "".join(
        f'<span class="badge badge-{("ok" if "可采" in k else "warn" if "待确认" in k else "review-attn")}">'
        f'{html.escape(k)}：{v}</span>'
        for k, v in sorted(stats["file_post_labels"].items())
    )
    field_chart = bar_chart(
        [(k, v, {"复核一致": "#22c55e", "待确认": "#eab308", "发现差异": "#f97316"}.get(k, "#94a3b8"))
         for k, v in sorted(stats["business_field_status"].items(), key=lambda x: -x[1])],
        max(stats["business_field_status"].values()) if stats["business_field_status"] else 1,
        unit="",
    )
    issue_sorted = sorted(stats["business_issue_type"].items(), key=lambda x: -x[1])[:8]
    issue_chart = bar_chart(
        [(k[:12], v, "#8b5cf6") for k, v in issue_sorted],
        issue_sorted[0][1] if issue_sorted else 1,
        unit="",
    )
    conf_chart = bar_chart(
        [(k, v, "#3b82f6") for k, v in sorted(stats["post_conf_buckets"].items())],
        len(review_by_file) or 1,
        unit="",
    )

    tpl_match_pills = "".join(
        f'<span class="badge badge-{("ok" if k == "PASS" else "warn" if k == "WARN" else "review-attn")}">'
        f'{"模板一致" if k == "PASS" else "模板待确认" if k == "WARN" else k}：{v}</span>'
        for k, v in sorted(tr["status"].items())
    )

    tpl_review_rows = []
    for row in tr["rows"]:
        orig = row["original"]
        corr = row["corrected"]
        changed = "是" if row["is_corrected"] or orig != corr else ""
        conf = f"{row['confidence']:.0%}" if row.get("confidence") is not None else "-"
        tpl_review_rows.append(
            f"<tr><td>{html.escape(row['file_id'])}</td>"
            f"<td>{html.escape(orig)}</td>"
            f"<td>{html.escape(corr)}</td>"
            f"<td>{changed}</td>"
            f"<td>{html.escape(row['issue'])}</td>"
            f"<td>{conf}</td></tr>"
        )

    compare_rows = []
    compare_chart_items = []
    for item in stats["by_template_compare"]:
        compare_rows.append(
            f"<tr><td>{html.escape(item['template'])}</td>"
            f"<td>{item['files']}</td>"
            f"<td>{item['before_rate']}%</td>"
            f"<td>{item['after_rate']}%</td>"
            f"<td>{'+' if item['delta'] >= 0 else ''}{item['delta']}%</td>"
            f"<td>{item['corrected']}</td></tr>"
        )
        compare_chart_items.append((item["template"][:14], item["delta"], "#22c55e" if item["delta"] >= 0 else "#ef4444"))

    field_pass = stats["business_field_status"].get("复核一致", 0)
    field_total = stats["business_field_total"] or 1
    pass_rate = field_pass / field_total * 100

    return f"""
    <section id="review" class="section-card">
      <h2>6. 解析结果 AI 复核</h2>
      <p class="section-desc">仅含 {MVP_DATE} 创建、任务名称含「测试01/测试-01」的 MVP 复核批次（取各类型最新批次）。
      本节以<strong>复核纠正后</strong>的最终取值为主视角，对比规则解析与 AI 复核的差异与提升。</p>

      <h3>复核前后对比（字段非空率）</h3>
      <div class="summary-grid">
        <div class="stat-card"><span>规则解析 · 非空字段</span><b>{ba['before_nonempty']}/{ba['before_total']}</b></div>
        <div class="stat-card ok"><span>复核后 · 非空字段</span><b>{ba['after_nonempty']}/{ba['after_total']}</b></div>
        <div class="stat-card ok"><span>非空率提升</span><b>{ba['before_rate']}% → {ba['after_rate']}%</b></div>
        <div class="stat-card"><span>字段修正/补全</span><b>{ba['fields_corrected']}</b></div>
        <div class="stat-card"><span>保持未改</span><b>{ba['fields_unchanged']}</b></div>
        <div class="stat-card ok"><span>输出有效值</span><b>{ba['corrected_value_count']}</b></div>
      </div>
      <div class="two-col">
        <div>
          {before_after_chart}
          <p class="stat-note">非空率 = 有值字段数 / 参与复核字段总数</p>
        </div>
        <div class="callout">
          <p>规则解析共产出 <b>{ba['before_nonempty']}</b> 项非空字段；经 AI 复核补全、修正后，
          最终有效取值增至 <b>{ba['after_nonempty']}</b> 项，非空率提升 <b>{ba['delta_rate']}</b> 个百分点。
          其中 <b>{ba['fields_corrected']}</b> 项字段被修正或补全，<b>{ba['fields_unchanged']}</b> 项维持原解析结果。</p>
        </div>
      </div>

      <h3>匹配模板复核</h3>
      <div class="summary-grid">
        <div class="stat-card ok"><span>复核文件</span><b>{tr['total']}</b></div>
        <div class="stat-card ok"><span>模板调整</span><b>{tr['corrected']}</b></div>
        <div class="stat-card ok"><span>模板复核后置信度</span><b>{tr['avg_confidence']:.0%}</b></div>
      </div>
      <div class="two-col">
        <div>
          <div class="status-pills">{tpl_match_pills}</div>
          <p class="stat-note">对自动匹配的 template_code 独立复核；置信度指 AI 对<strong>最终模板归类</strong>的可信程度</p>
        </div>
        <div class="callout">
          <ul class="compact">
            <li>模板匹配正常：{tr['issue_type'].get('模板匹配正常', 0)} 份</li>
            <li>模板疑似不匹配：{tr['issue_type'].get('模板疑似不匹配', 0)} 份（已建议调整 {tr['corrected']} 份）</li>
          </ul>
        </div>
      </div>
      <details><summary>展开：匹配模板复核明细（{tr['total']} 份）</summary>
      <table class="compact-table"><thead>
        <tr><th>file_id</th><th>原匹配模板</th><th>复核后模板</th><th>已调整</th><th>差异类型</th><th>复核后置信度</th></tr>
      </thead><tbody>{''.join(tpl_review_rows)}</tbody></table></details>

      <h3>业务字段复核（纠正后视角）</h3>
      <div class="summary-grid">
        <div class="stat-card"><span>复核批次</span><b>{len(batches)}</b></div>
        <div class="stat-card ok"><span>复核文件</span><b>{len(review_by_file)}</b></div>
        <div class="stat-card"><span>业务字段项</span><b>{stats['business_field_total']}</b></div>
        <div class="stat-card ok"><span>复核后一致率</span><b>{pass_rate:.0f}%</b></div>
        <div class="stat-card ok"><span>复核后置信度（均值）</span><b>{avg_post_conf:.0%}</b></div>
        <div class="stat-card"><span>LLM 模型</span><b style="font-size:14px">{html.escape(llm)}</b></div>
      </div>
      <div class="two-col">
        <div>
          <h3>复核后字段结论分布</h3>
          {field_chart}
          <p class="stat-note">基于复核后最终取值逐字段判定，不含模板匹配项</p>
        </div>
        <div>
          <h3>文件级复核结论（纠正后）</h3>
          <div class="status-pills">{file_pills}</div>
          <p class="stat-note" style="margin-top:10px">
            按复核后全部业务字段综合判定 · 复核后置信度均值 {avg_post_conf:.0%}（对各字段最终取值可信程度的评估）
          </p>
          <h3 style="margin-top:16px">复核后置信度区间（文件数）</h3>
          {conf_chart}
        </div>
      </div>
      <div class="two-col">
        <div>
          <h3>主要差异类型（纠正前 → 触发修正）</h3>
          {issue_chart}
        </div>
        <div class="callout">
          <h3>复核成效摘要</h3>
          <ul class="compact">
            <li>共发现 <b>{stats['business_field_status'].get('发现差异', 0)}</b> 项字段差异、
              <b>{stats['business_field_status'].get('待确认', 0)}</b> 项待确认，均已输出复核后建议值</li>
            <li>修正/补全 <b>{ba['fields_corrected']}</b> 项，非空率由 {ba['before_rate']}% 提升至 {ba['after_rate']}%</li>
            <li>高频触发项：取值疑似有误（{stats['business_issue_type'].get('取值疑似有误', 0)}）、
              必填项缺失（{stats['business_issue_type'].get('必填项缺失', 0)}）、
              规则未抽取到（{stats['business_issue_type'].get('规则未抽取到', 0)}）</li>
          </ul>
        </div>
      </div>

      <h3>各模板类型 · 复核前后非空率对比</h3>
      {bar_chart(compare_chart_items, max(abs(x[1]) for x in compare_chart_items) if compare_chart_items else 1, unit="pt")}
      <table class="compact-table"><thead>
        <tr><th>模板类型</th><th>文件数</th><th>解析后非空率</th><th>复核后非空率</th><th>变化</th><th>修正字段数</th></tr>
      </thead><tbody>{''.join(compare_rows)}</tbody></table>

      <details><summary>展开：复核批次明细</summary>
      <table class="compact-table"><thead><tr><th>复核任务</th><th>任务状态</th><th>完成/总数</th><th>模型</th></tr></thead>
      <tbody>{''.join(batch_rows)}</tbody></table></details>
    </section>
    """


def build_conclusion_section(db: dict, md_urls: dict, ods_report: dict | None = None) -> str:
    batches = db["mvp_parse_batches"]
    review_stats = compute_review_stats(db["review_by_file"])
    ods = ods_import_stats(ods_report)
    total_ok = total_fail = 0
    for idx, (name, urls) in md_urls.items():
        folder = DOC_PARSE / f"{idx:02d}_{name}"
        ok = len([f for f in folder.iterdir() if f.is_file()]) if folder.exists() else 0
        total_ok += ok
        total_fail += max(0, len(urls) - ok)

    mvp_files = sum(len(db["files_by_template"].get(c, [])) for c in LIFECYCLE_CODES)
    batch_ok = sum(1 for b in batches if b.get("status") == "SUCCESS")
    batch_partial = sum(1 for b in batches if b.get("status") == "PARTIAL_SUCCESS")
    total_success = sum(
        sum(1 for f in db["files_by_template"].get(c, []) if f.get("status") == "SUCCESS")
        for c in LIFECYCLE_CODES
    )
    fill_rates = []
    for code in LIFECYCLE_CODES:
        for f in db["files_by_template"].get(code, []):
            total, nonempty = count_fields(f.get("extracted_fields") or {})
            if total:
                fill_rates.append(nonempty / total * 100)
    avg_fill = sum(fill_rates) / len(fill_rates) if fill_rates else 0
    high_fill = sum(1 for r in fill_rates if r >= 50)
    field_pass_rate = (
        review_stats["field_status"].get("复核一致", 0) / review_stats["total_field_reviews"] * 100
        if review_stats["total_field_reviews"] else 0
    )

    ods_stat_cards = ""
    ods_verified = ""
    ods_improve = ""
    ods_suggest = ""
    if ods:
        ods_stat_cards = f"""
        <div class="stat-card ok"><span>ODS 表覆盖</span><b>{ods['table_count']}/13</b></div>
        <div class="stat-card ok"><span>ODS 入库</span><b>{ods['total_matched']}/{ods['total_source']}</b></div>
        <div class="stat-card"><span>ODS 匹配率</span><b>{ods['match_rate']:.0f}%</b></div>"""
        ods_verified = (
            f"<li><b>源文件映射</b>：13 类附件 URL 抽取 SQL + 统一映射表 "
            f"<code>{MAPPING_TABLE}</code> 已落地，按 ATTACHMENT_NAME 建立项目关联</li>"
            f"<li><b>ODS 模型导入</b>：解析 + 复核结构化结果关联映射表后写入 Proj_Theme "
            f"13 张宽表，MVP 批次 {ods['total_matched']}/{ods['total_source']} 条入库"
            f"（匹配率 {ods['match_rate']:.0f}%）</li>"
        )
        if ods["total_skipped"]:
            partial = "、".join(ods["partial_types"])
            ods_improve = (
                f"<li><b>映射挂接</b>：{ods['total_skipped']} 份 MVP 样例因文件名与映射库 "
                f"<code>attachment_name</code> 未对上而跳过（涉及 {partial}），需优化文件名规范化或补充映射</li>"
            )
        ods_suggest = (
            "<li>完善解析文件名与映射库 attachment_name 的对齐策略，降低 ODS 导入未匹配率</li>"
        )

    pipeline_desc = (
        "「源文件映射 → 样例获取 → 模板分类 → 字段配置 → 规则解析 → AI 复核 → ODS 模型导入」"
        if ods
        else "「样例获取 → 模板分类 → 字段配置 → 规则解析 → AI 复核」"
    )

    return f"""
    <section id="conclusion" class="section-card conclusion">
      <h2>8. MVP 测试结论</h2>
      <div class="conclusion-verdict">
        <div class="verdict-icon">✓</div>
        <div>
          <h3>总体结论：全链路可行性验证通过，具备继续推进条件</h3>
          <p>本次 MVP 围绕项目全生命周期 <strong>13 类</strong>非结构化批复/证照文件，完成了
          {pipeline_desc}完整链路的小范围实测。
          各环节均可跑通，核心能力得到验证，同时明确了后续优化方向。</p>
        </div>
      </div>
      <div class="summary-grid">
        <div class="stat-card ok"><span>模板覆盖</span><b>13/13</b></div>
        <div class="stat-card ok"><span>解析批次成功</span><b>{batch_ok}/{len(batches)}</b></div>
        <div class="stat-card ok"><span>文件解析完成</span><b>{total_success}/{mvp_files}</b></div>
        <div class="stat-card"><span>平均字段填充率</span><b>{avg_fill:.0f}%</b></div>
        <div class="stat-card ok"><span>AI 复核覆盖</span><b>{len(db['review_by_file'])} 文件</b></div>
        <div class="stat-card"><span>复核后一致率</span><b>{field_pass_rate:.0f}%</b></div>
        <div class="stat-card ok"><span>非空率提升</span><b>{review_stats['before_after']['before_rate']}%→{review_stats['before_after']['after_rate']}%</b></div>
        {ods_stat_cards}
      </div>
      <div class="two-col">
        <div class="callout ok-callout">
          <h3>已验证能力</h3>
          <ul class="compact">
            <li><b>模板体系</b>：13 套 Schema v2 模板预置入库，自动分类匹配 13/13 离线冒烟通过</li>
            <li><b>规则解析</b>：电子证照类 PDF 填充率较高（01_项目备案通知书约 76%）；{high_fill}/{len(fill_rates)} 份样例填充率 ≥50%</li>
            <li><b>AI 复核</b>：对 {review_stats['business_field_total']} 项业务字段逐项比对，修正/补全 {review_stats['before_after']['fields_corrected']} 项；
              非空率由 {review_stats['before_after']['before_rate']}% 提升至 {review_stats['before_after']['after_rate']}%（+{review_stats['before_after']['delta_rate']}pt）</li>
            <li><b>模板复核</b>：{review_stats['template_review']['total']} 份文件完成匹配模板独立复核，调整 {review_stats['template_review']['corrected']} 份</li>
            <li><b>产品流程</b>：「文件智能解析」功能支持按类型批量上传、解析、复核，13 类 MVP 批次均已完成</li>
            {ods_verified}
          </ul>
        </div>
        <div class="callout warn-callout">
          <h3>待改进项</h3>
          <ul class="compact">
            <li><b>样例获取</b>：下载仅覆盖网盘接口小样本（{total_ok}/{total_ok + total_fail}），工改共享接口需策略开通，公共资源交易附件未纳入</li>
            <li><b>复杂版式</b>：表格版式证照、多页 jpg 扫描件、分页切割图片的 OCR 与字段抽取率偏低</li>
            <li><b>规则精度</b>：04_用地预审与选址意见书、08_建设工程消防设计审查等类型填充率不足 30%，需结合更多样例调优 extraction_rules</li>
            <li><b>源文件缺口</b>：06_建设工程规划许可证等类型仍有 {batch_partial} 个批次因样例未齐而部分成功</li>
            {ods_improve}
          </ul>
        </div>
      </div>
      <div class="callout">
        <h3>后续建议</h3>
        <ol class="compact">
          <li>扩大样例覆盖面：协调开通工改共享网盘策略，补充各类型 5–10 份典型样例</li>
          <li>针对低填充率类型（04_用地预审与选址意见书、08_建设工程消防设计审查、07_施工图设计审批等）专项优化字段规则与 OCR 预处理</li>
          <li>建立「规则解析 + AI 复核 + 人工抽检」三级质量闭环，持续迭代模板与 prompt</li>
          {ods_suggest}
          <li>在样例充足后开展准确率量化评估，为正式上线设定验收指标</li>
        </ol>
      </div>
    </section>
    """


def build_html(db: dict, md_urls: dict) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    mvp_files = sum(len(db["files_by_template"].get(c, [])) for c in LIFECYCLE_CODES)
    pfi_artifacts = copy_parsed_file_import_artifacts()
    ods_report = load_ods_import_report()
    summary = {
        "generated_at": now,
        "mvp_date": MVP_DATE,
        "template_count": len(db["templates"]),
        "mvp_parse_batches": len(db["mvp_parse_batches"]),
        "mvp_parse_files": mvp_files,
        "mvp_review_batches": len(db["mvp_review_batches"]),
        "mvp_review_files": len(db["review_by_file"]),
    }
    ods_kpi = ""
    if ods_report:
        templates = ods_report.get("templates") or []
        ods_matched = sum(int(t.get("matched") or 0) for t in templates)
        ods_skipped = sum(int(t.get("skipped_unmatched") or 0) for t in templates)
        summary["ods_import_matched"] = ods_matched
        summary["ods_import_skipped"] = ods_skipped
        ods_kpi = f"""
      <div><span>ODS 入库</span><b>{ods_matched}</b></div>
      <div><span>ODS 跳过</span><b>{ods_skipped}</b></div>"""
    write_json("summary.json", summary)

    body = (
        build_source_mapping_section(ods_report, pfi_artifacts)
        + build_download_section(md_urls)
        + build_classification_section(db)
        + build_field_config_section(db)
        + build_parse_section(db)
        + build_review_section(db)
        + build_ods_import_section(ods_report, pfi_artifacts)
        + build_conclusion_section(db, md_urls, ods_report)
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>文件智能解析 MVP 测试报告</title>
<style>
  :root {{
    --sidebar-w: 220px;
    --bg: #f8fafc;
    --card: #fff;
    --border: #e2e8f0;
    --primary: #2563eb;
    --text: #1e293b;
    --muted: #64748b;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Segoe UI", "Microsoft YaHei", sans-serif; color: var(--text); background: var(--bg); }}
  .layout {{ display: flex; min-height: 100vh; }}
  .sidebar {{
    width: var(--sidebar-w); flex-shrink: 0; background: #1e293b; color: #e2e8f0;
    position: fixed; top: 0; left: 0; bottom: 0; overflow-y: auto; padding: 20px 0;
  }}
  .sidebar h1 {{ font-size: 15px; margin: 0 16px 4px; color: #fff; line-height: 1.4; }}
  .sidebar .meta {{ font-size: 11px; color: #94a3b8; margin: 0 16px 16px; }}
  .sidebar nav a {{
    display: block; padding: 10px 16px; color: #cbd5e1; text-decoration: none; font-size: 13px;
    border-left: 3px solid transparent;
  }}
  .sidebar nav a:hover {{ background: #334155; color: #fff; }}
  .sidebar nav a.active {{ background: #334155; color: #fff; border-left-color: var(--primary); }}
  .sidebar .kpi-mini {{ margin: 16px; padding: 12px; background: #334155; border-radius: 8px; font-size: 12px; }}
  .sidebar .kpi-mini div {{ display: flex; justify-content: space-between; margin: 4px 0; }}
  .sidebar .kpi-mini b {{ color: #4ade80; }}
  .main {{ margin-left: var(--sidebar-w); flex: 1; padding: 24px 32px 48px; max-width: 1100px; }}
  .page-header {{ margin-bottom: 24px; }}
  .page-header h2 {{ margin: 0; font-size: 22px; }}
  .page-header p {{ margin: 6px 0 0; color: var(--muted); font-size: 14px; }}
  .section-card {{
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 24px; margin-bottom: 24px; box-shadow: 0 1px 3px rgba(0,0,0,.04);
  }}
  .section-card > h2 {{ margin: 0 0 16px; font-size: 18px; color: var(--primary); }}
  .section-desc {{ color: var(--muted); font-size: 13px; margin: -8px 0 16px; }}
  .summary-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin-bottom: 20px; }}
  .stat-card {{ background: #f1f5f9; border-radius: 8px; padding: 14px 16px; }}
  .stat-card span {{ display: block; font-size: 12px; color: var(--muted); }}
  .stat-card b {{ font-size: 24px; }}
  .stat-card.ok {{ background: #f0fdf4; border: 1px solid #bbf7d0; }}
  .stat-card.ok b {{ color: #15803d; }}
  .stat-card.warn {{ background: #fffbeb; border: 1px solid #fde68a; }}
  .stat-card.warn b {{ color: #b45309; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 16px; }}
  @media (max-width: 900px) {{ .two-col {{ grid-template-columns: 1fr; }} .sidebar {{ display: none; }} .main {{ margin-left: 0; }} }}
  .callout {{ background: #eff6ff; border-radius: 8px; padding: 14px 16px; font-size: 13px; }}
  .callout h3 {{ margin: 0 0 8px; font-size: 14px; }}
  ul.compact {{ margin: 0; padding-left: 18px; }}
  ul.compact li {{ margin: 6px 0; }}
  .bar-row {{ display: flex; align-items: center; gap: 8px; margin: 6px 0; font-size: 12px; }}
  .bar-label {{ width: 120px; flex-shrink: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .bar-track {{ flex: 1; height: 18px; background: #e2e8f0; border-radius: 4px; overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 4px; transition: width .3s; }}
  .bar-val {{ width: 36px; text-align: right; font-weight: 600; }}
  .pie-chart-wrap {{ display: flex; flex-wrap: wrap; align-items: flex-start; gap: 16px; }}
  .pie-svg {{ flex-shrink: 0; }}
  .pie-legend {{ flex: 1; min-width: 180px; max-height: 280px; overflow-y: auto; font-size: 11px; }}
  .pie-legend-item {{ display: flex; align-items: center; gap: 6px; margin: 4px 0; }}
  .pie-swatch {{ width: 10px; height: 10px; border-radius: 2px; flex-shrink: 0; }}
  .pie-legend-label {{ flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .pie-legend-val {{ color: var(--muted); white-space: nowrap; }}
  table.compact-table {{ width: 100%; border-collapse: collapse; font-size: 13px; margin: 12px 0; }}
  table.compact-table th, table.compact-table td {{ border: 1px solid var(--border); padding: 8px 10px; text-align: left; }}
  table.compact-table th {{ background: #f1f5f9; }}
  table.field-table {{ width: 100%; border-collapse: collapse; font-size: 12px; margin: 8px 0; }}
  table.field-table th, table.field-table td {{ border: 1px solid var(--border); padding: 6px 8px; }}
  table.field-table th {{ background: #f8fafc; }}
  .field-panels {{ margin-top: 12px; }}
  .field-panel {{ border: 1px solid var(--border); border-radius: 8px; margin: 8px 0; padding: 0 12px 12px; }}
  .field-panel summary {{ cursor: pointer; font-weight: 600; padding: 10px 0; font-size: 13px; }}
  details summary {{ cursor: pointer; font-weight: 600; font-size: 13px; margin: 8px 0; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }}
  .badge-ok {{ background: #dcfce7; color: #166534; }}
  .badge-warn {{ background: #fef9c3; color: #854d0e; }}
  .badge-fail {{ background: #fee2e2; color: #991b1b; }}
  .badge-review-attn {{ background: #ffedd5; color: #c2410c; }}
  .badge-neutral {{ background: #f1f5f9; color: #475569; }}
  .stat-note {{ font-size: 12px; color: var(--muted); margin: 6px 0 0; }}
  .conclusion-verdict {{ display: flex; gap: 16px; align-items: flex-start; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 10px; padding: 20px; margin-bottom: 20px; }}
  .verdict-icon {{ width: 40px; height: 40px; background: #22c55e; color: #fff; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 20px; flex-shrink: 0; }}
  .conclusion-verdict h3 {{ margin: 0 0 8px; font-size: 16px; color: #15803d; }}
  .conclusion-verdict p {{ margin: 0; font-size: 14px; }}
  .ok-callout {{ background: #f0fdf4; border: 1px solid #bbf7d0; }}
  .warn-callout {{ background: #fffbeb; border: 1px solid #fde68a; }}
  .status-pills {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  code {{ background: #f1f5f9; padding: 1px 5px; border-radius: 3px; font-size: 12px; }}
  a {{ color: var(--primary); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  .muted {{ color: var(--muted); }}
  .footer {{ margin-top: 24px; font-size: 12px; color: var(--muted); }}
</style>
</head>
<body>
<div class="layout">
  <aside class="sidebar">
    <h1>文件智能解析<br/>MVP 测试报告</h1>
    <p class="meta">{now}<br/>MVP 日期 {MVP_DATE}</p>
    <nav>
      <a href="#source-mapping">1. 源文件映射</a>
      <a href="#download">2. URL 下载</a>
      <a href="#classification">3. 模板分类</a>
      <a href="#field-config">4. 字段配置</a>
      <a href="#parse">5. 文件解析</a>
      <a href="#review">6. AI 复核</a>
      <a href="#ods-import">7. ODS 模型导入</a>
      <a href="#conclusion">8. 测试结论</a>
    </nav>
    <div class="kpi-mini">
      <div><span>模板</span><b>{summary['template_count']}</b></div>
      <div><span>解析文件</span><b>{summary['mvp_parse_files']}</b></div>
      <div><span>复核批次</span><b>{summary['mvp_review_batches']}</b></div>
      <div><span>复核文件</span><b>{summary['mvp_review_files']}</b></div>{ods_kpi}
    </div>
  </aside>
  <main class="main">
    <div class="page-header">
      <h2>项目全生命周期 · 13 类非结构化文件 MVP 可行性测试</h2>
      <p>覆盖 源文件映射 → URL 样例下载 → 模板分类 → 字段配置 → 解析 → AI 复核 → ODS 模型导入 全链路（MVP 批次：{MVP_DATE} · 测试01）</p>
    </div>
    {body}
    <p class="footer">报告目录 uploads/doc_parse/mvp_report/ · 明细 JSON 见 artifacts/</p>
  </main>
</div>
<script>
document.querySelectorAll('.sidebar nav a[href^="#"]').forEach(a => {{
  a.addEventListener('click', e => {{
    document.querySelectorAll('.sidebar nav a').forEach(x => x.classList.remove('active'));
    a.classList.add('active');
  }});
}});
const obs = new IntersectionObserver(entries => {{
  entries.forEach(e => {{
    if (e.isIntersecting) {{
      const id = e.target.id;
      document.querySelectorAll('.sidebar nav a').forEach(a => {{
        a.classList.toggle('active', a.getAttribute('href') === '#' + id);
      }});
    }}
  }});
}}, {{ rootMargin: '-20% 0px -70% 0px' }});
document.querySelectorAll('section[id]').forEach(s => obs.observe(s));
</script>
</body>
</html>"""


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    if ARTIFACTS.exists():
        shutil.rmtree(ARTIFACTS)
    ARTIFACTS.mkdir(parents=True)

    md_urls = parse_md_urls()
    db = fetch_db()
    html_content = build_html(db, md_urls)
    out = REPORT_DIR / "index.html"
    out.write_text(html_content, encoding="utf-8")
    print(f"Report: {out}")
    print(f"MVP parse batches: {len(db['mvp_parse_batches'])}")
    print(f"MVP review batches: {len(db['mvp_review_batches'])}")
    print(f"MVP files: {len(db['mvp_file_ids'])}")


if __name__ == "__main__":
    main()
