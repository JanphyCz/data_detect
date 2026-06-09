import yaml
from pathlib import Path

from .score_tables import quick_field_match
from .table_rules import is_noise_table, load_table_rules
from .text_norm import clean, norm_text, type_compat

CORE_ROLES_DEFAULT = {
    "project_code", "project_name", "approval_doc", "investment_amount",
    "date_start", "date_finish", "legal_entity_credit", "permit_no",
}


def _role_boost(code_info, pf):
    subtype = norm_text((code_info or {}).get("result_sub_type")).upper()
    if pf.is_primary_key or subtype in {"LOGICAL_PRIMARY_KEY_FIELD", "PHYSICAL_PRIMARY_KEY_FIELD"}:
        return 1.0
    if subtype == "LOGICAL_FOREIGN_KEY_FIELD":
        return 0.92
    fn = norm_text(pf.field_name)
    if fn.endswith("_code") or fn.endswith("_id") or fn in {"code", "id"}:
        return 0.72
    return 0.35


def _quality_score(q):
    if not q:
        return 0.45
    comp = float(q.get("completeness_rate") or 0)
    valid = float(q.get("validity_rate") or 0)
    uniq = float(q.get("uniqueness_rate") or 0)
    if comp > 1:
        comp /= 100.0
    if valid > 1:
        valid /= 100.0
    if uniq > 1:
        uniq /= 100.0
    return max(0.0, min(1.0, comp * 0.55 + valid * 0.25 + min(uniq, 1.0) * 0.2))


def _pk_placeholder_penalty(lf, pf, code_info, fs):
    pfn = norm_text(pf.field_name)
    subtype = norm_text((code_info or {}).get("result_sub_type")).upper()
    pen = float(fs.get("pk_placeholder_penalty", 0.42))
    if lf.semantic_role in ("project_code",):
        if pfn in {"seq_id"} and subtype in {"LOGICAL_PRIMARY_KEY_FIELD", "PHYSICAL_PRIMARY_KEY_FIELD"}:
            return pen * 0.6
        return 0.0
    is_pk_role = subtype in {"LOGICAL_PRIMARY_KEY_FIELD", "PHYSICAL_PRIMARY_KEY_FIELD"} or pf.is_primary_key
    if not is_pk_role:
        return 0.0
    if pfn in {"id", "seq_id"}:
        if lf.semantic_role in ("legal_entity_credit", "date_start", "date_finish", "contact", "approval_doc"):
            return pen
        if lf.semantic_role not in ("status", "general") and lf.field_weight >= 0.8:
            return pen
    if lf.semantic_role == "legal_entity_credit" and pfn in {"project_id", "project_code"}:
        return pen * 0.85
    if lf.semantic_role in ("date_start", "date_finish") and pfn in {"create_time", "update_time", "id", "seq_id"}:
        if "date" not in pfn and "time" not in pfn:
            return pen * 0.9
    return 0.0


def _hard_conflict(lf, pf):
    reasons = []
    lfc, pfc = clean(lf.field_comment), clean(pf.field_name_cn)
    logical_credit = lf.semantic_role == "legal_entity_credit" or "信用" in lfc
    physical_project = "project" in norm_text(pf.field_name) or "项目代码" in pfc
    if logical_credit and physical_project:
        reasons.append("信用代码字段不宜映射为项目代码")
    logical_date = lf.semantic_role in ("date_start", "date_finish") or "日期" in lfc
    if logical_date and (norm_text(pf.field_name).startswith("is_") or "状态" in pfc):
        reasons.append("日期字段不宜映射为状态标志")
    return reasons


