#!/usr/bin/env python
"""根据映射终版 Excel 生成 PG DDL 与清洗 SQL。"""
import json
import sys
from pathlib import Path

PM_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PM_DIR.parents[1]
sys.path.insert(0, str(PM_DIR))

from pipeline.generate_model_sql import generate_all_sql  # noqa: E402

if __name__ == "__main__":
    info = generate_all_sql(PROJECT_ROOT)
    print(json.dumps({"entity_count": info["entity_count"], "output_dir": info["output_dir"]}, ensure_ascii=False, indent=2))
