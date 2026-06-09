import re
import json
import pandas as pd
import re
try:
    import psycopg2  # type: ignore
    from psycopg2 import sql  # type: ignore
except Exception:
    psycopg2 = None
    sql = None
from datetime import datetime
import uuid
import os


def _safe_int(value, default):
    try:
        return int(value)
    except Exception:
        return default

class DataSourceConnector:
    DB_SOURCE_TYPES = {'POSTGRESQL', 'MYSQL', 'ORACLE', 'KINGBASE', 'DAMENG'}
    FILE_SOURCE_TYPES = {'EXCEL', 'CSV'}
    DB_DEFAULT_PORTS = {
        'POSTGRESQL': 5432,
        'MYSQL': 3306,
        'ORACLE': 1521,
        'KINGBASE': 54321,
        'DAMENG': 5236,
    }

    def __init__(self, source_config):
        self.config = source_config
        self.connection = None
        self._driver = None

    def _source_type(self):
        return str(self.config.get('source_type') or '').strip().upper()

    def is_database_source(self):
        return self._source_type() in self.DB_SOURCE_TYPES

    def is_file_source(self):
        return self._source_type() in self.FILE_SOURCE_TYPES

    def _qualified_table_text(self, schema_name, table_name):
        table_name = str(table_name or '').strip()
        if not table_name:
            raise Exception('table_name is required')
        schema_text = str(schema_name or '').strip()
        if schema_text:
            return f"{schema_text}.{table_name}"
        return table_name

    def _quote_identifier(self, identifier, source_type=None):
        ident = str(identifier or '').strip()
        if not ident:
            raise Exception('identifier is required')
        source = (source_type or self._source_type()).upper()
        if source == 'MYSQL':
            return f"`{ident.replace('`', '``')}`"
        return f"\"{ident.replace('\"', '\"\"')}\""

    def _qualified_table_text_quoted(self, schema_name, table_name, source_type=None):
        source = (source_type or self._source_type()).upper()
        table_ident = self._quote_identifier(table_name, source)
        schema_text = str(schema_name or '').strip()
        if schema_text:
            return f"{self._quote_identifier(schema_text, source)}.{table_ident}"
        return table_ident

    def _build_stats_payload(self, row_count, total_count, distinct_count, enum_rows):
        total_count_int = int(total_count or 0)
        payload = {
            'row_count': int(row_count or 0),
            'total_count': total_count_int,
            'distinct_count': int(distinct_count or 0),
            'enum_samples': [],
            'enum_values': [],
        }
        if total_count_int <= 0:
            return payload

        for enum_value, value_count in enum_rows or []:
            if enum_value is None:
                continue
            enum_value_text = str(enum_value)
            count_int = int(value_count or 0)
            payload['enum_values'].append({
                'enum_value': enum_value_text,
                'value_count': count_int,
                'value_frequency': (count_int / total_count_int) if total_count_int > 0 else 0,
                'value_length': len(enum_value_text),
                'value_type': self._classify_value_type(enum_value_text),
            })
            if len(payload['enum_samples']) < 20:
                payload['enum_samples'].append(enum_value_text)
        return payload

    def _effective_db_port(self):
        source_type = self._source_type()
        default_port = self.DB_DEFAULT_PORTS.get(source_type, 5432)
        return _safe_int(self.config.get('port', default_port), default_port)

    def _import_db_driver(self):
        source_type = self._source_type()
        if source_type in ('POSTGRESQL', 'KINGBASE'):
            try:
                import psycopg2 as driver  # type: ignore
                return driver
            except Exception as e:
                raise Exception(f'{source_type} driver not available: {e}')
        if source_type == 'MYSQL':
            try:
                import pymysql as driver  # type: ignore
                return driver
            except Exception as e:
                raise Exception(f'MYSQL driver not available: {e}')
        if source_type in ('ORACLE', 'DAMENG'):
            try:
                import oracledb as driver  # type: ignore
                return driver
            except Exception as e:
                raise Exception(f'{source_type} driver not available: {e}')
        raise Exception(f'Unsupported source_type: {source_type}')

    def _db_execute(self, query, params=None):
        cursor = self.connection.cursor()
        try:
            cursor.execute(query, params or ())
            return cursor
        except Exception:
            try:
                cursor.close()
            except Exception:
                pass
            raise

    def _fetch_dataframe(self, schema_name, table_name):
        if not self.connection:
            raise Exception('No active DB connection')
        table_ref = self._qualified_table_text_quoted(schema_name, table_name)
        try:
            return pd.read_sql(f'SELECT * FROM {table_ref}', self.connection)
        except Exception as e:
            raise Exception(f'Failed to read table as DataFrame: {e}')

    def _get_column_sample_values_db(self, schema_name, table_name, field_name, limit=1000):
        source_type = self._source_type()
        safe_limit = max(1, min(int(limit or 1000), 5000))
        field_name_text = str(field_name or '').strip()
        if not field_name_text:
            return []
        field_ident = self._quote_identifier(field_name_text, source_type)
        table_ref = self._qualified_table_text_quoted(schema_name, table_name, source_type)

        if source_type in ('POSTGRESQL', 'KINGBASE'):
            query = f'SELECT {field_ident} FROM {table_ref} WHERE {field_ident} IS NOT NULL LIMIT %s'
            params = (safe_limit,)
        elif source_type == 'MYSQL':
            query = f'SELECT {field_ident} FROM {table_ref} WHERE {field_ident} IS NOT NULL LIMIT %s'
            params = (safe_limit,)
        else:
            query = (
                f'SELECT {field_ident} FROM {table_ref} '
                f'WHERE {field_ident} IS NOT NULL AND ROWNUM <= :limit'
            )
            params = {'limit': safe_limit}

        cursor = self._db_execute(query, params)
        try:
            return [str(row[0]) for row in cursor.fetchall() if row and row[0] is not None]
        finally:
            cursor.close()

    def get_field_statistics(self, schema_name, table_name, field_name):
        source_type = self._source_type()
        if source_type in self.FILE_SOURCE_TYPES:
            df = pd.read_excel(self.config.get('file_path'), sheet_name=table_name) if source_type == 'EXCEL' else pd.read_csv(self.config.get('file_path'))
            if field_name not in df.columns:
                return None
            series = df[field_name]
            values = series.dropna().astype(str).map(lambda x: x.strip()).replace('', pd.NA).dropna()
            total_count = int(values.shape[0])
            distinct_count = int(values.nunique())
            enum_series = values.value_counts().head(1000)
            enum_values = []
            enum_samples = []
            for enum_value, cnt in enum_series.items():
                enum_value_text = str(enum_value)
                enum_values.append({
                    'enum_value': enum_value_text,
                    'value_count': int(cnt),
                    'value_frequency': (int(cnt) / total_count) if total_count > 0 else 0,
                    'value_length': len(enum_value_text),
                    'value_type': self._classify_value_type(enum_value_text),
                })
                if len(enum_samples) < 20:
                    enum_samples.append(enum_value_text)
            return {
                'row_count': int(df.shape[0]),
                'total_count': total_count,
                'distinct_count': distinct_count,
                'enum_samples': enum_samples,
                'enum_values': enum_values,
            }

        if source_type in ('POSTGRESQL', 'KINGBASE'):
            if sql is None:
                raise Exception('psycopg2 sql helper not available')
            schema = str(schema_name or '').strip() or 'public'
            table_ident = sql.Identifier(schema, table_name)
            field_ident = sql.Identifier(field_name)
            cursor = self.connection.cursor()
            try:
                count_sql = sql.SQL("""
                    WITH base AS (
                        SELECT NULLIF(BTRIM(CAST({field} AS TEXT)), '') AS enum_value
                        FROM {table}
                    )
                    SELECT
                        COUNT(*) AS row_count,
                        COUNT(enum_value) AS total_count,
                        COUNT(DISTINCT enum_value) AS distinct_count
                    FROM base
                """).format(field=field_ident, table=table_ident)
                cursor.execute(count_sql)
                row = cursor.fetchone()
                if not row:
                    return None
                row_count, total_count, distinct_count = row[0], row[1], row[2]
                if total_count == 0:
                    return {
                        'row_count': int(row_count or 0),
                        'total_count': 0,
                        'distinct_count': 0,
                        'enum_samples': [],
                        'enum_values': [],
                    }
                enum_sql = sql.SQL("""
                    WITH base AS (
                        SELECT NULLIF(BTRIM(CAST({field} AS TEXT)), '') AS enum_value
                        FROM {table}
                    )
                    SELECT enum_value, COUNT(*) AS value_count
                    FROM base
                    WHERE enum_value IS NOT NULL
                    GROUP BY enum_value
                    ORDER BY COUNT(*) DESC
                    LIMIT 1000
                """).format(field=field_ident, table=table_ident)
                cursor.execute(enum_sql)
                enum_rows = cursor.fetchall()
            finally:
                cursor.close()
            return self._build_stats_payload(row_count, total_count, distinct_count, enum_rows)

        if source_type == 'MYSQL':
            try:
                field_ident = self._quote_identifier(field_name, source_type)
                table_ref = self._qualified_table_text_quoted(schema_name, table_name, source_type)
                cursor = self.connection.cursor()
                try:
                    count_sql = f"""
                        SELECT
                            COUNT(*) AS row_count,
                            COUNT(NULLIF(TRIM(CAST({field_ident} AS CHAR)), '')) AS total_count,
                            COUNT(DISTINCT NULLIF(TRIM(CAST({field_ident} AS CHAR)), '')) AS distinct_count
                        FROM {table_ref}
                    """
                    cursor.execute(count_sql)
                    row = cursor.fetchone()
                    if not row:
                        return None
                    row_count, total_count, distinct_count = row[0], row[1], row[2]
                    if int(total_count or 0) <= 0:
                        return self._build_stats_payload(row_count, total_count, distinct_count, [])
                    enum_sql = f"""
                        SELECT enum_value, COUNT(*) AS value_count
                        FROM (
                            SELECT NULLIF(TRIM(CAST({field_ident} AS CHAR)), '') AS enum_value
                            FROM {table_ref}
                        ) t
                        WHERE enum_value IS NOT NULL
                        GROUP BY enum_value
                        ORDER BY COUNT(*) DESC
                        LIMIT 1000
                    """
                    cursor.execute(enum_sql)
                    enum_rows = cursor.fetchall()
                    return self._build_stats_payload(row_count, total_count, distinct_count, enum_rows)
                finally:
                    cursor.close()
            except Exception:
                # Fallback to DataFrame path for unsupported field types.
                pass

        if source_type in ('ORACLE', 'DAMENG'):
            try:
                field_ident = self._quote_identifier(field_name, source_type)
                table_ref = self._qualified_table_text_quoted(schema_name, table_name, source_type)
                cursor = self.connection.cursor()
                try:
                    count_sql = f"""
                        SELECT
                            COUNT(*) AS row_count,
                            COUNT(NULLIF(TRIM(CAST({field_ident} AS VARCHAR2(4000))), '')) AS total_count,
                            COUNT(DISTINCT NULLIF(TRIM(CAST({field_ident} AS VARCHAR2(4000))), '')) AS distinct_count
                        FROM {table_ref}
                    """
                    cursor.execute(count_sql)
                    row = cursor.fetchone()
                    if not row:
                        return None
                    row_count, total_count, distinct_count = row[0], row[1], row[2]
                    if int(total_count or 0) <= 0:
                        return self._build_stats_payload(row_count, total_count, distinct_count, [])
                    enum_sql = f"""
                        SELECT enum_value, value_count
                        FROM (
                            SELECT enum_value, COUNT(*) AS value_count
                            FROM (
                                SELECT NULLIF(TRIM(CAST({field_ident} AS VARCHAR2(4000))), '') AS enum_value
                                FROM {table_ref}
                            ) b
                            WHERE enum_value IS NOT NULL
                            GROUP BY enum_value
                            ORDER BY COUNT(*) DESC
                        )
                        WHERE ROWNUM <= 1000
                    """
                    cursor.execute(enum_sql)
                    enum_rows = cursor.fetchall()
                    return self._build_stats_payload(row_count, total_count, distinct_count, enum_rows)
                finally:
                    cursor.close()
            except Exception:
                # Fallback to DataFrame path for unsupported field types.
                pass

        # Fallback for unexpected DBs: DataFrame path.
        df = self._fetch_dataframe(schema_name, table_name)
        if field_name not in df.columns:
            return None
        series = df[field_name]
        values = series.dropna().astype(str).map(lambda x: x.strip()).replace('', pd.NA).dropna()
        total_count = int(values.shape[0])
        distinct_count = int(values.nunique())
        enum_series = values.value_counts().head(1000)
        enum_values = []
        enum_samples = []
        for enum_value, cnt in enum_series.items():
            enum_value_text = str(enum_value)
            enum_values.append({
                'enum_value': enum_value_text,
                'value_count': int(cnt),
                'value_frequency': (int(cnt) / total_count) if total_count > 0 else 0,
                'value_length': len(enum_value_text),
                'value_type': self._classify_value_type(enum_value_text),
            })
            if len(enum_samples) < 20:
                enum_samples.append(enum_value_text)
        return {
            'row_count': int(df.shape[0]),
            'total_count': total_count,
            'distinct_count': distinct_count,
            'enum_samples': enum_samples,
            'enum_values': enum_values,
        }

    def iter_field_distinct_values(self, schema_name, table_name, field_name, fetch_size=2000):
        source_type = self._source_type()
        safe_fetch_size = max(200, min(int(fetch_size or 2000), 20000))

        if source_type in self.FILE_SOURCE_TYPES:
            df = pd.read_excel(self.config.get('file_path'), sheet_name=table_name) if source_type == 'EXCEL' else pd.read_csv(self.config.get('file_path'))
            if field_name not in df.columns:
                return
            values = df[field_name].dropna().astype(str).map(lambda x: x.strip()).replace('', pd.NA).dropna().drop_duplicates()
            for item in values.tolist():
                if item is None:
                    continue
                text = str(item).strip()
                if text:
                    yield text
            return

        if source_type in ('POSTGRESQL', 'KINGBASE'):
            field_ident = self._quote_identifier(field_name, source_type)
            table_ref = self._qualified_table_text_quoted(schema_name, table_name, source_type)
            query = (
                f"SELECT DISTINCT NULLIF(BTRIM(CAST({field_ident} AS TEXT)), '') AS enum_value "
                f"FROM {table_ref} "
                "WHERE NULLIF(BTRIM(CAST("
                f"{field_ident}"
                " AS TEXT)), '') IS NOT NULL"
            )
            cursor = self._db_execute(query)
            try:
                while True:
                    rows = cursor.fetchmany(safe_fetch_size)
                    if not rows:
                        break
                    for row in rows:
                        value = row[0] if row else None
                        if value is None:
                            continue
                        text = str(value).strip()
                        if text:
                            yield text
            finally:
                cursor.close()
            return

        if source_type == 'MYSQL':
            field_ident = self._quote_identifier(field_name, source_type)
            table_ref = self._qualified_table_text_quoted(schema_name, table_name, source_type)
            query = (
                f"SELECT DISTINCT NULLIF(TRIM(CAST({field_ident} AS CHAR)), '') AS enum_value "
                f"FROM {table_ref} "
                f"WHERE NULLIF(TRIM(CAST({field_ident} AS CHAR)), '') IS NOT NULL"
            )
            cursor = self._db_execute(query)
            try:
                while True:
                    rows = cursor.fetchmany(safe_fetch_size)
                    if not rows:
                        break
                    for row in rows:
                        value = row[0] if row else None
                        if value is None:
                            continue
                        text = str(value).strip()
                        if text:
                            yield text
            finally:
                cursor.close()
            return

        if source_type in ('ORACLE', 'DAMENG'):
            field_ident = self._quote_identifier(field_name, source_type)
            table_ref = self._qualified_table_text_quoted(schema_name, table_name, source_type)
            query = (
                f"SELECT DISTINCT NULLIF(TRIM(CAST({field_ident} AS VARCHAR2(4000))), '') AS enum_value "
                f"FROM {table_ref} "
                f"WHERE NULLIF(TRIM(CAST({field_ident} AS VARCHAR2(4000))), '') IS NOT NULL"
            )
            cursor = self._db_execute(query)
            try:
                while True:
                    rows = cursor.fetchmany(safe_fetch_size)
                    if not rows:
                        break
                    for row in rows:
                        value = row[0] if row else None
                        if value is None:
                            continue
                        text = str(value).strip()
                        if text:
                            yield text
            finally:
                cursor.close()
            return

    def connect(self):
        source_type = self._source_type()
        if source_type == 'POSTGRESQL':
            return self._connect_postgresql()
        elif source_type in ['MYSQL', 'ORACLE', 'KINGBASE', 'DAMENG']:
            return self._connect_database_generic()
        elif source_type in ['EXCEL', 'CSV']:
            return self._connect_file()
        raise Exception(f"Unsupported source_type: {self.config.get('source_type')}")
    
    def _connect_postgresql(self):
        if psycopg2 is None:
            raise Exception('PostgreSQL driver not available: psycopg2 is required')
        attempts = self._build_postgresql_connection_attempts()
        passwords = self._build_postgresql_password_candidates()
        user = self.config.get('username')
        errors = []
        for host, port in attempts:
            for idx, pwd in enumerate(passwords, start=1):
                try:
                    self.connection = psycopg2.connect(
                        host=host,
                        port=port,
                        user=user,
                        password=pwd,
                        database=self.config.get('database'),
                        connect_timeout=8
                    )
                    return True
                except Exception as e:
                    err_text = str(e)
                    # Do not expose password content in logs/errors.
                    errors.append(f"{host}:{port} (pwd#{idx}) -> {err_text}")

        attempts_text = '; '.join(errors)
        raise Exception(f"PostgreSQL connection failed: {attempts_text}")

    def _build_db_connection_attempts_generic(self):
        raw_host = str(self.config.get('host') or '').strip() or 'localhost'
        base_port = self._effective_db_port()
        attempts = []

        def add_attempt(host_value, port_value):
            host_text = str(host_value or '').strip()
            if not host_text:
                return
            port_num = _safe_int(port_value, base_port)
            key = (host_text, port_num)
            if key not in attempts:
                attempts.append(key)

        add_attempt(raw_host, base_port)
        localhost_aliases = {'localhost', '127.0.0.1', '0.0.0.0', '::1'}
        if raw_host.lower() in localhost_aliases:
            add_attempt('127.0.0.1', base_port)
        return attempts

    def _connect_database_generic(self):
        source_type = self._source_type()
        attempts = self._build_db_connection_attempts_generic()
        passwords = self._build_postgresql_password_candidates()
        user = self.config.get('username')
        dbname = self.config.get('database')
        errors = []

        self._driver = self._import_db_driver()
        for host, port in attempts:
            for idx, pwd in enumerate(passwords, start=1):
                try:
                    if source_type in ('KINGBASE',):
                        self.connection = self._driver.connect(
                            host=host,
                            port=port,
                            user=user,
                            password=pwd,
                            database=dbname,
                            connect_timeout=8
                        )
                    elif source_type == 'MYSQL':
                        self.connection = self._driver.connect(
                            host=host,
                            port=port,
                            user=user,
                            password=pwd,
                            database=dbname,
                            connect_timeout=8,
                            charset='utf8mb4'
                        )
                    elif source_type in ('ORACLE', 'DAMENG'):
                        connect_target = f"{host}:{port}/{dbname}" if dbname else f"{host}:{port}"
                        self.connection = self._driver.connect(
                            user=user,
                            password=pwd,
                            dsn=connect_target
                        )
                    else:
                        raise Exception(f'Unsupported source_type: {source_type}')
                    return True
                except Exception as e:
                    errors.append(f"{host}:{port} (pwd#{idx}) -> {str(e)}")

        attempts_text = '; '.join(errors) if errors else 'no available connection attempts'
        raise Exception(f"{source_type} connection failed: {attempts_text}")

    def _build_postgresql_connection_attempts(self):
        raw_host = str(self.config.get('host') or '').strip()
        base_host = raw_host or 'localhost'
        raw_port = self.config.get('port', 5432)
        try:
            base_port = int(raw_port or 5432)
        except Exception:
            base_port = 5432

        attempts = []

        def add_attempt(host_value, port_value):
            host_text = str(host_value or '').strip()
            if not host_text:
                return
            try:
                port_num = int(port_value or 5432)
            except Exception:
                port_num = 5432
            key = (host_text, port_num)
            if key not in attempts:
                attempts.append(key)

        add_attempt(base_host, base_port)

        # If user configured host port mapping in Docker, try that port as fallback.
        host_mapped_port = os.environ.get('POSTGRES_HOST_PORT')
        if host_mapped_port:
            add_attempt(base_host, host_mapped_port)
        elif base_port == 5432:
            # Common Docker host-mapped PostgreSQL port in this project.
            add_attempt(base_host, 15432)

        # Inside Docker, localhost in datasource config often actually means postgres service.
        localhost_aliases = {'localhost', '127.0.0.1', '0.0.0.0', '::1'}
        if base_host.lower() in localhost_aliases:
            add_attempt('postgres', 5432)
            if host_mapped_port:
                add_attempt('postgres', host_mapped_port)

        return attempts

    def _build_postgresql_password_candidates(self):
        candidates = []

        def add_candidate(value):
            if value is None:
                return
            text = str(value)
            key = ('__NONE__' if value is None else text)
            if key not in seen:
                seen.add(key)
                candidates.append(value)

        seen = set()
        # 1) Always try the datasource-configured password first.
        add_candidate(self.config.get('password'))

        # 2) Try env primary DB password (common in Docker deploy mode).
        add_candidate(os.environ.get('DB_PASSWORD'))
        add_candidate(os.environ.get('POSTGRES_PASSWORD'))

        # 3) Try fallback password list (comma/semicolon/newline separated).
        fallback_text = str(os.environ.get('DB_PASSWORD_FALLBACKS') or '').strip()
        if fallback_text:
            for raw in re.split(r'[,;\r\n]+', fallback_text):
                token = str(raw or '').strip()
                if token:
                    add_candidate(token)

        # Keep at least one attempt even if all values are empty.
        if not candidates:
            candidates.append('')

        return candidates
    
    def _connect_file(self):
        file_path = self.config.get('file_path')
        if not file_path or not os.path.exists(file_path):
            raise Exception(f"File not found: {file_path}")
        return True
    
    def disconnect(self):
        if self.connection:
            self.connection.close()
            self.connection = None
    
    def test_connection(self):
        try:
            source_type = self._source_type()
            if source_type == 'POSTGRESQL':
                attempts = self._build_postgresql_connection_attempts()
                passwords = self._build_postgresql_password_candidates()
                user = self.config.get('username')
                errors = []
                for host, port in attempts:
                    for idx, pwd in enumerate(passwords, start=1):
                        try:
                            conn = psycopg2.connect(
                                host=host,
                                port=port,
                                user=user,
                                password=pwd,
                                database=self.config.get('database'),
                                connect_timeout=5
                            )
                            conn.close()
                            suffix = '' if idx == 1 else f', fallback_password={idx}'
                            return {'success': True, 'message': f'Connection successful ({host}:{port}{suffix})'}
                        except Exception as e:
                            errors.append(f"{host}:{port} (pwd#{idx}) -> {str(e)}")
                return {'success': False, 'message': ' | '.join(errors)}
            elif source_type in ['MYSQL', 'ORACLE', 'KINGBASE', 'DAMENG']:
                attempts = self._build_db_connection_attempts_generic()
                passwords = self._build_postgresql_password_candidates()
                user = self.config.get('username')
                dbname = self.config.get('database')
                self._driver = self._import_db_driver()
                errors = []
                for host, port in attempts:
                    for idx, pwd in enumerate(passwords, start=1):
                        try:
                            if source_type in ('KINGBASE',):
                                conn = self._driver.connect(
                                    host=host, port=port, user=user, password=pwd,
                                    database=dbname, connect_timeout=5
                                )
                            elif source_type == 'MYSQL':
                                conn = self._driver.connect(
                                    host=host, port=port, user=user, password=pwd,
                                    database=dbname, connect_timeout=5, charset='utf8mb4'
                                )
                            else:
                                connect_target = f"{host}:{port}/{dbname}" if dbname else f"{host}:{port}"
                                conn = self._driver.connect(user=user, password=pwd, dsn=connect_target)
                            conn.close()
                            suffix = '' if idx == 1 else f', fallback_password={idx}'
                            return {'success': True, 'message': f'Connection successful ({host}:{port}{suffix})'}
                        except Exception as e:
                            errors.append(f"{host}:{port} (pwd#{idx}) -> {str(e)}")
                return {'success': False, 'message': ' | '.join(errors)}
            elif source_type in ['EXCEL', 'CSV']:
                file_path = self.config.get('file_path')
                if os.path.exists(file_path):
                    return {'success': True, 'message': 'File exists and accessible'}
                else:
                    return {'success': False, 'message': 'File not found'}
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def get_tables(self):
        source_type = self._source_type()
        if source_type == 'POSTGRESQL':
            return self._get_postgresql_tables()
        elif source_type in ['MYSQL', 'ORACLE', 'KINGBASE', 'DAMENG']:
            return self._get_database_tables_generic()
        elif source_type in ['EXCEL', 'CSV']:
            return self._get_file_sheets()
        return []

    def _get_database_tables_generic(self):
        source_type = self._source_type()
        tables = []
        cursor = self.connection.cursor()
        try:
            if source_type == 'MYSQL':
                cursor.execute("""
                    SELECT table_schema, table_name, table_type, COALESCE(table_comment, '')
                    FROM information_schema.tables
                    WHERE table_schema = DATABASE()
                    ORDER BY table_name
                """)
                rows = cursor.fetchall()
                for row in rows:
                    tables.append({
                        'schema_name': row[0],
                        'table_name': row[1],
                        'table_type': row[2] or 'TABLE',
                        'table_name_cn': row[3] if row[3] else None,
                        'description': row[3] if row[3] else None
                    })
                return tables

            # Oracle / Dameng generic path.
            if source_type in ('ORACLE', 'DAMENG'):
                try:
                    cursor.execute("""
                        SELECT
                            t.owner,
                            t.table_name,
                            'TABLE' AS table_type,
                            COALESCE(tc.comments, '') AS table_comment
                        FROM all_tables t
                        LEFT JOIN all_tab_comments tc
                          ON tc.owner = t.owner
                         AND tc.table_name = t.table_name
                         AND tc.table_type = 'TABLE'
                        ORDER BY t.owner, t.table_name
                    """)
                except Exception:
                    cursor.execute("""
                        SELECT owner, table_name, 'TABLE' AS table_type, '' AS table_comment
                        FROM all_tables
                        ORDER BY owner, table_name
                    """)
                rows = cursor.fetchall()
                for row in rows:
                    tables.append({
                        'schema_name': row[0],
                        'table_name': row[1],
                        'table_type': row[2],
                        'table_name_cn': row[3] if row[3] else None,
                        'description': row[3] if row[3] else None
                    })
                return tables

            # Kingbase fallback via information_schema
            cursor.execute("""
                SELECT table_schema, table_name, table_type
                FROM information_schema.tables
                WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
                ORDER BY table_schema, table_name
            """)
            rows = cursor.fetchall()
            for row in rows:
                tables.append({
                    'schema_name': row[0],
                    'table_name': row[1],
                    'table_type': row[2] or 'TABLE',
                    'table_name_cn': None,
                    'description': None
                })
            return tables
        except Exception as e:
            raise Exception(f"Failed to get tables: {str(e)}")
        finally:
            cursor.close()
    
    def _get_postgresql_tables(self):
        if psycopg2 is None:
            raise Exception('PostgreSQL driver not available: psycopg2 is required')
        tables = []
        try:
            cursor = self.connection.cursor()
            cursor.execute("""
                SELECT 
                    n.nspname AS table_schema,
                    c.relname AS table_name,
                    CASE c.relkind
                        WHEN 'r' THEN 'BASE TABLE'
                        WHEN 'p' THEN 'BASE TABLE'
                        WHEN 'v' THEN 'VIEW'
                        WHEN 'm' THEN 'MATERIALIZED VIEW'
                        WHEN 'f' THEN 'FOREIGN TABLE'
                        ELSE 'TABLE'
                    END AS table_type,
                    COALESCE(obj_description(c.oid, 'pg_class'), '') AS table_comment
                FROM pg_catalog.pg_class c
                JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
                  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
                ORDER BY n.nspname, c.relname
            """)
            for row in cursor.fetchall():
                tables.append({
                    'schema_name': row[0],
                    'table_name': row[1],
                    'table_type': row[2],
                    'table_name_cn': row[3] if row[3] else None,
                    'description': row[3] if row[3] else None
                })
            cursor.close()
        except Exception as e:
            raise Exception(f"Failed to get tables: {str(e)}")
        return tables
    
    def _get_file_sheets(self):
        sheets = []
        file_path = self.config.get('file_path')
        source_type = self._source_type()
        try:
            if source_type == 'EXCEL':
                xl = pd.ExcelFile(file_path)
                for sheet_name in xl.sheet_names:
                    df = pd.read_excel(file_path, sheet_name=sheet_name)
                    sheets.append({
                        'schema_name': None,
                        'table_name': sheet_name,
                        'table_type': 'SHEET',
                        'row_count': len(df),
                        'columns': list(df.columns)
                    })
            elif source_type == 'CSV':
                df = pd.read_csv(file_path)
                sheets.append({
                    'schema_name': None,
                    'table_name': os.path.basename(file_path),
                    'table_type': 'FILE',
                    'row_count': len(df),
                    'columns': list(df.columns)
                })
        except Exception as e:
            raise Exception(f"Failed to read file: {str(e)}")
        return sheets
    
    def get_table_fields(self, schema_name, table_name):
        source_type = self._source_type()
        if source_type == 'POSTGRESQL':
            return self._get_postgresql_fields(schema_name, table_name)
        elif source_type in ['MYSQL', 'ORACLE', 'KINGBASE', 'DAMENG']:
            return self._get_database_fields_generic(schema_name, table_name)
        elif source_type in ['EXCEL', 'CSV']:
            return self._get_file_fields(table_name)
        return []

    @staticmethod
    def _normalize_type_text(value):
        text = str(value or '').strip()
        if not text:
            return ''
        text = text.replace('"', '').replace("'", '')
        text = re.sub(r'^(?:pg_catalog|information_schema)\.', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\s+', ' ', text)
        return text

    @classmethod
    def normalize_data_type(cls, source_type, data_type, char_len=None, num_precision=None, num_scale=None, udt_name=None):
        source = str(source_type or '').strip().upper()
        raw = cls._normalize_type_text(data_type)
        udt = cls._normalize_type_text(udt_name)
        generic_raw_markers = {
            '',
            'user-defined',
            'array',
            'anyelement',
            'anyarray',
            'record',
            'unknown',
        }
        raw_l = raw.lower()
        # For generic placeholders (e.g. USER-DEFINED), prefer udt_name as the real type.
        base = (udt if (raw_l in generic_raw_markers and udt) else (raw or udt or '')).strip()
        # Normalize schema-qualified type names such as pg_oracle.TIMESTAMP.
        if '.' in base:
            tail = base.split('.')[-1].strip()
            if tail:
                base = tail
        lower = base.lower()

        if source in ('POSTGRESQL', 'KINGBASE'):
            type_map = {
                'character varying': 'VARCHAR',
                'varchar': 'VARCHAR',
                'varying character': 'VARCHAR',
                'character': 'CHAR',
                'char': 'CHAR',
                'bpchar': 'CHAR',
                'name': 'VARCHAR',
                'numeric': 'NUMERIC',
                'decimal': 'NUMERIC',
                'smallint': 'SMALLINT',
                'int2': 'SMALLINT',
                'integer': 'INTEGER',
                'int4': 'INTEGER',
                'bigint': 'BIGINT',
                'int8': 'BIGINT',
                'real': 'REAL',
                'double precision': 'DOUBLE PRECISION',
                'boolean': 'BOOLEAN',
                'bool': 'BOOLEAN',
                'date': 'DATE',
                'timestamp without time zone': 'TIMESTAMP',
                'timestamp with time zone': 'TIMESTAMP WITH TIME ZONE',
                'time without time zone': 'TIME',
                'time with time zone': 'TIME WITH TIME ZONE',
                'text': 'TEXT',
                'uuid': 'UUID',
                'json': 'JSON',
                'jsonb': 'JSONB',
                'bytea': 'BYTEA',
                'money': 'NUMERIC',
                'oid': 'INTEGER',
                'interval': 'INTERVAL',
                'xml': 'XML',
                # Keep as generic fallback only; real type should come from udt_name.
                'user-defined': 'VARCHAR',
            }
        elif source == 'MYSQL':
            type_map = {
                'varchar': 'VARCHAR',
                'char': 'CHAR',
                'binary': 'BINARY',
                'varbinary': 'VARBINARY',
                'tinyint': 'TINYINT',
                'smallint': 'SMALLINT',
                'mediumint': 'MEDIUMINT',
                'int': 'INT',
                'integer': 'INT',
                'bigint': 'BIGINT',
                'decimal': 'DECIMAL',
                'numeric': 'DECIMAL',
                'float': 'FLOAT',
                'double': 'DOUBLE',
                'date': 'DATE',
                'datetime': 'DATETIME',
                'timestamp': 'TIMESTAMP',
                'time': 'TIME',
                'year': 'YEAR',
                'text': 'TEXT',
                'tinytext': 'TEXT',
                'mediumtext': 'TEXT',
                'longtext': 'LONGTEXT',
                'blob': 'BLOB',
                'tinyblob': 'BLOB',
                'mediumblob': 'BLOB',
                'longblob': 'LONGBLOB',
                'json': 'JSON',
                'bit': 'BIT',
                'enum': 'VARCHAR',
                'set': 'VARCHAR',
                'bool': 'BOOLEAN',
                'boolean': 'BOOLEAN',
                'user-defined': 'VARCHAR',
            }
        elif source in ('ORACLE', 'DAMENG'):
            type_map = {
                'varchar2': 'VARCHAR2',
                'nvarchar2': 'NVARCHAR2',
                'char': 'CHAR',
                'nchar': 'NCHAR',
                'number': 'NUMBER',
                'numeric': 'NUMBER',
                'decimal': 'NUMBER',
                'float': 'FLOAT',
                'binary_float': 'BINARY_FLOAT',
                'binary_double': 'BINARY_DOUBLE',
                'date': 'DATE',
                'timestamp': 'TIMESTAMP',
                'timestamp with time zone': 'TIMESTAMP WITH TIME ZONE',
                'timestamp with local time zone': 'TIMESTAMP WITH LOCAL TIME ZONE',
                'clob': 'CLOB',
                'nclob': 'NCLOB',
                'blob': 'BLOB',
                'raw': 'RAW',
                'long': 'LONG',
                'interval day to second': 'INTERVAL DAY TO SECOND',
                'interval year to month': 'INTERVAL YEAR TO MONTH',
                'user-defined': 'VARCHAR2',
            }
        else:
            type_map = {}

        normalized = type_map.get(lower, '')
        if not normalized:
            if any(key in lower for key in ('character varying', 'varchar')):
                normalized = 'VARCHAR2' if source in ('ORACLE', 'DAMENG') else 'VARCHAR'
            elif any(key in lower for key in ('character', 'char', 'bpchar', 'nchar')):
                normalized = 'NCHAR' if source in ('ORACLE', 'DAMENG') and 'nchar' in lower else ('CHAR' if source not in ('ORACLE', 'DAMENG') else 'CHAR')
            elif any(key in lower for key in ('numeric', 'decimal', 'number')):
                normalized = 'NUMBER' if source in ('ORACLE', 'DAMENG') else 'NUMERIC'
            elif 'timestamp' in lower or 'datetime' in lower:
                normalized = 'TIMESTAMP' if source in ('POSTGRESQL', 'KINGBASE', 'ORACLE', 'DAMENG') else 'DATETIME'
            elif 'time' == lower or lower.startswith('time '):
                normalized = 'TIME'
            elif lower.endswith('date') or lower == 'date' or lower.endswith('.date'):
                normalized = 'DATE'
            elif any(key in lower for key in ('bool', 'boolean')):
                normalized = 'BOOLEAN'
            elif lower in ('name', 'user-defined') or 'user-defined' in lower:
                normalized = 'VARCHAR2' if source in ('ORACLE', 'DAMENG') else 'VARCHAR'
            else:
                normalized = raw.upper() if raw else (udt.upper() if udt else '')

        if not normalized:
            normalized = 'VARCHAR2' if source in ('ORACLE', 'DAMENG') else 'VARCHAR'

        char_like = {'VARCHAR', 'VARCHAR2', 'NVARCHAR2', 'CHAR', 'NCHAR', 'VARBINARY', 'BINARY', 'RAW'}
        numeric_like = {'NUMERIC', 'DECIMAL', 'NUMBER'}
        if normalized in char_like:
            length = None
            if char_len is not None:
                try:
                    length = int(char_len)
                except Exception:
                    length = None
            if length is None and '(' in base and ')' in base:
                m = re.search(r'\((\d+)\)', base)
                if m:
                    try:
                        length = int(m.group(1))
                    except Exception:
                        length = None
            if length is None:
                length = 255 if normalized not in ('CHAR', 'NCHAR') else 1
            return f'{normalized}({length})'

        if normalized in numeric_like:
            if num_precision is not None and num_scale is not None:
                return f'{normalized}({int(num_precision)},{int(num_scale)})'
            if num_precision is not None:
                return f'{normalized}({int(num_precision)})'
            precision_match = re.search(r'\((\d+)\s*,\s*(\d+)\)', base)
            if precision_match:
                return f"{normalized}({int(precision_match.group(1))},{int(precision_match.group(2))})"
            precision_only_match = re.search(r'\((\d+)\)', base)
            if precision_only_match:
                return f"{normalized}({int(precision_only_match.group(1))})"
            return normalized

        return normalized

    def _format_data_type(self, data_type, char_len=None, num_precision=None, num_scale=None, udt_name=None):
        return self.normalize_data_type(
            self._source_type(),
            data_type,
            char_len=char_len,
            num_precision=num_precision,
            num_scale=num_scale,
            udt_name=udt_name,
        )

    def _get_database_fields_generic(self, schema_name, table_name):
        source_type = self._source_type()
        fields = []
        cursor = self.connection.cursor()
        try:
            if source_type == 'MYSQL':
                target_schema = str(schema_name or self.config.get('database') or '').strip()
                cursor.execute("""
                    SELECT
                        column_name, data_type, is_nullable, column_default, ordinal_position,
                        character_maximum_length, numeric_precision, numeric_scale, column_comment, column_key
                    FROM information_schema.columns
                    WHERE table_schema = %s AND table_name = %s
                    ORDER BY ordinal_position
                """, (target_schema, table_name))
                rows = cursor.fetchall()
                for row in rows:
                    fields.append({
                        'field_name': row[0],
                        'data_type': self._format_data_type(row[1], row[5], row[6], row[7]),
                        'is_nullable': str(row[2]).upper() == 'YES',
                        'default_value': row[3],
                        'position': row[4],
                        'character_maximum_length': row[5],
                        'field_name_cn': row[8] if row[8] else None,
                        'description': row[8] if row[8] else None,
                        'is_primary_key': str(row[9]).upper() == 'PRI'
                    })
                return fields

            if source_type in ('ORACLE', 'DAMENG'):
                owner = str(schema_name or self.config.get('username') or '').upper()
                table_name_upper = str(table_name or '').upper()
                cursor.execute("""
                    SELECT
                        c.column_name, c.data_type, c.nullable, c.data_default, c.column_id,
                        c.char_length, c.data_precision, c.data_scale
                    FROM all_tab_columns c
                    WHERE c.owner = :owner AND c.table_name = :table_name
                    ORDER BY c.column_id
                """, {'owner': owner, 'table_name': table_name_upper})
                rows = cursor.fetchall()

                pk_columns = set()
                try:
                    cursor.execute("""
                        SELECT acc.column_name
                        FROM all_constraints ac
                        JOIN all_cons_columns acc
                          ON ac.owner = acc.owner
                         AND ac.constraint_name = acc.constraint_name
                        WHERE ac.owner = :owner
                          AND ac.table_name = :table_name
                          AND ac.constraint_type = 'P'
                    """, {'owner': owner, 'table_name': table_name_upper})
                    for row in cursor.fetchall():
                        pk_columns.add(str(row[0]))
                except Exception:
                    pk_columns = set()

                column_comments = {}
                try:
                    cursor.execute("""
                        SELECT c.column_name, COALESCE(c.comments, '')
                        FROM all_col_comments c
                        WHERE c.owner = :owner AND c.table_name = :table_name
                    """, {'owner': owner, 'table_name': table_name_upper})
                    for comment_row in cursor.fetchall():
                        col_name = str(comment_row[0] or '')
                        col_comment = str(comment_row[1] or '').strip()
                        if col_name:
                            column_comments[col_name] = col_comment
                except Exception:
                    column_comments = {}

                for row in rows:
                    fname = row[0]
                    field_comment = column_comments.get(str(fname), '')
                    fields.append({
                        'field_name': fname,
                        'data_type': self._format_data_type(row[1], row[5], row[6], row[7]),
                        'is_nullable': str(row[2]).upper() == 'Y',
                        'default_value': row[3],
                        'position': row[4],
                        'character_maximum_length': row[5],
                        'field_name_cn': field_comment if field_comment else None,
                        'description': field_comment if field_comment else None,
                        'is_primary_key': fname in pk_columns
                    })
                return fields

            # Kingbase fallback
            cursor.execute("""
                SELECT
                    cols.column_name, cols.data_type, cols.is_nullable, cols.column_default,
                    cols.ordinal_position, cols.character_maximum_length, cols.numeric_precision, cols.numeric_scale
                FROM information_schema.columns cols
                WHERE cols.table_schema = %s AND cols.table_name = %s
                ORDER BY cols.ordinal_position
            """, (schema_name, table_name))
            rows = cursor.fetchall()
            cursor.execute("""
                SELECT kcu.column_name
                FROM information_schema.table_constraints tc
                JOIN information_schema.key_column_usage kcu
                  ON tc.constraint_name = kcu.constraint_name
                 AND tc.table_schema = kcu.table_schema
                WHERE tc.constraint_type = 'PRIMARY KEY'
                  AND tc.table_schema = %s
                  AND tc.table_name = %s
            """, (schema_name, table_name))
            pk_columns = {row[0] for row in cursor.fetchall()}
            for row in rows:
                fields.append({
                    'field_name': row[0],
                    'data_type': self._format_data_type(row[1], row[5], row[6], row[7]),
                    'is_nullable': row[2] == 'YES',
                    'default_value': row[3],
                    'position': row[4],
                    'character_maximum_length': row[5],
                    'field_name_cn': None,
                    'description': None,
                    'is_primary_key': row[0] in pk_columns
                })
            return fields
        except Exception as e:
            raise Exception(f"Failed to get fields: {str(e)}")
        finally:
            cursor.close()
    
    def _get_postgresql_fields(self, schema_name, table_name):
        if psycopg2 is None or sql is None:
            raise Exception('PostgreSQL driver not available: psycopg2 is required')
        fields = []
        try:
            cursor = self.connection.cursor()
            cursor.execute("""
                SELECT 
                    cols.column_name,
                    cols.data_type,
                    cols.is_nullable,
                    cols.column_default,
                    cols.ordinal_position,
                    cols.character_maximum_length,
                    cols.numeric_precision,
                    cols.numeric_scale,
                    cols.udt_name,
                    COALESCE(pg_catalog.col_description(c.oid, cols.ordinal_position), '') AS column_comment
                FROM information_schema.columns cols
                JOIN pg_catalog.pg_class c
                  ON c.relname = cols.table_name
                JOIN pg_catalog.pg_namespace n
                  ON n.oid = c.relnamespace
                 AND n.nspname = cols.table_schema
                WHERE cols.table_schema = %s AND cols.table_name = %s
                ORDER BY cols.ordinal_position
            """, (schema_name, table_name))
            
            for row in cursor.fetchall():
                fields.append({
                    'field_name': row[0],
                    'data_type': self._format_data_type(row[1], row[5], row[6], row[7], udt_name=row[8]),
                    'is_nullable': row[2] == 'YES',
                    'default_value': row[3],
                    'position': row[4],
                    'character_maximum_length': row[5],
                    'field_name_cn': row[9] if row[9] else None,
                    'description': row[9] if row[9] else None
                })
            
            cursor.execute("""
                SELECT kcu.column_name
                FROM information_schema.table_constraints tc
                JOIN information_schema.key_column_usage kcu
                    ON tc.constraint_name = kcu.constraint_name
                    AND tc.table_schema = kcu.table_schema
                WHERE tc.constraint_type = 'PRIMARY KEY'
                    AND tc.table_schema = %s
                    AND tc.table_name = %s
            """, (schema_name, table_name))
            
            pk_columns = [row[0] for row in cursor.fetchall()]
            for field in fields:
                field['is_primary_key'] = field['field_name'] in pk_columns
            
            cursor.close()
        except Exception as e:
            raise Exception(f"Failed to get fields: {str(e)}")
        return fields
    
    def _get_file_fields(self, table_name):
        fields = []
        file_path = self.config.get('file_path')
        source_type = self._source_type()
        try:
            if source_type == 'EXCEL':
                df = pd.read_excel(file_path, sheet_name=table_name)
            else:
                df = pd.read_csv(file_path)
            
            for i, col in enumerate(df.columns):
                dtype = str(df[col].dtype)
                fields.append({
                    'field_name': col,
                    'data_type': dtype,
                    'is_nullable': True,
                    'default_value': None,
                    'position': i + 1,
                    'is_primary_key': False
                })
        except Exception as e:
            raise Exception(f"Failed to get file fields: {str(e)}")
        return fields
    
    def get_table_row_count(self, schema_name, table_name):
        source_type = self._source_type()
        if source_type == 'POSTGRESQL':
            if sql is None:
                raise Exception('PostgreSQL driver not available: psycopg2 is required')
            try:
                cursor = self.connection.cursor()
                if schema_name:
                    query = sql.SQL("SELECT COUNT(*) FROM {}.{}").format(
                        sql.Identifier(schema_name),
                        sql.Identifier(table_name)
                    )
                else:
                    query = sql.SQL("SELECT COUNT(*) FROM {}").format(
                        sql.Identifier(table_name)
                    )
                cursor.execute(query)
                count = cursor.fetchone()[0]
                cursor.close()
                return count
            except Exception as e:
                raise Exception(f"Failed to get row count: {str(e)}")
        if source_type in ['MYSQL', 'ORACLE', 'KINGBASE', 'DAMENG']:
            try:
                table_ref = self._qualified_table_text_quoted(schema_name, table_name, source_type)
                cursor = self.connection.cursor()
                cursor.execute(f"SELECT COUNT(*) FROM {table_ref}")
                count = cursor.fetchone()[0]
                cursor.close()
                return int(count or 0)
            except Exception as e:
                raise Exception(f"Failed to get row count: {str(e)}")
        return 0
    
    def get_sample_data(self, schema_name, table_name, limit=100):
        source_type = self._source_type()
        if source_type == 'POSTGRESQL':
            if sql is None:
                raise Exception('PostgreSQL driver not available: psycopg2 is required')
            try:
                cursor = self.connection.cursor()
                if schema_name:
                    query = sql.SQL("SELECT * FROM {}.{} LIMIT %s").format(
                        sql.Identifier(schema_name),
                        sql.Identifier(table_name)
                    )
                else:
                    query = sql.SQL("SELECT * FROM {} LIMIT %s").format(
                        sql.Identifier(table_name)
                    )
                cursor.execute(query, (limit,))
                columns = [desc[0] for desc in cursor.description]
                rows = cursor.fetchall()
                cursor.close()
                
                data = []
                for row in rows:
                    data.append(dict(zip(columns, row)))
                return {'columns': columns, 'data': data}
            except Exception as e:
                raise Exception(f"Failed to get sample data: {str(e)}")
        elif source_type in ['MYSQL', 'ORACLE', 'KINGBASE', 'DAMENG']:
            try:
                safe_limit = max(1, min(int(limit or 100), 5000))
                table_ref = self._qualified_table_text_quoted(schema_name, table_name, source_type)
                if source_type in ('ORACLE', 'DAMENG'):
                    query = f'SELECT * FROM {table_ref} WHERE ROWNUM <= :limit'
                    params = {'limit': safe_limit}
                else:
                    query = f'SELECT * FROM {table_ref} LIMIT %s'
                    params = (safe_limit,)
                cursor = self._db_execute(query, params)
                columns = [desc[0] for desc in (cursor.description or [])]
                rows = cursor.fetchall()
                cursor.close()
                data = []
                for row in rows:
                    data.append(dict(zip(columns, row)))
                return {'columns': columns, 'data': data}
            except Exception as e:
                raise Exception(f"Failed to get sample data: {str(e)}")
        elif source_type in ['EXCEL', 'CSV']:
            file_path = self.config.get('file_path')
            try:
                if source_type == 'EXCEL':
                    df = pd.read_excel(file_path, sheet_name=table_name, nrows=limit)
                else:
                    df = pd.read_csv(file_path, nrows=limit)
                return {'columns': list(df.columns), 'data': df.to_dict('records')}
            except Exception as e:
                raise Exception(f"Failed to read file data: {str(e)}")
        return {'columns': [], 'data': []}

    def _classify_value_type(self, value):
        value_str = str(value).strip()
        if re.match(r'^\d+$', value_str):
            return 'NUMERIC'
        if re.match(r'^[A-Za-z]+$', value_str):
            return 'LETTER'
        if re.match(r'^[A-Za-z0-9]+$', value_str):
            return 'ALPHANUMERIC'
        if re.search(r'[\u4e00-\u9fff]', value_str):
            return 'CHINESE'
        return 'OTHER'


class DataProbeEngine:
    
    DIMENSION_WEIGHTS = {
        'D1': 0.1,
        'D2': 0.2,
        'D3': 0.6,
        'D4': 0.1
    }
    
    MATCH_DEGREE_CONFIG = {
        'EXTREME_HIGH': {'min': 90, 'max': 100, 'label': '极高'},
        'HIGH': {'min': 80, 'max': 90, 'label': '高'},
        'MEDIUM': {'min': 60, 'max': 80, 'label': '中'},
        'LOW': {'min': 20, 'max': 60, 'label': '低'},
        'EXTREME_LOW': {'min': 0, 'max': 20, 'label': '极低'}
    }
    
    def __init__(self, connector, db_session=None):
        self.connector = connector
        self._compiled_patterns = {}
        self._sensitive_rules = {}
        self._db_session = db_session
        self._load_sensitive_rules()

    def _load_sensitive_rules(self):
        try:
            from app.models import SensitiveRuleDefault, GovernanceRule
            
            default_rules = []
            rules = SensitiveRuleDefault.query.filter_by(is_active=True).all()
            for rule in rules:
                default_rule = {
                    'rule_key': rule.rule_code,
                    'name': rule.rule_name,
                    'level': rule.rule_level,
                    'level_name': rule.level_name,
                    'regex': rule.detection_pattern,
                    'data_types': json.loads(rule.data_types) if rule.data_types else [],
                    'length_range': json.loads(rule.length_range) if rule.length_range else [0, 999],
                    'cn_keywords': json.loads(rule.cn_keywords) if rule.cn_keywords else {},
                    'en_keywords': json.loads(rule.en_keywords) if rule.en_keywords else {},
                    'description': rule.description,
                    'validation_config': json.loads(rule.validation_config) if rule.validation_config else None
                }
                default_rules.append(default_rule)
            
            custom_rules = GovernanceRule.query.filter_by(
                rule_type='SENSITIVE',
                status='ACTIVE'
            ).all()

            custom_names = {
                (rule.rule_name or '').strip().lower()
                for rule in custom_rules
                if (rule.rule_name or '').strip()
            }

            for default_rule in default_rules:
                default_name = (default_rule.get('name') or '').strip().lower()
                if default_name and default_name in custom_names:
                    continue

                rule_key = default_rule['rule_key']
                rule_data = dict(default_rule)
                rule_data.pop('rule_key', None)
                self._sensitive_rules[rule_key] = rule_data

                if rule_data.get('regex'):
                    try:
                        self._compiled_patterns[rule_key] = re.compile(rule_data['regex'])
                    except Exception as e:
                        print(f"Failed to compile pattern for {rule_key}: {e}")

            for rule in custom_rules:
                rule_config = json.loads(rule.rule_config) if rule.rule_config else {}
                self._sensitive_rules[rule.rule_id] = {
                    'name': rule.rule_name,
                    'level': rule_config.get('level', 'MEDIUM'),
                    'level_name': rule_config.get('level_name', '重要敏感'),
                    'regex': rule.detection_pattern,
                    'data_types': rule_config.get('data_types', []),
                    'length_range': rule_config.get('length_range', [0, 999]),
                    'cn_keywords': rule_config.get('cn_keywords', {}),
                    'en_keywords': rule_config.get('en_keywords', {}),
                    'description': rule.description,
                    'is_custom': True,
                    'validation_config': rule_config.get('validation_config')
                }
                if rule.detection_pattern:
                    try:
                        self._compiled_patterns[rule.rule_id] = re.compile(rule.detection_pattern)
                    except Exception as e:
                        print(f"Failed to compile pattern for {rule.rule_id}: {e}")
                        
        except Exception as e:
            print(f"Failed to load sensitive rules: {e}")
            self._sensitive_rules = {}

    def _get_compiled_pattern(self, sensitive_type):
        if sensitive_type not in self._compiled_patterns:
            rule = self._sensitive_rules.get(sensitive_type)
            if rule and rule.get('regex'):
                self._compiled_patterns[sensitive_type] = re.compile(rule['regex'])
        return self._compiled_patterns.get(sensitive_type)
    
    def generate_id(self, prefix):
        return f"{prefix}-{datetime.now().strftime('%Y%m%d')}-{str(uuid.uuid4())[:8].upper()}"

    def _to_native_scalar(self, value):
        """Convert pandas/numpy scalar to native Python scalar for JSON serialization."""
        if value is None:
            return None
        if hasattr(value, 'item'):
            try:
                return value.item()
            except Exception:
                pass
        return value

    def _calculate_sample_size(self, row_count):
        """
        Determine sample size for file-based sensitive detection.
        Keep behavior aligned with PostgreSQL branch (max 1000), while
        using full rows for small tables.
        """
        try:
            count = int(self._to_native_scalar(row_count) or 0)
        except Exception:
            count = 0
        if count <= 0:
            return 0
        return min(count, 1000)

    def _source_type(self):
        try:
            return str(self.connector.config.get('source_type') or '').strip().upper()
        except Exception:
            return ''
    
    def probe_table_quality(self, schema_name, table_name):
        results = []

        source_type = self._source_type()
        if source_type in ['EXCEL', 'CSV']:
            file_path = self.connector.config.get('file_path')
            if source_type == 'EXCEL':
                df = pd.read_excel(file_path, sheet_name=table_name)
            else:
                df = pd.read_csv(file_path)
            
            row_count = len(df)
            for col in df.columns:
                field_result = self._probe_field_quality_dataframe(col, df[col], row_count, data_type=str(df[col].dtype))
                field_result['table_name'] = table_name
                results.append(field_result)
            return results

        if not self.connector.is_database_source():
            return results

        fields = self.connector.get_table_fields(schema_name, table_name)
        row_count = self.connector.get_table_row_count(schema_name, table_name)
        table_df_cache = None

        for field in fields:
            field_result = self._probe_field_quality_database(
                schema_name,
                table_name,
                field,
                row_count,
                table_df_cache=table_df_cache
            )
            if field_result.get('_table_df_cache') is not None and table_df_cache is None:
                table_df_cache = field_result.pop('_table_df_cache')
            else:
                field_result.pop('_table_df_cache', None)
            field_result['table_name'] = table_name
            results.append(field_result)
        
        return results
    
    def _calculate_d1_score(self, field_name_cn, sensitive_type):
        if not field_name_cn:
            return 0, {}
        
        rule = self._sensitive_rules.get(sensitive_type)
        if not rule:
            return 0, {}
        
        keywords = rule.get('cn_keywords', {})
        exclude_keywords = keywords.get('exclude', [])
        
        for exclude_kw in exclude_keywords:
            if exclude_kw in field_name_cn:
                return 0, {'matched': True, 'type': 'exclude', 'keyword': exclude_kw}
        
        exact_keywords = keywords.get('exact', [])
        for exact_kw in exact_keywords:
            if field_name_cn == exact_kw:
                return 100, {'matched': True, 'type': 'exact', 'keyword': exact_kw}
        
        for exact_kw in exact_keywords:
            if exact_kw in field_name_cn:
                return 90, {'matched': True, 'type': 'contains_exact', 'keyword': exact_kw}
        
        fuzzy_keywords = keywords.get('fuzzy', [])
        for fuzzy_kw in fuzzy_keywords:
            if fuzzy_kw in field_name_cn:
                return 60, {'matched': True, 'type': 'fuzzy', 'keyword': fuzzy_kw}
        
        return 0, {'matched': False}
    
    def _calculate_d2_score(self, field_name, sensitive_type):
        if not field_name:
            return 0, {}
        
        rule = self._sensitive_rules.get(sensitive_type)
        if not rule:
            return 0, {}
        
        field_name_lower = field_name.lower()
        
        keywords = rule.get('en_keywords', {})
        exclude_keywords = keywords.get('exclude', [])
        
        for exclude_kw in exclude_keywords:
            if exclude_kw in field_name_lower:
                return 0, {'matched': True, 'type': 'exclude', 'keyword': exclude_kw}
        
        exact_keywords = keywords.get('exact', [])
        for exact_kw in exact_keywords:
            if field_name_lower == exact_kw:
                return 100, {'matched': True, 'type': 'exact', 'keyword': exact_kw}
        
        for exact_kw in exact_keywords:
            if exact_kw in field_name_lower:
                return 90, {'matched': True, 'type': 'contains_exact', 'keyword': exact_kw}
        
        fuzzy_keywords = keywords.get('fuzzy', [])
        for fuzzy_kw in fuzzy_keywords:
            if fuzzy_kw in field_name_lower:
                return 60, {'matched': True, 'type': 'fuzzy', 'keyword': fuzzy_kw}
        
        return 0, {'matched': False}
    
    def _calculate_d3_score(self, sample_values, sensitive_type):
        if not sample_values or len(sample_values) == 0:
            return 0, {'match_rate': 0, 'valid_count': 0, 'total_count': 0, 'sample_values': []}
        
        rule = self._sensitive_rules.get(sensitive_type)
        if not rule:
            return 0, {'match_rate': 0, 'valid_count': 0, 'total_count': 0, 'sample_values': []}
        
        pattern = self._get_compiled_pattern(sensitive_type)
        if not pattern:
            return 0, {'match_rate': 0, 'valid_count': 0, 'total_count': 0, 'sample_values': []}

        valid_count = 0
        total_count = len(sample_values)
        matched_samples = []
        
        for value in sample_values:
            if value and isinstance(value, str):
                if pattern.fullmatch(value.strip()):
                    if self._validate_compliance(value, sensitive_type):
                        valid_count += 1
                        if len(matched_samples) < 10:
                            matched_samples.append(value)
        
        match_rate = (valid_count / total_count * 100) if total_count > 0 else 0
        
        if match_rate >= 95:
            score = 100
        elif match_rate >= 80:
            score = 80
        elif match_rate >= 50:
            score = 50
        elif match_rate >= 30:
            score = 30
        else:
            score = 0
        
        return score, {
            'match_rate': round(match_rate, 2), 
            'valid_count': valid_count, 
            'total_count': total_count,
            'sample_values': matched_samples
        }
    
    def _validate_compliance(self, value, sensitive_type):
        rule = self._sensitive_rules.get(sensitive_type)
        if not rule:
            return True

        validation_config = rule.get('validation_config')
        if not validation_config:
            return True

        validate_type = validation_config.get('type')
        if not validate_type:
            return True

        if validate_type == 'phone':
            clean_value = re.sub(r'[^\d]', '', value)
            if len(clean_value) != 11:
                return False
            prefix = clean_value[:3]
            valid_prefixes = validation_config.get('valid_prefixes', [])
            return prefix in valid_prefixes

        elif validate_type == 'id_card':
            if len(value) != 18:
                return False
            weights = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
            check_codes = ['1', '0', 'X', '9', '8', '7', '6', '5', '4', '3', '2']
            total = 0
            for i in range(17):
                total += int(value[i]) * weights[i]
            check_code = check_codes[total % 11]
            return value[17].upper() == check_code

        elif validate_type == 'bank_card':
            clean_value = re.sub(r'[^\d]', '', value)
            if len(clean_value) < 16 or len(clean_value) > 19:
                return False

            total = 0
            for i, digit in enumerate(reversed(clean_value)):
                n = int(digit)
                if i % 2 == 1:
                    n *= 2
                    if n > 9:
                        n = n - 9
                total += n
            return total % 10 == 0

        return True
    
    def _calculate_d4_score(self, data_type, field_length, sensitive_type):
        rule = self._sensitive_rules.get(sensitive_type)
        if not rule:
            return 0, {}
        
        valid_types = rule.get('data_types', [])
        length_range = rule.get('length_range', [0, 999])
        
        type_lower = data_type.lower() if data_type else ''
        type_match = any(vt in type_lower for vt in valid_types)
        
        if not type_match:
            return 0, {'type_match': False, 'length_match': False}
        
        min_length, max_length = length_range
        field_length = field_length or 0
        if min_length <= field_length <= max_length:
            return 100, {'type_match': True, 'length_match': True, 'length': field_length}
        elif field_length <= max_length * 1.2:
            return 60, {'type_match': True, 'length_match': False, 'length': field_length}
        else:
            return 0, {'type_match': True, 'length_match': False, 'length': field_length}
    
    def _calculate_weighted_score(self, d1_score, d2_score, d3_score, d4_score):
        weights = self.DIMENSION_WEIGHTS
        total_score = (
            weights['D1'] * d1_score +
            weights['D2'] * d2_score +
            weights['D3'] * d3_score +
            weights['D4'] * d4_score
        )
        return round(total_score, 2)
    
    def _get_result_type(self, total_score):
        if total_score >= 90:
            return 'EXTREME_HIGH'
        elif total_score >= 80:
            return 'HIGH'
        elif total_score >= 60:
            return 'MEDIUM'
        elif total_score >= 20:
            return 'LOW'
        else:
            return 'EXTREME_LOW'

    def _get_match_degree_label(self, result_type):
        mapping = {
            'EXTREME_HIGH': '极高',
            'HIGH': '高',
            'MEDIUM': '中',
            'LOW': '低',
            'EXTREME_LOW': '极低'
        }
        return mapping.get(result_type, '极低')
    
    def detect_sensitive_data(self, schema_name, table_name, field_name, field_name_cn=None, data_type=None, field_length=None, sample_values=None):
        if sample_values is None:
            sample_values = []

        results = []

        for sensitive_type, rule in self._sensitive_rules.items():
            d1_score, d1_detail = self._calculate_d1_score(field_name_cn, sensitive_type)
            d2_score, d2_detail = self._calculate_d2_score(field_name, sensitive_type)
            d3_score, d3_detail = self._calculate_d3_score(sample_values, sensitive_type)
            d4_score, d4_detail = self._calculate_d4_score(data_type, field_length, sensitive_type)

            total_score = self._calculate_weighted_score(d1_score, d2_score, d3_score, d4_score)
            result_type = self._get_result_type(total_score)

            if total_score > 0:
                results.append({
                    'sensitive_type': sensitive_type,
                    'type_name': rule.get('name', sensitive_type),
                    'sensitive_level': rule.get('level', 'LOW'),
                    'level_name': rule.get('level_name', '一般敏感'),
                    'total_score': total_score,
                    'result_type': result_type,
                    'match_degree': self._get_match_degree_label(result_type),
                    'dimension_scores': {
                        'D1': d1_score,
                        'D2': d2_score,
                        'D3': d3_score,
                        'D4': d4_score
                    },
                    'dimension_details': {
                        'D1': d1_detail,
                        'D2': d2_detail,
                        'D3': d3_detail,
                        'D4': d4_detail
                    },
                    'weights': self.DIMENSION_WEIGHTS
                })

        results.sort(key=lambda x: x['total_score'], reverse=True)

        return results

    def _calculate_d1_score_custom(self, field_name_cn, rule_config):
        if not field_name_cn:
            return 0, {}

        cn_keywords = rule_config['config'].get('cn_keywords', {})
        exclude_keywords = cn_keywords.get('exclude', [])

        for exclude_kw in exclude_keywords:
            if exclude_kw in field_name_cn:
                return 0, {'matched': True, 'type': 'exclude', 'keyword': exclude_kw}

        exact_keywords = cn_keywords.get('exact', [])
        for exact_kw in exact_keywords:
            if field_name_cn == exact_kw:
                return 100, {'matched': True, 'type': 'exact', 'keyword': exact_kw}

        for exact_kw in exact_keywords:
            if exact_kw in field_name_cn:
                return 90, {'matched': True, 'type': 'contains_exact', 'keyword': exact_kw}

        fuzzy_keywords = cn_keywords.get('fuzzy', [])
        for fuzzy_kw in fuzzy_keywords:
            if fuzzy_kw in field_name_cn:
                return 60, {'matched': True, 'type': 'fuzzy', 'keyword': fuzzy_kw}

        return 0, {'matched': False}

    def _calculate_d2_score_custom(self, field_name, rule_config):
        if not field_name:
            return 0, {}

        field_name_lower = field_name.lower()

        en_keywords = rule_config['config'].get('en_keywords', {})
        exclude_keywords = en_keywords.get('exclude', [])

        for exclude_kw in exclude_keywords:
            if exclude_kw in field_name_lower:
                return 0, {'matched': True, 'type': 'exclude', 'keyword': exclude_kw}

        exact_keywords = en_keywords.get('exact', [])
        for exact_kw in exact_keywords:
            if field_name_lower == exact_kw:
                return 100, {'matched': True, 'type': 'exact', 'keyword': exact_kw}

        for exact_kw in exact_keywords:
            if exact_kw in field_name_lower:
                return 90, {'matched': True, 'type': 'contains_exact', 'keyword': exact_kw}

        fuzzy_keywords = en_keywords.get('fuzzy', [])
        for fuzzy_kw in fuzzy_keywords:
            if fuzzy_kw in field_name_lower:
                return 60, {'matched': True, 'type': 'fuzzy', 'keyword': fuzzy_kw}

        return 0, {'matched': False}

    def _calculate_d3_score_custom(self, sample_values, rule_id):
        if not sample_values or len(sample_values) == 0:
            return 0, {'match_rate': 0, 'valid_count': 0, 'total_count': 0, 'sample_values': []}

        pattern = self._get_compiled_pattern(rule_id)
        if not pattern:
            return 0, {'match_rate': 0, 'valid_count': 0, 'total_count': 0, 'sample_values': []}

        valid_count = 0
        total_count = len(sample_values)
        matched_samples = []

        for value in sample_values:
            if value and isinstance(value, str):
                if pattern.fullmatch(value.strip()):
                    valid_count += 1
                    if len(matched_samples) < 10:
                        matched_samples.append(value)

        match_rate = (valid_count / total_count * 100) if total_count > 0 else 0

        if match_rate >= 95:
            score = 100
        elif match_rate >= 80:
            score = 80
        elif match_rate >= 50:
            score = 50
        elif match_rate >= 30:
            score = 30
        else:
            score = 0

        return score, {
            'match_rate': round(match_rate, 2),
            'valid_count': valid_count,
            'total_count': total_count,
            'sample_values': matched_samples
        }

    def _calculate_d4_score_custom(self, data_type, field_length, rule_config):
        valid_types = rule_config['config'].get('data_types', ['varchar', 'char', 'string', 'text'])
        length_range = rule_config['config'].get('length_range', (0, 999))

        type_lower = data_type.lower() if data_type else ''
        type_match = any(vt in type_lower for vt in valid_types)

        if not type_match:
            return 0, {'type_match': False, 'length_match': False}

        min_length, max_length = length_range
        if min_length <= field_length <= max_length:
            return 100, {'type_match': True, 'length_match': True, 'length': field_length}
        elif field_length <= max_length * 1.2:
            return 60, {'type_match': True, 'length_match': False, 'length': field_length}
        else:
            return 0, {'type_match': True, 'length_match': False, 'length': field_length}
    
    def probe_all_sensitive_fields(self, schema_name, table_name):
        results = []

        source_type = self._source_type()
        if source_type in ['EXCEL', 'CSV']:
            file_path = self.connector.config.get('file_path')
            if source_type == 'EXCEL':
                df = pd.read_excel(file_path, sheet_name=table_name)
            else:
                df = pd.read_csv(file_path)
            
            row_count = len(df)
            sample_size = self._calculate_sample_size(row_count)
            
            for col in df.columns:
                sample_values = df[col].dropna().head(sample_size).astype(str).tolist()
                detections = self.detect_sensitive_data(
                    None,
                    table_name,
                    col,
                    None,
                    str(df[col].dtype),
                    0,
                    sample_values
                )
                
                for detection in detections:
                    detection['field_name'] = col
                    detection['field_name_cn'] = None
                    detection['table_name'] = table_name
                    detection['data_type'] = str(df[col].dtype)
                    results.append(detection)
            return results

        if not self.connector.is_database_source():
            return results

        fields = self.connector.get_table_fields(schema_name, table_name)
        for field in fields:
            sample_values = self.connector._get_column_sample_values_db(
                schema_name, table_name, field.get('field_name'), limit=1000
            )
            detections = self.detect_sensitive_data(
                schema_name,
                table_name,
                field['field_name'],
                field.get('field_name_cn'),
                field['data_type'],
                field.get('character_maximum_length', 0),
                sample_values
            )
            for detection in detections:
                detection['field_name'] = field['field_name']
                detection['field_name_cn'] = field.get('field_name_cn')
                detection['table_name'] = table_name
                detection['data_type'] = field['data_type']
                results.append(detection)
        
        return results

    def _probe_field_quality_database(self, schema_name, table_name, field, row_count, table_df_cache=None):
        source_type = self._source_type()
        if source_type in ('POSTGRESQL', 'KINGBASE'):
            return self._probe_field_quality_postgresql(schema_name, table_name, field, row_count)
        if source_type in ('MYSQL', 'ORACLE', 'DAMENG'):
            try:
                return self._probe_field_quality_generic_db_native(schema_name, table_name, field, row_count)
            except Exception:
                # Keep backward-compatible fallback path for edge field types.
                pass
        # Fallback: DataFrame-based statistics.
        df = table_df_cache if table_df_cache is not None else self.connector._fetch_dataframe(schema_name, table_name)
        field_name = field.get('field_name')
        if field_name not in df.columns:
            return {
                'field_name': field_name,
                'data_type': field.get('data_type', 'UNKNOWN'),
                'total_count': int(len(df)),
                'null_count': int(len(df)),
                'non_null_count': 0,
                'unique_count': 0,
                'duplicate_count': int(len(df)),
                'completeness_rate': 0,
                'uniqueness_rate': 0,
                'min_length': 0,
                'max_length': 0,
                'sample_values': []
            }
        result = self._probe_field_quality_dataframe(
            field_name,
            df[field_name],
            len(df),
            data_type=field.get('data_type', str(df[field_name].dtype))
        )
        if table_df_cache is None:
            result['_table_df_cache'] = df
        return result

    def _probe_field_quality_generic_db_native(self, schema_name, table_name, field, row_count):
        source_type = self._source_type()
        field_name = str(field.get('field_name') or '').strip()
        if not field_name:
            raise Exception('field_name is required')

        total = int(self._to_native_scalar(row_count) or 0)
        field_ident = self.connector._quote_identifier(field_name, source_type)
        table_ref = self.connector._qualified_table_text_quoted(schema_name, table_name, source_type)

        cursor = self.connector.connection.cursor()
        try:
            if source_type == 'MYSQL':
                stats_sql = f"""
                    SELECT
                        COUNT({field_ident}) AS non_null_count,
                        COUNT(DISTINCT {field_ident}) AS unique_count,
                        MIN(CHAR_LENGTH(CAST({field_ident} AS CHAR))) AS min_length,
                        MAX(CHAR_LENGTH(CAST({field_ident} AS CHAR))) AS max_length
                    FROM {table_ref}
                """
                sample_sql = f"SELECT {field_ident} FROM {table_ref} WHERE {field_ident} IS NOT NULL LIMIT %s"
                sample_params = (10,)
            else:
                stats_sql = f"""
                    SELECT
                        COUNT({field_ident}) AS non_null_count,
                        COUNT(DISTINCT CAST({field_ident} AS VARCHAR2(4000))) AS unique_count,
                        MIN(LENGTH(CAST({field_ident} AS VARCHAR2(4000)))) AS min_length,
                        MAX(LENGTH(CAST({field_ident} AS VARCHAR2(4000)))) AS max_length
                    FROM {table_ref}
                """
                sample_sql = (
                    f"SELECT {field_ident} FROM {table_ref} "
                    f"WHERE {field_ident} IS NOT NULL AND ROWNUM <= :limit"
                )
                sample_params = {'limit': 10}

            cursor.execute(stats_sql)
            row = cursor.fetchone()
            non_null = int(self._to_native_scalar(row[0]) or 0) if row else 0
            unique_count = int(self._to_native_scalar(row[1]) or 0) if row else 0
            min_length = int(self._to_native_scalar(row[2]) or 0) if row and row[2] is not None else 0
            max_length = int(self._to_native_scalar(row[3]) or 0) if row and row[3] is not None else 0

            cursor.execute(sample_sql, sample_params)
            sample_values = [str(sample_row[0]) for sample_row in cursor.fetchall() if sample_row and sample_row[0] is not None]
        finally:
            cursor.close()

        null_count = max(total - non_null, 0)
        duplicate_count = max(total - unique_count, 0)
        return {
            'field_name': field_name,
            'data_type': field.get('data_type', 'UNKNOWN'),
            'total_count': total,
            'null_count': null_count,
            'non_null_count': non_null,
            'unique_count': unique_count,
            'duplicate_count': duplicate_count,
            'completeness_rate': round((non_null / total * 100), 2) if total > 0 else 0,
            'uniqueness_rate': round((unique_count / total * 100), 2) if total > 0 else 0,
            'min_length': min_length,
            'max_length': max_length,
            'sample_values': sample_values
        }

    @staticmethod
    def _pg_distinct_expr_for_quality(field_ident, data_type):
        """PostgreSQL json/jsonb (and similar) lack equality operators; cast before DISTINCT."""
        dtype = str(data_type or '').strip().lower()
        base = dtype.split('(')[0].strip()
        needs_cast = base in {
            'json', 'jsonb', 'xml', 'array', 'bytea',
            'point', 'line', 'lseg', 'box', 'path', 'polygon', 'circle',
            'tsvector', 'tsquery', 'inet', 'cidr', 'macaddr', 'macaddr8',
            'interval', 'bit', 'varbit',
        } or base.endswith('[]') or '[]' in dtype
        if needs_cast:
            return sql.SQL("CAST({} AS TEXT)").format(field_ident)
        return field_ident

    def _probe_field_quality_postgresql(self, schema_name, table_name, field, row_count):
        cursor = self.connector.connection.cursor()
        field_name = field['field_name']
        field_ident = sql.Identifier(field_name)
        distinct_expr = self._pg_distinct_expr_for_quality(field_ident, field.get('data_type'))

        query = sql.SQL(
            "SELECT COUNT(*) as total, COUNT({field}) as non_null, "
            "COUNT(DISTINCT {distinct}) as unique_count FROM {schema}.{table}"
        ).format(
            field=field_ident,
            distinct=distinct_expr,
            schema=sql.Identifier(schema_name) if schema_name else sql.Identifier('public'),
            table=sql.Identifier(table_name),
        )
        cursor.execute(query)
        
        stats = cursor.fetchone()
        total = stats[0]
        non_null = stats[1]
        unique_count = stats[2]
        null_count = total - non_null
        duplicate_count = total - unique_count
        
        sample_query = sql.SQL("SELECT {} FROM {}.{} WHERE {} IS NOT NULL LIMIT 10").format(
            sql.Identifier(field_name),
            sql.Identifier(schema_name) if schema_name else sql.Identifier('public'),
            sql.Identifier(table_name),
            sql.Identifier(field_name)
        )
        cursor.execute(sample_query)
        sample_values = [str(row[0]) for row in cursor.fetchall()]
        
        min_length = 0
        max_length = 0
        if sample_values:
            string_values = [v for v in sample_values if v and isinstance(v, str)]
            if string_values:
                min_length = min(len(v) for v in string_values)
                max_length = max(len(v) for v in string_values)
        
        cursor.close()
        
        return {
            'field_name': field_name,
            'data_type': field['data_type'],
            'total_count': total,
            'null_count': null_count,
            'non_null_count': non_null,
            'unique_count': unique_count,
            'duplicate_count': duplicate_count,
            'completeness_rate': round((non_null / total * 100), 2) if total > 0 else 0,
            'uniqueness_rate': round((unique_count / total * 100), 2) if total > 0 else 0,
            'min_length': min_length,
            'max_length': max_length,
            'sample_values': sample_values
        }
    
    def _probe_field_quality_dataframe(self, field_name, series, row_count, data_type=None):
        row_count_native = int(self._to_native_scalar(row_count) or 0)
        non_null = int(self._to_native_scalar(series.count()) or 0)
        null_count = row_count_native - non_null
        unique_count = int(self._to_native_scalar(series.nunique()) or 0)
        duplicate_count = row_count_native - unique_count
        
        sample_values = series.dropna().head(10).astype(str).tolist()
        
        min_length = 0
        max_length = 0
        if sample_values:
            string_values = [v for v in sample_values if v and isinstance(v, str)]
            if string_values:
                min_length = min(len(v) for v in string_values)
                max_length = max(len(v) for v in string_values)
        
        return {
            'field_name': field_name,
            'data_type': data_type if data_type else str(series.dtype),
            'total_count': row_count_native,
            'null_count': null_count,
            'non_null_count': non_null,
            'unique_count': unique_count,
            'duplicate_count': duplicate_count,
            'completeness_rate': round((non_null / row_count_native * 100), 2) if row_count_native > 0 else 0,
            'uniqueness_rate': round((unique_count / row_count_native * 100), 2) if row_count_native > 0 else 0,
            'min_length': min_length,
            'max_length': max_length,
            'sample_values': sample_values
        }
    
    
    def get_table_statistics(self, schema_name, table_name):
        stats = {
            'row_count': 0,
            'column_count': 0,
            'null_rate_avg': 0,
            'unique_rate_avg': 0,
            'field_stats': []
        }
        
        quality_results = self.probe_table_quality(schema_name, table_name)
        
        if quality_results:
            stats['column_count'] = len(quality_results)
            stats['row_count'] = quality_results[0]['total_count'] if quality_results else 0
            
            total_null_rate = sum(r['completeness_rate'] for r in quality_results)
            total_unique_rate = sum(r['uniqueness_rate'] for r in quality_results)
            
            stats['null_rate_avg'] = round(100 - (total_null_rate / len(quality_results)), 2)
            stats['unique_rate_avg'] = round(total_unique_rate / len(quality_results), 2)
            stats['field_stats'] = quality_results
        
        return stats