def detailed_field_score(lf, pf, q, code_info, ontology, weights):
    fs = weights["field_score"]
    roles = ontology.get("roles", {})
    e_sem = quick_field_match(lf, pf, roles)
    e_type = type_compat(lf.pg_type, pf.data_type)
    e_qual = _quality_score(q)
    e_role = _role_boost(code_info, pf)
    conflicts = _hard_conflict(lf, pf)
    score = e_sem * fs["w_sem"] + e_type * fs["w_type"] + e_qual * fs["w_qual"] + e_role * fs["w_role"]
    score -= _pk_placeholder_penalty(lf, pf, code_info, fs)
    if conflicts:
        score = min(score, fs.get("hard_conflict_cap", 0.30))
    score = max(0.0, min(1.0, score))
    reasons = conflicts[:]
    if e_sem >= 0.78:
        reasons.append("语义高度接近")
    elif e_sem >= 0.55:
        reasons.append("语义可解释匹配")
    if e_type >= 0.9:
        reasons.append("类型兼容")
    if e_qual >= 0.8:
        reasons.append("质量较好")
    st = clean((code_info or {}).get("result_sub_type"))
    if st:
        reasons.append(f"代码探查:{st}")
    if not reasons:
        reasons.append("建议业务复核")
    return score, "；".join(reasons), {"e_sem": e_sem, "e_type": e_type, "e_qual": e_qual, "e_role": e_role}


def mapping_type(score, pf, lf, thresholds):
    if score < thresholds["review"]:
        return "待补采字段"
    if score >= thresholds["direct"] and (
        norm_text(pf.field_name) == norm_text(lf.field_code) or pf.field_name_cn == lf.field_comment
    ):
        return "直接映射"
    if score >= thresholds["synonym"]:
        return "同义字段映射"
    if score >= thresholds["review"]:
        return "需业务确认"
    return "待补采字段"


def _model_change_status(lf, combined, mtype, weights):
    mc = weights.get("model_change", {})
    core_roles = set(mc.get("core_roles", list(CORE_ROLES_DEFAULT)))
    if mtype == "待补采字段":
        if lf.semantic_role in core_roles and combined >= mc.get("delete_core_min_score", 0.55):
            return "保留"
        if lf.field_weight <= mc.get("audit_weight_max", 0.5) or lf.semantic_role == "audit":
            if combined < mc.get("delete_max_score", 0.45):
                return "删除-待确认"
        if combined < mc.get("delete_max_score", 0.45) and lf.semantic_role not in core_roles:
            return "删除-待确认"
        return "保留"
    return "保留"


def _build_candidates_for_field(
    lf, entity, top_tables, primary_tid, tables, fields_by_table,
    quality_by_field, code_by_field, ontology, weights, relation_lookup, bundle_table_id,
    rules=None,
):
    rules = rules or {}
    fs = weights["field_score"]
    primary_row = int(tables[primary_tid].row_count or 1) if primary_tid else 1
    row_ratio_thresh = fs.get("row_ratio_vs_primary", 0.05)
    penalty_factor = fs.get("row_ratio_penalty_factor", 0.75)
    cross_sem = fs.get("cross_table_semantic_min", 0.88)
    compl_gap = fs.get("completeness_gap_min", 0.30)

    candidates = []
    primary_best_on_primary = 0.0
    primary_pf_best = None

    for table_rank, (tscore, tid, _, _) in enumerate(top_tables, 1):
        is_primary = tid == primary_tid
        ctx = {1: 1.0, 2: 0.85, 3: 0.70}.get(table_rank, 0.6)
        if is_primary:
            ctx = 1.0
        for pf in fields_by_table.get(tid, []):
            if is_noise_table(pf.table_name, rules, ontology):
                continue
            q = quality_by_field.get(pf.field_id, {})
            ci = code_by_field.get(pf.field_id, {})
            fscore, freason, parts = detailed_field_score(lf, pf, q, ci, ontology, weights)
            ph = _pk_placeholder_penalty(lf, pf, ci, fs)
            if ph >= 0.35:
                freason += "；PK占位惩罚"
            combined = 0.68 * fscore + 0.24 * tscore + fs.get("w_ctx", 0.12) * ctx + relation_lookup.get(tid, 0.0) * 0.06
            if bundle_table_id and pf.table_id == bundle_table_id:
                combined += fs.get("bundle_bonus", 0.08)
            row_count = int(tables[tid].row_count or 0)
            if primary_tid and tid != primary_tid and row_count < primary_row * row_ratio_thresh:
                combined *= penalty_factor
                freason += "；数据规模显著低于实体主表"
            if is_primary:
                if fscore > primary_best_on_primary:
                    primary_best_on_primary = fscore
                    primary_pf_best = (pf, q, fscore)
            if not is_primary and primary_tid:
                allow = False
                if fscore >= cross_sem:
                    allow = True
                    freason += "；跨表例外(高语义)"
                elif primary_pf_best:
                    pcomp = float(quality_by_field.get(primary_pf_best[0].field_id, {}).get("completeness_rate") or 0)
                    if pcomp > 1:
                        pcomp /= 100.0
                    fcomp = float(q.get("completeness_rate") or 0)
                    if fcomp > 1:
                        fcomp /= 100.0
                    if fcomp - pcomp >= compl_gap and fscore >= 0.65:
                        allow = True
                        freason += "；跨表例外(完整率显著更优)"
                if not allow and primary_best_on_primary >= 0.52:
                    continue
            combined = max(0.0, min(1.0, combined))
            candidates.append((combined, fscore, tscore, table_rank, pf, q, ci, freason, parts, is_primary, tid != primary_tid))

    max_score = max((c[0] for c in candidates), default=0.0)
    if max_score < fs.get("extend_threshold", 0.52):
        extend_count = 0
        for tid, pfs in fields_by_table.items():
            if extend_count >= fs.get("extend_max_tables", 5):
                break
            if any(tid == x[1] for x in top_tables):
                continue
            role_hit = max(quick_field_match(lf, pf, ontology.get("roles", {})) for pf in pfs) if pfs else 0.0
            if role_hit < 0.55:
                continue
            extend_count += 1
            if is_noise_table(tables[tid].table_name, rules, ontology):
                continue
            for pf in pfs:
                q = quality_by_field.get(pf.field_id, {})
                ci = code_by_field.get(pf.field_id, {})
                fscore, freason, parts = detailed_field_score(lf, pf, q, ci, ontology, weights)
                if fscore < 0.62:
                    continue
                combined = 0.82 * fscore + 0.08 + relation_lookup.get(tid, 0.0) * 0.06
                candidates.append((combined, fscore, 0.46, 99, pf, q, ci, freason + "；扩展域", parts, False, True))

    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[:3], candidates


