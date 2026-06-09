"""实体级主表裁定。"""
import math
import yaml
from pathlib import Path

from .score_tables import quick_field_match, _field_coverage, _stage_score, _load_stage_alignment
from .table_rules import (
    is_noise_table,
    load_table_rules,
    resolve_primary_override_tid,
    table_bonus_adjustment,
    table_penalty_adjustment,
)
from .text_norm import clean


def _table_avg_completeness(tid, fields_by_table, quality_by_field):
    pfs = fields_by_table.get(tid, [])
    if not pfs:
        return 0.0
    scores = []
    for pf in pfs:
        q = quality_by_field.get(pf.field_id, {})
        comp = float(q.get("completeness_rate") or 0)
        if comp > 1:
            comp /= 100.0
        scores.append(comp)
    return sum(scores) / len(scores) if scores else 0.0


def resolve_primary_tables(
    entities,
    table_top,
    tables,
    fields_by_table,
    quality_by_field,
    config_dir: Path,
    graph_bonus_by_table=None,
    ontology=None,
):
    weights = yaml.safe_load((config_dir / "scoring_weights.yaml").read_text(encoding="utf-8"))
    if ontology is None:
        ontology = yaml.safe_load((config_dir / "field_ontology.yaml").read_text(encoding="utf-8"))
    pt_cfg = weights.get("primary_table", {})
    stage_cfg = _load_stage_alignment(config_dir)
    rules = load_table_rules(config_dir)
    ontology_full = ontology
    graph_bonus_by_table = graph_bonus_by_table or {}

    primary_by_key = {}
    meta_by_key = {}

    for entity in entities:
        logical_key = (entity.stage, entity.link, entity.event, entity.entity_code, entity.table_cn)
        top = table_top.get(logical_key, [])
        if not top:
            continue

        override_tid = resolve_primary_override_tid(entity.entity_code, tables, rules)

        scored = []
        for tscore, tid, table_reason, parts in top:
            table = tables[tid]
            if is_noise_table(table.table_name, rules, ontology_full):
                continue
            c_field, _ = _field_coverage(entity, fields_by_table.get(tid, []), ontology)
            c_stage = _stage_score(entity.stage, table.table_level, stage_cfg)
            row_count = int(table.row_count or 0)
            c_row = min(1.0, math.log10(max(row_count, 1)) / 6.0)
            c_compl = _table_avg_completeness(tid, fields_by_table, quality_by_field)
            c_graph = graph_bonus_by_table.get(tid, 0.0)
            adj_pen = table_penalty_adjustment(table.table_name, entity.entity_code, rules)
            adj_bonus = table_bonus_adjustment(table.table_name, entity.entity_code, rules)
            primary_score = (
                pt_cfg.get("w_field_coverage", 0.38) * c_field
                + pt_cfg.get("w_row_count", 0.22) * c_row
                + pt_cfg.get("w_table_completeness", 0.18) * c_compl
                + pt_cfg.get("w_stage", 0.12) * c_stage
                + pt_cfg.get("w_graph", 0.10) * c_graph
                - adj_pen
                + adj_bonus
            )
            if override_tid and tid == override_tid:
                primary_score += 0.25
            scored.append((primary_score, tscore, tid, table, c_field, c_row, c_compl, table_reason))

        if override_tid and override_tid in tables and not any(s[2] == override_tid for s in scored):
            t = tables[override_tid]
            c_field, _ = _field_coverage(entity, fields_by_table.get(override_tid, []), ontology)
            c_stage = _stage_score(entity.stage, t.table_level, stage_cfg)
            row_count = int(t.row_count or 0)
            c_row = min(1.0, math.log10(max(row_count, 1)) / 6.0)
            c_compl = _table_avg_completeness(override_tid, fields_by_table, quality_by_field)
            c_graph = graph_bonus_by_table.get(override_tid, 0.0)
            inj_score = 0.95 + table_bonus_adjustment(t.table_name, entity.entity_code, rules)
            scored.append(
                (inj_score, 0.5, override_tid, t, c_field, c_row, c_compl, "Agent规则主表覆盖")
            )

        scored.sort(key=lambda x: x[0], reverse=True)
        if not scored:
            continue
        if override_tid and any(s[2] == override_tid for s in scored):
            scored = sorted(scored, key=lambda x: (0 if x[2] == override_tid else 1, -x[0]))
        best = scored[0]
        primary_by_key[logical_key] = best[2]
        meta_by_key[logical_key] = {
            "primary_table_id": best[2],
            "primary_table_name": best[3].table_name,
            "primary_row_count": best[3].row_count,
            "primary_score": round(best[0], 4),
            "primary_field_coverage": round(best[4], 4),
            "candidates": [
                {
                    "table_id": tid,
                    "table_name": t.table_name,
                    "row_count": t.row_count,
                    "primary_score": round(ps, 4),
                    "table_top_score": round(ts, 4),
                }
                for ps, ts, tid, t, *_ in scored[:3]
            ],
            "disputed": len(scored) >= 2 and scored[0][0] - scored[1][0] < 0.08,
        }

    return primary_by_key, meta_by_key
