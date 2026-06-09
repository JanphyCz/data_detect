#!/usr/bin/env python
"""项目全生命周期：逻辑模型 -> 物理模型映射 V2。"""
import argparse
import json
import sys
from pathlib import Path

import yaml

PM_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PM_DIR.parents[1]
sys.path.insert(0, str(PM_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import importlib.util

_cfg_spec = importlib.util.spec_from_file_location("project_config", PROJECT_ROOT / "config.py")
_project_config = importlib.util.module_from_spec(_cfg_spec)
assert _cfg_spec.loader is not None
_cfg_spec.loader.exec_module(_project_config)
Config = _project_config.Config

from pipeline.export_workbook import export_workbook, write_summary_and_issues  # noqa: E402
from pipeline.ingest_logic import parse_logic_excel, save_logic_json  # noqa: E402
from pipeline.ingest_physical import load_physical_context  # noqa: E402
from pipeline.agent_review_bundle import write_agent_review_bundle  # noqa: E402
from pipeline.llm_review import run_llm_review  # noqa: E402
from pipeline.phase0_profile import (  # noqa: E402
    build_cross_system_relations,
    build_source_system_profile,
    build_table_semantic_cards_rule,
    save_phase0,
)
from pipeline.llm_review import enrich_table_cards_with_llm  # noqa: E402
from pipeline.primary_table import resolve_primary_tables  # noqa: E402
from pipeline.relations import compute_relationships, graph_bonus_and_hubs  # noqa: E402
from pipeline.score_fields import score_fields  # noqa: E402
from pipeline.score_tables import score_tables_top3  # noqa: E402


def _primary_meta_rows(primary_meta_by_key, entities):
    rows = []
    for entity in entities:
        key = (entity.stage, entity.link, entity.event, entity.entity_code, entity.table_cn)
        meta = primary_meta_by_key.get(key, {})
        if not meta:
            continue
        rows.append({
            "项目阶段": entity.stage,
            "环节": entity.link,
            "事件": entity.event,
            "逻辑信息表英文": entity.entity_code,
            "逻辑信息表中文": entity.table_cn,
            "裁定主表": meta.get("primary_table_name"),
            "主表row_count": meta.get("primary_row_count"),
            "主表裁定分": meta.get("primary_score"),
            "字段覆盖率": meta.get("primary_field_coverage"),
            "存在竞争": "是" if meta.get("disputed") else "否",
            "候选表JSON": json.dumps(meta.get("candidates", []), ensure_ascii=False),
        })
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-llm",
        action="store_true",
        help="跳过外部 AI API（默认行为；与不加参数相同）",
    )
    parser.add_argument(
        "--use-external-llm",
        action="store_true",
        help="启用 config/llm_review.yaml + TABLE_TYPE_AI_* 外部接口（非 Cursor Agent）",
    )
    args = parser.parse_args()
    use_external_llm = args.use_external_llm and not args.skip_llm

    output_dir = PROJECT_ROOT / "output"
    config_dir = PM_DIR / "config"
    intermediate = PM_DIR / "intermediate"
    logic_excel = output_dir / "项目全生命周期-逻辑模型表结构.xlsx"
    out_excel = output_dir / "项目全生命周期-物理模型映射.xlsx"
    out_excel_v1 = output_dir / "项目全生命周期-物理模型映射-规则初版.xlsx"

    if not logic_excel.exists():
        raise FileNotFoundError(f"缺少逻辑模型 Excel: {logic_excel}")

    weights = yaml.safe_load((config_dir / "scoring_weights.yaml").read_text(encoding="utf-8"))
    stage_cfg = yaml.safe_load((config_dir / "stage_alignment.yaml").read_text(encoding="utf-8"))
    distinct_cfg = weights.get("distinct", {})

    print("[0/8] 阶段0 准备：解析逻辑模型 ...")
    entities, summary = parse_logic_excel(logic_excel, config_dir)
    save_logic_json(entities, summary, intermediate)

    print("[1/8] 加载物理元数据与探查证据 ...")
    engine, tables, fields_by_table, quality_by_field, code_by_field, catalog = load_physical_context(
        Config.SQLALCHEMY_DATABASE_URI, config_dir, intermediate
    )

    print("[2/8] 预计算关系（枢纽发现）...")
    heavy_ids = sorted(tables.keys(), key=lambda tid: tables[tid].row_count, reverse=True)[:80]
    rel_pre = compute_relationships(
        engine, heavy_ids, tables, fields_by_table, code_by_field, quality_by_field,
        distinct_limit=distinct_cfg.get("per_field_limit", 0),
        fk_distinct_limit=distinct_cfg.get("fk_field_limit", 2000),
        field_cap=distinct_cfg.get("relation_field_cap", 260),
        pk_only_load=distinct_cfg.get("pk_only", True),
    )
    graph_bonus, hubs = graph_bonus_and_hubs(rel_pre)

    print("[3/8] 阶段0 语义画像 ...")
    source_profile = build_source_system_profile(tables, catalog, hubs)
    table_cards = build_table_semantic_cards_rule(tables, fields_by_table)
    if use_external_llm:
        llm_cfg = yaml.safe_load((config_dir / "llm_review.yaml").read_text(encoding="utf-8"))
        llm_cfg["enabled"] = True
        table_cards = enrich_table_cards_with_llm(
            tables, fields_by_table, table_cards, llm_cfg, _project_config
        )
    cross_rel = build_cross_system_relations(rel_pre, tables)
    save_phase0(intermediate, source_profile, table_cards, cross_rel)

    print("[4/8] 逻辑表 Top3 + 主表裁定 ...")
    table_top, table_candidates, table_scores = score_tables_top3(
        entities, tables, fields_by_table, config_dir, graph_bonus_by_table=graph_bonus
    )
    primary_by_key, primary_meta_by_key = resolve_primary_tables(
        entities, table_top, tables, fields_by_table, quality_by_field, config_dir, graph_bonus
    )
    (intermediate / "03_table_scores.json").write_text(
        json.dumps(table_scores, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (intermediate / "03_primary_tables.json").write_text(
        json.dumps({str(k): v for k, v in primary_meta_by_key.items()}, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )

    selected_ids = {tid for rows in table_top.values() for _, tid, _, _ in rows}
    selected_ids |= {tid for tid in primary_by_key.values() if tid}

    print("[5/8] 精算关系（PK全量 distinct）...")
    relationships = compute_relationships(
        engine, [x for x in selected_ids if x], tables, fields_by_table, code_by_field, quality_by_field,
        distinct_limit=distinct_cfg.get("per_field_limit", 0),
        fk_distinct_limit=distinct_cfg.get("fk_field_limit", 2000),
        field_cap=distinct_cfg.get("relation_field_cap", 260),
        pk_only_load=distinct_cfg.get("pk_only", True),
    )
    rel_bonus, _ = graph_bonus_and_hubs(relationships)
    relation_lookup = {tid: rel_bonus.get(tid, 0.0) for tid in selected_ids if tid}

    print("[6/8] 字段映射 + 模型变更标记 ...")
    field_mapping, field_candidates, issues, model_change_rows = score_fields(
        entities, table_top, tables, fields_by_table, quality_by_field, code_by_field,
        config_dir, relation_lookup=relation_lookup,
        primary_by_key=primary_by_key, primary_meta_by_key=primary_meta_by_key,
    )

    outputs_v1 = {
        "field_mapping": field_mapping,
        "table_candidates": table_candidates,
        "field_candidates": field_candidates,
        "relationships": relationships,
        "issues": issues,
        "model_changes": model_change_rows,
        "primary_meta_rows": _primary_meta_rows(primary_meta_by_key, entities),
    }
    export_workbook(out_excel_v1, outputs_v1, weights, stage_cfg)
    summary_v1 = write_summary_and_issues(
        output_dir, field_mapping, table_candidates, issues, hubs, catalog,
        model_change_rows=model_change_rows, version_label="v1-rules",
    )
    print("      规则初版:", out_excel_v1)

    print("[7/8] 复核（默认：规则 + Cursor Agent 复核包；可选外部 API）...")
    field_mapping, corrections, _report = run_llm_review(
        config_dir, _project_config, entities, tables, fields_by_table,
        primary_meta_by_key, field_mapping, field_candidates, issues, model_change_rows,
        intermediate, output_dir, summary_v1, skip_llm=not use_external_llm,
    )

    print("[8/8] 导出终版 + Agent 复核包 ...")
    outputs = {**outputs_v1, "field_mapping": field_mapping}
    export_workbook(out_excel, outputs, weights, stage_cfg)
    summary_v2 = write_summary_and_issues(
        output_dir, field_mapping, table_candidates, issues, hubs, catalog,
        model_change_rows=model_change_rows, version_label="v2",
    )
    agent_bundle = write_agent_review_bundle(output_dir, intermediate, summary_v2)
    print(f"      Agent 复核包: {agent_bundle}")

    print("[+] 生成模型表 DDL 与清洗 SQL ...")
    from pipeline.generate_model_sql import generate_all_sql  # noqa: E402

    sql_info = generate_all_sql(PROJECT_ROOT)
    print(f"      SQL 输出: {sql_info['output_dir']} ({sql_info['entity_count']} 张表)")

    print(json.dumps({"v1": summary_v1, "v2": summary_v2}, ensure_ascii=False, indent=2))
    print(f"完成: {out_excel}")


if __name__ == "__main__":
    main()
