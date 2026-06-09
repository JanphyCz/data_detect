import argparse
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

from psycopg2 import connect

from config import Config


def _resolve_db_params():
    host = Config.DB_URL
    port = Config.DB_PORT
    user = Config.DB_ACCOUNT
    password = Config.DB_PASSWORD
    target_db = Config.DB_NAME

    if Config.DATABASE_URL:
        parsed = urlparse(Config.DATABASE_URL)
        host = parsed.hostname or host
        port = parsed.port or port
        user = parsed.username or user
        password = parsed.password or password
        target_db = (parsed.path or "").lstrip("/") or target_db

    return host, port, user, password, target_db


def _split_ident_list(text):
    items = []
    for part in text.split(","):
        name = part.strip()
        if not name:
            continue
        if name.startswith('"') and name.endswith('"'):
            name = name[1:-1]
        items.append(name)
    return items


def _normalize_default(value):
    if value is None:
        return None
    text = str(value).strip().rstrip(",")
    text = re.sub(r"::[a-zA-Z0-9_\s\[\]\.]+", "", text)
    text = text.strip().lower()
    if text in ("now()", "current_timestamp"):
        return "current_timestamp"
    return text


def _normalize_type(raw_type):
    if raw_type is None:
        return ""
    text = str(raw_type).strip().lower()
    text = text.replace('"', "")
    text = re.sub(r"\s+", " ", text)

    if text in ("bigserial", "serial8"):
        return "int8"
    if text in ("serial", "serial4"):
        return "int4"
    if text in ("int8", "bigint"):
        return "int8"
    if text in ("int4", "integer", "int"):
        return "int4"
    if text in ("float8", "double precision"):
        return "float8"
    if text in ("bool", "boolean"):
        return "bool"
    if text.startswith("varchar") or text.startswith("character varying"):
        match = re.search(r"\((\d+)\)", text)
        if match:
            return f"varchar({match.group(1)})"
        return "varchar"
    if text.startswith("numeric"):
        match = re.search(r"\((\d+)\s*,\s*(\d+)\)", text)
        if match:
            return f"numeric({match.group(1)},{match.group(2)})"
        return "numeric"
    if text.startswith("timestamp"):
        return "timestamp"
    if text.startswith("text"):
        return "text"
    if text.startswith("jsonb"):
        return "jsonb"
    return text


def _normalize_db_type(data_type, udt_name, char_len, num_precision, num_scale):
    if udt_name in ("int8", "int4", "float8", "bool", "text", "jsonb"):
        return udt_name
    if udt_name == "varchar" or data_type == "character varying":
        if char_len:
            return f"varchar({int(char_len)})"
        return "varchar"
    if udt_name == "numeric":
        if num_precision is not None and num_scale is not None:
            return f"numeric({int(num_precision)},{int(num_scale)})"
        return "numeric"
    if data_type and data_type.startswith("timestamp"):
        return "timestamp"
    return udt_name or data_type or ""


