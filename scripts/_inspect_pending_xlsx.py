# -*- coding: utf-8 -*-
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
p = ROOT / "output" / "table_field_comments" / "系统与表-待语义注释处理.xlsx"
xl = pd.ExcelFile(p)
rows = []
for s in xl.sheet_names:
    df = pd.read_excel(p, sheet_name=s)
    for _, r in df.iterrows():
        rows.append({"sheet": s, "col0": str(r.iloc[0]), "col1": str(r.iloc[1])})
out = ROOT / "output" / "table_field_comments" / "_pending_tables.json"
out.write_text(json.dumps({"sheets": xl.sheet_names, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"wrote {len(rows)} rows, sheets={xl.sheet_names}")
