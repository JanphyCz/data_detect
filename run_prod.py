import os
import sys
import time
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

def _as_bool(value):
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _as_int(value, default_value):
    try:
        return int(value)
    except Exception:
        return int(default_value)


def _run_with_retries(action_name, func, max_retries=1, retry_delay_sec=2):
    attempts = max(1, int(max_retries or 1))
    delay_sec = max(1, int(retry_delay_sec or 1))
    last_exc = None
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except Exception as exc:
            last_exc = exc
            print(f"[WARN] {action_name} failed ({attempt}/{attempts}): {exc}")
            err_text = str(exc).lower()
            if 'password authentication failed' in err_text:
                print(
                    "[HINT] PostgreSQL credentials may be inconsistent with existing data volume. "
                    "You can set DB_PASSWORD/DB_PASSWORD_FALLBACKS or reset password in DB."
                )
            if attempt >= attempts:
                break
            time.sleep(delay_sec)
    if last_exc:
        raise last_exc


def _get_app():
    from app.main import app
    return app


def _get_config():
    from config import Config
    return Config


def _db_env_or_default(key, default_value=''):
    return str(os.environ.get(key) or default_value).strip()


def _resolve_db_connect_params_from_env():
    host = _db_env_or_default('DB_URL', 'localhost')
    port = _as_int(_db_env_or_default('DB_PORT', '5432'), 5432)
    user = _db_env_or_default('DB_ACCOUNT', 'postgres')
    password = _db_env_or_default('DB_PASSWORD', '')
    database = _db_env_or_default('DB_NAME', 'data_detect')

    database_url = _db_env_or_default('DATABASE_URL', '')
    if database_url:
        try:
            parsed = urlparse(database_url)
            host = parsed.hostname or host
            port = int(parsed.port or port)
            user = parsed.username or user
            password = parsed.password or password
            database = (parsed.path or '').lstrip('/') or database
        except Exception:
            pass

    return host, port, user, password, database


def _build_db_password_candidates(primary_password):
    candidates = []
    for token in (
        primary_password,
        os.environ.get('POSTGRES_PASSWORD', ''),
        os.environ.get('DB_PASSWORD_FALLBACKS', ''),
        'postgres',
    ):
        if token is None:
            continue
        if isinstance(token, str) and ',' in token:
            parts = [x.strip() for x in token.split(',') if x and x.strip()]
        else:
            parts = [str(token).strip()]
        for part in parts:
            if part and part not in candidates:
                candidates.append(part)
    return candidates


def _try_fix_db_password_from_fallbacks():
    host, port, user, current_password, database = _resolve_db_connect_params_from_env()
    candidates = _build_db_password_candidates(current_password)
    if len(candidates) <= 1:
        return

    try:
        import psycopg2
    except Exception:
        return

    def _can_connect(password_value):
        conn = None
        try:
            conn = psycopg2.connect(
                host=host,
                port=port,
                user=user,
                password=password_value,
                database=database,
                connect_timeout=3,
            )
            return True
        except Exception:
            return False
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    if _can_connect(current_password):
        return

    for candidate in candidates:
        if candidate == current_password:
            continue
        if not _can_connect(candidate):
            continue
        os.environ['DB_PASSWORD'] = candidate
        if os.environ.get('DATABASE_URL'):
            os.environ['DATABASE_URL'] = ''
        print('[WARN] DB_PASSWORD authentication failed; fallback password is applied for startup.')
        return


def _maybe_init_db():
    if not _as_bool(os.environ.get('AUTO_INIT_DB')):
        return
    try:
        from app.init_db import init_tables
    except Exception as exc:
        raise RuntimeError(
            "Failed to import database initializer. Please check app/init_db.py"
        ) from exc

    init_tables()

def _maybe_apply_sql_migrations():
    if not _as_bool(os.environ.get('AUTO_APPLY_SQL_MIGRATIONS', 'true')):
        return
    try:
        from pathlib import Path
        from scripts.apply_sql_migrations import DEFAULT_SQL_FILES, ROOT_DIR, apply_sql_file
    except Exception as exc:
        raise RuntimeError(
            "Failed to import SQL migration runner. Please check scripts/apply_sql_migrations.py"
        ) from exc

    app = _get_app()
    with app.app_context():
        success = 0
        failed = 0
        for rel in DEFAULT_SQL_FILES:
            path = ROOT_DIR / rel if not isinstance(rel, Path) else rel
            if not path.exists():
                print(f"[SKIP] {path} (not found)")
                continue
            ok = apply_sql_file(path, strict=False)
            if ok:
                success += 1
            else:
                failed += 1
        print(f"SQL seed bootstrap done. success={success}, failed={failed}")


if __name__ == '__main__':
    _try_fix_db_password_from_fallbacks()

    try:
        from waitress import serve
    except ImportError as exc:
        raise RuntimeError(
            "waitress is required for production startup. Please run: pip install -r requirements.txt"
        ) from exc

    _run_with_retries(
        action_name='database initialization',
        func=_maybe_init_db,
        max_retries=_as_int(os.environ.get('AUTO_INIT_DB_MAX_RETRIES', '20'), 20),
        retry_delay_sec=_as_int(os.environ.get('AUTO_INIT_DB_RETRY_DELAY_SEC', '3'), 3),
    )
    _run_with_retries(
        action_name='sql migration bootstrap',
        func=_maybe_apply_sql_migrations,
        max_retries=_as_int(os.environ.get('AUTO_APPLY_SQL_MIGRATIONS_MAX_RETRIES', '5'), 5),
        retry_delay_sec=_as_int(os.environ.get('AUTO_APPLY_SQL_MIGRATIONS_RETRY_DELAY_SEC', '3'), 3),
    )
    app = _get_app()
    Config = _get_config()
    print("Starting Data Detection Application (Production Mode)...")
    print(f"Access the application at: http://localhost:{Config.FLASK_PORT}")
    serve(app, host=Config.FLASK_HOST, port=Config.FLASK_PORT, threads=8)
