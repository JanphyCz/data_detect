"""为 Cursor Agent（对话内 LLM）生成可读的深度复核输入包。

不调用项目 .env 中的外部 AI 接口；供用户在 Cursor 中 @ 本文件后请 Agent 撰写复核结论与纠正建议。
"""
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _read_issues_csv(path: Path, limit: int = 0) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if limit > 0:
        return rows[:limit]
    return rows


def _format_primary_disputes(primary_meta: dict) -> list[str]:
    lines = []
    if not isinstance(primary_meta, dict):
        return lines
    for key, meta in primary_meta.items():
        if not isinstance(meta, dict) or not meta.get("disputed"):
            continue
        if isinstance(key, str) and key.startswith("("):
            parts = key.strip("()").replace("'", "").split(", ")
            entity_cn = parts[-1] if parts else key
        else:
            entity_cn = str(key)
        lines.append(
            f"- **{entity_cn}** | 当前主表: `{meta.get('primary_table_name')}` "
            f"(row_count={meta.get('primary_row_count')}, 字段覆盖率={meta.get('primary_field_coverage')})"
        )
        for c in (meta.get("candidates") or [])[:4]:
            lines.append(
                f"  - 候选: `{c.get('table_name')}` score={c.get('score')} "
                f"row_count={c.get('row_count')} coverage={c.get('field_coverage')}"
            )
    return lines


def build_agent_review_markdown(
    output_dir: Path,
    intermediate_dir: Path,
    summary_stats: dict | None = None,
    *,
    p0_limit: int = 45,
    p1_limit: int = 25,
) -> str:
    """汇总规则引擎产出，供 Cursor Agent 深度复核。"""
    summary_path = output_dir / "物理模型映射-质量摘要.json"
    issues_path = output_dir / "物理模型映射-待复核清单.csv"
    primary_path = intermediate_dir / "03_primary_tables.json"
    corrections_path = intermediate_dir / "04_llm_corrections.json"

    stats = summary_stats or _read_json(summary_path) or {}
    primary_meta = _read_json(primary_path) or {}
    corrections = _read_json(corrections_path) or {}
    all_issues = _read_issues_csv(issues_path)
    p0 = [r for r in all_issues if r.get("优先级") == "P0"][:p0_limit]
    p1 = [r for r in all_issues if r.get("优先级") == "P1"][:p1_limit]

    disputed_lines = _format_primary_disputes(primary_meta)
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        "# 物理模型映射 — Cursor Agent 深度复核包",
        "",
        f"> 生成时间: {ts}  ",
        "> **用途**: 在 Cursor 对话中 @ 本文件，请 Agent（对话内 LLM）做语义/业务裁定；**不要**依赖 `TABLE_TYPE_AI_*` 等外部 API。",
        "",
        "## 1. 质量摘要（规则引擎）",
        "",
        f"| 指标 | 值 |",
        f"|------|-----|",
        f"| 逻辑字段数 | {stats.get('logical_field_count', '—')} |",
        f"| 非待补采映射占比 | {stats.get('field_mapped_non_pending_ratio', 0):.1%} |",
        f"| 高置信(≥78%)字段占比 | {stats.get('field_high_confidence_ratio', 0):.1%} |",
        f"| 主表字段集中度 | {stats.get('primary_table_concentration_ratio', 0):.1%} |",
        f"| 待复核项总数 | {stats.get('issue_count', '—')} |",
        f"| P0 项 | {stats.get('p0_issue_count', '—')} |",
        f"| 删除-待确认 / 补充-待确认 | {stats.get('delete_pending_count', 0)} / {stats.get('supplement_pending_count', 0)} |",
        "",
        "## 2. 主表竞争（需 Agent 裁定）",
        "",
    ]
    if disputed_lines:
        lines.extend(disputed_lines)
    else:
        lines.append("- （无 `disputed` 记录，或缺少 `intermediate/03_primary_tables.json`）")

    lines.extend([
        "",
        "## 3. P0 待复核样本",
        "",
        "| 逻辑表 | 逻辑字段 | 实体主表 | 推荐物理表.字段 | 置信度 | 说明 |",
        "|--------|----------|----------|-----------------|--------|------|",
    ])
    for r in p0:
        phys = f"{r.get('推荐物理表', '')}.{r.get('推荐物理字段', '')}"
        lines.append(
            f"| {r.get('逻辑信息表', '')} | {r.get('逻辑字段', '')} | "
            f"{r.get('实体主表', '')} | {phys} | {r.get('置信度', '')} | "
            f"{(r.get('说明') or '')[:60]} |"
        )

    lines.extend([
        "",
        "## 4. P1 待复核样本（节选）",
        "",
        "| 逻辑表 | 逻辑字段 | 推荐物理表.字段 | 置信度 |",
        "|--------|----------|-----------------|--------|",
    ])
    for r in p1:
        phys = f"{r.get('推荐物理表', '')}.{r.get('推荐物理字段', '')}"
        lines.append(
            f"| {r.get('逻辑信息表', '')} | {r.get('逻辑字段', '')} | {phys} | {r.get('置信度', '')} |"
        )

    hub = stats.get("hub_tables") or []
    if hub:
        lines.extend(["", "## 5. 关系枢纽表（Top）", ""])
        for h in hub[:8]:
            lines.append(f"- `{h.get('table_id')}` hub_score={h.get('hub_score')}")

    ext_corr = corrections.get("primary") or corrections.get("fields")
    if ext_corr:
        lines.extend([
            "",
            "## 6. 外部 API 纠正记录（如有 `--use-external-llm`）",
            "",
            "```json",
            json.dumps(corrections, ensure_ascii=False, indent=2)[:4000],
            "```",
        ])

    lines.extend([
        "",
        "## 7. 请 Agent 输出的交付物",
        "",
        "1. **Markdown 复核报告**（覆盖：总体结论、表级映射合理性、字段完整性、模型变更建议、P0 人工项）→ 建议写入 `output/物理模型映射-复核报告-Agent.md`",
        "2. **主表裁定表**（仅 disputed 实体）：推荐 `primary_table_id`、理由、置信度",
        "3. **字段纠正清单**（仅明显误映射）：逻辑表/字段 → 建议物理表.字段",
        "4. 若需回写 Excel，说明应改的 Sheet 行键（逻辑表+逻辑字段）",
        "",
        "## 8. 参考文件路径",
        "",
        f"- 终版 Excel: `{output_dir / '项目全生命周期-物理模型映射.xlsx'}`",
        f"- 规则初版: `{output_dir / '项目全生命周期-物理模型映射-规则初版.xlsx'}`",
        f"- 待复核 CSV: `{issues_path}`",
        f"- 表级评分: `{intermediate_dir / '03_table_scores.json'}`",
        f"- 主表元数据: `{primary_path}`",
    ])
    return "\n".join(lines)


def write_agent_review_bundle(
    output_dir: Path,
    intermediate_dir: Path,
    summary_stats: dict | None = None,
) -> Path:
    md = build_agent_review_markdown(output_dir, intermediate_dir, summary_stats)
    out_path = output_dir / "物理模型映射-Agent复核包.md"
    out_path.write_text(md, encoding="utf-8")
    return out_path
