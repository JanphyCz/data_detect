"""阶段2：LLM 深度复核、纠正与报告。"""
import json
from pathlib import Path

import yaml

from .llm_client import call_chat, extract_json_object


def _load_llm_config(config_dir: Path):
    return yaml.safe_load((config_dir / "llm_review.yaml").read_text(encoding="utf-8"))


def enrich_table_cards_with_llm(tables, fields_by_table, cards, llm_cfg, project_config):
    if not llm_cfg.get("enabled"):
        return cards
    max_n = int(llm_cfg.get("max_table_cards", 60))
    tpl = llm_cfg["prompts"]["table_card"]
    sorted_ids = sorted(cards.keys(), key=lambda k: tables[k].row_count if k in tables else 0, reverse=True)[:max_n]
    for tid in sorted_ids:
        if tid not in tables:
            continue
        t = tables[tid]
        card = cards[tid]
        tl = t.table_level or {}
        prompt = tpl.format(
            table_name=t.table_name,
            table_name_cn=t.table_name_cn,
            row_count=t.row_count,
            lifecycle=card.get("lifecycle", ""),
            business_tags=str(tl.get("final_business_tags", ""))[:300],
            report_snippet=str(tl.get("analysis_report_text", ""))[:400],
            field_samples="、".join(card.get("field_samples", [])[:6]),
        )
        try:
            _, parsed = call_chat(llm_cfg, [{"role": "user", "content": prompt}], project_config)
            if parsed:
                card["business_role"] = parsed.get("business_role") or card["business_role"]
                card["recommended_stages"] = parsed.get("recommended_stages") or []
                card["is_hub_candidate"] = parsed.get("is_hub_candidate")
                card["llm_confidence"] = parsed.get("confidence")
                card["source"] = "llm"
        except Exception as exc:
            card["llm_error"] = str(exc)[:200]
        cards[tid] = card
    return cards


def llm_primary_rulings(entities, primary_meta_by_key, tables, llm_cfg, project_config):
    corrections = []
    if not llm_cfg.get("enabled"):
        return corrections
    tpl = llm_cfg["prompts"]["primary_ruling"]
    count = 0
    for entity in entities:
        key = (entity.stage, entity.link, entity.event, entity.entity_code, entity.table_cn)
        meta = primary_meta_by_key.get(key)
        if not meta or not meta.get("disputed"):
            continue
        if count >= int(llm_cfg.get("max_entity_disputes", 20)):
            break
        count += 1
        prompt = tpl.format(
            entity_cn=entity.table_cn,
            stage=entity.stage,
            link=entity.link,
            candidates_json=json.dumps(meta.get("candidates", []), ensure_ascii=False),
        )
        try:
            _, parsed = call_chat(llm_cfg, [{"role": "user", "content": prompt}], project_config)
            if parsed and parsed.get("primary_table_id"):
                corrections.append({
                    "type": "primary_table",
                    "entity_code": entity.entity_code,
                    "primary_table_id": parsed["primary_table_id"],
                    "reason": parsed.get("reason", ""),
                    "confidence": float(parsed.get("confidence") or 0) / 100.0,
                })
        except Exception as exc:
            corrections.append({"type": "primary_table", "entity_code": entity.entity_code, "error": str(exc)})
    return corrections


def llm_field_corrections(field_mapping, field_candidates, tables, llm_cfg, project_config):
    """灰区字段 LLM 纠正建议。"""
    applied = []
    if not llm_cfg.get("enabled"):
        return field_mapping, applied
    min_conf = float(llm_cfg.get("apply_correction_min_confidence", 0.82))
    max_n = int(llm_cfg.get("max_field_corrections", 80))
    tpl = llm_cfg["prompts"]["field_correction"]

    cand_by_key = {}
    for r in field_candidates:
        k = (r["逻辑信息表英文"], r["逻辑字段名称"])
        cand_by_key.setdefault(k, []).append(r)

    count = 0
    new_mapping = []
    for row in field_mapping:
        conf = float(row.get("综合置信度") or 0) / 100.0
        if not (0.45 <= conf <= 0.72) or row.get("推荐映射类型") == "待补采字段":
            new_mapping.append(row)
            continue
        if count >= max_n:
            new_mapping.append(row)
            continue
        count += 1
        k = (row["逻辑信息表英文"], row["逻辑字段名称"])
        cands = cand_by_key.get(k, [])[:3]
        prompt = tpl.format(
            field_comment=row.get("逻辑字段中文注释"),
            semantic_role=row.get("语义角色"),
            primary_table=row.get("实体主表"),
            candidates_json=json.dumps(cands, ensure_ascii=False, default=str),
        )
        try:
            _, parsed = call_chat(llm_cfg, [{"role": "user", "content": prompt}], project_config)
            if parsed and float(parsed.get("confidence") or 0) / 100.0 >= min_conf:
                fid = parsed.get("field_id") or parsed.get("物理字段ID")
                tid = parsed.get("table_id") or parsed.get("推荐物理表ID")
                corrected = dict(row)
                corrected["纠正前物理表"] = row.get("推荐物理表名")
                corrected["纠正前物理字段"] = row.get("推荐物理字段名")
                if tid and tid in tables:
                    t = tables[tid]
                    corrected["推荐物理表ID"] = tid
                    corrected["推荐物理表名"] = t.table_name
                corrected["LLM纠正说明"] = parsed.get("reason", "")
                applied.append({"row_key": k, "parsed": parsed})
                new_mapping.append(corrected)
                continue
        except Exception:
            pass
        new_mapping.append(row)
    return new_mapping, applied


