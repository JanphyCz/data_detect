"""根据物理模型映射终版 Excel 生成 PG DDL 与清洗查询 SQL。"""
from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
import yaml

from .ingest_logic import parse_logic_excel
from .text_norm import clean, norm_text


@dataclass
class FieldMapping:
    stage: str
    link: str
    event: str
    entity_code: str
    table_cn: str
    logic_field: str
    logic_comment: str
    logic_pg_type: str
    map_type: str
    model_status: str
    primary_table: str
    phys_table: str
    phys_field: str
    phys_dtype: str
    source_id: str
    source_name: str
    confidence: float
    is_cross: bool


@dataclass
class EntityBundle:
    entity_code: str
    table_cn: str
    stage: str
    link: str
    event: str
    primary_table: str
    fields: list[FieldMapping] = field(default_factory=list)


def _load_sql_config(config_dir: Path) -> dict:
    p = config_dir / "sql_generation.yaml"
    if not p.is_file():
        return {
            "target_schema": "dm_lifecycle",
            "source_schema": "public",
            "source_table_prefix": "",
            "min_confidence_for_sql": 55,
            "apply_agent_field_corrections": True,
            "agent_corrections_csv": "物理模型映射-字段纠正-Agent-v2.csv",
        }
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def _load_agent_pending(output_dir: Path, cfg: dict) -> set[tuple[str, str]]:
    pending = set()
    if not cfg.get("apply_agent_field_corrections", True):
        return pending
    name = cfg.get("agent_corrections_csv") or ""
    path = output_dir / name
    if not path.is_file():
        return pending
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            mtype = clean(row.get("映射类型建议") or row.get("建议物理字段"))
            if mtype in ("待补采", "待库内确认", ""):
                tbl = clean(row.get("逻辑信息表"))
                fld = clean(row.get("逻辑字段"))
                if tbl and fld:
                    pending.add((tbl, fld))
    return pending


def _parse_confidence(val) -> float:
    try:
        return float(val or 0)
    except (TypeError, ValueError):
        return 0.0


def load_mapping_from_excel(excel_path: Path) -> list[FieldMapping]:
    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb["物理模型字段映射"]
    headers = [clean(c.value) for c in next(ws.iter_rows(min_row=1, max_row=1))]
    col = {h: i for i, h in enumerate(headers)}

    def g(row, name, alts=None):
        alts = alts or []
        idx = col.get(name)
        for a in alts:
            if idx is None:
                idx = col.get(a)
        if idx is None:
            return ""
        val = row[idx]
        if hasattr(val, "value"):
            val = val.value
        return clean(val)

    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or not row[col.get("逻辑信息表英文", 0)]:
            continue
        rows.append(
            FieldMapping(
                stage=g(row, "项目阶段"),
                link=g(row, "环节"),
                event=g(row, "事件"),
                entity_code=g(row, "逻辑信息表英文"),
                table_cn=g(row, "逻辑信息表中文"),
                logic_field=g(row, "逻辑字段名称"),
                logic_comment=g(row, "逻辑字段中文注释"),
                logic_pg_type=g(row, "逻辑字段类型"),
                map_type=g(row, "推荐映射类型"),
                model_status=g(row, "模型变更状态"),
                primary_table=g(row, "实体主表"),
                phys_table=g(row, "推荐物理表名"),
                phys_field=g(row, "推荐物理字段名"),
                phys_dtype=g(row, "源字段类型"),
                source_id=g(row, "推荐source_id"),
                source_name=g(row, "推荐数据源名称"),
                confidence=_parse_confidence(row[col.get("综合置信度")] if "综合置信度" in col else 0),
                is_cross=g(row, "是否跨表例外") == "是",
            )
        )
    wb.close()
    return rows


def group_entities(mappings: list[FieldMapping]) -> dict[str, EntityBundle]:
    groups: dict[str, EntityBundle] = {}
    for m in mappings:
        key = m.entity_code
        if key not in groups:
            groups[key] = EntityBundle(
                entity_code=m.entity_code,
                table_cn=m.table_cn,
                stage=m.stage,
                link=m.link,
                event=m.event,
                primary_table=m.primary_table or "",
            )
        b = groups[key]
        if m.primary_table:
            b.primary_table = m.primary_table
        b.fields.append(m)
    return groups