def _parse_ddl(ddl_path):
    content = Path(ddl_path).read_text(encoding="utf-8")
    schema = {}

    table_pattern = re.compile(
        r"CREATE TABLE public\.([A-Za-z0-9_\"]+)\s*\((.*?)\);\s*",
        re.IGNORECASE | re.DOTALL,
    )
    for match in table_pattern.finditer(content):
        table_name = match.group(1).strip('"')
        body = match.group(2)
        table_info = {
            "columns": {},
            "pk": [],
            "unique": [],
            "fks": [],
            "indexes": [],
        }

        for raw_line in body.splitlines():
            line = re.sub(r"--.*$", "", raw_line).strip()
            if not line:
                continue
            line = line.rstrip(",")

            if line.upper().startswith("CONSTRAINT"):
                pk_match = re.search(r"PRIMARY KEY\s*\(([^)]+)\)", line, re.IGNORECASE)
                if pk_match:
                    table_info["pk"] = _split_ident_list(pk_match.group(1))
                    continue

                unique_match = re.search(r"UNIQUE\s*\(([^)]+)\)", line, re.IGNORECASE)
                if unique_match:
                    table_info["unique"].append(_split_ident_list(unique_match.group(1)))
                    continue

                fk_match = re.search(
                    r"FOREIGN KEY\s*\(([^)]+)\)\s+REFERENCES\s+public\.([A-Za-z0-9_\"]+)\s*\(([^)]+)\)(?:\s+ON DELETE\s+([A-Za-z]+))?",
                    line,
                    re.IGNORECASE,
                )
                if fk_match:
                    table_info["fks"].append(
                        {
                            "columns": _split_ident_list(fk_match.group(1)),
                            "ref_table": fk_match.group(2).strip('"'),
                            "ref_columns": _split_ident_list(fk_match.group(3)),
                            "on_delete": (fk_match.group(4) or "").upper(),
                        }
                    )
                continue

            col_match = re.match(r'^("?[A-Za-z0-9_]+"?)\s+(.+)$', line)
            if not col_match:
                continue
            col_name = col_match.group(1).strip('"')
            rest = col_match.group(2).strip()

            tokens = rest.split()
            type_tokens = []
            for token in tokens:
                if token.lower() in ("default", "not", "null", "constraint", "primary", "references"):
                    break
                type_tokens.append(token)
            raw_type = " ".join(type_tokens)

            default_match = re.search(
                r"\bDEFAULT\b\s+(.+?)(?:\s+NOT NULL|\s+NULL|\s+CONSTRAINT|$)",
                rest,
                re.IGNORECASE,
            )
            default_value = default_match.group(1).strip() if default_match else None

            nullable = "NOT NULL" not in rest.upper()
            is_serial = raw_type.lower() in ("serial", "serial4", "bigserial", "serial8")

            table_info["columns"][col_name] = {
                "type": _normalize_type(raw_type),
                "nullable": nullable,
                "default": _normalize_default(default_value),
                "serial": is_serial,
            }

        schema[table_name] = table_info

    index_pattern = re.compile(
        r"CREATE INDEX\s+([A-Za-z0-9_\"]+)\s+ON public\.([A-Za-z0-9_\"]+)\s+USING\s+\w+\s*\(([^)]+)\)",
        re.IGNORECASE,
    )
    for match in index_pattern.finditer(content):
        table_name = match.group(2).strip('"')
        cols = _split_ident_list(match.group(3))
        if table_name in schema:
            schema[table_name]["indexes"].append(cols)

    return schema


