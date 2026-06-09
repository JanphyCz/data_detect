#!/usr/bin/env python
"""物理模型映射前置检查（配合 physical-model-design Skill）。"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _expand(path: str, ctx: dict) -> Path:
    s = path
    for _ in range(5):
        prev = s
        s = s.format(**ctx)
        if s == prev:
            break
    return Path(s)


def _load_yaml(path: Path) -> dict:
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def main() -> int:
    errors = []
    warnings = []

    skill_cfg_path = PROJECT_ROOT / ".cursor" / "skill-config.yaml"
    if not skill_cfg_path.is_file():
        warnings.append(f"缺少 {skill_cfg_path}，将使用默认路径")
        skill_cfg = {
            "project_root": str(PROJECT_ROOT),
            "pipeline_dir": str(PROJECT_ROOT / "output" / "physical_mapping"),
            "domain_profile": str(PROJECT_ROOT / "config" / "domain-profile.lifecycle-fgw.yaml"),
        }
    else:
        skill_cfg = _load_yaml(skill_cfg_path)

    ctx = {"project_root": skill_cfg.get("project_root", str(PROJECT_ROOT))}
    dp_path = _expand(skill_cfg.get("domain_profile", ""), ctx)
    if not dp_path.is_file():
        errors.append(f"domain-profile 不存在: {dp_path}")
        domain = {}
    else:
        domain = _load_yaml(dp_path)
        ctx["output_dir"] = _expand(domain.get("output_dir", f"{ctx['project_root']}/output"), ctx)
        ctx["pipeline_dir"] = _expand(domain.get("pipeline_dir", skill_cfg.get("pipeline_dir", "")), ctx)

    pipeline = Path(_expand(domain.get("pipeline_dir", skill_cfg.get("pipeline_dir", "")), ctx))
    logic_excel = _expand(domain.get("logic_excel", ""), ctx)
    if logic_excel and not logic_excel.is_file():
        errors.append(f"逻辑模型 Excel 不存在: {logic_excel}")
    if not (pipeline / "run_mapping.py").is_file():
        errors.append(f"流水线不存在: {pipeline / 'run_mapping.py'}")

    for name in ("field_ontology.yaml", "scoring_weights.yaml", "table_rules.yaml"):
        p = pipeline / "config" / name
        if not p.is_file():
            errors.append(f"缺少配置: {p}")

    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location("cfg", PROJECT_ROOT / "config.py")
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader
        spec.loader.exec_module(mod)
        uri = getattr(mod.Config, "SQLALCHEMY_DATABASE_URI", "")
        if not uri:
            warnings.append("SQLALCHEMY_DATABASE_URI 未配置")
        else:
            from sqlalchemy import create_engine, text

            eng = create_engine(uri)
            with eng.connect() as conn:
                n = conn.execute(text("SELECT COUNT(*) FROM datasource_tables WHERE row_count > 0")).scalar()
                print(f"  物理候选表(row_count>0): {n}")
    except Exception as exc:
        warnings.append(f"数据库检查跳过: {exc}")

    mapping = _expand(domain.get("mapping_excel", ""), ctx)
    if mapping.is_file():
        print(f"  已有映射产出: {mapping.name}")
    else:
        warnings.append("尚未生成映射 Excel，需先 run_mapping.py")

    print("=== 物理模型映射前置检查 ===")
    print(f"  domain_profile: {dp_path}")
    print(f"  pipeline: {pipeline}")
    if warnings:
        print("\n警告:")
        for w in warnings:
            print(f"  - {w}")
    if errors:
        print("\n错误:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("\n通过（允许有警告）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
