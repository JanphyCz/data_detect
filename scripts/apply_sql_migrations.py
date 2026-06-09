import argparse

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from app.models import db


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SQL_FILES = [
    "migrations/seed_sensitive_rules_default.sql",
]

SCHEMA_KEYWORDS = (
    "create table",
    "alter table",
    "drop table",
    "create index",
    "drop index",
    "comment on table",
    "comment on column",
    "create schema",
    "drop schema",
)


def apply_sql_file(file_path: Path, strict: bool) -> bool:
    sql = file_path.read_text(encoding="utf-8")
    lowered = sql.lower()
    for keyword in SCHEMA_KEYWORDS:
        if keyword in lowered:
            message = f"Seed script contains schema change keyword: {keyword}"
            print(f"[BLOCKED] {file_path}: {message}")
            if strict:
                raise RuntimeError(message)
            return False
    raw_conn = db.engine.raw_connection()
    try:
        cursor = raw_conn.cursor()
        cursor.execute(sql)
        raw_conn.commit()
        print(f"[OK] {file_path}")
        return True
    except Exception as exc:
        raw_conn.rollback()
        print(f"[FAILED] {file_path}: {exc}")
        if strict:
            raise
        return False
    finally:
        raw_conn.close()


def main():
    parser = argparse.ArgumentParser(description="Apply project SQL seed data in order.")
    parser.add_argument("--strict", action="store_true", help="Stop immediately on first failure.")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        success = 0
        failed = 0

        for rel in DEFAULT_SQL_FILES:
            path = ROOT_DIR / rel
            if not path.exists():
                print(f"[SKIP] {path} (not found)")
                continue
            ok = apply_sql_file(path, strict=args.strict)
            if ok:
                success += 1
            else:
                failed += 1

        print(f"Done. success={success}, failed={failed}")
        if failed > 0 and args.strict:
            sys.exit(1)


if __name__ == "__main__":
    main()