def _load_actual_schema(conn):
    schema = {}
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
        """
    )
    tables = {row[0] for row in cursor.fetchall()}
    for table in tables:
        schema[table] = {
            "columns": {},
            "pk": [],
            "unique": [],
            "fks": [],
            "indexes": [],
        }

    cursor.execute(
        """
        SELECT table_name, column_name, is_nullable, data_type, udt_name,
               column_default, character_maximum_length, numeric_precision, numeric_scale
        FROM information_schema.columns
        WHERE table_schema = 'public'
        ORDER BY table_name, ordinal_position
        """
    )
    for row in cursor.fetchall():
        (
            table_name,
            column_name,
            is_nullable,
            data_type,
            udt_name,
            column_default,
            char_len,
            num_precision,
            num_scale,
        ) = row
        if table_name not in schema:
            continue
        normalized_type = _normalize_db_type(
            data_type, udt_name, char_len, num_precision, num_scale
        )
        schema[table_name]["columns"][column_name] = {
            "type": normalized_type,
            "nullable": (is_nullable == "YES"),
            "default": _normalize_default(column_default),
            "serial": bool(column_default and "nextval(" in str(column_default).lower()),
        }

    cursor.execute(
        """
        SELECT tc.table_name, tc.constraint_name, tc.constraint_type,
               kcu.column_name, kcu.ordinal_position
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
         AND tc.table_schema = kcu.table_schema
        WHERE tc.table_schema = 'public'
          AND tc.constraint_type IN ('PRIMARY KEY', 'UNIQUE')
        ORDER BY tc.table_name, tc.constraint_name, kcu.ordinal_position
        """
    )
    pk_map = {}
    unique_map = {}
    for table_name, constraint_name, constraint_type, column_name, _ in cursor.fetchall():
        if constraint_type == "PRIMARY KEY":
            pk_map.setdefault((table_name, constraint_name), []).append(column_name)
        else:
            unique_map.setdefault((table_name, constraint_name), []).append(column_name)

    for (table_name, _), cols in pk_map.items():
        if table_name in schema:
            schema[table_name]["pk"] = cols
    for (table_name, _), cols in unique_map.items():
        if table_name in schema:
            schema[table_name]["unique"].append(cols)

    cursor.execute(
        """
        SELECT tc.table_name, tc.constraint_name,
               kcu.column_name, ccu.table_name AS foreign_table_name,
               ccu.column_name AS foreign_column_name, rc.delete_rule
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
         AND tc.table_schema = kcu.table_schema
        JOIN information_schema.referential_constraints rc
          ON tc.constraint_name = rc.constraint_name
         AND tc.table_schema = rc.constraint_schema
        JOIN information_schema.constraint_column_usage ccu
          ON rc.unique_constraint_name = ccu.constraint_name
         AND rc.unique_constraint_schema = ccu.constraint_schema
        WHERE tc.table_schema = 'public'
          AND tc.constraint_type = 'FOREIGN KEY'
        ORDER BY tc.table_name, tc.constraint_name, kcu.ordinal_position
        """
    )
    fk_map = {}
    for row in cursor.fetchall():
        table_name, constraint_name, column_name, ref_table, ref_column, delete_rule = row
        key = (table_name, constraint_name)
        entry = fk_map.setdefault(
            key,
            {
                "columns": [],
                "ref_table": ref_table,
                "ref_columns": [],
                "on_delete": (delete_rule or "").upper(),
            },
        )
        entry["columns"].append(column_name)
        entry["ref_columns"].append(ref_column)

    for (table_name, _), fk in fk_map.items():
        if table_name in schema:
            schema[table_name]["fks"].append(fk)

    cursor.execute(
        """
        SELECT tablename, indexdef
        FROM pg_indexes
        WHERE schemaname = 'public'
        """
    )
    for table_name, indexdef in cursor.fetchall():
        if table_name not in schema:
            continue
        match = re.search(r"\((.+)\)", indexdef)
        if not match:
            continue
        cols = _split_ident_list(match.group(1))
        schema[table_name]["indexes"].append(cols)

    cursor.close()
    return schema


def _compare_schema(ddl_schema, actual_schema, args):
    issues = []

    ddl_tables = set(ddl_schema.keys())
    actual_tables = set(actual_schema.keys())

    missing_tables = sorted(ddl_tables - actual_tables)
    extra_tables = sorted(actual_tables - ddl_tables)

    for table in missing_tables:
        issues.append(("missing_table", f"Missing table: {table}"))
    if not args.ignore_extra_tables:
        for table in extra_tables:
            issues.append(("extra_table", f"Extra table: {table}"))

    for table in sorted(ddl_tables & actual_tables):
        ddl_info = ddl_schema[table]
        act_info = actual_schema[table]

        ddl_cols = ddl_info["columns"]
        act_cols = act_info["columns"]

        for col in sorted(set(ddl_cols) - set(act_cols)):
            issues.append(("missing_column", f"{table}.{col} missing"))
        for col in sorted(set(act_cols) - set(ddl_cols)):
            issues.append(("extra_column", f"{table}.{col} extra"))

        for col in sorted(set(ddl_cols) & set(act_cols)):
            ddl_col = ddl_cols[col]
            act_col = act_cols[col]

            if ddl_col["type"] != act_col["type"]:
                issues.append(
                    (
                        "type_mismatch",
                        f"{table}.{col} type mismatch: ddl={ddl_col['type']} db={act_col['type']}",
                    )
                )

            if ddl_col["nullable"] != act_col["nullable"]:
                issues.append(
                    (
                        "null_mismatch",
                        f"{table}.{col} nullability mismatch: ddl={ddl_col['nullable']} db={act_col['nullable']}",
                    )
                )

            if not args.ignore_defaults:
                if ddl_col["serial"] or act_col["serial"]:
                    continue
                if ddl_col["default"] != act_col["default"]:
                    issues.append(
                        (
                            "default_mismatch",
                            f"{table}.{col} default mismatch: ddl={ddl_col['default']} db={act_col['default']}",
                        )
                    )

        ddl_pk = ddl_info["pk"]
        act_pk = act_info["pk"]
        if ddl_pk and ddl_pk != act_pk:
            issues.append(
                (
                    "pk_mismatch",
                    f"{table} primary key mismatch: ddl={ddl_pk} db={act_pk}",
                )
            )

        ddl_unique = {tuple(u) for u in ddl_info["unique"]}
        act_unique = {tuple(u) for u in act_info["unique"]}
        if ddl_unique != act_unique:
            issues.append(
                (
                    "unique_mismatch",
                    f"{table} unique constraints mismatch: ddl={sorted(ddl_unique)} db={sorted(act_unique)}",
                )
            )

        ddl_fks = {
            (
                tuple(fk["columns"]),
                fk["ref_table"],
                tuple(fk["ref_columns"]),
                fk["on_delete"],
            )
            for fk in ddl_info["fks"]
        }
        act_fks = {
            (
                tuple(fk["columns"]),
                fk["ref_table"],
                tuple(fk["ref_columns"]),
                fk["on_delete"],
            )
            for fk in act_info["fks"]
        }
        if ddl_fks != act_fks:
            issues.append(
                (
                    "fk_mismatch",
                    f"{table} foreign keys mismatch: ddl={sorted(ddl_fks)} db={sorted(act_fks)}",
                )
            )

        if not args.ignore_indexes:
            ddl_indexes = {tuple(idx) for idx in ddl_info["indexes"]}
            act_indexes = {tuple(idx) for idx in act_info["indexes"]}
            missing_idx = ddl_indexes - act_indexes
            for idx in sorted(missing_idx):
                issues.append(
                    ("missing_index", f"{table} index missing: {list(idx)}")
                )

    return issues


def main():
    parser = argparse.ArgumentParser(
        description="Compare db_init_ddl.sql with actual PostgreSQL schema."
    )
    parser.add_argument(
        "--ddl",
        default=str(Path(__file__).resolve().parents[2] / "db_init_ddl.sql"),
        help="Path to db_init_ddl.sql",
    )
    parser.add_argument(
        "--strict", action="store_true", help="Exit non-zero when mismatches found."
    )
    parser.add_argument(
        "--ignore-extra-tables", action="store_true", help="Ignore extra tables in DB."
    )
    parser.add_argument(
        "--ignore-indexes", action="store_true", help="Ignore index differences."
    )
    parser.add_argument(
        "--ignore-defaults", action="store_true", help="Ignore default value differences."
    )
    args = parser.parse_args()

    ddl_path = Path(args.ddl)
    if not ddl_path.exists():
        print(f"[ERROR] DDL file not found: {ddl_path}")
        sys.exit(2)

    ddl_schema = _parse_ddl(ddl_path)
    if not ddl_schema:
        print(f"[ERROR] No tables parsed from DDL: {ddl_path}")
        sys.exit(2)

    host, port, user, password, target_db = _resolve_db_params()
    conn = connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=target_db,
    )
    try:
        actual_schema = _load_actual_schema(conn)
    finally:
        conn.close()

    issues = _compare_schema(ddl_schema, actual_schema, args)
    if not issues:
        print("[OK] Schema matches db_init_ddl.sql")
        return

    print(f"[WARN] Found {len(issues)} schema differences:")
    for _, message in issues:
        print(f"- {message}")

    if args.strict:
        sys.exit(1)


if __name__ == "__main__":
    main()
