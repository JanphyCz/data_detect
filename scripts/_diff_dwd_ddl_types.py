#!/usr/bin/env python3
"""对比 DWD DDL 复核前后字段类型差异（复核前=旧生成器逻辑，复核后=当前 DDL 文件）。"""
from __future__ import annotations

import re
from pathlib import Path

import importlib.util

ROOT = Path(__file__).resolve().parents[1]
DDL_PATH = ROOT / "output" / "AI_ASK" / "项目全生命周期-招投中标模型-DWD物理模型DDL.sql"
GEN_PATH = ROOT / "scripts" / "generate_dwd_ddl_from_rules.py"


def parse_ddl_types(path: Path) -> dict[str, dict[str, str]]:
    text = path.read_text(encoding="utf-8")
    tables: dict[str, dict[str, str]] = {}
    current = None
    for line in text.splitlines():
        m = re.match(r"CREATE TABLE IF NOT EXISTS (\w+)", line)
        if m:
            current = m.group(1)
            tables[current] = {}
            continue
        if current and line.strip().endswith(");"):
            current = None
            continue
        if current:
            cm = re.match(r"\s+(\w+)\s+(.+?),?\s*$", line)
            if cm:
                tables[current][cm.group(1)] = cm.group(2).strip()
    return tables


def load_gen_module():
    spec = importlib.util.spec_from_file_location("gen", GEN_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def infer_before_types(gen) -> dict[str, dict[str, str]]:
    """复核前：无 datasource、无 CTE 解析，使用旧版列名启发式（含 operatedate→numeric 误判）。"""

    def old_fallback(col: str) -> str:
        if col == "etl_time":
            return "timestamp"
        if col.endswith("_count") or col in {"pingwei_beian_count", "contract_sign_days"}:
            return "bigint"
        if col.endswith("_date") or col.endswith("_time") or col in {
            "operate_date",
            "kaibiao_date",
            "pingbiao_date",
            "tzs_operate_date",
            "winbid_date",
        }:
            return "timestamp"
        if col.endswith("_guid") or col.endswith("guid") or col.endswith("_rowguid"):
            return "varchar(64)"
        if col.endswith("_code") or col.endswith("_no") or "code" in col:
            return "varchar(128)"
        if any(
            token in col
            for token in [
                "money",
                "amount",
                "price",
                "rate",
                "total",
                "assets",
                "liability",
                "profit",
                "area",
                "estimate",
                "capital",
                "income",
                "cost",
                "bond",
            ]
        ):
            return "numeric(20,4)"
        if any(
            token in col
            for token in [
                "name",
                "title",
                "address",
                "content",
                "reason",
                "remark",
                "desc",
                "members",
                "scope",
                "requirement",
            ]
        ):
            return "text"
        return "varchar(255)"

    def old_infer(item, alias_map, pair_type, col_types):
        if item.alias == "etl_time":
            return "timestamp"
        refs = re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)\b", item.expression)
        candidates = set()
        for alias, col in refs:
            table = alias_map.get(alias)
            if table and (table, col) in pair_type:
                candidates.add(pair_type[(table, col)])
                continue
            candidates.update(col_types.get(col, set()))
        if candidates:
            return gen.resolve_common_type(candidates)
        return old_fallback(item.alias)

    sql_text = gen.RULE_SQL.read_text(encoding="utf-8")
    pair_type, col_types = {}, {}  # ODS 未建表时为空 → 几乎全部走 fallback
    out: dict[str, dict[str, str]] = {}

    for i, (marker, table_name) in enumerate(gen.MARKERS):
        next_marker = gen.MARKERS[i + 1][0] if i + 1 < len(gen.MARKERS) else "-- 第三部分"
        block = gen.extract_block(sql_text, marker, next_marker)
        items = gen.extract_select_items(block)
        if not items:
            continue
        alias_map = gen.extract_alias_table_map(block, {})  # 旧版：不解析 CTE
        out[table_name] = {}
        for item in items:
            out[table_name][item.alias] = old_infer(item, alias_map, pair_type, col_types)
    return out


def normalize(t: str) -> str:
    t = t.lower().strip()
    t = t.replace("timestamp without time zone", "timestamp")
    t = t.replace("character varying", "varchar")
    return t


def main():
    gen = load_gen_module()
    before = infer_before_types(gen)
    after = parse_ddl_types(DDL_PATH)

    changes: list[tuple[str, str, str, str]] = []
    for table in gen.MARKERS:
        tname = table[1]
        bcols = before.get(tname, {})
        acols = after.get(tname, {})
        all_cols = sorted(set(bcols) | set(acols))
        for col in all_cols:
            bt = normalize(bcols.get(col, "—"))
            at = normalize(acols.get(col, "—"))
            if bt != at:
                changes.append((tname, col, bcols.get(col, "—"), acols.get(col, "—")))

    lines = [
        "# DWD DDL 字段类型复核前后差异",
        "",
        f"共 **{len(changes)}** 个字段类型发生变化。",
        "",
        "| DWD表 | 字段 | 复核前 | 复核后 |",
        "|-------|------|--------|--------|",
    ]
    for tname, col, bt, at in changes:
        lines.append(f"| {tname} | {col} | {bt} | {at} |")

    out_md = ROOT / "output" / "AI_ASK" / "config" / "dwd_ddl_type_diff.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out_md)
    print(f"changed={len(changes)}")


if __name__ == "__main__":
    main()
