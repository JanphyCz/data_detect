#!/usr/bin/env python3
import json
from pathlib import Path
import psycopg2
from psycopg2.extras import RealDictCursor

ROOT = Path(__file__).resolve().parents[1]

def load_env():
    cfg = dict(host="127.0.0.1", port=5432, user="postgres", password="postgres", dbname="data_detect")
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k == "DB_URL": cfg["host"] = v
            elif k == "DB_PORT": cfg["port"] = int(v)
            elif k == "DB_ACCOUNT": cfg["user"] = v
            elif k == "DB_PASSWORD": cfg["password"] = v
            elif k == "DB_NAME": cfg["dbname"] = v
    return cfg

def main():
    cfg = load_env()
    conn = psycopg2.connect(**cfg)
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute("SELECT * FROM standard_code_info ORDER BY code_name")
    infos = cur.fetchall()

    cur.execute("""
        SELECT i.code_table_id, i.code_name AS table_code_name, i.english_name,
               it.code_type, it.code_value, it.code_name AS item_name
        FROM standard_code_items it
        JOIN standard_code_info i ON i.code_table_id = it.code_table_id
        WHERE it.is_enabled AND i.is_enabled
        ORDER BY i.code_name, it.sort_order, it.code_value
    """)
    items = cur.fetchall()

    # datasource_fields columns
    cur.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_schema='public' AND table_name='datasource_fields'
        ORDER BY ordinal_position
    """)
    cols = [r["column_name"] for r in cur.fetchall()]

    field_hits = []
    if cols:
        code_cols = [c for c in cols if "standard" in c.lower() or "code" in c.lower()]
        want = ["zhaobiaofangshi", "zhaobiaotype", "projectjiaoyitype", "leibietype"]
        if "field_name" in cols:
            cur.execute(
                "SELECT * FROM datasource_fields WHERE field_name = ANY(%s) LIMIT 50",
                (want,),
            )
            field_hits = cur.fetchall()

    # search english_name / code_type contains keywords
    keywords = ["zhaobiao", "jiaoyi", "leibie", "招标", "交易", "标段"]
    hits = []
    for row in items:
        blob = " ".join(
            str(row.get(k) or "") for k in ("table_code_name", "english_name", "code_type", "item_name")
        ).lower()
        if any(kw.lower() in blob for kw in keywords):
            hits.append(row)

    out = {
        "standard_code_info": infos,
        "item_count": len(items),
        "datasource_fields_columns": cols,
        "datasource_field_hits": field_hits,
        "keyword_item_hits": hits[:200],
    }
    path = ROOT / "output" / "AI_ASK" / "config" / "_standard_code_probe.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("wrote", path, "tables", len(infos), "items", len(items), "kw_hits", len(hits))
    conn.close()

if __name__ == "__main__":
    main()
