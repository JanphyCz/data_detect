#!/usr/bin/env python3
"""为加工规则 SQL 中未限定 schema 的表名添加 schema 前缀。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULE_SQL = ROOT / "output" / "AI_ASK" / "项目全生命周期-招投中标模型-加工规则.sql"

SCHEMA_RULES = [
    ("public", r"standard_code_info\b"),
    ("public", r"standard_code_items\b"),
    ("ods_tdld", r"ods_tdld_\w+"),
    ("ods", r"ods_xmqsmzq_\w+"),
    ("dwd", r"dwd_xmqsmzq_\w+"),
]


def qualify_tables(sql: str) -> str:
    for schema, table_pat in SCHEMA_RULES:
        sql = re.sub(
            rf"(?<!/)(?<!\.)\b({table_pat})",
            rf"{schema}.\1",
            sql,
        )
    return sql


def main() -> None:
    text = RULE_SQL.read_text(encoding="utf-8")
    old_assumption = "-- 假设：源表已同步至 ods_tdld_{表名}（与 GGJY 源结构一致）；落地时替换为实际源 schema。\n"
    schema_block = """-- Schema 约定（落地可按环境修改 CREATE SCHEMA）：
--   ods_tdld.*  贴源同步源表（ods_tdld_{源表}）
--   ods.*       本项目 ODS 层（ods_xmqsmzq_*、码表）
--   dwd.*       本项目 DWD 层（dwd_xmqsmzq_*）
--   public.*    标准码表（standard_code_info / standard_code_items）
"""
    if old_assumption in text:
        text = text.replace(
            old_assumption,
            "-- 假设：源表已同步至 ods_tdld.ods_tdld_{表名}（与 GGJY 源结构一致）。\n" + schema_block,
        )
    text = text.replace(
        "-- 层级：ODS 贴源 (ods_xmqsmzq_*) → DWD 标准宽表 (dwd_xmqsmzq_*)",
        "-- 层级：ODS 贴源 (ods.ods_xmqsmzq_*) → DWD 标准宽表 (dwd.dwd_xmqsmzq_*)",
    )
    text = text.replace(
        "-- 码表：ods_xmqsmzq_code_field_mapping（由 standard_code_info/items 加载，见 §1.5）",
        "-- 码表：ods.ods_xmqsmzq_code_field_mapping（由 public.standard_code_info/items 加载，见 §1.5）",
    )
    text = qualify_tables(text)
    RULE_SQL.write_text(text, encoding="utf-8")
    print("Updated", RULE_SQL)


if __name__ == "__main__":
    main()
