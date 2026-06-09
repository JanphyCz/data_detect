# -*- coding: utf-8 -*-
"""Export semantic annotation markdown table to Excel."""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MD_PATH = ROOT / "output" / "_semantic_annotation_17tables.md"
JSON_PATH = ROOT / "output" / "_semantic_export_17tables.json"
OUT_XLSX = ROOT / "output" / "_semantic_annotation_18tables.xlsx"
OUT_XLSX_LEGACY = ROOT / "output" / "_semantic_annotation_17tables.xlsx"


def load_rows_from_md():
    rows = []
    for line in MD_PATH.read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\|\s*\d+\s*\|", line):
            continue
        parts = [p.strip() for p in line.split("|")[1:-1]]
        if len(parts) != 5:
            continue
        rows.append(
            {
                "序号": int(parts[0]),
                "表名": parts[1],
                "字段名": parts[2],
                "字段中文名": parts[3],
                "字段语义注释": parts[4],
            }
        )
    return rows


def enrich_from_json(rows):
    if not JSON_PATH.exists():
        return rows
    meta = {}
    for r in json.loads(JSON_PATH.read_text(encoding="utf-8")):
        key = (r["table_name"], r["field_name"])
        meta[key] = {
            "表中文名": r.get("table_name_cn") or "",
            "数据类型": r.get("data_type") or "",
            "探查结果": r.get("probe_result") or "",
            "完整率%": r.get("completeness_rate"),
        }
    for row in rows:
        extra = meta.get((row["表名"], row["字段名"]), {})
        row.update(extra)
    return rows


def main():
    rows = load_rows_from_md()
    if not rows:
        raise SystemExit(f"no data rows parsed from {MD_PATH}")
    rows = enrich_from_json(rows)
    df = pd.DataFrame(rows)
    col_order = [
        "序号", "表名", "表中文名", "字段名", "字段中文名",
        "数据类型", "完整率%", "探查结果", "字段语义注释",
    ]
    df = df[[c for c in col_order if c in df.columns]]
    for target in (OUT_XLSX, OUT_XLSX_LEGACY):
        try:
            with pd.ExcelWriter(target, engine="openpyxl") as writer:
                df.to_excel(writer, sheet_name="字段语义注释", index=False)
                ws = writer.sheets["字段语义注释"]
                widths = {"A": 8, "B": 32, "C": 22, "D": 24, "E": 18, "F": 16, "G": 10, "H": 14, "I": 80}
                for col, w in widths.items():
                    if col in [chr(65 + i) for i in range(len(df.columns))]:
                        ws.column_dimensions[col].width = w
            print(f"exported {len(df)} rows -> {target}")
            break
        except PermissionError:
            if target == OUT_XLSX_LEGACY:
                raise
            print(f"skip locked file: {target}")


if __name__ == "__main__":
    main()
