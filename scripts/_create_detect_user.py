# -*- coding: utf-8 -*-
"""Create read-only PostgreSQL user detect_user."""
import secrets
import string
from pathlib import Path

import psycopg2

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
            if k == "DB_URL":
                cfg["host"] = v
            elif k == "DB_PORT":
                cfg["port"] = int(v)
            elif k == "DB_ACCOUNT":
                cfg["user"] = v
            elif k == "DB_PASSWORD":
                cfg["password"] = v
            elif k == "DB_NAME":
                cfg["dbname"] = v
    return cfg


def gen_password(length=20):
    alphabet = string.ascii_letters + string.digits + "!@#$%&*"
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.islower() for c in pwd) and any(c.isupper() for c in pwd) and any(c.isdigit() for c in pwd):
            return pwd


def main():
    password = gen_password()
    cfg = load_db()
    conn = psycopg2.connect(**cfg)
    conn.autocommit = True
    cur = conn.cursor()

    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'detect_user'")
    if cur.fetchone():
        cur.execute("REASSIGN OWNED BY detect_user TO postgres")
        cur.execute("DROP OWNED BY detect_user")
        cur.execute("DROP ROLE detect_user")

    cur.execute(
        "CREATE ROLE detect_user WITH LOGIN PASSWORD %s NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT",
        (password,),
    )
    cur.execute("GRANT CONNECT ON DATABASE data_detect TO detect_user")
    cur.execute("GRANT USAGE ON SCHEMA public TO detect_user")
    cur.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO detect_user")
    cur.execute("GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO detect_user")
    cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO detect_user")
    cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON SEQUENCES TO detect_user")
    conn.close()

    # verify select works, write blocked
    test = psycopg2.connect(
        host=cfg["host"], port=cfg["port"], dbname=cfg["dbname"],
        user="detect_user", password=password,
    )
    tc = test.cursor()
    tc.execute("SELECT COUNT(*) FROM data_sources")
    cnt = tc.fetchone()[0]
    write_blocked = False
    try:
        tc.execute("CREATE TEMP TABLE _ro_test(id int)")
        test.commit()
    except Exception:
        test.rollback()
        write_blocked = True
    test.close()

    out = ROOT / "output" / "table_field_comments" / "detect_user_credentials.txt"
    out.write_text(
        "\n".join([
            "数据探查后端库只读账号",
            "====================",
            f"Host:     {cfg['host']}",
            f"Port:     {cfg['port']}",
            f"Database: {cfg['dbname']}",
            "Username: detect_user",
            f"Password: {password}",
            "",
            f"JDBC/URL: postgresql://detect_user:{password}@{cfg['host']}:{cfg['port']}/{cfg['dbname']}",
            "",
            "权限: CONNECT + USAGE(public) + SELECT(全部现有表/序列)",
            f"验证: SELECT data_sources -> {cnt} 行; 写操作已拒绝={write_blocked}",
        ]),
        encoding="utf-8",
    )
    print(f"USER=detect_user")
    print(f"PASSWORD={password}")
    print(f"HOST={cfg['host']} PORT={cfg['port']} DB={cfg['dbname']}")
    print(f"VERIFY_SELECT_ROWS={cnt} WRITE_BLOCKED={write_blocked}")
    print(f"CREDENTIALS_FILE={out}")


if __name__ == "__main__":
    main()