def detect_supplement_fields(entity, primary_tid, tables, fields_by_table, quality_by_field, code_by_field, ontology, weights):
    if not primary_tid:
        return []
    mc = weights.get("model_change", {})
    min_sem = mc.get("supplement_min_sem", 0.75)
    existing = {(norm_text(f.field_code), clean(f.field_comment)) for f in entity.fields}
    rows = []
    for pf in fields_by_table.get(primary_tid, []):
        fake_lf = type("LF", (), {"field_code": pf.field_name, "field_comment": pf.field_name_cn or pf.description, "semantic_role": "general", "pg_type": ""})()
        sem = quick_field_match(fake_lf, pf, ontology.get("roles", {}))
        key = (norm_text(pf.field_name), clean(pf.field_name_cn))
        if key in existing or (norm_text(pf.field_name), "") in existing:
            continue
        ci = code_by_field.get(pf.field_id, {})
        subtype = norm_text(ci.get("result_sub_type")).upper()
        if sem < min_sem and subtype not in {"LOGICAL_PRIMARY_KEY_FIELD", "PHYSICAL_PRIMARY_KEY_FIELD"}:
            continue
        if sem < min_sem:
            continue
        q = quality_by_field.get(pf.field_id, {})
        rows.append({
            "项目阶段": entity.stage,
            "环节": entity.link,
            "事件": entity.event,
            "逻辑信息表英文": entity.entity_code,
            "逻辑信息表中文": entity.table_cn,
            "逻辑字段名称": pf.field_name,
            "逻辑字段中文注释": pf.field_name_cn or pf.description,
            "模型变更状态": "补充-待确认",
            "推荐映射类型": "模型补充建议",
            "实体主表": tables[primary_tid].table_name,
            "推荐物理表名": pf.table_name,
            "推荐物理字段名": pf.field_name,
            "推荐物理字段中文名": pf.field_name_cn,
            "综合置信度": round(sem * 100, 2),
            "完整率": q.get("completeness_rate"),
            "代码字段类型": ci.get("result_sub_type"),
            "匹配依据说明": f"主表核心字段建议补充进逻辑模型；语义分={sem:.2f}",
        })
    return rows


