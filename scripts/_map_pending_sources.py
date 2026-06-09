# -*- coding: utf-8 -*-
import json
from pathlib import Path
import psycopg2
import psycopg2.extras

ROOT = Path(__file__).resolve().parents[1]

def load_db():
    cfg = dict(host="127.0.0.1", port=5432, dbname="data_detect", user="postgres", password="postgres")
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k == "DB_URL": cfg["host"] = v
            elif k == "DB_PORT": cfg["port"] = int(v)
            elif k == "DB_ACCOUNT": cfg["user"] = v
            elif k == "DB_PASSWORD": cfg["password"] = v
            elif k == "DB_NAME": cfg["dbname"] = v
    return cfg

pending = json.loads((ROOT / "output/table_field_comments/_pending_tables.json").read_text(encoding="utf-8"))
pairs = [(r["col0"], r["col1"]) for r in pending["rows"]]

conn = psycopg2.connect(**load_db())
cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
cur.execute("SELECT source_id, source_name FROM data_sources ORDER BY source_name")
sources = cur.fetchall()

# map excel system -> source
SYSTEM_MAP = {
    "江西省重大建设项目管理调度平台": "重大项目调度",
    "投资平台归档系统": "投资平台归档",
    "投资平台全生命周期": "投资项目全生命周期",
    "投资项目审核备子系统": "投资项目审核备",
    "投资项目信息管理系统": "投资项目信息管理",
}

def find_source(system_name):
    hint = SYSTEM_MAP.get(system_name, system_name)
    for s in sources:
        if hint in s["source_name"] or system_name in s["source_name"]:
            return s
    return None

results = {"sources": sources, "mapping": [], "missing": []}
for sys_name, tbl in pairs:
    src = find_source(sys_name)
    if not src:
        results["missing"].append({"system": sys_name, "table": tbl, "reason": "no source"})
        continue
    cur.execute(
        "SELECT table_name, table_name_cn FROM datasource_tables WHERE source_id=%s AND upper(table_name)=upper(%s)",
        (src["source_id"], tbl),
    )
    hit = cur.fetchone()
    results["mapping"].append({
        "system": sys_name,
        "table_excel": tbl,
        "source_id": src["source_id"],
        "source_name": src["source_name"],
        "found": bool(hit),
        "table_name": hit["table_name"] if hit else None,
        "table_name_cn": hit["table_name_cn"] if hit else None,
    })
    if not hit:
        results["missing"].append({"system": sys_name, "table": tbl, "source": src["source_name"], "reason": "no table"})

out = ROOT / "output/table_field_comments/_pending_mapping.json"
out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
found = sum(1 for m in results["mapping"] if m["found"])
print(f"mapped {len(pairs)} pairs, found={found}, missing={len(results['missing'])} -> {out}")
conn.close()
