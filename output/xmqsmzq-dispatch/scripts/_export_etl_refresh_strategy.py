# -*- coding: utf-8 -*-
"""Export ETL refresh strategy probe hints (ODS/DWD) — SRC uses verify rules yaml."""
import json
from pathlib import Path

import psycopg2
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parents[1]
SOURCE_ID = "DS-20260403-B4160994"

TABLES = [
    ("COM_POINT_PLAN_TASK_PROJECT", "ods_xmqsmzq_com_point_plan_task_project", "P0", "重大"),
    ("COM_PROJECT_DISPATCH_IMPL_POINT", "ods_xmqsmzq_com_project_dispatch_impl_point", "P0", "重大"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT", "ods_xmqsmzq_com_project_dispatch_impl_history_point", "P0", "重大"),
    ("COM_MAJOR_PLAN_TASK_PROJECT", "ods_xmqsmzq_com_major_plan_task_project", "P0", "大中型"),
    ("COM_PROJECT_DISPATCH_IMPL_MAJOR", "ods_xmqsmzq_com_project_dispatch_impl_major", "P0", "大中型"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE", "ods_xmqsmzq_com_project_dispatch_impl_history_large", "P0", "大中型"),
    ("COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR", "ods_xmqsmzq_com_project_dispatch_impl_history_major", "P0", "大中型"),
    ("COM_DISPATCH_TASK_ISSUED", "ods_xmqsmzq_com_dispatch_task_issued", "P0", "共用"),
    ("COM_DISPATCH_TASK_ISSUED_PROJECT", "ods_xmqsmzq_com_dispatch_task_issued_project", "P0", "共用"),
]

DWD_TABLES = [
    ("dwd_xmqsmzq_zdxmddxxkb", "重大项目调度宽表", "重大"),
    ("dwd_xmqsmzq_dzxxmddxxkb", "大中型项目调度宽表", "大中型"),
]

# 语义 + 探查 final_table_type 驱动的 SRC 初判（非终判，复核可覆盖）
SRC_PRELIMINARY = {
    "COM_POINT_PLAN_TASK_PROJECT": (
        "merge_upsert",
        "DIM；逻辑主键 ID；有 update_time；行规模小，倾向按 id 合并",
    ),
    "COM_PROJECT_DISPATCH_IMPL_POINT": (
        "merge_upsert",
        "DIM；当前重大调度；project_id 基数接近行数",
    ),
    "COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT": (
        "versioned_upsert",
        "FACT；历史期次表；预期 (project_id,task_number) 多版本",
    ),
    "COM_MAJOR_PLAN_TASK_PROJECT": (
        "merge_upsert",
        "DIM；大中型计划维表",
    ),
    "COM_PROJECT_DISPATCH_IMPL_MAJOR": (
        "incremental_watermark",
        "FACT；当前调度主表；有 update_time",
    ),
    "COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE": (
        "incremental_watermark",
        "FACT；历史明细行数大；有 update_time",
    ),
    "COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR": (
        "versioned_upsert",
        "FACT；历史主表；期次多版本 + update_time",
    ),
    "COM_DISPATCH_TASK_ISSUED": (
        "merge_upsert",
        "DIM；任务下发表；行数少",
    ),
    "COM_DISPATCH_TASK_ISSUED_PROJECT": (
        "incremental_watermark",
        "FACT；项目下发桥表；行数大；有 update_time",
    ),
}

SRC_TO_ODS = {
    "full_replace": "full_replace",
    "merge_upsert": "merge_upsert",
    "incremental_watermark": "incremental_watermark",
    "versioned_upsert": "full_replace",
    "append_only": "append_only",
}

CURRENT_ETL = {
    "ods_p0": "append_only",
    "code_mapping": "full_replace",
    "dwd": "append_only",
}


def load_db():
    cfg = dict(host="127.0.0.1", port=5432, dbname="data_detect", user="postgres", password="postgres")
    env = PROJECT_ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k == "DB_URL":
                cfg["host"] = v
            elif k == "DB_PORT":
                cfg["port"] = int(v)
            elif k == "DB_PASSWORD":
                cfg["password"] = v
            elif k == "DB_ACCOUNT":
                cfg["user"] = v
            elif k == "DB_NAME":
                cfg["dbname"] = v
    return cfg


def _final_mode(verify_row: dict):
    final = verify_row.get("src_load_mode_final") or verify_row.get("src_load_mode")
    if final in (None, "", "TBD"):
        return None
    return final


def parse_json_list(val):
    if val is None:
        return []
    if isinstance(val, list):
        return val
    try:
        return json.loads(str(val))
    except json.JSONDecodeError:
        return []


def fetch_probe(cur, source_table: str) -> dict:
    cur.execute(
        """
        SELECT dt.row_count, dt.table_name_cn,
               tlp.final_table_type, tlp.time_increment_field,
               tlp.avg_daily_increment_7d, tlp.logical_primary_keys,
               tlp.physical_primary_keys
        FROM datasource_tables dt
        LEFT JOIN table_level_probe_results tlp ON tlp.table_id = dt.table_id
        WHERE dt.source_id = %s AND upper(dt.table_name) = upper(%s)
        """,
        (SOURCE_ID, source_table),
    )
    row = cur.fetchone()
    if not row:
        return {}
    cur.execute(
        """
        SELECT field_name FROM code_field_probe_results
        WHERE upper(table_name) = upper(%s)
          AND upper(result_sub_type) = 'TIME_INCREMENT_FIELD'
        LIMIT 1
        """,
        (source_table,),
    )
    ti = cur.fetchone()
    cur.execute(
        """
        SELECT bool_or(upper(field_name) = 'UPDATE_TIME'),
               bool_or(upper(field_name) = 'CREATE_TIME')
        FROM datasource_fields df
        JOIN datasource_tables dt ON dt.table_id = df.table_id
        WHERE dt.source_id = %s AND upper(dt.table_name) = upper(%s)
        """,
        (SOURCE_ID, source_table),
    )
    has_ut, has_ct = cur.fetchone() or (False, False)
    return {
        "row_count": int(row[0] or 0),
        "table_name_cn": row[1] or "",
        "final_table_type": row[2] or "",
        "time_increment_field": row[3] or (ti[0] if ti else ""),
        "avg_daily_increment_7d": float(row[4]) if row[4] is not None else None,
        "logical_primary_keys": parse_json_list(row[5]),
        "physical_primary_keys": parse_json_list(row[6]),
        "has_update_time": bool(has_ut),
        "has_create_time": bool(has_ct),
        "probe_hint_only": True,
        "not_src_final": True,
    }


def ods_load_preliminary(src_mode: str) -> str:
    return SRC_TO_ODS.get(src_mode, "full_replace")


def _load_mode_specs() -> dict:
    path = OUT_DIR / "config" / "load_mode_specs.yaml"
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _compact_rule(spec):
    if not spec:
        return None
    mode = spec.get("load_mode")
    if mode == "full_replace":
        return spec.get("note") or "TRUNCATE + INSERT 全表"
    parts = [mode]
    if spec.get("conflict_key"):
        parts.append(f"冲突键={spec['conflict_key']}")
    if spec.get("business_key"):
        parts.append(f"业务键={spec['business_key']}")
    if spec.get("watermark_field"):
        parts.append(f"水位={spec['watermark_field']}")
    if spec.get("version_order"):
        parts.append(f"版本序={spec['version_order']}")
    if spec.get("tie_breaker"):
        parts.append(spec["tie_breaker"])
    elif mode == "merge_upsert":
        parts.append("防回退=EXCLUDED.update_time>=TARGET.update_time")
    return "；".join(parts)


def ods_load_hint(probe: dict, src_preliminary: str) -> str:
    """探查类型与 SRC 初判交叉说明。"""
    tt = (probe.get("final_table_type") or "").upper()
    ods_p = ods_load_preliminary(src_preliminary)
    if tt == "DIM" and src_preliminary == "merge_upsert":
        return f"{ods_p}（探查 DIM 与初判一致）"
    if tt == "FACT" and src_preliminary in ("incremental_watermark", "versioned_upsert"):
        return f"{ods_p}（探查 FACT；SRC={src_preliminary}）"
    return f"{ods_p}（探查 {tt or '未知'}，以 SRC 初判为准）"


def main():
    conn = psycopg2.connect(**load_db())
    cur = conn.cursor()
    probe_rows = []
    strategy = {
        "source_id": SOURCE_ID,
        "domain_slug": "xmqsmzq-dispatch",
        "src_layer_note": "本域 SRC=ods_tdld；src_load_mode_preliminary 为探查+语义初判；终判见复核后 src_load_mode_final",
        "judgment_legend": {
            "preliminary": "探查 final_table_type + 表语义 + 加工目标推导，实施前须 R01-R05 复核",
            "final": "复核 SQL/Python 执行后填写，可覆盖初判",
            "current_etl": "现网加工规则.sql 实际模式",
        },
        "layers": {"src": [], "ods": [], "dwd": [], "code_mapping": []},
    }

    specs_cfg = _load_mode_specs()
    table_specs = specs_cfg.get("tables") or {}

    verify_path = OUT_DIR / "config" / "src_table_growth_verify_rules.yaml"
    verify_by_src = {}
    if verify_path.exists():
        verify_cfg = yaml.safe_load(verify_path.read_text(encoding="utf-8"))
        for t in verify_cfg.get("tables") or []:
            verify_by_src[t["source_table"]] = t

    for src, ods, tier, subject in TABLES:
        probe = fetch_probe(cur, src)
        probe["source_table"] = src
        probe["ods_table"] = f"ods.{ods}"
        probe_rows.append(probe)

        pre_mode, pre_basis = SRC_PRELIMINARY.get(src, ("full_replace", "未配置语义初判"))
        tt = probe.get("final_table_type") or ""
        v = verify_by_src.get(src, {})
        ods_pre = ods_load_preliminary(pre_mode)

        ts = table_specs.get(src) or {}
        src_spec = ts.get("src")
        ods_spec = ts.get("ods")

        strategy["layers"]["src"].append(
            {
                "source_table": src,
                "src_table": v.get("src_table") or f"ods_tdld.ods_tdld_{src.lower()}",
                "table_name_cn": probe.get("table_name_cn"),
                "row_count_probe": probe.get("row_count"),
                "probe_hint_table_type": tt or v.get("probe_hint_table_type"),
                "verify_rule_ids": v.get("verify_rule_ids"),
                "src_load_mode_preliminary": pre_mode,
                "preliminary_basis": pre_basis,
                "load_mode_rule_summary": _compact_rule(src_spec),
                "load_mode_spec": src_spec,
                "src_load_mode_final": _final_mode(v),
                "verified_at": v.get("verified_at"),
                "verified_by": v.get("verified_by"),
            }
        )
        strategy["layers"]["ods"].append(
            {
                "source_table": src,
                "ods_table": f"ods.{ods}",
                "tier": tier,
                "subject": subject,
                "primary_key": ["id"],
                "watermark_candidate": "update_time" if probe.get("has_update_time") else None,
                "probe_hint_table_type": tt,
                "row_count_probe": probe.get("row_count"),
                "ods_load_mode_preliminary": ods_pre,
                "ods_load_mode_hint": ods_load_hint(probe, pre_mode),
                "load_mode_rule_summary": _compact_rule(ods_spec),
                "load_mode_spec": ods_spec,
                "current_etl_mode": CURRENT_ETL["ods_p0"],
                "depends_on_src_preliminary": pre_mode,
            }
        )

    strategy["layers"]["code_mapping"].append(
        {
            "ods_table": "ods.ods_xmqsmzq_code_field_mapping",
            "ods_load_mode_preliminary": "full_replace",
            "current_etl_mode": CURRENT_ETL["code_mapping"],
            "preliminary_basis": "§1.5 已定 TRUNCATE+刷新 standard_code",
            "note": "§1.5 TRUNCATE + INSERT from standard_code",
        }
    )

    for dwd, cn, subject in DWD_TABLES:
        strategy["layers"]["dwd"].append(
            {
                "dwd_table": f"dwd.{dwd}",
                "table_name_cn": cn,
                "subject": subject,
                "grain": "project_id + dispatch_period_no",
                "dwd_load_mode_preliminary": "full_replace",
                "current_etl_mode": CURRENT_ETL["dwd"],
                "preliminary_basis": "宽表聚合；段内+跨段 ROW_NUMBER 去重；不继承 ODS 增量",
                "depends_on": "ODS 9 tables + code_mapping",
            }
        )

    conn.close()

    batch_order = [
        "COM_POINT_PLAN_TASK_PROJECT",
        "COM_MAJOR_PLAN_TASK_PROJECT",
        "COM_DISPATCH_TASK_ISSUED",
        "COM_PROJECT_DISPATCH_IMPL_POINT",
        "COM_PROJECT_DISPATCH_IMPL_MAJOR",
        "COM_PROJECT_DISPATCH_IMPL_HISTORY_POINT",
        "COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE",
        "COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR",
        "COM_DISPATCH_TASK_ISSUED_PROJECT",
    ]
    strategy["batch_order_ods"] = batch_order
    strategy["batch_order_dwd"] = ["dwd_xmqsmzq_zdxmddxxkb", "dwd_xmqsmzq_dzxxmddxxkb"]
    strategy["load_mode_specs_ref"] = "config/load_mode_specs.yaml"
    strategy["mode_templates"] = specs_cfg.get("mode_templates")
    strategy["watermark_store"] = specs_cfg.get("watermark_store")

    (OUT_DIR / "config" / "etl_refresh_strategy_probe.json").write_text(
        json.dumps({"tables": probe_rows}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT_DIR / "config" / "etl_refresh_strategy.yaml").write_text(
        yaml.dump(strategy, allow_unicode=True, sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )
    print("Wrote etl_refresh_strategy.yaml and probe json")


if __name__ == "__main__":
    main()
