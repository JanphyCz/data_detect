import sys
import os
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from psycopg2 import connect
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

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
        target_db = (parsed.path or '').lstrip('/') or target_db

    return host, port, user, password, target_db


def create_database():
    host, port, user, password, target_db = _resolve_db_params()
    admin_db = os.environ.get('DB_ADMIN_DB', 'postgres')

    conn = connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=admin_db
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cursor = conn.cursor()

    cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
    exists = cursor.fetchone()

    if not exists:
        cursor.execute(f'CREATE DATABASE "{target_db}"')
        print(f"Database '{target_db}' created successfully!")
    else:
        print(f"Database '{target_db}' already exists.")

    cursor.close()
    conn.close()


def init_tables():
    from app.models import db
    from app.main import (
        app,
        ensure_ai_ask_schema,
        ensure_auth_schema,
        ensure_doc_parse_schema,
        ensure_standard_code_items_schema,
        ensure_table_level_probe_schema,
        ensure_tag_taxonomy_schema,
    )

    with app.app_context():
        db.create_all()
        ensure_standard_code_items_schema()
        ensure_table_level_probe_schema()
        ensure_tag_taxonomy_schema()
        ensure_auth_schema()
        ensure_ai_ask_schema()
        ensure_doc_parse_schema()
        print("All tables created successfully!")


if __name__ == '__main__':
    print("Initializing database...")
    create_database()
    init_tables()
    print("Database initialization completed!")
