import json
from collections import defaultdict

from sqlalchemy import bindparam, text

from .text_norm import clean, norm_text


def _is_pk_field(pf, code_info, table_level):
    subtype = norm_text((code_info or {}).get("result_sub_type")).upper()
    if pf.is_primary_key or subtype in {"PHYSICAL_PRIMARY_KEY_FIELD", "LOGICAL_PRIMARY_KEY_FIELD"}:
        return True
    lpk = table_level.get("logical_primary_keys") if table_level else None
    if isinstance(lpk, str):
        try:
            lpk = json.loads(lpk)
        except Exception:
            lpk = []
    if isinstance(lpk, list) and pf.field_name in lpk:
        return True
    return False


def _is_fk_field(pf, code_info):
    subtype = norm_text((code_info or {}).get("result_sub_type")).upper()
    if subtype == "LOGICAL_FOREIGN_KEY_FIELD":
        return True
    fn = norm_text(pf.field_name)
    if fn.endswith("_id") or fn.endswith("_code") or "project" in fn:
        return True
    if "项目" in clean(pf.field_name_cn) and ("代码" in clean(pf.field_name_cn) or "编号" in clean(pf.field_name_cn)):
        return True
    return False


def _name_compatible(fk_name, pk_name, fk_cn, pk_cn):
    f, p = norm_text(fk_name), norm_text(pk_name)
    if f == p:
        return True
    if "project" in f and "project" in p:
        return True
    if "项目" in fk_cn and "项目" in pk_cn:
        return True
    if f.endswith("_id") and p in {"id", f}:
        return True
    if f.endswith("_code") and p.endswith("_code"):
        return True
    return False


def load_distinct_sets(engine, field_ids, per_field_limit=0, quality_by_field=None):
    """per_field_limit=0 表示全量；>0 则采样。"""
    result = defaultdict(set)
    if not field_ids:
        return result
    quality_by_field = quality_by_field or {}

    if per_field_limit and per_field_limit > 0:
        stmt = text(
            """
            WITH ranked AS (
                SELECT field_id, field_value,
                       ROW_NUMBER() OVER (PARTITION BY field_id ORDER BY id) AS rn
                FROM datasource_fields_distinct_values
                WHERE field_id IN :field_ids
                  AND field_value IS NOT NULL
                  AND field_value <> ''
            )
            SELECT field_id, field_value FROM ranked WHERE rn <= :per_field
            """
        ).bindparams(bindparam("field_ids", expanding=True))
        params = {"field_ids": list(field_ids), "per_field": per_field_limit}
    else:
        stmt = text(
            """
            SELECT field_id, field_value
            FROM datasource_fields_distinct_values
            WHERE field_id IN :field_ids
              AND field_value IS NOT NULL
              AND field_value <> ''
            """
        ).bindparams(bindparam("field_ids", expanding=True))
        params = {"field_ids": list(field_ids)}

    with engine.connect() as conn:
        for row in conn.execute(stmt, params).mappings():
            result[clean(row["field_id"])].add(clean(row["field_value"]))

    for fid in field_ids:
        if fid not in result:
            q = quality_by_field.get(fid, {})
            uc = int(q.get("unique_count") or 0)
            if uc > 0:
                result[fid]  # mark empty set but actual count from quality
    return result


def _actual_distinct_count(field_id, distinct_set, quality_by_field):
    if distinct_set:
        return len(distinct_set)
    q = quality_by_field.get(field_id, {})
    return int(q.get("unique_count") or q.get("distinct_count") or 0)