def generate_review_report_md(stats, issues_sample, model_changes, llm_cfg, project_config):
    if not llm_cfg.get("enabled"):
        return _fallback_report_md(stats, issues_sample, model_changes)
    tpl = llm_cfg["prompts"]["review_report"]
    prompt = tpl.format(stats_json=json.dumps(stats, ensure_ascii=False, indent=2, default=str)[:12000])
    try:
        content, _ = call_chat(
            llm_cfg,
            [{"role": "user", "content": prompt}],
            project_config,
            json_mode=False,
        )
        if content and "#" in content:
            return content
    except Exception:
        pass
    return _fallback_report_md(stats, issues_sample, model_changes)


def _fallback_report_md(stats, issues_sample, model_changes):
    lines = [
        "# 物理模型映射复核报告",
        "",
        "## 总体结论",
        f"- 逻辑字段数：{stats.get('logical_field_count')}",
        f"- 非待补采映射占比：{stats.get('field_mapped_non_pending_ratio', 0):.1%}",
        f"- 高置信字段占比：{stats.get('field_high_confidence_ratio', 0):.1%}",
        f"- 主表字段集中度：{stats.get('primary_table_concentration_ratio', 0):.1%}",
        f"- 待复核项：{stats.get('issue_count')}",
        "",
        "## 模型变更",
        f"- 删除待确认：{stats.get('delete_pending_count', 0)}",
        f"- 补充待确认：{stats.get('supplement_pending_count', 0)}",
        "",
        "## P0 样本",
    ]
    for item in issues_sample[:15]:
        lines.append(f"- [{item.get('复核维度')}] {item.get('逻辑信息表')} / {item.get('逻辑字段')}: {item.get('说明', '')[:80]}")
    return "\n".join(lines)


def run_llm_review(
    config_dir: Path,
    project_config,
    entities,
    tables,
    fields_by_table,
    primary_meta_by_key,
    field_mapping,
    field_candidates,
    issues,
    model_change_rows,
    intermediate_dir: Path,
    output_dir: Path,
    summary_stats: dict,
    skip_llm: bool = False,
):
    llm_cfg = _load_llm_config(config_dir)
    if skip_llm:
        llm_cfg["enabled"] = False

    corrections = {"primary": [], "fields": [], "errors": []}

    report_md = _fallback_report_md(
        summary_stats,
        [i for i in issues if i.get("优先级") == "P0"][:20],
        model_change_rows,
    )

    if llm_cfg.get("enabled"):
        try:
            api_key = getattr(project_config.Config, "TABLE_TYPE_AI_API_KEY", "")
            if llm_cfg.get("skip_if_no_api_key") and not api_key:
                llm_cfg["enabled"] = False
            else:
                corrections["primary"] = llm_primary_rulings(
                    entities, primary_meta_by_key, tables, llm_cfg, project_config
                )
                field_mapping, corrections["fields"] = llm_field_corrections(
                    field_mapping, field_candidates, tables, llm_cfg, project_config
                )
                report_md = generate_review_report_md(
                    summary_stats,
                    issues[:30],
                    model_change_rows,
                    llm_cfg,
                    project_config,
                )
        except Exception as exc:
            corrections["errors"].append(str(exc))

    (intermediate_dir / "04_llm_corrections.json").write_text(
        json.dumps(corrections, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    (output_dir / "物理模型映射-复核报告.md").write_text(report_md, encoding="utf-8")
    return field_mapping, corrections, report_md
