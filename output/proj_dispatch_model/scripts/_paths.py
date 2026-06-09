# -*- coding: utf-8 -*-
"""Path constants for proj_dispatch_model (scripts import from parent package)."""
from pathlib import Path

# output/proj_dispatch_model
MODEL_ROOT = Path(__file__).resolve().parent.parent
# repository root (for .env, physical_mapping, etc.)
PROJECT_ROOT = MODEL_ROOT.parent.parent

DATA_DIR = MODEL_ROOT / "data"
DOCS_DIR = MODEL_ROOT / "docs"
SQL_DIR = MODEL_ROOT / "sql"
PROBE_DIR = MODEL_ROOT / "scripts" / "probe"

DISPATCH_ER_PROBE_JSON = DATA_DIR / "dispatch_er_probe_export.json"
POINT_DISPATCH_PROBE_JSON = DATA_DIR / "point_dispatch_probe.json"