def score_fields(
    entities,
    table_top,
    tables,
    fields_by_table,
    quality_by_field,
    code_by_field,
    config_dir: Path,
    relation_lookup=None,
    primary_by_key=None,
    primary_meta_by_key=None,
    ontology=None,
):
    weights = yaml.safe_load((config_dir / "scoring_weights.yaml").read_text(encoding="utf-8"))
    if ontology is None:
        ontology = yaml.safe_load((config_dir / "field_ontology.yaml").read_text(encoding="utf-8"))
    rules = load_table_rules(config_dir)
    relation_lookup = relation_lookup or {}
    primary_by_key = primary_by_key or {}
    primary_meta_by_key = primary_meta_by_key or {}
    fs = weights["field_score"]
    mt = weights["mapping_type"]

    field_mapping_rows = []
    field_candidate_rows = []
    issue_rows = []
    model_change_rows = []

    for entity in entities:
        logical_key = (entity.stage, entity.link, entity.event, entity.entity_code, entity.table_cn)
        top_tables = table_top.get(logical_key, [])
        primary_tid = primary_by_key.get(logical_key)
        pmeta = primary_meta_by_key.get(logical_key, {})
        primary_name = pmeta.get("primary_table_name", "")
        anchor_table_by_entity = {}

        for lf in sorted(entity.fields, key=lambda f: 0 if f.semantic_role == "project_code" else 1):
            bundle_table_id = anchor_table_by_entity.get(logical_key)
            top3, _all = _build_candidates_for_field(
                lf, entity, top_tables, primary_tid, tables, fields_by_table,
                quality_by_field, code_by_field, ontology, weights, relation_lookup, bundle_table_id,
                rules=rules,
            )

            for rank, item in enumerate(top3, 1):
                combined, fscore, tscore, table_rank, pf, q, ci, freason, parts, is_primary, is_cross = item
                comp = q.get("completeness_rate")
                field_candidate_rows.append({
                    "项目阶段": entity.stage,
                    "环节": entity.link,
                    "事件": entity.event,
                    "逻辑信息表英文": entity.entity_code,
                    "逻辑信息表中文": entity.table_cn,
                    "逻辑字段名称": lf.field_code,
                    "逻辑字段中文注释": lf.field_comment,
                    "候选排名": rank,
                    "实体主表": primary_name,
                    "候选来源表排名": table_rank,
                    "source_id": pf.source_id,
                    "物理表名": pf.table_name,
                    "物理字段名": pf.field_name,
                    "字段匹配置信度": round(combined * 100, 2),
                    "完整率": comp,
                    "是否跨表例外": "是" if is_cross else "否",
                    "匹配理由": freason,
                })

            if top3:
                combined, fscore, tscore, table_rank, pf, q, ci, freason, parts, is_primary, is_cross = top3[0]
                mtype = mapping_type(combined, pf, lf, mt)
                mstatus = _model_change_status(lf, combined, mtype, weights)
                if lf.semantic_role == "project_code" and combined >= mt["review"]:
                    anchor_table_by_entity[logical_key] = pf.table_id
                row = {
                    "项目阶段": entity.stage,
                    "环节": entity.link,
                    "事件": entity.event,
                    "逻辑信息表英文": entity.entity_code,
                    "逻辑信息表中文": entity.table_cn,
                    "逻辑字段名称": lf.field_code,
                    "逻辑字段中文注释": lf.field_comment,
                    "逻辑字段类型": lf.pg_type,
                    "语义角色": lf.semantic_role,
                    "模型变更状态": mstatus,
                    "推荐映射类型": mtype,
                    "实体主表": primary_name,
                    "实体主表row_count": pmeta.get("primary_row_count"),
                    "映射来源表排名": table_rank,
                    "是否跨表例外": "是" if is_cross else "否",
                    "推荐source_id": pf.source_id,
                    "推荐数据源名称": pf.source_name,
                    "推荐物理表ID": pf.table_id,
                    "推荐物理表名": pf.table_name,
                    "推荐物理表中文名": pf.table_name_cn,
                    "推荐物理字段名": pf.field_name,
                    "推荐物理字段中文名": pf.field_name_cn,
                    "源字段类型": pf.data_type,
                    "来源表row_count": tables[pf.table_id].row_count,
                    "字段完整率": q.get("completeness_rate"),
                    "唯一率": q.get("uniqueness_rate"),
                    "distinct_count": ci.get("distinct_count"),
                    "代码字段类型": ci.get("result_sub_type"),
                    "综合置信度": round(combined * 100, 2),
                    "置信等级": "高" if combined >= 0.78 else ("中" if combined >= 0.58 else "低"),
                    "匹配依据说明": freason,
                    "纠正前物理表": "",
                    "纠正前物理字段": "",
                }
                field_mapping_rows.append(row)
                if mstatus == "删除-待确认":
                    model_change_rows.append({**row, "变更类型": "删除-待确认", "变更说明": "逻辑字段无高质量物理映射，建议人工确认删除"})
                if combined < 0.58 or mtype in {"需业务确认", "待补采字段"} or is_cross:
                    issue_rows.append({
                        "复核维度": "字段有效性" if combined < 0.58 else "表级合理性",
                        "问题类型": mtype if combined >= 0.55 else "低置信度字段映射",
                        "优先级": "P0" if combined < 0.45 or is_cross else "P1",
                        "项目阶段": entity.stage,
                        "逻辑信息表": entity.table_cn,
                        "逻辑字段": lf.field_comment or lf.field_code,
                        "实体主表": primary_name,
                        "推荐物理表": pf.table_name,
                        "推荐物理字段": pf.field_name,
                        "字段完整率": q.get("completeness_rate"),
                        "置信度": round(combined * 100, 2),
                        "说明": freason,
                    })
            else:
                mstatus = _model_change_status(lf, 0, "待补采字段", weights)
                row = {
                    "项目阶段": entity.stage,
                    "环节": entity.link,
                    "事件": entity.event,
                    "逻辑信息表英文": entity.entity_code,
                    "逻辑信息表中文": entity.table_cn,
                    "逻辑字段名称": lf.field_code,
                    "逻辑字段中文注释": lf.field_comment,
                    "逻辑字段类型": lf.pg_type,
                    "语义角色": lf.semantic_role,
                    "模型变更状态": mstatus,
                    "推荐映射类型": "待补采字段",
                    "实体主表": primary_name,
                    "综合置信度": 0,
                    "置信等级": "低",
                    "匹配依据说明": "未找到可用候选物理字段",
                }
                field_mapping_rows.append(row)
                if mstatus == "删除-待确认":
                    model_change_rows.append({**row, "变更类型": "删除-待确认"})
                issue_rows.append({
                    "复核维度": "字段有效性",
                    "问题类型": "待补采字段",
                    "优先级": "P0",
                    "项目阶段": entity.stage,
                    "逻辑信息表": entity.table_cn,
                    "逻辑字段": lf.field_comment or lf.field_code,
                    "说明": "无候选",
                })

        supplements = detect_supplement_fields(
            entity, primary_tid, tables, fields_by_table, quality_by_field, code_by_field, ontology, weights
        )
        model_change_rows.extend({**s, "变更类型": "补充-待确认"} for s in supplements)

        mapped_tables = {
            r.get("推荐物理表ID")
            for r in field_mapping_rows
            if r.get("逻辑信息表英文") == entity.entity_code and r.get("推荐物理表ID")
        }
        if len(mapped_tables) > 2:
            issue_rows.append({
                "复核维度": "表级合理性",
                "问题类型": "一致性分散",
                "优先级": "P0",
                "项目阶段": entity.stage,
                "逻辑信息表": entity.table_cn,
                "逻辑字段": "(整表)",
                "实体主表": primary_name,
                "说明": f"字段映射分散在{len(mapped_tables)}张物理表",
            })
        if pmeta.get("disputed"):
            issue_rows.append({
                "复核维度": "表级合理性",
                "问题类型": "主表竞争",
                "优先级": "P0",
                "项目阶段": entity.stage,
                "逻辑信息表": entity.table_cn,
                "实体主表": primary_name,
                "说明": "主表裁定分差<0.08，建议结合LLM/report复核",
            })

    return field_mapping_rows, field_candidate_rows, issue_rows, model_change_rows