def _safe_ident(name: str) -> str:
    s = norm_text(name).lower()
    s = re.sub(r"[^a-z0-9_]", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if not s:
        s = "col"
    if s[0].isdigit():
        s = f"c_{s}"
    return s[:63]


def _parse_pg_type(pg_type: str) -> str:
    t = clean(pg_type).lower()
    if not t:
        return "text"
    if re.match(r"(varchar|character varying)\s*\(\s*\d+\s*\)", t):
        return t
    if re.match(r"(numeric|decimal)\s*\(", t):
        return t
    mapping = {
        "string": "text",
        "text": "text",
        "int": "bigint",
        "integer": "bigint",
        "bigint": "bigint",
        "float": "double precision",
        "double": "double precision",
        "decimal": "numeric(18,4)",
        "numeric": "numeric(18,4)",
        "date": "date",
        "datetime": "timestamp",
        "timestamp": "timestamp",
        "boolean": "boolean",
        "bool": "boolean",
        "json": "jsonb",
        "jsonb": "jsonb",
    }
    base = t.split("(")[0].strip()
    return mapping.get(base, t if len(t) < 40 else "text")


def _source_table_ref(cfg: dict, table_name: str) -> str:
    schema = cfg.get("source_schema") or "public"
    prefix = cfg.get("source_table_prefix") or ""
    t = f"{prefix}{table_name}".lower() if prefix else table_name.lower()
    return f"{schema}.{t}"


def _target_table(cfg: dict, entity_code: str) -> str:
    schema = cfg.get("target_schema") or "dm_lifecycle"
    return f"{schema}.{_safe_ident(entity_code)}"


def _should_skip_field(m: FieldMapping, pending: set, min_conf: float) -> bool:
    if m.model_status == "删除-待确认":
        return True
    if m.map_type == "待补采字段":
        return True
    key = (m.table_cn, m.logic_comment or m.logic_field)
    if key in pending:
        return True
    if m.confidence < min_conf and m.map_type not in ("直接映射", "同义字段映射"):
        return True
    if not m.phys_table or not m.phys_field:
        return True
    return False


JOIN_KEY_CANDIDATES = (
    "project_code",
    "project_id",
    "unified_project_code",
    "fgw_project_code",
    "xmdm",
    "source_project_id",
)


def _pick_join_key(table_fields: dict[str, set[str]]) -> str:
    for k in JOIN_KEY_CANDIDATES:
        if all(k in cols or "project_code" in cols for cols in table_fields.values()):
            for cols in table_fields.values():
                if k in cols:
                    return k
    for cols in table_fields.values():
        if "project_code" in cols:
            return "project_code"
        if "project_id" in cols:
            return "project_id"
    return "id"


def generate_ddl(bundle: EntityBundle, logic_types: dict[tuple[str, str], str], cfg: dict) -> str:
    schema = cfg.get("target_schema") or "dm_lifecycle"
    tname = _safe_ident(bundle.entity_code)
    lines = [
        f"-- DDL: {bundle.table_cn} ({bundle.entity_code})",
        f"-- 阶段: {bundle.stage} | 环节: {bundle.link} | 事件: {bundle.event}",
        f"-- 实体主表(映射): {bundle.primary_table or '未裁定'}",
        "",
        f"CREATE SCHEMA IF NOT EXISTS {schema};",
        "",
        f"DROP TABLE IF EXISTS {schema}.{tname};",
        f"CREATE TABLE {schema}.{tname} (",
        "    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,",
        "    _etl_source_primary_table text,",
    ]
    col_defs = []
    seen = set()
    for m in bundle.fields:
        col = _safe_ident(m.logic_field or m.logic_comment)
        if col in seen or col.startswith("_etl"):
            col = _safe_ident(f"{col}_{len(seen)}")
        seen.add(col)
        pg_t = logic_types.get((bundle.entity_code, m.logic_field)) or m.logic_pg_type
        pg_t = _parse_pg_type(pg_t)
        comment = (m.logic_comment or m.logic_field).replace("'", "''")
        col_defs.append(f"    {col} {pg_t}  -- {comment}")
    if not col_defs:
        col_defs.append("    _placeholder text")
    lines.append(",\n".join(col_defs))
    lines.append(");")
    lines.append("")
    lines.append(f"COMMENT ON TABLE {schema}.{tname} IS '{bundle.table_cn.replace(chr(39), chr(39)+chr(39))}';")
  # column comments
    for m in bundle.fields:
        col = _safe_ident(m.logic_field or m.logic_comment)
        if col.startswith("_etl") and col != "_etl_load_time":
            continue
        cmt = (m.logic_comment or m.logic_field).replace("'", "''")
        lines.append(f"COMMENT ON COLUMN {schema}.{tname}.{col} IS '{cmt}';")
    lines.append("")
    lines.append(f"CREATE INDEX IF NOT EXISTS ix_{tname}_load_time ON {schema}.{tname} (_etl_load_time);")
    return "\n".join(lines)


def generate_cleanse_sql(
    bundle: EntityBundle,
    logic_types: dict[tuple[str, str], str],
    cfg: dict,
    pending: set[tuple[str, str]],
) -> str:
    min_conf = float(cfg.get("min_confidence_for_sql", 55))
    target = _target_table(cfg, bundle.entity_code)
    primary = (bundle.primary_table or "").lower()
    if not primary:
        for m in bundle.fields:
            if m.phys_table:
                primary = m.phys_table.lower()
                break

    table_alias: dict[str, str] = {}
    table_cols: dict[str, set[str]] = defaultdict(set)
    alias_seq = 0

    def alias_for(ptable: str) -> str:
        nonlocal alias_seq
        pkey = ptable.lower()
        if pkey not in table_alias:
            alias_seq += 1
            table_alias[pkey] = "m" if pkey == primary else f"j{alias_seq}"
        return table_alias[pkey]

    select_parts = [
        "    CURRENT_TIMESTAMP AS _etl_load_time,",
        f"    '{primary}'::text AS _etl_source_primary_table,",
    ]
    skipped = []
    used_pending = []

    for m in bundle.fields:
        col_alias = _safe_ident(m.logic_field or m.logic_comment)
        pg_t = _parse_pg_type(logic_types.get((bundle.entity_code, m.logic_field)) or m.logic_pg_type)

        if _should_skip_field(m, pending, min_conf) or _placeholder_bad(m):
            skipped.append(m)
            select_parts.append(f"    NULL::{pg_t} AS {col_alias},  -- 待补采/低置信: {m.logic_comment}")
            continue

        pt = m.phys_table.lower()
        pf = m.phys_field.lower()
        al = alias_for(pt)
        table_cols[pt].add(pf)
        select_parts.append(
            f"    {al}.{pf} AS {col_alias},  -- {m.logic_comment} <- {m.phys_table}.{m.phys_field}"
        )

    # ensure primary in alias map
    if primary:
        alias_for(primary)
        table_cols[primary].add("project_code")

    join_lines = []
    m_alias = table_alias.get(primary, "m")
    from_ref = _source_table_ref(cfg, primary) if primary else f"{cfg.get('source_schema', 'public')}.dual"
    join_key = _pick_join_key(table_cols) if len(table_cols) > 1 else "project_code"

    for pt, al in sorted(table_alias.items(), key=lambda x: x[1]):
        if al == m_alias:
            continue
        join_lines.append(
            f"LEFT JOIN {_source_table_ref(cfg, pt)} {al}\n"
            f"       ON {al}.{join_key} = {m_alias}.{join_key}"
        )

    lines = [
        f"-- 清洗查询: {bundle.table_cn} ({bundle.entity_code})",
        f"-- 阶段: {bundle.stage} | 环节: {bundle.link} | 事件: {bundle.event}",
        f"-- 主表: {primary or 'N/A'} | 目标: {target}",
        f"-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel",
        "",
        f"-- 建议落库: TRUNCATE {target}; INSERT INTO {target}",
        f"INSERT INTO {target} (",
    ]
    # column list for insert
    ins_cols = ["_etl_load_time", "_etl_source_primary_table"]
    for m in bundle.fields:
        ins_cols.append(_safe_ident(m.logic_field or m.logic_comment))
    lines.append("    " + ",\n    ".join(ins_cols))
    lines.append(")")
    if select_parts:
        select_parts[-1] = select_parts[-1].rstrip().rstrip(",")
    lines.append("SELECT")
    lines.append(",\n".join(select_parts))
    lines.append(f"FROM {from_ref} {m_alias}")
    lines.extend(join_lines)
    if skipped:
        lines.append(f"-- 待补采/跳过的逻辑字段数: {len(skipped)}")
    lines.append(";")
    return "\n".join(lines)


def _placeholder_bad(m: FieldMapping) -> bool:
    pf = norm_text(m.phys_field)
    lf = norm_text(m.logic_field)
    if pf in {"id", "seq_id"} and lf not in {"id", "seq_id", "project_id", "project_code"}:
        if m.map_type not in ("直接映射",) or m.confidence < 78:
            return True
    return False


def build_logic_type_index(entities) -> dict[tuple[str, str], str]:
    idx = {}
    for e in entities:
        for f in e.fields:
            idx[(e.entity_code, f.field_code)] = f.pg_type
    return idx


def generate_all_sql(
    project_root: Path,
    mapping_excel: Path | None = None,
    output_sql_dir: Path | None = None,
) -> dict:
    pm_dir = project_root / "output" / "physical_mapping"
    config_dir = pm_dir / "config"
    output_dir = project_root / "output"
    cfg = _load_sql_config(config_dir)
    mapping_excel = mapping_excel or (output_dir / "项目全生命周期-物理模型映射.xlsx")
    output_sql_dir = output_sql_dir or (pm_dir / "sql")
    ddl_dir = output_sql_dir / "ddl"
    cleanse_dir = output_sql_dir / "cleanse"
    ddl_dir.mkdir(parents=True, exist_ok=True)
    cleanse_dir.mkdir(parents=True, exist_ok=True)

    logic_excel = output_dir / "项目全生命周期-逻辑模型表结构.xlsx"
    entities, _ = parse_logic_excel(logic_excel, config_dir)
    logic_types = build_logic_type_index(entities)
    pending = _load_agent_pending(output_dir, cfg)
    mappings = load_mapping_from_excel(mapping_excel)
    bundles = group_entities(mappings)

    schema = cfg.get("target_schema") or "dm_lifecycle"
    (output_sql_dir / "ddl" / "00_create_schema.sql").write_text(
        f"CREATE SCHEMA IF NOT EXISTS {schema};\n\n"
        f"COMMENT ON SCHEMA {schema} IS '项目全生命周期物理模型（映射终版清洗层）';\n",
        encoding="utf-8",
    )

    manifest = []
    for code in sorted(bundles.keys()):
        b = bundles[code]
        ddl_path = ddl_dir / f"{code}.sql"
        cl_path = cleanse_dir / f"{code}.sql"
        ddl_path.write_text(generate_ddl(b, logic_types, cfg), encoding="utf-8")
        cl_path.write_text(generate_cleanse_sql(b, logic_types, cfg, pending), encoding="utf-8")
        mapped_n = sum(
            1 for f in b.fields
            if not _should_skip_field(f, pending, float(cfg.get("min_confidence_for_sql", 55)))
            and not _placeholder_bad(f)
        )
        manifest.append({
            "entity_code": code,
            "table_cn": b.table_cn,
            "primary_table": b.primary_table,
            "field_count": len(b.fields),
            "sql_mapped_fields": mapped_n,
            "ddl_file": str(ddl_path.relative_to(project_root)),
            "cleanse_file": str(cl_path.relative_to(project_root)),
        })

    (output_sql_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    readme = output_sql_dir / "README.md"
    readme.write_text(
        "# 项目全生命周期 · 模型表 SQL（PG）\n\n"
        f"- 来源映射：`{mapping_excel.name}`\n"
        f"- 目标 schema：`{schema}`\n"
        f"- 源 schema：`{cfg.get('source_schema', 'public')}`\n\n"
        "## 目录\n\n"
        "- `ddl/00_create_schema.sql` — 创建 schema\n"
        "- `ddl/<entity_code>.sql` — 每张逻辑模型表 DDL\n"
        "- `cleanse/<entity_code>.sql` — 清洗 INSERT…SELECT\n"
        "- `manifest.json` — 文件清单\n\n"
        "## 执行顺序\n\n"
        "1. `ddl/00_create_schema.sql`\n"
        "2. 各 `ddl/*.sql`\n"
        "3. 各 `cleanse/*.sql`（或改为 CTAS）\n",
        encoding="utf-8",
    )
    return {"entity_count": len(manifest), "output_dir": str(output_sql_dir), "manifest": manifest}


if __name__ == "__main__":
    import sys

    root = Path(__file__).resolve().parents[3]
    if len(sys.argv) >= 2:
        root = Path(sys.argv[1])
    info = generate_all_sql(root)
    print(json.dumps({"entity_count": info["entity_count"], "output_dir": info["output_dir"]}, ensure_ascii=False))
