import argparse
import os
import tempfile
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import psycopg2
from psycopg2 import sql


@dataclass(frozen=True)
class DbConfig:
    host: str
    port: int
    dbname: str
    user: str
    password: str


SOURCE_DEFAULT = DbConfig(
    host="localhost",
    port=5432,
    dbname="data_detect",
    user="postgres",
    password="1q2w3e!@#",
)

TARGET_DEFAULT = DbConfig(
    host="47.101.213.175",
    port=15432,
    dbname="data_detect",
    user="postgres",
    password="postgres",
)


def _connect(cfg: DbConfig):
    return psycopg2.connect(
        host=cfg.host,
        port=cfg.port,
        dbname=cfg.dbname,
        user=cfg.user,
        password=cfg.password,
        connect_timeout=15,
    )


def _get_public_tables(conn) -> List[str]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """
        )
        return [row[0] for row in cur.fetchall()]


def _filter_tables(
    tables: List[str],
    exclude_tables: List[str],
    exclude_prefixes: List[str],
    exclude_suffixes: List[str],
) -> List[str]:
    exclude_table_set = {t.strip() for t in exclude_tables if t.strip()}
    prefixes = [p for p in exclude_prefixes if p]
    suffixes = [s for s in exclude_suffixes if s]

    result: List[str] = []
    for t in tables:
        if t in exclude_table_set:
            continue
        if any(t.startswith(p) for p in prefixes):
            continue
        if any(t.endswith(s) for s in suffixes):
            continue
        result.append(t)
    return result


def _get_table_columns(conn, table_name: str) -> List[str]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = %s
            ORDER BY ordinal_position
            """,
            (table_name,),
        )
        return [row[0] for row in cur.fetchall()]


