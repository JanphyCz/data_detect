import json
from collections import defaultdict
from pathlib import Path

from sqlalchemy import create_engine, text

from .models import PhysicalField, PhysicalTable
from .text_norm import clean, norm_text, tokenize_cn_en


def _parse_json_field(raw, default=None):
    if default is None:
        default = []
    if not raw:
        return default
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return default


def _extract_report_bag(report_json_raw):
    result = set()
    obj = _parse_json_field(report_json_raw, {})
    if not isinstance(obj, dict):
        return result

    def walk(node, depth=0):
        if depth > 4:
            return
        if isinstance(node, dict):
            for k in ("table_positioning", "core_conclusion", "table_name", "field_name"):
                v = node.get(k)
                if isinstance(v, str) and v:
                    result.update(tokenize_cn_en(v))
            for v in node.values():
                walk(v, depth + 1)
        elif isinstance(node, list):
            for item in node[:30]:
                walk(item, depth + 1)
        elif isinstance(node, str) and len(node) < 200:
            result.update(tokenize_cn_en(node))

    for key in ("overview", "governance_actions", "domain_diagnosis"):
        walk(obj.get(key))
    domains = obj.get("four_probe_domains")
    if isinstance(domains, dict):
        code = domains.get("code")
        if isinstance(code, dict):
            for item in code.get("top_field_details") or []:
                if isinstance(item, dict):
                    fn = item.get("field_name")
                    if fn:
                        result.add(norm_text(fn))
    return result


