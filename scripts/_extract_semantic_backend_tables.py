# -*- coding: utf-8 -*-
"""Extract semantic-annotation-related backend DB table stats."""
import json
from pathlib import Path

import psycopg2
import psycopg2.extras

ROOT = Path(__file__).resolve().parents[1]

SOURCE_IDS = [
    "DS-20260529-64C42D58",  # 发改-公共资源服务和监管平台
    "DS-20260403-B4160994",    # 重大项目调度
    "DS-20260427-827E4348",    # 投资平台归档
    "DS-20260415-8C59AFD7",    # 投资项目全生命周期
    "DS-20260419-69641EBF",    # 投资项目审核备
    "DS-20260419-B74C1072",    # 投资项目信息管理
]

TABLES_OF_INTEREST = [
    "data_sources",
    "datasource_tables",
    "datasource_fields",
    "datasource_fields_distinct_values",
    "data_quality_results",
    "code_field_probe_results",
    "code_field_enum_values",
    "code_field_rules_config",
    "code_field_probe_tasks",
    "probe_tasks",
    "standard_code_info",
    "standard_code_items",
    "table_level_probe_results",
    "table_relations",
]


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


def main():
    conn = psycopg2.connect(**load_db())
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    out = {"tables": [], "sources": [], "scope_counts": {}}

    for tbl in TABLES_OF_INTEREST:
        cur.execute(
            """
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema='public' AND table_name=%s
            ORDER BY ordinal_position
            """,
            (tbl,),
        )
        cols = cur.fetchall()
        if not cols:
            continue
        cur.execute(f"SELECT COUNT(*) AS cnt FROM {tbl}")
        total = cur.fetchone()["cnt"]
        cur.execute(
            "SELECT obj_description((quote_ident(%s))::regclass, 'pg_class') AS comment",
            (tbl,),
        )
        tbl_comment = (cur.fetchone() or {}).get("comment")
        out["tables"].append({
            "table_name": tbl,
            "comment": tbl_comment,
            "row_count_total": total,
            "columns": cols,
        })

    cur.execute(
        "SELECT source_id, source_name FROM data_sources WHERE source_id = ANY(%s) ORDER BY source_name",
        (SOURCE_IDS,),
    )
    out["sources"] = cur.fetchall()

    # scope counts for semantic task sources
    cur.execute(
        "SELECT COUNT(*) cnt FROM datasource_tables WHERE source_id = ANY(%s)",
        (SOURCE_IDS,),
    )
    out["scope_counts"]["datasource_tables"] = cur.fetchone()["cnt"]

    cur.execute(
        """
        SELECT COUNT(*) cnt FROM datasource_fields f
        JOIN datasource_tables t ON t.table_id = f.table_id
        WHERE t.source_id = ANY(%s)
        """,
        (SOURCE_IDS,),
    )
    out["scope_counts"]["datasource_fields"] = cur.fetchone()["cnt"]

    cur.execute(
        """
        SELECT COUNT(*) cnt FROM data_quality_results q
        JOIN datasource_tables t ON t.table_id = q.table_id
        WHERE t.source_id = ANY(%s)
        """,
        (SOURCE_IDS,),
    )
    out["scope_counts"]["data_quality_results"] = cur.fetchone()["cnt"]

    cur.execute(
        """
        SELECT COUNT(DISTINCT cr.id) cnt
        FROM code_field_probe_results cr
        JOIN datasource_tables t ON lower(t.table_name)=lower(cr.table_name)
        WHERE t.source_id = ANY(%s)
        """,
        (SOURCE_IDS,),
    )
    out["scope_counts"]["code_field_probe_results"] = cur.fetchone()["cnt"]

    cur.execute(
        """
        SELECT COUNT(*) cnt FROM code_field_enum_values ev
        JOIN code_field_probe_results cr ON cr.id = ev.result_id
        JOIN datasource_tables t ON lower(t.table_name)=lower(cr.table_name)
        WHERE t.source_id = ANY(%s)
        """,
        (SOURCE_IDS,),
    )
    out["scope_counts"]["code_field_enum_values"] = cur.fetchone()["cnt"]

    for extra in ("table_level_probe_results", "table_relations"):
        try:
            cur.execute(
                f"SELECT COUNT(*) cnt FROM {extra} WHERE source_id = ANY(%s)",
                (SOURCE_IDS,),
            )
            out["scope_counts"][extra] = cur.fetchone()["cnt"]
        except Exception:
            conn.rollback()

    path = ROOT / "output" / "table_field_comments" / "_semantic_backend_db_extract.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"wrote -> {path}")
    conn.close()


if __name__ == "__main__":
    main()
