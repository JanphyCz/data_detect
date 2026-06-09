"""阶段0：源系统语义画像与跨系统关系。"""
import json
from collections import defaultdict
from pathlib import Path

from .text_norm import clean, norm_text


def build_source_system_profile(tables, catalog, hubs):
    by_source = defaultdict(lambda: {"tables": 0, "total_rows": 0, "table_names": []})
    for t in tables.values():
        sid = t.source_id
        by_source[sid]["source_name"] = t.source_name
        by_source[sid]["database"] = t.source_database
        by_source[sid]["tables"] += 1
        by_source[sid]["total_rows"] += int(t.row_count or 0)
        if len(by_source[sid]["table_names"]) < 30:
            by_source[sid]["table_names"].append(t.table_name)
    hub_ids = {h["table_id"] for h in hubs}
    profile = {}
    for sid, info in by_source.items():
        hub_tables = [tables[tid].table_name for tid in hub_ids if tid in tables and tables[tid].source_id == sid]
        profile[sid] = {
            **info,
            "hub_tables": hub_tables[:5],
            "comment": f"数据源 {info['source_name']}，约 {info['tables']} 张有效物理表，累计行数 {info['total_rows']}",
        }
    return {"sources": profile, "catalog": catalog}


def build_table_semantic_cards_rule(tables, fields_by_table, limit=200):
    """规则版表语义卡片（LLM 可覆盖）。"""
    sorted_ids = sorted(tables.keys(), key=lambda tid: tables[tid].row_count, reverse=True)[:limit]
    cards = {}
    for tid in sorted_ids:
        t = tables[tid]
        tl = t.table_level or {}
        fields = fields_by_table.get(tid, [])[:12]
        samples = [f"{pf.field_name}({pf.field_name_cn})" for pf in fields[:8]]
        cards[tid] = {
            "table_id": tid,
            "source_id": t.source_id,
            "table_name": t.table_name,
            "table_name_cn": t.table_name_cn,
            "row_count": t.row_count,
            "lifecycle": clean(tl.get("lifecycle_stage_full")),
            "business_role": clean(tl.get("lifecycle_stage_full")) or t.table_name_cn or t.table_name,
            "field_samples": samples,
            "recommended_stages": [],
            "source": "rule",
        }
    return cards


def build_cross_system_relations(relationships, tables):
    edges = []
    for r in relationships[:100]:
        if float(r.get("relation_score") or 0) < 0.5:
            continue
        st = tables.get(r["source_table_id"])
        tt = tables.get(r["target_table_id"])
        if not st or not tt:
            continue
        if st.source_id != tt.source_id:
            edges.append({
                "from_source": st.source_id,
                "to_source": tt.source_id,
                "from_table": st.table_name,
                "to_table": tt.table_name,
                "field_pair": f"{r['source_field']}->{r['target_field']}",
                "relation_type": r.get("relation_type"),
                "relation_score": r.get("relation_score"),
            })
    return {"cross_source_edges": edges, "count": len(edges)}


def save_phase0(intermediate_dir: Path, source_profile, table_cards, cross_rel):
    intermediate_dir.mkdir(parents=True, exist_ok=True)
    (intermediate_dir / "00_source_system_profile.json").write_text(
        json.dumps(source_profile, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    (intermediate_dir / "00_table_semantic_cards.json").write_text(
        json.dumps(table_cards, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    (intermediate_dir / "00_cross_system_relations.json").write_text(
        json.dumps(cross_rel, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
