import json
import math
from collections import defaultdict
from pathlib import Path

import yaml

from .models import LogicalEntity
from .table_rules import is_noise_table, load_table_rules, table_bonus_adjustment, table_penalty_adjustment
from .text_norm import clean, compact_text, jaccard, norm_text, ratio, tokenize_cn_en


def _load_weights(config_dir: Path):
    return yaml.safe_load((config_dir / "scoring_weights.yaml").read_text(encoding="utf-8"))


def _load_stage_alignment(config_dir: Path):
    return yaml.safe_load((config_dir / "stage_alignment.yaml").read_text(encoding="utf-8"))


def _stage_score(logical_stage, table_level, stage_cfg):
    cfg = (stage_cfg.get("stage_keywords") or {}).get(logical_stage, {})
    if not cfg:
        return 0.5
    text = " ".join(
        [
            clean(table_level.get("lifecycle_stage_lv1")),
            clean(table_level.get("lifecycle_stage_lv2")),
            clean(table_level.get("lifecycle_stage_full")),
        ]
    )
    hits = 0
    total = 0
    for group in ("lv1", "lv2", "link_hints"):
        for kw in cfg.get(group, []):
            total += 1
            if kw and kw in text:
                hits += 1
    return hits / total if total else 0.5


def _bag_overlap(logical_bag, physical_bag):
    if not logical_bag or not physical_bag:
        return 0.0
    return jaccard(logical_bag, physical_bag)


def quick_field_match(lf, pf, ontology_roles):
    lfn = norm_text(lf.field_code)
    pfn = norm_text(pf.field_name)
    if lfn and pfn and (lfn == pfn or lfn.replace("_", "") == pfn.replace("_", "")):
        return 1.0
    if lfn and pfn and (lfn in pfn or pfn in lfn):
        return 0.78
    cn = 0.0
    if lf.field_comment and pf.field_name_cn:
        if lf.field_comment == pf.field_name_cn:
            cn = 1.0
        elif lf.field_comment in pf.field_name_cn or pf.field_name_cn in lf.field_comment:
            cn = 0.85
        else:
            cn = ratio(lf.field_comment, pf.field_name_cn)
    tok = jaccard(tokenize_cn_en(f"{lf.field_code} {lf.field_comment}"), pf.tokens)
    role_cfg = ontology_roles.get(lf.semantic_role, {})
    role_hit = 0.0
    for pat in role_cfg.get("en_patterns", []) + role_cfg.get("cn_patterns", []):
        p = norm_text(pat) if len(pat) < 20 else pat
        if isinstance(p, str) and p and (p in pfn or (isinstance(pat, str) and pat in pf.field_name_cn)):
            role_hit = 0.75
            break
    return max(tok * 0.45 + cn * 0.4 + role_hit * 0.15, cn * 0.7, tok * 0.6)


def _field_coverage(entity: LogicalEntity, physical_fields, ontology):
    roles = ontology.get("roles", {})
    sims = []
    for lf in entity.fields:
        best = 0.0
        for pf in physical_fields:
            best = max(best, quick_field_match(lf, pf, roles))
        sims.append((best, lf.field_weight))
    if not sims:
        return 0.0, 0.0
    weighted = sum(s * w for s, w in sims) / sum(w for _, w in sims)
    strong = sum(1 for s, _ in sims if s >= 0.62) / len(sims)
    core_miss = any(
        s < 0.45 for (s, _), lf in zip(sims, entity.fields) if lf.semantic_role == "project_code"
    )
    return weighted * 0.75 + strong * 0.25, 0.0 if not core_miss else -0.12


def _tags_score(entity, table):
    tl = table.table_level or {}
    tags_raw = tl.get("final_business_tags")
    text = clean(tags_raw)
    if isinstance(tags_raw, list):
        text = " ".join(str(x) for x in tags_raw)
    bag = tokenize_cn_en(f"{entity.link} {entity.event} {entity.table_cn} {text}")
    return _bag_overlap(tokenize_cn_en(f"{entity.link} {entity.event}"), bag)


def _noise_penalty(table_name, ontology, weights, entity_code="", rules=None):
    if rules and is_noise_table(table_name, rules, ontology):
        return float(weights.get("table_score", {}).get("noise_penalty", 0.35))
    tokens = set(norm_text(table_name).replace("_", " ").split())
    noise = set(ontology.get("noise_table_tokens", []))
    base = float(weights.get("table_score", {}).get("noise_penalty", 0.35))
    if tokens & noise:
        return base
    if any(n in norm_text(table_name) for n in noise):
        return base * 0.85
    extra = table_penalty_adjustment(table_name, entity_code, rules or {})
    return extra


def recall_table_ids(entity, tables, fields_by_table, stage_cfg, ontology, weights, rules=None):
    rc = weights["recall"]
    rules = rules or {}
    logical_bag = tokenize_cn_en(
        f"{entity.stage} {entity.link} {entity.event} {entity.table_cn} "
        + " ".join(f.field_comment for f in entity.fields[:15])
    )
    roles = ontology.get("roles", {})
    scored = []
    for tid, table in tables.items():
        if is_noise_table(table.table_name, rules, ontology):
            continue
        s_stage = _stage_score(entity.stage, table.table_level, stage_cfg)
        s_bag = _bag_overlap(logical_bag, table.word_bag)
        core_hits = []
        for lf in entity.fields:
            if lf.semantic_role not in ("project_code", "project_name", "approval_doc"):
                continue
            best = max(
                (quick_field_match(lf, pf, roles) for pf in fields_by_table.get(tid, [])),
                default=0.0,
            )
            core_hits.append(best)
        s_core = sum(core_hits) / len(core_hits) if core_hits else 0.3
        score = rc["w_stage"] * s_stage + rc["w_bag"] * s_bag + rc["w_core"] * s_core
        if score >= rc["threshold"]:
            scored.append((score, tid))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [tid for _, tid in scored[: rc["max_tables"]]]