def compute_relationships(
    engine,
    selected_table_ids,
    tables,
    fields_by_table,
    code_by_field,
    quality_by_field=None,
    distinct_limit=0,
    fk_distinct_limit=2000,
    field_cap=260,
    pk_only_load=True,
):
    quality_by_field = quality_by_field or {}
    items = []
    for tid in selected_table_ids:
        table = tables.get(tid)
        tl = (table.table_level if table else {}) or {}
        for pf in fields_by_table.get(tid, []):
            ci = code_by_field.get(pf.field_id, {})
            role = ""
            if _is_pk_field(pf, ci, tl):
                role = "PK"
            elif _is_fk_field(pf, ci):
                role = "FK"
            if role:
                items.append((role, pf, ci))

    pk_items = [(r, pf, ci) for r, pf, ci in items if r == "PK"]
    fk_items = [(r, pf, ci) for r, pf, ci in items if r == "FK"]

    pk_field_ids = {pf.field_id for _, pf, _ in pk_items if pf.field_id}
    fk_field_ids = {pf.field_id for _, pf, _ in fk_items if pf.field_id}

    pk_limit = 0 if pk_only_load else distinct_limit
    fk_limit = fk_distinct_limit if fk_distinct_limit else distinct_limit

    preferred, other = [], []
    for fid in pk_field_ids | fk_field_ids:
        found = None
        for _, pf, _ in pk_items + fk_items:
            if pf.field_id == fid:
                found = pf
                break
        label = f"{found.field_name} {found.field_name_cn}" if found else ""
        if "project" in norm_text(label) or "项目" in label:
            preferred.append(fid)
        else:
            other.append(fid)
    ordered = (preferred + other)[:field_cap]
    pk_sets = load_distinct_sets(engine, [f for f in ordered if f in pk_field_ids], pk_limit, quality_by_field)
    fk_sets = load_distinct_sets(
        engine,
        [f for f in ordered if f in fk_field_ids],
        fk_limit if fk_limit else 0,
        quality_by_field,
    )
    distinct_sets = {**pk_sets, **fk_sets}

    metrics = []
    for _, fk, _ in fk_items[:400]:
        fk_set = distinct_sets.get(fk.field_id, set())
        fk_actual = _actual_distinct_count(fk.field_id, fk_set, quality_by_field)
        if fk_actual <= 0:
            continue
        for _, pk, _ in pk_items[:400]:
            if fk.table_id == pk.table_id:
                continue
            if not _name_compatible(fk.field_name, pk.field_name, fk.field_name_cn, pk.field_name_cn):
                continue
            pk_set = distinct_sets.get(pk.field_id, set())
            pk_actual = _actual_distinct_count(pk.field_id, pk_set, quality_by_field)
            if pk_actual <= 0:
                continue
            if fk_set and pk_set:
                inter = fk_set & pk_set
                union = fk_set | pk_set
                inter_n = len(inter)
            else:
                inter_n = 0
                union = set()
            fk_in_pk = inter_n / len(fk_set) if fk_set else 0.0
            pk_in_fk = inter_n / len(pk_set) if pk_set else 0.0
            jac = inter_n / len(union) if union else 0.0
            score = 0.55 * fk_in_pk + 0.22 * jac + 0.11 * pk_in_fk + 0.12 * (1 - (1 - fk_in_pk))
            rel_type = "PARTIAL_OVERLAP"
            if fk_in_pk >= 0.999 and len(fk_set) <= len(pk_set):
                rel_type = "FK_SUBSET_OF_PK"
            elif fk_in_pk >= 0.999 and pk_in_fk >= 0.999:
                rel_type = "SET_EQUAL"
            elif jac >= 0.9:
                rel_type = "STRONG_OVERLAP"
            metrics.append({
                "source_table_id": fk.table_id,
                "source_table": fk.table_name,
                "source_table_cn": fk.table_name_cn,
                "source_field": fk.field_name,
                "source_field_cn": fk.field_name_cn,
                "target_table_id": pk.table_id,
                "target_table": pk.table_name,
                "target_table_cn": pk.table_name_cn,
                "target_field": pk.field_name,
                "target_field_cn": pk.field_name_cn,
                "fk_distinct_count": len(fk_set) if fk_set else fk_actual,
                "fk_distinct_count_actual": fk_actual,
                "pk_distinct_count": len(pk_set) if pk_set else pk_actual,
                "pk_distinct_count_actual": pk_actual,
                "distinct_sampled": bool(fk_limit and len(fk_set) >= fk_limit) or bool(pk_limit and len(pk_set) >= pk_limit),
                "data_source": "datasource_fields_distinct_values",
                "intersection_count": inter_n,
                "fk_in_pk_ratio": round(fk_in_pk, 6),
                "pk_in_fk_ratio": round(pk_in_fk, 6),
                "jaccard": round(jac, 6),
                "relation_type": rel_type,
                "relation_score": round(min(1.0, score), 6),
                "sample_intersections": "、".join(sorted(list(inter))[:8]) if inter_n else "",
            })
    metrics.sort(key=lambda r: (r["relation_score"], r["intersection_count"]), reverse=True)
    return metrics[:500]


def graph_bonus_and_hubs(relationships, top_n=15):
    bonus = defaultdict(float)
    hub_scores = defaultdict(float)
    for r in relationships:
        sc = float(r.get("relation_score") or 0)
        bonus[r["source_table_id"]] = max(bonus[r["source_table_id"]], sc * 0.85)
        bonus[r["target_table_id"]] = max(bonus[r["target_table_id"]], sc)
        hub_scores[r["target_table_id"]] += sc
        hub_scores[r["source_table_id"]] += sc * 0.5
    hubs = sorted(hub_scores.items(), key=lambda x: x[1], reverse=True)[:top_n]
    hub_list = [{"table_id": tid, "hub_score": round(sc, 4)} for tid, sc in hubs]
    return dict(bonus), hub_list