def _get_column_meta(conn, table_name: str) -> Dict[str, Dict[str, Optional[int]]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT column_name, data_type, udt_name, character_maximum_length
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = %s
            ORDER BY ordinal_position
            """,
            (table_name,),
        )
        rows = cur.fetchall()

    result: Dict[str, Dict[str, Optional[int]]] = {}
    for col_name, data_type, udt_name, char_len in rows:
        result[col_name] = {
            "data_type": (data_type or "").lower(),
            "udt_name": (udt_name or "").lower(),
            "char_len": int(char_len) if char_len is not None else None,
        }
    return result


def _maybe_widen_target_columns(source_conn, target_conn, table: str, columns: List[str]):
    src_meta = _get_column_meta(source_conn, table)
    tgt_meta = _get_column_meta(target_conn, table)
    if not src_meta or not tgt_meta:
        return

    with target_conn.cursor() as cur:
        for col in columns:
            src = src_meta.get(col) or {}
            tgt = tgt_meta.get(col) or {}
            src_type = str(src.get("data_type") or "")
            tgt_type = str(tgt.get("data_type") or "")
            src_len = src.get("char_len")
            tgt_len = tgt.get("char_len")

            # Safe-only widening rules:
            # 1) target varchar -> text when source is text
            if tgt_type == "character varying" and src_type == "text":
                cur.execute(
                    sql.SQL("ALTER TABLE {}.{} ALTER COLUMN {} TYPE TEXT").format(
                        sql.Identifier("public"),
                        sql.Identifier(table),
                        sql.Identifier(col),
                    )
                )
                print(f"[ADAPT] widened public.{table}.{col}: varchar -> text")
                continue

            # 2) target varchar(n) -> varchar(m) when source varchar(m) and m > n
            if (
                tgt_type == "character varying"
                and src_type == "character varying"
                and isinstance(src_len, int)
                and isinstance(tgt_len, int)
                and src_len > tgt_len
            ):
                cur.execute(
                    sql.SQL("ALTER TABLE {}.{} ALTER COLUMN {} TYPE VARCHAR({})").format(
                        sql.Identifier("public"),
                        sql.Identifier(table),
                        sql.Identifier(col),
                        sql.SQL(str(src_len)),
                    )
                )
                print(f"[ADAPT] widened public.{table}.{col}: varchar({tgt_len}) -> varchar({src_len})")


def _ensure_schema_compatible(
    source_conn,
    target_conn,
    tables: List[str],
    skip_missing_target: bool,
) -> Tuple[Dict[str, List[str]], List[str]]:
    copy_columns_map: Dict[str, List[str]] = {}
    skipped_missing_tables: List[str] = []
    for table in tables:
        src_cols = _get_table_columns(source_conn, table)
        tgt_cols = _get_table_columns(target_conn, table)
        if not tgt_cols:
            if skip_missing_target:
                skipped_missing_tables.append(table)
                print(f"[WARN] skip missing target table: public.{table}")
                continue
            raise RuntimeError(f"Target table missing: public.{table}")

        src_set = set(src_cols)
        tgt_set = set(tgt_cols)
        if src_set != tgt_set:
            missing_in_target = [c for c in src_cols if c not in tgt_set]
            extra_in_target = [c for c in tgt_cols if c not in src_set]
            raise RuntimeError(
                f"Column mismatch on public.{table}\n"
                f"source={src_cols}\n"
                f"target={tgt_cols}\n"
                f"missing_in_target={missing_in_target}\n"
                f"extra_in_target={extra_in_target}"
            )
        # Keep COPY column order aligned with target table to avoid false mismatch on
        # environments where only ordinal_position differs.
        copy_columns_map[table] = [c for c in tgt_cols if c in src_set]
    return copy_columns_map, skipped_missing_tables


def _truncate_target_tables(target_conn, tables: List[str]):
    if not tables:
        return
    with target_conn.cursor() as cur:
        cur.execute("SET session_replication_role = replica;")
        identifiers = [sql.Identifier("public", t) for t in tables]
        truncate_sql = sql.SQL("TRUNCATE TABLE {} CASCADE").format(
            sql.SQL(", ").join(identifiers)
        )
        cur.execute(truncate_sql)


def _copy_table(source_conn, target_conn, table: str, columns: List[str]) -> int:
    col_sql = sql.SQL(", ").join(sql.Identifier(c) for c in columns)
    src_copy_sql = sql.SQL(
        "COPY (SELECT {} FROM {}.{}) TO STDOUT WITH CSV"
    ).format(
        col_sql,
        sql.Identifier("public"),
        sql.Identifier(table),
    )
    tgt_copy_sql = sql.SQL(
        "COPY {}.{} ({}) FROM STDIN WITH CSV"
    ).format(
        sql.Identifier("public"),
        sql.Identifier(table),
        col_sql,
    )

    with tempfile.NamedTemporaryFile(
        mode="w+b", delete=False, suffix=f"_{table}.csv"
    ) as tmp:
        tmp_name = tmp.name

    try:
        with open(tmp_name, "w+b") as fp:
            with source_conn.cursor() as src_cur:
                src_cur.copy_expert(src_copy_sql.as_string(source_conn), fp)
            fp.flush()
            size = fp.tell()
            fp.seek(0)
            with target_conn.cursor() as tgt_cur:
                tgt_cur.copy_expert(tgt_copy_sql.as_string(target_conn), fp)
        return size
    finally:
        try:
            os.remove(tmp_name)
        except Exception:
            pass


def _reset_sequences(target_conn):
    with target_conn.cursor() as cur:
        cur.execute(
            """
            SELECT c.table_name, c.column_name,
                   pg_get_serial_sequence(
                     quote_ident(c.table_schema) || '.' || quote_ident(c.table_name),
                     c.column_name
                   ) AS seq_name
            FROM information_schema.columns c
            WHERE c.table_schema = 'public'
              AND c.column_default LIKE 'nextval%%'
            ORDER BY c.table_name, c.ordinal_position
            """
        )
        rows: List[Tuple[str, str, str]] = cur.fetchall()

        for table_name, column_name, seq_name in rows:
            if not seq_name:
                continue
            max_sql = sql.SQL("SELECT COALESCE(MAX({}), 0) FROM {}.{}").format(
                sql.Identifier(column_name),
                sql.Identifier("public"),
                sql.Identifier(table_name),
            )
            cur.execute(max_sql)
            max_val = int(cur.fetchone()[0] or 0)
            if max_val > 0:
                cur.execute("SELECT setval(%s, %s, true)", (seq_name, max_val))
            else:
                cur.execute("SELECT setval(%s, 1, false)", (seq_name,))


def sync_overwrite(
    source_cfg: DbConfig,
    target_cfg: DbConfig,
    exclude_tables: List[str],
    exclude_prefixes: List[str],
    exclude_suffixes: List[str],
    skip_missing_target: bool,
):
    start = time.time()
    print("[START] full overwrite sync from source to target")
    print(
        f"[SOURCE] {source_cfg.user}@{source_cfg.host}:{source_cfg.port}/{source_cfg.dbname}"
    )
    print(
        f"[TARGET] {target_cfg.user}@{target_cfg.host}:{target_cfg.port}/{target_cfg.dbname}"
    )

    source_conn = _connect(source_cfg)
    target_conn = _connect(target_cfg)
    source_conn.autocommit = True
    target_conn.autocommit = False

    try:
        source_tables = _get_public_tables(source_conn)
        if not source_tables:
            raise RuntimeError("No tables found in source public schema.")

        print(f"[INFO] tables discovered in source: {len(source_tables)}")
        tables = _filter_tables(
            source_tables,
            exclude_tables=exclude_tables,
            exclude_prefixes=exclude_prefixes,
            exclude_suffixes=exclude_suffixes,
        )
        print(f"[INFO] tables after filter: {len(tables)}")
        if not tables:
            raise RuntimeError("No tables left after filters.")

        copy_columns_map, skipped_missing_tables = _ensure_schema_compatible(
            source_conn, target_conn, tables, skip_missing_target=skip_missing_target
        )
        tables = [t for t in tables if t in copy_columns_map]
        if skipped_missing_tables:
            print(
                f"[INFO] skipped missing target tables: {len(skipped_missing_tables)}"
            )
        if not tables:
            raise RuntimeError("No compatible tables to sync after schema checks.")

        print("[INFO] schema compatibility check passed")

        for table in tables:
            _maybe_widen_target_columns(source_conn, target_conn, table, copy_columns_map[table])
        print("[INFO] target schema adaptive widening done")

        _truncate_target_tables(target_conn, tables)
        print("[INFO] target tables truncated")

        total_bytes = 0
        for idx, table in enumerate(tables, start=1):
            cols = copy_columns_map[table]
            copied_size = _copy_table(source_conn, target_conn, table, cols)
            total_bytes += copied_size
            print(
                f"[COPY] ({idx}/{len(tables)}) public.{table} done, bytes={copied_size}"
            )

        _reset_sequences(target_conn)
        print("[INFO] sequence reset done")

        with target_conn.cursor() as cur:
            cur.execute("SET session_replication_role = DEFAULT;")
        target_conn.commit()

        elapsed = time.time() - start
        print(
            f"[DONE] success. tables={len(tables)}, bytes={total_bytes}, elapsed={elapsed:.2f}s"
        )
    except Exception:
        target_conn.rollback()
        try:
            with target_conn.cursor() as cur:
                cur.execute("SET session_replication_role = DEFAULT;")
            target_conn.commit()
        except Exception:
            pass
        raise
    finally:
        source_conn.close()
        target_conn.close()


def main():
    parser = argparse.ArgumentParser(
        description="One-click overwrite sync from source PostgreSQL to target PostgreSQL."
    )
    parser.add_argument("--source-host", default=SOURCE_DEFAULT.host)
    parser.add_argument("--source-port", type=int, default=SOURCE_DEFAULT.port)
    parser.add_argument("--source-db", default=SOURCE_DEFAULT.dbname)
    parser.add_argument("--source-user", default=SOURCE_DEFAULT.user)
    parser.add_argument("--source-password", default=SOURCE_DEFAULT.password)
    parser.add_argument("--target-host", default=TARGET_DEFAULT.host)
    parser.add_argument("--target-port", type=int, default=TARGET_DEFAULT.port)
    parser.add_argument("--target-db", default=TARGET_DEFAULT.dbname)
    parser.add_argument("--target-user", default=TARGET_DEFAULT.user)
    parser.add_argument("--target-password", default=TARGET_DEFAULT.password)
    parser.add_argument(
        "--exclude-table",
        action="append",
        default=[],
        help="Exact table name(s) to exclude; can pass multiple times.",
    )
    parser.add_argument(
        "--exclude-prefix",
        action="append",
        default=[],
        help="Exclude table name prefix(es); can pass multiple times.",
    )
    parser.add_argument(
        "--exclude-suffix",
        action="append",
        default=["_backup"],
        help="Exclude table name suffix(es); default includes '_backup'. Can pass multiple times.",
    )
    parser.add_argument(
        "--error-on-missing-target-table",
        action="store_true",
        help="Fail when source table does not exist in target. Default behavior is skip with warning.",
    )
    args = parser.parse_args()

    src = DbConfig(
        host=args.source_host,
        port=args.source_port,
        dbname=args.source_db,
        user=args.source_user,
        password=args.source_password,
    )
    tgt = DbConfig(
        host=args.target_host,
        port=args.target_port,
        dbname=args.target_db,
        user=args.target_user,
        password=args.target_password,
    )
    sync_overwrite(
        src,
        tgt,
        exclude_tables=args.exclude_table,
        exclude_prefixes=args.exclude_prefix,
        exclude_suffixes=args.exclude_suffix,
        skip_missing_target=not args.error_on_missing_target_table,
    )


if __name__ == "__main__":
    main()