def score_tables_top3(
    entities: list[LogicalEntity],
    tables,
    fields_by_table,
    config_dir: Path,
    graph_bonus_by_table: dict | None = None,
):
    weights = _load_weights(config_dir)
    stage_cfg = _load_stage_alignment(config_dir)
    ontology = yaml.safe_load((config_dir / "field_ontology.yaml").read_text(encoding="utf-8"))
    rules = load_table_rules(config_dir)
    ts = weights["table_score"]
    graph_bonus_by_table = graph_bonus_by_table or {}

    table_top = {}
    table_candidate_rows = []
    all_scores_dump = []

    for entity in entities:
        logical_key = (entity.stage, entity.link, entity.event, entity.entity_code, entity.table_cn)
        recall_ids = recall_table_ids(entity, tables, fields_by_table, stage_cfg, ontology, weights, rules)
        if not recall_ids:
            recall_ids = list(tables.keys())[:120]

        scored = []
        for tid in recall_ids:
            table = tables[tid]
            if is_noise_table(table.table_name, rules, ontology):
                continue
            pfields = fields_by_table.get(tid, [])
            c_field, core_pen = _field_coverage(entity, pfields, ontology)
            c_stage = _stage_score(entity.stage, table.table_level, stage_cfg)
            probe_text = clean((table.table_level or {}).get("analysis_report_text", ""))[:500]
            c_probe = ratio(
                f"{entity.link} {entity.event} {entity.table_cn}",
                probe_text or table.table_name_cn,
            )
            c_tags = _tags_score(entity, table)
            row_count = int(table.row_count or 0)
            c_data = min(1.0, math.log10(max(row_count, 1)) / 6.0)
            tl = table.table_level or {}
            conf = float(tl.get("final_confidence") or 0)
            c_qual = min(1.0, conf / 100.0) if conf else 0.55
            c_graph = graph_bonus_by_table.get(tid, 0.0)
            p_noise = _noise_penalty(
                table.table_name, ontology, weights, entity.entity_code, rules
            )
            t_bonus = table_bonus_adjustment(table.table_name, entity.entity_code, rules)

            score = (
                ts["w_field_coverage"] * c_field
                + ts["w_stage"] * c_stage
                + ts["w_probe"] * c_probe
                + ts["w_tags"] * c_tags
                + ts["w_data"] * (c_data * 0.6 + c_qual * 0.4)
                + ts["w_graph"] * c_graph
                + core_pen
                - p_noise
                + t_bonus
            )
            if len(pfields) < max(3, len(entity.fields) * ts["field_min_ratio"]) and c_field < 0.25:
                continue
            if "stat" in norm_text(table.table_name) and "统计" not in entity.table_cn:
                score = min(score, ts["cap_non_stats"])
            score = max(0.0, min(1.0, score))
            if score >= ts["min_score_top3"]:
                reason = (
                    f"字段覆盖={c_field:.2f}；阶段={c_stage:.2f}；探查定位={c_probe:.2f}；"
                    f"标签={c_tags:.2f}；规模={row_count}；图纽带={c_graph:.2f}"
                )
                if p_noise:
                    reason += "；噪声降权"
                scored.append(
                    (score, tid, reason, {
                        "c_field": c_field,
                        "c_stage": c_stage,
                        "c_probe": c_probe,
                        "c_tags": c_tags,
                        "c_data": c_data,
                        "c_graph": c_graph,
                    })
                )
                all_scores_dump.append({
                    "entity_code": entity.entity_code,
                    "table_id": tid,
                    "table_name": table.table_name,
                    "score": round(score, 4),
                })

        scored.sort(key=lambda x: x[0], reverse=True)
        top3 = scored[:3]
        table_top[logical_key] = top3

        for rank, (score, tid, reason, parts) in enumerate(top3, 1):
            table = tables[tid]
            tl = table.table_level or {}
            table_candidate_rows.append({
                "项目阶段": entity.stage,
                "环节": entity.link,
                "事件": entity.event,
                "逻辑信息表英文": entity.entity_code,
                "逻辑信息表中文": entity.table_cn,
                "候选排名": rank,
                "source_id": table.source_id,
                "数据源名称": table.source_name,
                "物理表ID": tid,
                "物理表名": table.table_name,
                "物理表中文名": table.table_name_cn,
                "row_count": table.row_count,
                "字段数": len(fields_by_table.get(tid, [])),
                "表匹配置信度": round(score * 100, 2),
                "置信等级": "高" if score >= 0.78 else ("中" if score >= 0.58 else "低"),
                "字段覆盖分": round(parts["c_field"] * 100, 2),
                "阶段一致分": round(parts["c_stage"] * 100, 2),
                "探查定位分": round(parts["c_probe"] * 100, 2),
                "业务标签分": round(parts["c_tags"] * 100, 2),
                "图纽带分": round(parts["c_graph"] * 100, 2),
                "探查生命周期": clean(tl.get("lifecycle_stage_full")),
                "探查表类型": clean(tl.get("final_table_type")),
                "推荐理由": reason,
            })

    return table_top, table_candidate_rows, all_scores_dump