def load_physical_context(db_uri: str, config_dir: Path, intermediate_dir: Path):
    engine = create_engine(db_uri, pool_pre_ping=True)
    tables = {}
    fields_by_table = defaultdict(list)
    quality_by_field = {}
    code_by_field = {}
    table_level_by_id = {}

    with engine.connect() as conn:
        for row in conn.execute(text(
            """
            SELECT t.source_id, t.table_id, t.schema_name, t.table_name, t.table_name_cn,
                   t.row_count, t.data_size, t.description,
                   ds.source_name, ds.database AS source_database
            FROM datasource_tables t
            JOIN data_sources ds ON ds.source_id = t.source_id
            WHERE t.schema_name = 'public'
              AND t.table_type = 'BASE TABLE'
              AND COALESCE(t.row_count, 0) > 0
            ORDER BY t.source_id, t.table_name
            """
        )).mappings():
            tid = clean(row["table_id"])
            tables[tid] = PhysicalTable(
                source_id=clean(row["source_id"]),
                source_name=clean(row["source_name"]),
                source_database=clean(row["source_database"]),
                table_id=tid,
                schema_name=clean(row["schema_name"]),
                table_name=clean(row["table_name"]),
                table_name_cn=clean(row["table_name_cn"]),
                description=clean(row["description"]),
                row_count=int(row["row_count"] or 0),
                data_size=int(row["data_size"] or 0),
            )

        for row in conn.execute(text(
            """
            SELECT f.source_id, f.table_id, f.field_id, f.field_name, f.field_name_cn,
                   f.data_type, f.is_primary_key, f.is_nullable, f.position, f.description
            FROM datasource_fields f
            JOIN datasource_tables t ON t.table_id = f.table_id
            WHERE t.schema_name = 'public'
              AND t.table_type = 'BASE TABLE'
              AND COALESCE(t.row_count, 0) > 0
            ORDER BY f.table_id, f.position NULLS LAST, f.field_name
            """
        )).mappings():
            tid = clean(row["table_id"])
            if tid not in tables:
                continue
            pf = PhysicalField(
                source_id=clean(row["source_id"]),
                source_name=tables[tid].source_name,
                table_id=tid,
                table_name=tables[tid].table_name,
                table_name_cn=tables[tid].table_name_cn,
                field_id=clean(row["field_id"]),
                field_name=clean(row["field_name"]),
                field_name_cn=clean(row["field_name_cn"]),
                data_type=clean(row["data_type"]),
                is_primary_key=bool(row["is_primary_key"]),
                is_nullable=bool(row["is_nullable"]),
                position=int(row["position"] or 0),
                description=clean(row["description"]),
                tokens=tokenize_cn_en(f"{row['field_name']} {row['field_name_cn']} {row['description']}"),
            )
            tables[tid].fields.append(pf)
            fields_by_table[tid].append(pf)

        for row in conn.execute(text(
            """
            SELECT DISTINCT ON (field_id)
                   field_id, table_id, table_name, field_name,
                   completeness_rate, uniqueness_rate, validity_rate,
                   total_count, unique_count, null_count
            FROM data_quality_results
            ORDER BY field_id, check_time DESC NULLS LAST
            """
        )).mappings():
            fid = clean(row["field_id"])
            if fid:
                quality_by_field[fid] = dict(row)

        for row in conn.execute(text(
            """
            SELECT DISTINCT ON (df.field_id)
                   df.field_id, t.table_id, t.source_id, t.table_name,
                   c.field_name, c.probe_result, c.result_sub_type,
                   c.enum_count, c.distinct_count, c.standard_code_match
            FROM code_field_probe_results c
            JOIN probe_tasks pt ON pt.task_id = c.task_id
            JOIN datasource_tables t ON t.table_id = pt.table_id
               AND t.source_id = pt.source_id
            JOIN datasource_fields df ON df.table_id = t.table_id
               AND lower(df.field_name) = lower(c.field_name)
            WHERE pt.table_id IS NOT NULL
            ORDER BY df.field_id, c.probed_at DESC NULLS LAST
            """
        )).mappings():
            fid = clean(row.get("field_id"))
            if not fid:
                continue
            code_by_field[fid] = dict(row)

        # fallback: match by source_id + table_name + field_name
        code_by_triple = {}
        for row in conn.execute(text(
            """
            SELECT c.id, c.table_name, c.field_name, c.probe_result, c.result_sub_type,
                   c.enum_count, c.distinct_count, c.standard_code_match,
                   pt.source_id, pt.table_id
            FROM code_field_probe_results c
            LEFT JOIN probe_tasks pt ON pt.task_id = c.task_id
            ORDER BY c.id DESC
            """
        )).mappings():
            key = (
                clean(row.get("source_id")),
                norm_text(row.get("table_name")),
                norm_text(row.get("field_name")),
            )
            if key not in code_by_triple:
                code_by_triple[key] = dict(row)

        for tid, table in tables.items():
            for pf in table.fields:
                if pf.field_id not in code_by_field:
                    k = (table.source_id, norm_text(pf.table_name), norm_text(pf.field_name))
                    if k in code_by_triple:
                        code_by_field[pf.field_id] = code_by_triple[k]

        for row in conn.execute(text(
            """
            SELECT table_id, source_id, table_name, table_name_cn, row_count,
                   final_table_type, final_confidence,
                   lifecycle_stage_lv1, lifecycle_stage_lv2, lifecycle_stage_full,
                   lifecycle_confidence, final_business_tags,
                   physical_primary_keys, logical_primary_keys, logical_foreign_key_count,
                   analysis_report_json, analysis_report_text
            FROM table_level_probe_results
            """
        )).mappings():
            tid = clean(row.get("table_id"))
            if tid:
                table_level_by_id[tid] = dict(row)

    for tid, table in tables.items():
        tl = table_level_by_id.get(tid, {})
        if not tl:
            tl = table_level_by_id.get(tid) or {}
        # fallback by source+table_name
        bag = tokenize_cn_en(
            f"{table.table_name} {table.table_name_cn} {table.description} "
            f"{tl.get('lifecycle_stage_full', '')} {tl.get('final_business_tags', '')}"
        )
        bag |= _extract_report_bag(tl.get("analysis_report_json"))
        table.word_bag = bag
        table.table_level = tl

    catalog = {
        "table_count": len(tables),
        "field_count": sum(len(t.fields) for t in tables.values()),
        "by_source": {},
    }
    for t in tables.values():
        catalog["by_source"].setdefault(t.source_id, {"source_name": t.source_name, "tables": 0})
        catalog["by_source"][t.source_id]["tables"] += 1

    intermediate_dir.mkdir(parents=True, exist_ok=True)
    (intermediate_dir / "02_physical_catalog_summary.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return engine, tables, fields_by_table, quality_by_field, code_by_field, catalog
