# -*- coding: utf-8 -*-
"""Run SRC growth verify SQL; output metrics template (no final src_load_mode)."""
import json
from datetime import datetime
from pathlib import Path

import psycopg2
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parents[1]
RULES = OUT_DIR / "config" / "src_table_growth_verify_rules.yaml"
HISTORY = OUT_DIR / "config" / "src_row_count_history.json"
OUT_JSON = OUT_DIR / "config" / "src_growth_verify_result.template.json"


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


def run_sql(cur, sql: str) -> list:
    try:
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    except Exception as e:
        return [{"error": str(e)[:500]}]


def expand_sql(template: str, table: dict) -> str:
    if not template:
        return ""
    return template.format(
        src_table=table["src_table"],
        business_key_cols=table.get("business_key_cols", "id"),
        business_key_filter=table.get("business_key_filter", "1=1"),
    )


def main():
    rules = yaml.safe_load(RULES.read_text(encoding="utf-8"))
    common = rules.get("common_rules") or {}
    history = {}
    if HISTORY.exists():
        history = json.loads(HISTORY.read_text(encoding="utf-8"))

    conn = psycopg2.connect(**load_db())
    conn.autocommit = True
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    report = {"run_at": now, "note": "指标供人工裁定 src_load_mode；本脚本不写入终判", "tables": []}

    for t in rules.get("tables") or []:
        src = t["source_table"]
        entry = {
            "source_table": src,
            "src_table": t["src_table"],
            "verify_rule_ids": t.get("verify_rule_ids"),
            "src_load_mode": "TBD",
            "rule_results": [],
        }
        rid_set = set(t.get("verify_rule_ids") or [])

        for rid in sorted(rid_set):
            rule = common.get(rid) or {}
            tpl = rule.get("sql_template")
            if tpl:
                sql = expand_sql(tpl, t)
                rows = run_sql(cur, sql)
                entry["rule_results"].append(
                    {"rule_id": rid, "sql": sql.strip(), "rows": rows, "pass": None, "decided_hint": None}
                )
            elif rid == "R02_row_delta":
                cnt_sql = f"SELECT COUNT(*) AS row_cnt FROM {t['src_table']}"
                rows = run_sql(cur, cnt_sql)
                row_cnt = rows[0].get("row_cnt") if rows and "row_cnt" in rows[0] else None
                prev = (history.get(src) or {}).get("row_cnt")
                entry["rule_results"].append(
                    {
                        "rule_id": rid,
                        "sql": cnt_sql,
                        "rows": rows,
                        "prev_row_cnt": prev,
                        "pass": None,
                        "decided_hint": "仅增→append_only；减少→full_replace",
                    }
                )
                if row_cnt is not None:
                    history[src] = {
                        "row_cnt": row_cnt,
                        "last_run_at": now,
                        "max_update_time": history.get(src, {}).get("max_update_time"),
                    }
            elif rid == "R04_update_time_monotonic":
                sql = expand_sql(
                    common.get("R04_update_time_monotonic", {}).get("sql_template", ""), t
                )
                rows = run_sql(cur, sql)
                max_ut = rows[0].get("max_update_time") if rows else None
                prev_ut = (history.get(src) or {}).get("max_update_time")
                entry["rule_results"].append(
                    {
                        "rule_id": rid,
                        "sql": sql.strip(),
                        "rows": rows,
                        "prev_max_update_time": str(prev_ut) if prev_ut else None,
                        "pass": None,
                    }
                )
                if max_ut and src in history:
                    history[src]["max_update_time"] = str(max_ut)
                elif max_ut:
                    history[src] = {"row_cnt": history.get(src, {}).get("row_cnt"), "max_update_time": str(max_ut)}

        for ex in t.get("extra_sql") or []:
            sql = ex.get("sql", "").strip()
            if sql:
                entry["rule_results"].append(
                    {"rule_id": f"extra:{ex.get('name')}", "sql": sql, "rows": run_sql(cur, sql), "pass": None}
                )

        report["tables"].append(entry)

    conn.close()
    HISTORY.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Wrote", OUT_JSON, "and updated", HISTORY)


if __name__ == "__main__":
    main()
