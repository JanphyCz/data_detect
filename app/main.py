import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, render_template, jsonify, request, g, send_file, stream_with_context
from flask_cors import CORS
from config import Config
from app.models import (
    db,
    DataSource,
    DataSourceTable,
    DataSourceField,
    DataSourceFieldDistinctValue,
    DataQualityResult,
    SensitiveFieldDetection,
    GovernanceRule,
    RuleExecutionLog,
    TableRelation,
    FieldLineage,
    ExceptionRecord,
    SearchHistory,
    ProbeTask,
    beijing_now,
    parse_json_field,
    SensitiveRuleDefault,
    CodeFieldProbeTask,
    CodeFieldProbeResult,
    CodeFieldEnumValue,
    CodeFieldRulesConfig,
    StandardCodeInfo,
    StandardCodeItem,
    TableLevelProbeResult,
    TagTaxonomyItem,
    SysUser,
    SysRole,
    SysPermission,
    SysUserRole,
    SysRolePermission,
    SysUserScope,
    SysAuthSession,
    SysAuditLog,
    AiAgentPromptAsset,
    AiAgentPromptPublishRecord,
    AiAgentPromptTestLog,
    AiAgentPromptInvocationLog,
    AiAgentProvider,
    AiAskSkillProviderBinding,
    AiProviderInvocationLog,
    AiConfigRelease,
    DocTemplate,
    DocParseBatch,
    DocParseFile,
    DocAiReviewBatch,
    DocAiReviewResult,
    DocStructuredFieldResult,
)
from app.data_connector import DataSourceConnector, DataProbeEngine
from app.task_runtime import TaskRuntimeManager
from app.serialization_utils import safe_text, json_safe, json_dumps, normalize_series_value
from app.llm_model_utils import normalize_temperature_for_model as _normalize_temperature_for_model
from app.handlers.datasource_handlers import DataSourceApiHandler
from app.handlers.probe_exec_handlers import ProbeExecutionHandler
from app.handlers.probe_query_handlers import ProbeQueryHandler
from app.handlers.governance_handlers import GovernanceApiHandler
from app.handlers.search_dashboard_handlers import SearchDashboardHandler
from app.handlers.probe_task_handlers import ProbeTaskHandler
from app.handlers.code_field_task_handlers import CodeFieldTaskHandler
from app.handlers.code_field_query_handlers import CodeFieldQueryHandler
from app.handlers.tag_taxonomy_handlers import TagTaxonomyHandler
from app.handlers.standard_code_handlers import StandardCodeHandler
from app.handlers.table_level_handlers import TableLevelHandler
from app.handlers.user_management_handlers import UserManagementHandler
from app.handlers.ai_ask_handlers import AiAskHandler
from app.handlers.cursor_agent_handlers import CursorAgentHandler
from app.handlers.doc_template_handlers import DocTemplateHandler
from app.handlers.doc_parse_handlers import DocParseHandler
from app.handlers.doc_review_handlers import DocReviewHandler
from app.doc_parse_routes import register_doc_parse_routes
import json
from datetime import datetime, timedelta
from decimal import Decimal
import uuid
import re
import traceback
import tempfile
import pandas as pd
import werkzeug
import io
import logging
import threading
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from app import table_business_semantic as _tbs
from sqlalchemy import inspect, text, func, or_, and_
from functools import wraps

try:
    from pypinyin import lazy_pinyin as _lazy_pinyin
except Exception:
    _lazy_pinyin = None

def generate_id(prefix):
    return f"{prefix}-{datetime.now().strftime('%Y%m%d')}-{str(uuid.uuid4())[:8].upper()}"


def _safe_str(value):
    if value is None:
        return ''
    value_str = str(value).strip()
    if value_str.lower() in ('nan', 'none'):
        return ''
    return value_str


def _safe_text_keep_whitespace(value):
    if value is None:
        return ''
    try:
        value_str = str(value)
    except Exception:
        return ''
    if value_str.strip().lower() in ('nan', 'none'):
        return ''
    return value_str


UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'uploads')

app = Flask(__name__,
            template_folder=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'templates'),
            static_folder=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static'))
app.config.from_object(Config)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER


def _configure_terminal_api_request_logging(flask_app):
    if not Config.FLASK_API_REQUEST_LOG:
        return
    flask_app.logger.setLevel(logging.INFO)
    if not flask_app.logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter('%(asctime)s %(message)s', datefmt='%H:%M:%S'))
        flask_app.logger.addHandler(handler)


_configure_terminal_api_request_logging(app)
CORS(app)
db.init_app(app)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASK_LOG_ROOT = os.path.join(PROJECT_ROOT, 'TaskLog')
_TASK_RUNTIME = TaskRuntimeManager(TASK_LOG_ROOT)
_DATASOURCE_API = DataSourceApiHandler(generate_id_fn=generate_id)
_PROBE_EXEC_API = None
_PROBE_QUERY_API = None
_GOVERNANCE_API = GovernanceApiHandler(generate_id_fn=generate_id)
_SEARCH_DASHBOARD_API = None
_PROBE_TASK_API = None
_CODE_FIELD_TASK_API = None
_CODE_FIELD_QUERY_API = None
_TAG_TAXONOMY_API = None
_STANDARD_CODE_API = None
_TABLE_LEVEL_API = None
_USER_MGMT_API = None
_AI_ASK_API = None
_CURSOR_AGENT_API = None
_DOC_TEMPLATE_API = None
_DOC_PARSE_API = None
_DOC_REVIEW_API = None

def _cfg_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')

def _cfg_float(value, default=0.0):
    if value is None or value == '':
        return float(default)
    try:
        return float(value)
    except Exception:
        return float(default)

def _cfg_int(value, default=0, min_value=None, max_value=None):
    try:
        val = int(value)
    except Exception:
        val = int(default)
    if min_value is not None:
        val = max(int(min_value), val)
    if max_value is not None:
        val = min(int(max_value), val)
    return val

TABLE_TYPE_AI_ENABLED = _cfg_bool(app.config.get('TABLE_TYPE_AI_ENABLED'), default=True)
TABLE_TYPE_AI_API_KEY = str(app.config.get('TABLE_TYPE_AI_API_KEY') or '').strip()
TABLE_TYPE_AI_MODEL = str(app.config.get('TABLE_TYPE_AI_MODEL') or '').strip()
TABLE_TYPE_AI_OPENAI_URL = str(app.config.get('TABLE_TYPE_AI_OPENAI_URL') or '').strip()
TABLE_TYPE_AI_TEMPERATURE = _cfg_float(app.config.get('TABLE_TYPE_AI_TEMPERATURE'), default=0.0)
TABLE_TYPE_AI_SENSITIVE_MIN_SCORE = _cfg_float(app.config.get('TABLE_TYPE_AI_SENSITIVE_MIN_SCORE'), default=40.0)

# Runtime fallback defaults (non-.env, used only when Agent/Skill/Provider runtime is absent).
AI_RUNTIME_FALLBACK_TIMEOUT_SEC = 500
AI_RUNTIME_FALLBACK_RETRY = 2
AI_RUNTIME_FALLBACK_STANDARD_RECHECK_MAX_TOKENS = 4000
AI_RUNTIME_FALLBACK_ANALYSIS_MAX_TOKENS = 6400
AI_RUNTIME_FALLBACK_ANALYSIS_REPAIR_MAX_TOKENS = 4800
AI_RUNTIME_FALLBACK_BUSINESS_SEMANTIC_MAX_TOKENS = max(1024, int(app.config.get('TABLE_BUSINESS_SEMANTIC_MAX_TOKENS') or 8000))
TABLE_BUSINESS_SEMANTIC_ENABLED = _cfg_bool(app.config.get('TABLE_BUSINESS_SEMANTIC_ENABLED'), default=True)
TABLE_BUSINESS_SEMANTIC_TIMEOUT_SEC = max(30, int(app.config.get('TABLE_BUSINESS_SEMANTIC_TIMEOUT_SEC') or 500))
TABLE_ANALYSIS_PROTOCOL_VERSION = _safe_str(app.config.get('TABLE_ANALYSIS_PROTOCOL_VERSION')) or 'table_comprehensive_analysis_v2'
BUSINESS_TAG_AI_MIN_CONF = _cfg_float(app.config.get('BUSINESS_TAG_AI_MIN_CONF'), default=72.0)
BUSINESS_TAG_AI_KEEP_TOP_N = max(1, int(app.config.get('BUSINESS_TAG_AI_KEEP_TOP_N') or 5))
BUSINESS_TAG_AI_REQUIRE_REASON = _cfg_bool(app.config.get('BUSINESS_TAG_AI_REQUIRE_REASON'), default=True)
LIFECYCLE_AI_PRIMARY_MIN_CONF = _cfg_float(app.config.get('LIFECYCLE_AI_PRIMARY_MIN_CONF'), default=70.0)
LIFECYCLE_REVIEW_MIN_CONF = _cfg_float(app.config.get('LIFECYCLE_REVIEW_MIN_CONF'), default=80.0)
LIFECYCLE_AI_MIN_EVIDENCE_COUNT = max(0, int(app.config.get('LIFECYCLE_AI_MIN_EVIDENCE_COUNT') or 2))
STANDARD_MATCH_AI_RECHECK_ENABLED = _cfg_bool(app.config.get('STANDARD_MATCH_AI_RECHECK_ENABLED'), default=True)
STANDARD_MATCH_AI_RECHECK_MIN_RATE = _cfg_float(app.config.get('STANDARD_MATCH_AI_RECHECK_MIN_RATE'), default=80.0)
STANDARD_MATCH_AI_RECHECK_MIN_CONF = _cfg_float(app.config.get('STANDARD_MATCH_AI_RECHECK_MIN_CONF'), default=75.0)
STANDARD_MATCH_AI_RECHECK_SHORT_CODE_LEN = max(1, int(app.config.get('STANDARD_MATCH_AI_RECHECK_SHORT_CODE_LEN') or 4))
STANDARD_MATCH_AI_RECHECK_MAX_SAMPLES = max(3, int(app.config.get('STANDARD_MATCH_AI_RECHECK_MAX_SAMPLES') or 20))
STANDARD_MATCH_AI_RECHECK_MAX_CALLS_PER_TASK = max(1, int(app.config.get('STANDARD_MATCH_AI_RECHECK_MAX_CALLS_PER_TASK') or 30))
TABLE_LEVEL_AI_BACKFILL_TASK_TYPE = 'tl_ai_backfill'
TABLE_LEVEL_AI_BACKFILL_TASK_TYPE_LEGACY = 'table_level_ai_backfill'
CODE_FIELD_AI_BACKFILL_TASK_TYPE = 'cf_ai_backfill'
CODE_FIELD_DISTINCT_SYNC_TASK_TYPE = 'cf_distinct_sync'
CODE_FIELD_DISTINCT_SYNC_WORKERS = _cfg_int(app.config.get('CODE_FIELD_DISTINCT_SYNC_WORKERS'), default=2, min_value=1, max_value=8)
CODE_FIELD_DISTINCT_COMMIT_EVERY_FIELDS = _cfg_int(app.config.get('CODE_FIELD_DISTINCT_COMMIT_EVERY_FIELDS'), default=10, min_value=1, max_value=500)
CODE_FIELD_DISTINCT_FETCH_SIZE_DEFAULT = _cfg_int(app.config.get('CODE_FIELD_DISTINCT_FETCH_SIZE_DEFAULT'), default=2000, min_value=200, max_value=50000)
CODE_FIELD_DISTINCT_FETCH_SIZE_BY_SOURCE = {
    'POSTGRESQL': _cfg_int(app.config.get('CODE_FIELD_DISTINCT_FETCH_SIZE_POSTGRESQL'), default=5000, min_value=200, max_value=50000),
    'KINGBASE': _cfg_int(app.config.get('CODE_FIELD_DISTINCT_FETCH_SIZE_KINGBASE'), default=5000, min_value=200, max_value=50000),
    'MYSQL': _cfg_int(app.config.get('CODE_FIELD_DISTINCT_FETCH_SIZE_MYSQL'), default=4000, min_value=200, max_value=50000),
    'ORACLE': _cfg_int(app.config.get('CODE_FIELD_DISTINCT_FETCH_SIZE_ORACLE'), default=2000, min_value=200, max_value=50000),
    'DAMENG': _cfg_int(app.config.get('CODE_FIELD_DISTINCT_FETCH_SIZE_DAMENG'), default=2000, min_value=200, max_value=50000),
}
AUTH_ENABLED = _cfg_bool(app.config.get('AUTH_ENABLED'), default=True)
AUTH_COMPAT_X_USER_ID = _cfg_bool(app.config.get('AUTH_COMPAT_X_USER_ID'), default=True)
AUTH_ENFORCE_EXISTING_APIS = _cfg_bool(app.config.get('AUTH_ENFORCE_EXISTING_APIS'), default=True)

_STANDARD_CODE_SCHEMA_READY = False
_STANDARD_CODE_SCHEMA_LOCK = threading.Lock()
_TABLE_LEVEL_SCHEMA_READY = False
_TABLE_LEVEL_SCHEMA_LOCK = threading.Lock()
_TAG_TAXONOMY_SCHEMA_READY = False
_TAG_TAXONOMY_SCHEMA_LOCK = threading.Lock()
_AUTH_SCHEMA_READY = False
_AUTH_SCHEMA_LOCK = threading.Lock()
_AI_ASK_SCHEMA_READY = False
_AI_ASK_SCHEMA_LOCK = threading.Lock()
_CURSOR_AGENT_SCHEMA_READY = False
_CURSOR_AGENT_SCHEMA_LOCK = threading.Lock()
_DOC_PARSE_SCHEMA_READY = False
_DOC_PARSE_SCHEMA_LOCK = threading.RLock()
_DATASOURCE_FIELD_DISTINCT_SCHEMA_READY = False
_DATASOURCE_FIELD_DISTINCT_SCHEMA_LOCK = threading.Lock()

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
TASK_LOG_ROOT = _TASK_RUNTIME.task_log_root
if _USER_MGMT_API is None:
    _USER_MGMT_API = UserManagementHandler(
        generate_id_fn=generate_id,
        app_config=app.config,
        app_logger=app.logger,
    )

def _safe_task_log_token(value, default_value='unknown'):
    return _TASK_RUNTIME.safe_task_log_token(value, default_value=default_value)

def _task_log_file_path(task_type, task_id):
    return _TASK_RUNTIME.task_log_file_path(task_type, task_id)

def _read_task_log_tail(task_type, task_id, tail_lines=300):
    return _TASK_RUNTIME.read_task_log_tail(task_type, task_id, tail_lines=tail_lines)

def log_task_stage(task_id, task_type, stage, message='', level='INFO'):
    _TASK_RUNTIME.log_task_stage(
        task_id,
        task_type,
        stage,
        message=message,
        level=level,
        now_fn=beijing_now,
        warning_fn=app.logger.warning
    )

def _truncate_text_for_log(text_value, max_len=20000):
    return _TASK_RUNTIME.truncate_text_for_log(
        text_value,
        stringify_fn=_safe_str,
        max_len=max_len
    )

def _safe_json_for_log(value, max_len=20000):
    return _TASK_RUNTIME.safe_json_for_log(
        value,
        json_safe_fn=_json_safe,
        stringify_fn=_safe_str,
        max_len=max_len
    )

def log_task_ai_io(task_id, task_type, stage, payload=None, level='INFO', max_len=20000):
    _TASK_RUNTIME.log_task_ai_io(
        task_id,
        task_type,
        stage,
        payload=payload,
        level=level,
        max_len=max_len,
        now_fn=beijing_now,
        warning_fn=app.logger.warning,
        json_safe_fn=_json_safe,
        stringify_fn=_safe_str
    )

def request_task_stop(task_id):
    _TASK_RUNTIME.request_task_stop(task_id)

def clear_task_stop(task_id):
    _TASK_RUNTIME.clear_task_stop(task_id)

def is_task_stop_requested(task_id):
    return _TASK_RUNTIME.is_task_stop_requested(task_id)

def ensure_standard_code_items_schema():
    global _STANDARD_CODE_SCHEMA_READY
    if _STANDARD_CODE_SCHEMA_READY:
        return

    with _STANDARD_CODE_SCHEMA_LOCK:
        if _STANDARD_CODE_SCHEMA_READY:
            return
        try:
            inspector = inspect(db.engine)
            if not inspector.has_table('standard_code_items'):
                _STANDARD_CODE_SCHEMA_READY = True
                return

            columns = {col['name'] for col in inspector.get_columns('standard_code_items')}
            if 'code_type' not in columns:
                db.session.execute(text("ALTER TABLE standard_code_items ADD COLUMN code_type VARCHAR(200)"))
                app.logger.info("Added missing column standard_code_items.code_type")
            # Prevent import/copy failures when code_name content exceeds historical VARCHAR(200).
            code_name_type = db.session.execute(text("""
                SELECT data_type
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'standard_code_items'
                  AND column_name = 'code_name'
            """)).scalar()
            if _safe_str(code_name_type).lower() == 'character varying':
                db.session.execute(text("ALTER TABLE standard_code_items ALTER COLUMN code_name TYPE TEXT"))
                app.logger.info("Widened standard_code_items.code_name to TEXT")

            db.session.execute(text("""
                UPDATE standard_code_items i
                SET code_type = s.code_name
                FROM standard_code_info s
                WHERE i.code_table_id = s.code_table_id
                  AND (i.code_type IS NULL OR btrim(i.code_type) = '')
            """))
            db.session.commit()
            _STANDARD_CODE_SCHEMA_READY = True
        except Exception as e:
            db.session.rollback()
            app.logger.warning(f"Failed to ensure standard_code_items schema: {e}")

def ensure_table_level_probe_schema():
    global _TABLE_LEVEL_SCHEMA_READY
    if _TABLE_LEVEL_SCHEMA_READY:
        return

    with _TABLE_LEVEL_SCHEMA_LOCK:
        if _TABLE_LEVEL_SCHEMA_READY:
            return
        try:
            inspector = inspect(db.engine)
            if not inspector.has_table('table_level_probe_results'):
                TableLevelProbeResult.__table__.create(bind=db.engine, checkfirst=True)
            else:
                columns = {col['name'] for col in inspector.get_columns('table_level_probe_results')}
                required_columns = {
                    'increment_trend_7d': "TEXT",
                    'logical_foreign_key_count': "INTEGER DEFAULT 0",
                    'rule_table_type': "VARCHAR(20)",
                    'rule_confidence': "DOUBLE PRECISION",
                    'rule_detail_json': "TEXT",
                    'ai_table_type': "VARCHAR(20)",
                    'ai_confidence': "DOUBLE PRECISION",
                    'ai_reason': "TEXT",
                    'ai_model': "VARCHAR(100)",
                    'ai_status': "VARCHAR(20)",
                    'ai_error': "TEXT",
                    'ai_business_tags': "TEXT",
                    'ai_business_tags_conf': "TEXT",
                    'ai_business_tags_reason': "TEXT",
                    'final_table_type': "VARCHAR(20)",
                    'final_confidence': "DOUBLE PRECISION",
                    'decision_source': "VARCHAR(20)",
                    'judged_at': "TIMESTAMP",
                    'final_business_tags': "TEXT",
                    'business_tags_source': "VARCHAR(20)",
                    'lifecycle_stage_lv1': "VARCHAR(200)",
                    'lifecycle_stage_lv2': "VARCHAR(200)",
                    'lifecycle_stage_full': "VARCHAR(500)",
                    'lifecycle_confidence': "DOUBLE PRECISION",
                    'lifecycle_source': "VARCHAR(20)",
                    'analysis_report_text': "TEXT",
                    'analysis_report_json': "TEXT",
                    'analysis_report_status': "VARCHAR(20)",
                    'analysis_report_model': "VARCHAR(100)",
                    'analysis_report_error': "TEXT",
                    'analysis_report_generated_at': "TIMESTAMP",
                    'analysis_input_snapshot_json': "TEXT",
                    'analysis_elapsed_ms': "INTEGER",
                    'business_semantic_json': "TEXT",
                    'business_semantic_status': "VARCHAR(20)",
                    'business_semantic_model': "VARCHAR(100)",
                    'business_semantic_error': "TEXT",
                    'business_semantic_generated_at': "TIMESTAMP",
                }
                added_columns = []
                for column_name, column_ddl in required_columns.items():
                    if column_name in columns:
                        continue
                    db.session.execute(text(
                        f"ALTER TABLE table_level_probe_results ADD COLUMN {column_name} {column_ddl}"
                    ))
                    added_columns.append(column_name)
                if added_columns:
                    db.session.commit()
                    app.logger.info(
                        "Added missing columns for table_level_probe_results: %s",
                        ','.join(added_columns)
                    )
            _TABLE_LEVEL_SCHEMA_READY = True
        except Exception as e:
            db.session.rollback()
            app.logger.warning(f"Failed to ensure table_level_probe_results schema: {e}")

def _normalize_string_list(raw_value):
    if raw_value is None:
        return []
    if isinstance(raw_value, list):
        values = raw_value
    elif isinstance(raw_value, str):
        token = raw_value.strip()
        if not token:
            return []
        try:
            parsed = json.loads(token)
            values = parsed if isinstance(parsed, list) else [s.strip() for s in token.split(',')]
        except Exception:
            values = [s.strip() for s in token.split(',')]
    else:
        return []

    result = []
    seen = set()
    for item in values:
        text_value = _safe_str(item)
        if not text_value:
            continue
        key = text_value.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(text_value)
    return result

def ensure_tag_taxonomy_schema():
    global _TAG_TAXONOMY_SCHEMA_READY
    if _TAG_TAXONOMY_SCHEMA_READY:
        return

    with _TAG_TAXONOMY_SCHEMA_LOCK:
        if _TAG_TAXONOMY_SCHEMA_READY:
            return
        try:
            inspector = inspect(db.engine)
            if not inspector.has_table('tag_taxonomy_items'):
                TagTaxonomyItem.__table__.create(bind=db.engine, checkfirst=True)
            else:
                columns = {col['name'] for col in inspector.get_columns('tag_taxonomy_items')}
                required_columns = {
                    'tag_type': "VARCHAR(20)",
                    'level': "INTEGER DEFAULT 1",
                    'parent_id': "INTEGER",
                    'tag_code': "VARCHAR(100)",
                    'tag_name': "VARCHAR(200)",
                    'full_name': "VARCHAR(400)",
                    'status': "VARCHAR(20)",
                    'sort_order': "INTEGER DEFAULT 100",
                    'synonyms_json': "TEXT",
                    'include_keywords_json': "TEXT",
                    'exclude_keywords_json': "TEXT",
                    'notes': "TEXT",
                    'is_deleted': "BOOLEAN DEFAULT FALSE",
                    'created_at': "TIMESTAMP",
                    'updated_at': "TIMESTAMP"
                }
                for column_name, column_ddl in required_columns.items():
                    if column_name in columns:
                        continue
                    db.session.execute(text(
                        f"ALTER TABLE tag_taxonomy_items ADD COLUMN {column_name} {column_ddl}"
                    ))
                db.session.commit()

            _TAG_TAXONOMY_SCHEMA_READY = True
        except Exception as e:
            db.session.rollback()
            app.logger.warning(f"Failed to ensure tag taxonomy schema: {e}")


def ensure_auth_schema():
    global _AUTH_SCHEMA_READY
    if _AUTH_SCHEMA_READY:
        return

    with _AUTH_SCHEMA_LOCK:
        if _AUTH_SCHEMA_READY:
            return
        try:
            SysUser.__table__.create(bind=db.engine, checkfirst=True)
            SysRole.__table__.create(bind=db.engine, checkfirst=True)
            SysPermission.__table__.create(bind=db.engine, checkfirst=True)
            SysUserRole.__table__.create(bind=db.engine, checkfirst=True)
            SysRolePermission.__table__.create(bind=db.engine, checkfirst=True)
            SysUserScope.__table__.create(bind=db.engine, checkfirst=True)
            SysAuthSession.__table__.create(bind=db.engine, checkfirst=True)
            SysAuditLog.__table__.create(bind=db.engine, checkfirst=True)
            _USER_MGMT_API.ensure_default_roles_and_admin()
            _AUTH_SCHEMA_READY = True
        except Exception as e:
            db.session.rollback()
            app.logger.warning(f"Failed to ensure auth schema: {e}")


def ensure_ai_ask_schema():
    global _AI_ASK_SCHEMA_READY
    if _AI_ASK_SCHEMA_READY:
        return

    with _AI_ASK_SCHEMA_LOCK:
        if _AI_ASK_SCHEMA_READY:
            return
        try:
            if _AI_ASK_API is not None:
                _AI_ASK_API.ensure_schema()
            _AI_ASK_SCHEMA_READY = True
        except Exception as e:
            db.session.rollback()
            app.logger.warning(f"Failed to ensure AI ask schema: {e}")


def ensure_cursor_agent_schema():
    global _CURSOR_AGENT_SCHEMA_READY
    if _CURSOR_AGENT_SCHEMA_READY:
        return
    with _CURSOR_AGENT_SCHEMA_LOCK:
        if _CURSOR_AGENT_SCHEMA_READY:
            return
        try:
            if _CURSOR_AGENT_API is not None:
                _CURSOR_AGENT_API.ensure_schema()
            _CURSOR_AGENT_SCHEMA_READY = True
        except Exception as e:
            db.session.rollback()
            app.logger.warning(f"Failed to ensure cursor agent schema: {e}")


def ensure_doc_parse_schema():
    global _DOC_PARSE_SCHEMA_READY
    if _DOC_PARSE_SCHEMA_READY:
        return

    with _DOC_PARSE_SCHEMA_LOCK:
        if _DOC_PARSE_SCHEMA_READY:
            return
        try:
            from app.models import DocParseTable, DocParseTableRow

            for model_cls in (
                DocTemplate,
                DocParseBatch,
                DocParseFile,
                DocParseTable,
                DocParseTableRow,
                DocAiReviewBatch,
                DocAiReviewResult,
                DocStructuredFieldResult,
            ):
                model_cls.__table__.create(bind=db.engine, checkfirst=True)
            inspector = inspect(db.engine)
            if inspector.has_table('doc_template'):
                cols = {c['name'] for c in inspector.get_columns('doc_template')}
                if 'review_prompt' not in cols:
                    db.session.execute(text('ALTER TABLE doc_template ADD COLUMN review_prompt TEXT'))
            if inspector.has_table('doc_ai_review_result'):
                review_cols = {c['name'] for c in inspector.get_columns('doc_ai_review_result')}
                if 'template_review_json' not in review_cols:
                    db.session.execute(text(
                        'ALTER TABLE doc_ai_review_result ADD COLUMN template_review_json TEXT'
                    ))
            if inspector.has_table('doc_parse_file'):
                file_cols = {c['name'] for c in inspector.get_columns('doc_parse_file')}
                if 'extracted_tables_json' not in file_cols:
                    db.session.execute(text(
                        'ALTER TABLE doc_parse_file ADD COLUMN extracted_tables_json TEXT'
                    ))
            db.session.commit()
            # 不在持锁期间调用 ensure_default_templates，避免与 list_templates 形成重入死锁
            _DOC_PARSE_SCHEMA_READY = True
        except Exception as e:
            db.session.rollback()
            app.logger.warning(f"Failed to ensure doc parse schema: {e}")


def ensure_datasource_field_distinct_schema():
    global _DATASOURCE_FIELD_DISTINCT_SCHEMA_READY
    if _DATASOURCE_FIELD_DISTINCT_SCHEMA_READY:
        return

    with _DATASOURCE_FIELD_DISTINCT_SCHEMA_LOCK:
        if _DATASOURCE_FIELD_DISTINCT_SCHEMA_READY:
            return
        try:
            inspector = inspect(db.engine)
            if not inspector.has_table('datasource_fields_distinct_values'):
                DataSourceFieldDistinctValue.__table__.create(bind=db.engine, checkfirst=True)
            else:
                index_names = {idx.get('name') for idx in (inspector.get_indexes('datasource_fields_distinct_values') or [])}
                if 'idx_dfdv_field_id' not in index_names:
                    db.session.execute(text(
                        "CREATE INDEX IF NOT EXISTS idx_dfdv_field_id ON datasource_fields_distinct_values(field_id)"
                    ))
                # Historical versions may have created a UNIQUE CONSTRAINT named uk_dfdv_field_value.
                # Drop constraint first, then best-effort drop index (if it exists independently).
                db.session.execute(text(
                    "ALTER TABLE datasource_fields_distinct_values "
                    "DROP CONSTRAINT IF EXISTS uk_dfdv_field_value"
                ))
                db.session.execute(text("DROP INDEX IF EXISTS uk_dfdv_field_value"))
                db.session.commit()
            _DATASOURCE_FIELD_DISTINCT_SCHEMA_READY = True
        except Exception as e:
            db.session.rollback()
            app.logger.warning(f"Failed to ensure datasource field distinct schema: {e}")

@app.before_request
def before_request():
    if Config.FLASK_API_REQUEST_LOG:
        g._api_request_started_at = time.perf_counter()
    g.user_id = request.headers.get('X-User-Id', 'anonymous')
    g.current_user = None
    g.user_permission_codes = []
    g.user_role_codes = []
    g.user_scope_items = []
    g.auth_session_id = ''
    g.auth_token_error = ''

    if not AUTH_ENABLED:
        return
    try:
        ensure_auth_schema()
        auth_ctx = _USER_MGMT_API.resolve_request_context()
        g.user_id = auth_ctx.get('user_id') or g.user_id
        g.current_user = auth_ctx.get('user')
        g.user_permission_codes = auth_ctx.get('permission_codes') or []
        g.user_role_codes = auth_ctx.get('role_codes') or []
        g.user_scope_items = auth_ctx.get('scope_items') or []
        g.auth_session_id = auth_ctx.get('session_id') or ''
        g.auth_token_error = auth_ctx.get('token_error') or ''
    except Exception as e:
        app.logger.warning(f"Failed to resolve auth context: {e}")

    if not AUTH_ENFORCE_EXISTING_APIS:
        return
    if request.method == 'OPTIONS':
        return
    path = request.path or ''
    if not path.startswith('/api/v1/'):
        return
    if path in (
        '/api/v1/auth/login',
        '/api/v1/auth/refresh',
    ):
        return
    if getattr(g, 'current_user', None) is None:
        return jsonify({'code': 401, 'message': 'Login required'}), 401


def require_login(view_fn):
    @wraps(view_fn)
    def _wrapped(*args, **kwargs):
        if not AUTH_ENABLED:
            return view_fn(*args, **kwargs)
        if (not AUTH_ENFORCE_EXISTING_APIS) and (
            not request.path.startswith('/api/v1/system')
            and not request.path.startswith('/api/v1/auth')
        ):
            return view_fn(*args, **kwargs)
        if getattr(g, 'current_user', None) is None:
            return jsonify({'code': 401, 'message': 'Login required'}), 401
        return view_fn(*args, **kwargs)
    return _wrapped


def require_permission(permission_code):
    def _decorator(view_fn):
        @wraps(view_fn)
        def _wrapped(*args, **kwargs):
            if not AUTH_ENABLED:
                return view_fn(*args, **kwargs)
            if (not AUTH_ENFORCE_EXISTING_APIS) and (not request.path.startswith('/api/v1/system')):
                return view_fn(*args, **kwargs)
            if getattr(g, 'current_user', None) is None:
                return jsonify({'code': 401, 'message': 'Login required'}), 401
            if not _USER_MGMT_API.current_user_has_permission(permission_code):
                return jsonify({'code': 403, 'message': 'Permission denied'}), 403
            return view_fn(*args, **kwargs)
        return _wrapped
    return _decorator


@app.after_request
def log_api_request_to_terminal(response):
    if not Config.FLASK_API_REQUEST_LOG:
        return response
    path = request.path or ''
    if not path.startswith('/api/'):
        return response
    started = getattr(g, '_api_request_started_at', None)
    elapsed = ''
    if started is not None:
        elapsed = f' {(time.perf_counter() - started) * 1000:.0f}ms'
    query = request.query_string.decode('utf-8', errors='ignore')
    target = f'{path}?{query}' if query else path
    user_id = getattr(g, 'user_id', None) or 'anonymous'
    app.logger.info(
        '[API] %s %s -> %s%s user=%s',
        request.method,
        target,
        getattr(response, 'status_code', 0),
        elapsed,
        user_id,
    )
    return response


@app.after_request
def log_user_operation_after_request(response):
    try:
        if _USER_MGMT_API is None:
            return response
        if request.method not in ('POST', 'PUT', 'DELETE'):
            return response
        path = request.path or ''
        if not path.startswith('/api/v1/'):
            return response
        if path.startswith('/api/v1/auth/refresh'):
            return response
        if path.startswith('/api/v1/upload/'):
            return response

        status_code = int(getattr(response, 'status_code', 0) or 0)
        if status_code < 200 or status_code >= 600:
            return response

        action = f'op.{request.method.lower()}'
        resource_type = 'api'
        resource_id = ''
        segments = [seg for seg in path.split('/') if seg]
        if len(segments) >= 3:
            resource_type = segments[2]
        if len(segments) >= 4:
            resource_id = segments[3]

        _USER_MGMT_API._write_audit_log(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            status_code=status_code,
            message='operation recorded',
            details={
                'method': request.method,
                'path': path,
                'query': request.query_string.decode('utf-8', errors='ignore')[:500],
            },
        )
        db.session.commit()
    except Exception:
        try:
            db.session.rollback()
        except Exception:
            pass
        app.logger.warning('Failed to write user operation log', exc_info=True)
    return response


def _build_source_config(source):
    return _DATASOURCE_API.build_source_config(source)


def _safe_text(value):
    return safe_text(value)


def _json_safe(value):
    return json_safe(value)


def _json_dumps(value, ensure_ascii=True, separators=None):
    return json_dumps(value, ensure_ascii=ensure_ascii, separators=separators)


def _normalize_series_value(value):
    return normalize_series_value(value)


if _PROBE_EXEC_API is None:
    _PROBE_EXEC_API = ProbeExecutionHandler(
        generate_id_fn=generate_id,
        json_safe_fn=_json_safe,
        json_dumps_fn=_json_dumps
    )


def _field_name_bonus(field_name):
    name = _safe_text(field_name).lower()
    return 10.0 if re.search(r'(^id$|_id$|id$|code|no$|number|uuid|key)', name) else 0.0


def _predict_field_comment_candidates(field_name, data_type, table_name, table_name_cn, sample_values):
    name = _safe_text(field_name).lower()
    table_en = _safe_text(table_name).lower()
    table_cn = _safe_text(table_name_cn)

    candidates = {}

    def add_candidate(label, score, reason):
        if not label:
            return
        if label not in candidates:
            candidates[label] = {'score': 0.0, 'reasons': []}
        candidates[label]['score'] += float(score)
        if reason and reason not in candidates[label]['reasons']:
            candidates[label]['reasons'].append(reason)

    name_rules = [
        (r'(^id$|_id$)', '标识ID'),
        (r'(name|_nm$)', '名称'),
        (r'(code|_cd$)', '代码'),
        (r'(status|state)', '状态'),
        (r'(type|category|class)', '类型'),
        (r'(phone|mobile|tel)', '联系电话'),
        (r'(email|mail)', '邮箱'),
        (r'(addr|address|location)', '地址'),
        (r'(date|time|dt|tm)', '日期时间'),
        (r'(amount|price|money|fee|amt)', '金额'),
        (r'(gender|sex)', '性别'),
        (r'(birth|birthday)', '出生日期')
    ]
    for pattern, label in name_rules:
        if re.search(pattern, name):
            add_candidate(label, 70, f'字段名命中规则: {pattern}')

    values = [_safe_text(v) for v in (sample_values or []) if _safe_text(v)]
    if values:
        email_hits = sum(1 for v in values if re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', v))
        phone_hits = sum(1 for v in values if re.match(r'^1\d{10}$', v))
        date_hits = sum(1 for v in values if re.match(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}', v))
        amount_hits = sum(1 for v in values if re.match(r'^[+-]?\d+(\.\d+)?$', v))
        gender_values = {v.lower() for v in values}

        if email_hits / len(values) >= 0.5:
            add_candidate('邮箱', 60, '样本值匹配邮箱格式占比>=50%')
        if phone_hits / len(values) >= 0.5:
            add_candidate('手机号', 60, '样本值匹配手机号格式占比>=50%')
        if date_hits / len(values) >= 0.5:
            add_candidate('日期', 55, '样本值匹配日期格式占比>=50%')
        if amount_hits / len(values) >= 0.7:
            add_candidate('金额', 45, '样本值为数值类型占比>=70%')
        if gender_values.issubset({'m', 'f', 'male', 'female', '男', '女', '1', '0'}) and len(gender_values) <= 4:
            add_candidate('性别', 50, '样本值集合符合性别编码')

    if ('user' in table_en or 'customer' in table_en or '用户' in table_cn) and re.search(r'(^id$|_id$)', name):
        add_candidate('用户ID', 20, '表语义上下文: 用户/客户')
    if ('order' in table_en or '订单' in table_cn) and re.search(r'(^id$|_id$)', name):
        add_candidate('订单ID', 20, '表语义上下文: 订单')

    if not candidates:
        is_numeric = re.search(r'(int|numeric|decimal|float|double)', _safe_text(data_type).lower())
        fallback = '数值字段' if is_numeric else '文本字段'
        add_candidate(fallback, 30, '兜底类型推断')

    ranked = sorted(
        [
            {
                'comment': k,
                'score': round(min(100.0, v['score']), 2),
                'reasons': v['reasons']
            }
            for k, v in candidates.items()
        ],
        key=lambda x: x['score'],
        reverse=True
    )
    return ranked[:3]


def _compute_business_key_candidates(df, field_names):
    total = int(len(df))
    if total <= 0:
        return {'single': [], 'composite': []}

    single = []
    for field in field_names:
        if field not in df.columns:
            continue
        series = df[field]
        non_null = int(series.notna().sum())
        distinct_non_null = int(series.dropna().astype(str).nunique()) if non_null > 0 else 0
        completeness_rate = round((non_null / total) * 100, 2) if total > 0 else 0.0
        uniqueness_rate = round((distinct_non_null / non_null) * 100, 2) if non_null > 0 else 0.0
        score = round(min(100.0, uniqueness_rate * 0.65 + completeness_rate * 0.25 + _field_name_bonus(field)), 2)
        if uniqueness_rate >= 99.0 and completeness_rate >= 95.0:
            single.append({
                'fields': [field],
                'key_type': 'single',
                'uniqueness_rate': uniqueness_rate,
                'completeness_rate': completeness_rate,
                'score': score
            })

    single_sorted = sorted(single, key=lambda x: (x['score'], x['uniqueness_rate']), reverse=True)

    composite = []
    combo_pool = [item['fields'][0] for item in single_sorted[:8]]
    for combo in combinations(combo_pool, 2):
        sub = df[list(combo)].dropna()
        non_null_rows = int(len(sub))
        if non_null_rows <= 0:
            continue
        distinct_rows = int(len(sub.drop_duplicates()))
        completeness_rate = round((non_null_rows / total) * 100, 2)
        uniqueness_rate = round((distinct_rows / non_null_rows) * 100, 2)
        score = round(min(100.0, uniqueness_rate * 0.7 + completeness_rate * 0.3), 2)
        if uniqueness_rate >= 99.0 and completeness_rate >= 95.0:
            composite.append({
                'fields': list(combo),
                'key_type': 'composite',
                'uniqueness_rate': uniqueness_rate,
                'completeness_rate': completeness_rate,
                'score': score
            })

    composite_sorted = sorted(composite, key=lambda x: (x['score'], x['uniqueness_rate']), reverse=True)
    return {'single': single_sorted[:10], 'composite': composite_sorted[:10]}


def _predict_foreign_keys(df, current_table, current_fields, peer_table_key_values):
    predictions = []
    local_candidate_fields = []
    pk_set = {f.field_name for f in current_fields if f.is_primary_key}
    for f in current_fields:
        name_lower = _safe_text(f.field_name).lower()
        if f.field_name in pk_set:
            continue
        if re.search(r'(_id$|^id$|code$|_code$)', name_lower):
            local_candidate_fields.append(f.field_name)

    for local_field in local_candidate_fields:
        if local_field not in df.columns:
            continue
        local_values = {_safe_text(v) for v in df[local_field].dropna().astype(str).tolist() if _safe_text(v)}
        if len(local_values) < 3:
            continue

        for peer in peer_table_key_values:
            ref_values = peer.get('values') or set()
            if not ref_values:
                continue
            inter = local_values.intersection(ref_values)
            coverage = len(inter) / len(local_values) if local_values else 0.0
            if coverage < 0.8:
                continue

            local_name = local_field.lower()
            ref_table = _safe_text(peer.get('table_name')).lower()
            name_bonus = 0.0
            if local_name.startswith(ref_table.replace('_', '')) or local_name.startswith(ref_table):
                name_bonus = 10.0

            score = round(min(100.0, coverage * 90 + name_bonus), 2)
            predictions.append({
                'local_field': local_field,
                'referenced_table_id': peer.get('table_id'),
                'referenced_table_name': peer.get('table_name'),
                'referenced_field': peer.get('key_field'),
                'coverage_rate': round(coverage * 100, 2),
                'orphan_rate': round((1 - coverage) * 100, 2),
                'score': score
            })

    predictions.sort(key=lambda x: (x['score'], x['coverage_rate']), reverse=True)
    return predictions[:20]

@app.route('/api/v1/upload/file', methods=['POST'])
def upload_file():
    try:
        if 'file' not in request.files:
            return jsonify({'code': 400, 'message': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'code': 400, 'message': 'No file selected'}), 400
        
        allowed_extensions = {'xlsx', 'xls', 'csv', 'txt', 'log', 'json', 'md', 'sql', 'yaml', 'yml'}
        file_ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
        
        if file_ext not in allowed_extensions:
            return jsonify({'code': 400, 'message': 'File type not allowed. Supported: xlsx, xls, csv, txt, log, json, md, sql, yaml, yml.'}), 400
        
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        safe_filename = werkzeug.utils.secure_filename(file.filename)
        unique_filename = f"{timestamp}_{safe_filename}"
        
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        file.save(file_path)
        
        return jsonify({
            'code': 200,
            'message': 'File uploaded successfully',
            'data': {
                'file_path': file_path,
                'filename': unique_filename,
                'original_filename': file.filename
            }
        })
    except Exception as e:
        print(f"Error uploading file: {str(e)}")
        return jsonify({'code': 500, 'message': str(e)}), 500

@app.route('/')
def index():
    return render_template(
        'index.html',
        auth_enabled=AUTH_ENABLED,
        auth_enforce_existing_apis=AUTH_ENFORCE_EXISTING_APIS,
    )


@app.route('/api/v1/auth/login', methods=['POST'])
def auth_login():
    return _USER_MGMT_API.login()


@app.route('/api/v1/auth/refresh', methods=['POST'])
def auth_refresh():
    return _USER_MGMT_API.refresh_token()


@app.route('/api/v1/auth/logout', methods=['POST'])
def auth_logout():
    return _USER_MGMT_API.logout()


@app.route('/api/v1/auth/me', methods=['GET'])
@require_login
def auth_me():
    return _USER_MGMT_API.me()


@app.route('/api/v1/auth/change-password', methods=['POST'])
@require_login
def auth_change_password():
    return _USER_MGMT_API.change_password()


@app.route('/api/v1/system/permissions', methods=['GET'])
@require_permission('permission.read')
def list_system_permissions():
    return _USER_MGMT_API.list_permissions()


@app.route('/api/v1/system/roles', methods=['GET'])
@require_permission('role.read')
def list_system_roles():
    return _USER_MGMT_API.list_roles()


@app.route('/api/v1/system/roles', methods=['POST'])
@require_permission('role.write')
def create_system_role():
    return _USER_MGMT_API.create_role()


@app.route('/api/v1/system/roles/<role_id>', methods=['PUT'])
@require_permission('role.write')
def update_system_role(role_id):
    return _USER_MGMT_API.update_role(role_id)


@app.route('/api/v1/system/roles/<role_id>', methods=['DELETE'])
@require_permission('role.write')
def delete_system_role(role_id):
    return _USER_MGMT_API.delete_role(role_id)


@app.route('/api/v1/system/users', methods=['GET'])
@require_permission('user.read')
def list_system_users():
    return _USER_MGMT_API.list_users()


@app.route('/api/v1/system/users', methods=['POST'])
@require_permission('user.write')
def create_system_user():
    return _USER_MGMT_API.create_user()


@app.route('/api/v1/system/users/<user_id>', methods=['GET'])
@require_permission('user.read')
def get_system_user(user_id):
    return _USER_MGMT_API.get_user_detail(user_id)


@app.route('/api/v1/system/users/<user_id>', methods=['PUT'])
@require_permission('user.write')
def update_system_user(user_id):
    return _USER_MGMT_API.update_user(user_id)


@app.route('/api/v1/system/users/<user_id>', methods=['DELETE'])
@require_permission('user.write')
def delete_system_user(user_id):
    return _USER_MGMT_API.delete_user(user_id)


@app.route('/api/v1/system/users/<user_id>/roles', methods=['PUT'])
@require_permission('user.write')
def update_system_user_roles(user_id):
    return _USER_MGMT_API.update_user_roles(user_id)


@app.route('/api/v1/system/users/<user_id>/scopes', methods=['PUT'])
@require_permission('user.scope.write')
def update_system_user_scopes(user_id):
    return _USER_MGMT_API.update_user_scopes(user_id)


@app.route('/api/v1/system/audit-logs', methods=['GET'])
@require_permission('audit.read')
def list_system_audit_logs():
    return _USER_MGMT_API.list_audit_logs()


@app.route('/api/v1/system/user-action-logs', methods=['GET'])
@require_permission('audit.read')
def list_system_user_action_logs():
    return _USER_MGMT_API.list_user_action_logs()

@app.route('/api/v1/datasources', methods=['GET'])
def get_datasources():
    return _DATASOURCE_API.get_datasources()

@app.route('/api/v1/datasources', methods=['POST'])
def create_datasource():
    return _DATASOURCE_API.create_datasource()

@app.route('/api/v1/datasources/<source_id>', methods=['GET'])
def get_datasource(source_id):
    return _DATASOURCE_API.get_datasource(source_id)

@app.route('/api/v1/datasources/<source_id>', methods=['PUT'])
def update_datasource(source_id):
    return _DATASOURCE_API.update_datasource(source_id)

@app.route('/api/v1/datasources/<source_id>', methods=['DELETE'])
def delete_datasource(source_id):
    return _DATASOURCE_API.delete_datasource(source_id)

@app.route('/api/v1/datasources/<source_id>/test', methods=['POST'])
def test_datasource_connection(source_id):
    return _DATASOURCE_API.test_datasource_connection(source_id)

@app.route('/api/v1/datasources/test-connection', methods=['POST'])
def test_new_connection():
    return _DATASOURCE_API.test_new_connection()

@app.route('/api/v1/datasources/<source_id>/sync', methods=['POST'])
def sync_datasource_metadata(source_id):
    ensure_datasource_field_distinct_schema()
    return _DATASOURCE_API.sync_datasource_metadata(source_id, logger=app.logger)

def _build_datasource_table_payload(source_id, include_fields=True):
    return _DATASOURCE_API.build_datasource_table_payload(source_id, include_fields=include_fields)

@app.route('/api/v1/datasources/<source_id>/tables', methods=['GET'])
def get_datasource_tables(source_id):
    return _DATASOURCE_API.get_datasource_tables(source_id)

@app.route('/api/v1/metadata/tables/export', methods=['GET'])
def export_metadata_tables():
    source_id = _safe_str(request.args.get('source_id', ''))
    schema_name = _safe_str(request.args.get('schema_name', '')).lower()
    table_type = _safe_str(request.args.get('table_type', '')).upper()
    keyword = _safe_str(request.args.get('keyword', '')).lower()

    def _normalize_metadata_table_type(value):
        val = _safe_str(value).upper()
        if val in ('BASE TABLE', 'TABLE'):
            return 'TABLE'
        return val

    table_rows = []
    if source_id:
        source = DataSource.query.get(source_id)
        if not source:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        source_tables = _build_datasource_table_payload(source_id, include_fields=True)
        for item in source_tables:
            item['source_name'] = source.source_name
            item['source_type'] = source.source_type
            table_rows.append(item)
    else:
        sources = DataSource.query.order_by(DataSource.create_time.desc()).all()
        for source in sources:
            source_tables = _build_datasource_table_payload(source.source_id, include_fields=True)
            for item in source_tables:
                item['source_name'] = source.source_name
                item['source_type'] = source.source_type
                table_rows.append(item)

    if keyword:
        table_rows = [
            item for item in table_rows
            if keyword in _safe_str(item.get('table_name')).lower()
            or keyword in _safe_str(item.get('table_name_cn')).lower()
        ]

    if schema_name:
        table_rows = [
            item for item in table_rows
            if _safe_str(item.get('schema_name') or 'public').lower() == schema_name
        ]

    if table_type:
        table_rows = [
            item for item in table_rows
            if _normalize_metadata_table_type(item.get('table_type') or 'TABLE')
            == _normalize_metadata_table_type(table_type)
        ]

    table_rows.sort(
        key=lambda x: (
            _safe_str(x.get('source_name')).lower(),
            _safe_str(x.get('schema_name')).lower(),
            _safe_str(x.get('table_name')).lower()
        )
    )

    table_info_records = []
    field_info_records = []

    for row in table_rows:
        source_type = _safe_str(row.get('source_type')).upper()
        table_info_records.append({
            '数据源ID': row.get('source_id'),
            '数据源名称': row.get('source_name'),
            '数据源类型': row.get('source_type'),
            '表ID': row.get('table_id'),
            '表名': row.get('table_name'),
            '表中文名': row.get('table_name_cn'),
            'Schema': row.get('schema_name'),
            '类型': row.get('table_type'),
            '行数': row.get('row_count'),
            '字段数': row.get('field_count'),
            '最后更新时间': row.get('last_update_time'),
            '创建时间': row.get('create_time'),
            '描述': row.get('description')
        })

        fields = row.get('fields') or []
        for field in fields:
            data_type = _safe_str(field.get('data_type'))
            if data_type:
                data_type = DataSourceConnector.normalize_data_type(source_type, data_type)
            field_info_records.append({
                '数据源ID': row.get('source_id'),
                '数据源名称': row.get('source_name'),
                '数据源类型': row.get('source_type'),
                '表ID': row.get('table_id'),
                '表名': row.get('table_name'),
                '表中文名': row.get('table_name_cn'),
                'Schema': row.get('schema_name'),
                '字段ID': field.get('field_id'),
                '字段名': field.get('field_name'),
                '字段中文名': field.get('field_name_cn'),
                '数据类型': data_type,
                '是否主键': '是' if field.get('is_primary_key') else '否',
                '可空': '是' if field.get('is_nullable') else '否',
                '默认值': field.get('default_value'),
                '位置': field.get('position'),
                '字段描述': field.get('description'),
                '字段创建时间': field.get('create_time')
            })

    table_df = pd.DataFrame(table_info_records)
    field_df = pd.DataFrame(field_info_records)

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        table_df.to_excel(writer, index=False, sheet_name='数据表信息')
        field_df.to_excel(writer, index=False, sheet_name='数据表字段信息')
    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name=f'metadata_tables_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )

@app.route('/api/v1/tables/<table_id>', methods=['GET'])
def get_table_detail(table_id):
    return _DATASOURCE_API.get_table_detail(table_id)

@app.route('/api/v1/tables/<table_id>/sample', methods=['GET'])
def get_table_sample_data(table_id):
    return _DATASOURCE_API.get_table_sample_data(table_id)


@app.route('/api/v1/probe/quality', methods=['POST'])
def probe_data_quality():
    return _PROBE_EXEC_API.probe_data_quality()

@app.route('/api/v1/probe/sensitive', methods=['POST'])
def probe_sensitive_data():
    return _PROBE_EXEC_API.probe_sensitive_data()

def _quality_latest_key(row):
    source_key = _safe_str(getattr(row, 'source_id', '')).lower()
    table_key = _safe_str(getattr(row, 'table_id', '')).lower() or _safe_str(getattr(row, 'table_name', '')).lower()
    field_key = _safe_str(getattr(row, 'field_name', '')).lower()
    if not field_key:
        fallback_field_id = _safe_str(getattr(row, 'field_id', '')).lower()
        field_key = f'field_id:{fallback_field_id}' if fallback_field_id else ''
    if not table_key or not field_key:
        return None
    return (source_key, table_key, field_key)

def _sensitive_latest_key(row):
    source_key = _safe_str(getattr(row, 'source_id', '')).lower()
    table_key = _safe_str(getattr(row, 'table_id', '')).lower() or _safe_str(getattr(row, 'table_name', '')).lower()
    field_key = _safe_str(getattr(row, 'field_name', '')).lower()
    if not field_key:
        fallback_field_id = _safe_str(getattr(row, 'field_id', '')).lower()
        field_key = f'field_id:{fallback_field_id}' if fallback_field_id else ''
    sensitive_key = _safe_str(getattr(row, 'sensitive_type', '')).lower()
    if not table_key or not field_key or not sensitive_key:
        return None
    return (source_key, table_key, field_key, sensitive_key)

def _dedup_latest_rows(rows, key_fn):
    latest = []
    seen = set()
    for row in rows:
        key = key_fn(row)
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        latest.append(row)
    return latest

def _build_table_meta_maps(table_rows):
    table_by_id = {}
    table_by_source_name = {}
    for table in table_rows or []:
        table_id_key = _safe_str(getattr(table, 'table_id', ''))
        if table_id_key and table_id_key not in table_by_id:
            table_by_id[table_id_key] = table

        source_key = _safe_str(getattr(table, 'source_id', '')).lower()
        table_name_key = _safe_str(getattr(table, 'table_name', '')).lower()
        if source_key and table_name_key and (source_key, table_name_key) not in table_by_source_name:
            table_by_source_name[(source_key, table_name_key)] = table
    return table_by_id, table_by_source_name

def _resolve_table_meta(source_id, table_id, table_name, table_by_id, table_by_source_name):
    table_id_key = _safe_str(table_id)
    if table_id_key and table_id_key in table_by_id:
        return table_by_id[table_id_key]

    source_key = _safe_str(source_id).lower()
    table_name_key = _safe_str(table_name).lower()
    if source_key and table_name_key:
        return table_by_source_name.get((source_key, table_name_key))
    return None

if _PROBE_QUERY_API is None:
    _PROBE_QUERY_API = ProbeQueryHandler(
        safe_str_fn=lambda value: _safe_str(value),
        dedup_latest_rows_fn=lambda rows, key_fn: _dedup_latest_rows(rows, key_fn),
        quality_latest_key_fn=lambda row: _quality_latest_key(row),
        sensitive_latest_key_fn=lambda row: _sensitive_latest_key(row),
        build_table_meta_maps_fn=lambda table_rows: _build_table_meta_maps(table_rows),
        resolve_table_meta_fn=lambda source_id, table_id, table_name, table_by_id, table_by_source_name: _resolve_table_meta(
            source_id, table_id, table_name, table_by_id, table_by_source_name
        )
    )

if _SEARCH_DASHBOARD_API is None:
    _SEARCH_DASHBOARD_API = SearchDashboardHandler(
        dedup_latest_rows_fn=lambda rows, key_fn: _dedup_latest_rows(rows, key_fn),
        sensitive_latest_key_fn=lambda row: _sensitive_latest_key(row),
    )

if _PROBE_TASK_API is None:
    _PROBE_TASK_API = ProbeTaskHandler(
        generate_id_fn=generate_id,
        safe_str_fn=lambda value: _safe_str(value),
        ensure_table_level_probe_schema_fn=ensure_table_level_probe_schema,
        clear_task_stop_fn=clear_task_stop,
        execute_probe_task_async_fn=lambda task_id: execute_probe_task_async(task_id),
        execute_code_field_probe_task_async_fn=lambda task_id: execute_code_field_probe_task_async(task_id),
        execute_code_field_ai_backfill_task_async_fn=lambda task_id: execute_code_field_ai_backfill_task_async(task_id),
        execute_table_level_probe_task_async_fn=lambda task_id: execute_table_level_probe_task_async(task_id),
        execute_table_level_ai_backfill_task_async_fn=lambda task_id: execute_table_level_ai_backfill_task_async(task_id),
        request_task_stop_fn=request_task_stop,
        log_task_stage_fn=log_task_stage,
        read_task_log_tail_fn=lambda task_type, task_id, tail_lines=300: _read_task_log_tail(task_type, task_id, tail_lines=tail_lines),
        table_level_ai_backfill_task_type=TABLE_LEVEL_AI_BACKFILL_TASK_TYPE,
        table_level_ai_backfill_task_type_legacy=TABLE_LEVEL_AI_BACKFILL_TASK_TYPE_LEGACY,
        code_field_ai_backfill_task_type=CODE_FIELD_AI_BACKFILL_TASK_TYPE,
    )

if _CODE_FIELD_TASK_API is None:
    _CODE_FIELD_TASK_API = CodeFieldTaskHandler(
        generate_id_fn=generate_id,
        to_bool_fn=lambda value, default=False: _to_bool(value, default=default),
        json_dumps_fn=_json_dumps,
        clear_task_stop_fn=clear_task_stop,
        execute_code_field_probe_task_async_fn=lambda task_id: execute_code_field_probe_task_async(task_id),
        execute_code_field_ai_backfill_task_async_fn=lambda task_id: execute_code_field_ai_backfill_task_async(task_id),
        execute_code_field_distinct_sync_task_async_fn=lambda task_id: execute_code_field_distinct_sync_task_async(task_id),
        log_task_stage_fn=log_task_stage,
        read_task_log_tail_fn=lambda task_type, task_id, tail_lines=300: _read_task_log_tail(task_type, task_id, tail_lines=tail_lines),
        code_field_ai_backfill_task_type=CODE_FIELD_AI_BACKFILL_TASK_TYPE,
        code_field_distinct_sync_task_type=CODE_FIELD_DISTINCT_SYNC_TASK_TYPE,
    )

if _CODE_FIELD_QUERY_API is None:
    _CODE_FIELD_QUERY_API = CodeFieldQueryHandler(
        safe_str_fn=lambda value: _safe_str(value),
        normalize_standard_code_match_fn=lambda match_info: _normalize_standard_code_match(match_info),
        is_standard_match_filter_hit_fn=lambda match_info, filter_value: _is_standard_match_filter_hit(match_info, filter_value),
        apply_code_field_sort_fn=lambda items, sort_by, sort_order: _apply_code_field_sort(items, sort_by, sort_order),
        build_table_meta_maps_fn=lambda table_rows: _build_table_meta_maps(table_rows),
    )

if _TAG_TAXONOMY_API is None:
    _TAG_TAXONOMY_API = TagTaxonomyHandler(
        ensure_tag_taxonomy_schema_fn=ensure_tag_taxonomy_schema,
        safe_str_fn=lambda value: _safe_str(value),
        normalize_string_list_fn=lambda raw_value: _normalize_string_list(raw_value),
    )

if _STANDARD_CODE_API is None:
    _STANDARD_CODE_API = StandardCodeHandler(
        ensure_standard_code_items_schema_fn=ensure_standard_code_items_schema,
        generate_id_fn=generate_id,
        safe_str_fn=lambda value: _safe_str(value),
        import_excel_fn=lambda: _import_standard_codes_from_excel_multi_type(),
    )

if _TABLE_LEVEL_API is None:
    _TABLE_LEVEL_API = TableLevelHandler(
        ensure_table_level_probe_schema_fn=ensure_table_level_probe_schema,
        safe_str_fn=lambda value: _safe_str(value),
        to_bool_fn=lambda value, default=False: _to_bool(value, default=default),
        json_dumps_fn=lambda value, ensure_ascii=True, separators=None: _json_dumps(value, ensure_ascii=ensure_ascii, separators=separators),
        execute_table_level_ai_backfill_task_async_fn=lambda task_id: execute_table_level_ai_backfill_task_async(task_id),
        execute_table_level_probe_task_async_fn=lambda task_id: execute_table_level_probe_task_async(task_id),
        normalize_analysis_status_for_display_fn=lambda row_dict: _normalize_analysis_status_for_display(row_dict),
        parse_json_or_default_fn=lambda raw_value, default_value: _parse_json_or_default(raw_value, default_value),
        format_percent_fn=lambda value: _format_percent(value),
        sanitize_analysis_report_text_fn=lambda report_text: _sanitize_analysis_report_text(report_text),
        render_table_comprehensive_report_text_fn=lambda report_json: _render_table_comprehensive_report_text(report_json),
        build_table_comprehensive_fallback_report_fn=lambda analysis_input, fallback_reason='': _build_table_comprehensive_fallback_report(
            analysis_input, fallback_reason=fallback_reason
        ),
        format_datetime_fn=lambda dt_value: _format_datetime(dt_value),
        generate_id_fn=generate_id,
        lifecycle_review_min_conf=LIFECYCLE_REVIEW_MIN_CONF,
        table_level_ai_backfill_task_type=TABLE_LEVEL_AI_BACKFILL_TASK_TYPE,
        app_logger=app.logger,
    )

    if _AI_ASK_API is None:
        _AI_ASK_API = AiAskHandler(
        generate_id_fn=generate_id,
        safe_str_fn=lambda value: _safe_str(value),
        json_dumps_fn=lambda value, ensure_ascii=True, separators=None: _json_dumps(
            value,
            ensure_ascii=ensure_ascii,
            separators=separators,
        ),
        app_logger=app.logger,
        run_async_fn=lambda task_id: execute_ai_ask_task_async(task_id),
        call_openai_chat_fn=lambda messages, timeout_sec=None, temperature=0.1, extra_payload=None: _call_openai_chat(
            messages,
            timeout_sec=timeout_sec,
            temperature=temperature,
            extra_payload=extra_payload,
        ),
        call_openai_chat_stream_fn=lambda messages, timeout_sec=None, temperature=0.1, extra_payload=None, on_delta_fn=None: _call_openai_chat_stream(
            messages,
            timeout_sec=timeout_sec,
            temperature=temperature,
            extra_payload=extra_payload,
            on_delta_fn=on_delta_fn,
        ),
        ai_enabled=TABLE_TYPE_AI_ENABLED,
        ai_api_key=TABLE_TYPE_AI_API_KEY,
        ai_model=TABLE_TYPE_AI_MODEL,
        ai_openai_url=TABLE_TYPE_AI_OPENAI_URL,
        ai_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
        ai_max_tokens=AI_RUNTIME_FALLBACK_ANALYSIS_MAX_TOKENS,
        ai_temperature=TABLE_TYPE_AI_TEMPERATURE,
        ai_response_format=str(app.config.get('AI_ASK_RESPONSE_FORMAT') or 'markdown'),
        ai_input_max_chars=int(app.config.get('AI_ASK_INPUT_MAX_CHARS') or 12000),
        ai_markdown_max_chars=int(app.config.get('AI_ASK_MARKDOWN_MAX_CHARS') or 32000),
        ai_summary_max_chars=int(app.config.get('AI_ASK_SUMMARY_MAX_CHARS') or 4000),
        ai_context_max_messages=int(app.config.get('AI_ASK_CONTEXT_MAX_MESSAGES') or 20),
        ai_context_max_chars=int(app.config.get('AI_ASK_CONTEXT_MAX_CHARS') or 60000),
        dify_timeout_sec=1200,
        dify_retry_count=1,
    )

if _CURSOR_AGENT_API is None:
    _CURSOR_AGENT_API = CursorAgentHandler(
        generate_id_fn=generate_id,
        safe_str_fn=lambda value: _safe_str(value),
        json_dumps_fn=lambda value, ensure_ascii=True, separators=None: _json_dumps(
            value,
            ensure_ascii=ensure_ascii,
            separators=separators,
        ),
        app_logger=app.logger,
    )

_DOC_PARSE_CFG = {
    'DOC_PARSE_UPLOAD_ROOT': app.config.get('DOC_PARSE_UPLOAD_ROOT'),
    'DOC_PARSE_MAX_WORKERS': app.config.get('DOC_PARSE_MAX_WORKERS'),
    'DOC_PARSE_FILE_CONCURRENCY_PER_BATCH': app.config.get('DOC_PARSE_FILE_CONCURRENCY_PER_BATCH'),
    'DOC_PARSE_MAX_RETRIES': app.config.get('DOC_PARSE_MAX_RETRIES'),
    'DOC_PARSE_AUTO_RETRY_SWEEP': app.config.get('DOC_PARSE_AUTO_RETRY_SWEEP'),
    'DOC_PARSE_MAX_FILE_MB': app.config.get('DOC_PARSE_MAX_FILE_MB'),
    'DOC_PARSE_MAX_FILES_PER_BATCH': app.config.get('DOC_PARSE_MAX_FILES_PER_BATCH'),
    'DOC_AI_REVIEW_MAX_FILES_PER_BATCH': app.config.get('DOC_AI_REVIEW_MAX_FILES_PER_BATCH'),
    'FLASK_MAX_CONTENT_LENGTH_MB': app.config.get('FLASK_MAX_CONTENT_LENGTH_MB'),
    'MINERU_SERVICE_URL': app.config.get('MINERU_SERVICE_URL'),
    'MINERU_TIMEOUT_SEC': app.config.get('MINERU_TIMEOUT_SEC'),
    'DOC_PARSE_PDF_ENGINE': app.config.get('DOC_PARSE_PDF_ENGINE'),
    'DOC_PARSE_OCR_ENABLED': app.config.get('DOC_PARSE_OCR_ENABLED'),
    'DOC_PARSE_OCR_MAX_PAGES': app.config.get('DOC_PARSE_OCR_MAX_PAGES'),
    'DOC_PARSE_IMAGE_AUTO_ORIENT': app.config.get('DOC_PARSE_IMAGE_AUTO_ORIENT'),
    'DOC_PARSE_IMAGE_ORIENT_MODE': app.config.get('DOC_PARSE_IMAGE_ORIENT_MODE'),
    'DOC_PARSE_IMAGE_ORIENT_PROBE_MIN_CHARS': app.config.get('DOC_PARSE_IMAGE_ORIENT_PROBE_MIN_CHARS'),
    'TESSDATA_PREFIX': app.config.get('TESSDATA_PREFIX'),
    'DOC_AI_REVIEW_MAX_WORKERS': app.config.get('DOC_AI_REVIEW_MAX_WORKERS'),
    'DOC_AI_REVIEW_MIN_CONFIDENCE': app.config.get('DOC_AI_REVIEW_MIN_CONFIDENCE'),
    'DOC_AI_REVIEW_TIMEOUT_SEC': app.config.get('DOC_AI_REVIEW_TIMEOUT_SEC'),
    'DOC_AI_REVIEW_MAX_RETRIES': app.config.get('DOC_AI_REVIEW_MAX_RETRIES'),
    'DOC_AI_REVIEW_MAX_TOKENS': app.config.get('DOC_AI_REVIEW_MAX_TOKENS'),
    'DOC_AI_REVIEW_OCR_MAX_CHARS': app.config.get('DOC_AI_REVIEW_OCR_MAX_CHARS'),
    'DOC_AI_REVIEW_OCR_HEADER_CHARS': app.config.get('DOC_AI_REVIEW_OCR_HEADER_CHARS'),
    'DOC_AI_REVIEW_TEMPLATE_PRESERVE_SCORE': app.config.get('DOC_AI_REVIEW_TEMPLATE_PRESERVE_SCORE'),
    'DOC_AI_REVIEW_TEMPLATE_MARGIN': app.config.get('DOC_AI_REVIEW_TEMPLATE_MARGIN'),
    'DOC_AI_REVIEW_MODEL': app.config.get('DOC_AI_REVIEW_MODEL'),
    'TABLE_TYPE_AI_MODEL': TABLE_TYPE_AI_MODEL,
    'TABLE_TYPE_AI_TEMPERATURE': TABLE_TYPE_AI_TEMPERATURE,
    'TABLE_TYPE_AI_API_KEY': TABLE_TYPE_AI_API_KEY,
    'TABLE_TYPE_AI_OPENAI_URL': TABLE_TYPE_AI_OPENAI_URL,
    'DOC_TEMPLATE_MATCH_ENABLED': app.config.get('DOC_TEMPLATE_MATCH_ENABLED'),
    'DOC_TEMPLATE_MATCH_USE_LLM': app.config.get('DOC_TEMPLATE_MATCH_USE_LLM'),
    'DOC_TEMPLATE_MATCH_MIN_CONF': app.config.get('DOC_TEMPLATE_MATCH_MIN_CONF'),
    'DOC_TEMPLATE_MATCH_MIN_MARGIN': app.config.get('DOC_TEMPLATE_MATCH_MIN_MARGIN'),
    'DOC_TEMPLATE_MATCH_ACCEPT_CONF': app.config.get('DOC_TEMPLATE_MATCH_ACCEPT_CONF'),
    'DOC_TEMPLATE_MATCH_OCR_HEAD_CHARS': app.config.get('DOC_TEMPLATE_MATCH_OCR_HEAD_CHARS'),
    'DOC_TEMPLATE_MATCH_HEADER_CHARS': app.config.get('DOC_TEMPLATE_MATCH_HEADER_CHARS'),
    'DOC_TEMPLATE_MATCH_TIMEOUT_SEC': app.config.get('DOC_TEMPLATE_MATCH_TIMEOUT_SEC'),
    'DOC_TEMPLATE_MATCH_MAX_TOKENS': app.config.get('DOC_TEMPLATE_MATCH_MAX_TOKENS'),
    'DOC_TEMPLATE_MATCH_TEMPERATURE': app.config.get('DOC_TEMPLATE_MATCH_TEMPERATURE'),
    'DOC_TEMPLATE_MATCH_MODEL': app.config.get('DOC_TEMPLATE_MATCH_MODEL'),
    'DOC_EXTRACT_HEADER_CHARS': app.config.get('DOC_EXTRACT_HEADER_CHARS'),
}

if _DOC_TEMPLATE_API is None:
    _DOC_TEMPLATE_API = DocTemplateHandler(
        generate_id_fn=generate_id,
        ensure_schema_fn=ensure_doc_parse_schema,
        app_config=_DOC_PARSE_CFG,
    )

if _DOC_PARSE_API is None:
    _DOC_PARSE_API = DocParseHandler(
        generate_id_fn=generate_id,
        ensure_schema_fn=ensure_doc_parse_schema,
        app_config=_DOC_PARSE_CFG,
        log_task_stage_fn=log_task_stage,
        read_task_log_tail_fn=lambda task_type, task_id, tail_lines=300: _read_task_log_tail(task_type, task_id, tail_lines=tail_lines),
        call_openai_chat_fn=lambda messages, timeout_sec=None, temperature=None, extra_payload=None: _call_openai_chat(
            messages, timeout_sec=timeout_sec, temperature=temperature, extra_payload=extra_payload
        ),
        request_task_stop_fn=request_task_stop,
        clear_task_stop_fn=clear_task_stop,
        is_task_stop_requested_fn=is_task_stop_requested,
    )

if _DOC_REVIEW_API is None:
    _DOC_REVIEW_API = DocReviewHandler(
        generate_id_fn=generate_id,
        ensure_schema_fn=ensure_doc_parse_schema,
        app_config=_DOC_PARSE_CFG,
        log_task_stage_fn=log_task_stage,
        read_task_log_tail_fn=lambda task_type, task_id, tail_lines=300: _read_task_log_tail(task_type, task_id, tail_lines=tail_lines),
        call_openai_chat_fn=lambda messages, timeout_sec=None, temperature=None, extra_payload=None: _call_openai_chat(
            messages, timeout_sec=timeout_sec, temperature=temperature, extra_payload=extra_payload
        ),
        clear_task_stop_fn=clear_task_stop,
        is_task_stop_requested_fn=is_task_stop_requested,
        request_task_stop_fn=request_task_stop,
    )


def execute_doc_parse_batch_async(batch_id, retry_failed_only=False):
    if _DOC_PARSE_API is None:
        return
    _DOC_PARSE_API.execute_batch_async(app, batch_id, retry_failed_only=retry_failed_only)


def execute_doc_review_batch_async(review_batch_id):
    if _DOC_REVIEW_API is None:
        return
    _DOC_REVIEW_API.execute_review_async(app, review_batch_id)


register_doc_parse_routes(
    app,
    require_login=require_login,
    require_permission=require_permission,
    ensure_doc_parse_schema=ensure_doc_parse_schema,
    generate_id=generate_id,
    handlers={
        'parse': _DOC_PARSE_API,
        'template': _DOC_TEMPLATE_API,
        'review': _DOC_REVIEW_API,
    },
    execute_doc_parse_batch_async=execute_doc_parse_batch_async,
    execute_doc_review_batch_async=execute_doc_review_batch_async,
)


def _sync_main_ai_agents_from_ai_ask_defaults():
    try:
        with app.app_context():
            if _AI_ASK_API is None:
                return
            ensure_ai_ask_schema()
            ai_assets = _AI_ASK_API._seed_agent_prompt_assets()
        if not isinstance(ai_assets, list):
            return
    except Exception as e:
        app.logger.warning(f'Failed to sync main AI agents: {e}')


_sync_main_ai_agents_from_ai_ask_defaults()

@app.route('/api/v1/sensitive/detections', methods=['GET'])
def get_sensitive_detections():
    return _PROBE_QUERY_API.get_sensitive_detections()

@app.route('/api/v1/sensitive/detections/<detection_id>', methods=['GET'])
def get_sensitive_detection_detail(detection_id):
    return _PROBE_QUERY_API.get_sensitive_detection_detail(detection_id)

@app.route('/api/v1/sensitive/stats', methods=['GET'])
def get_sensitive_stats():
    return _PROBE_QUERY_API.get_sensitive_stats()

@app.route('/api/v1/sensitive/types', methods=['GET'])
def get_sensitive_types():
    return _PROBE_QUERY_API.get_sensitive_types()

@app.route('/api/v1/quality/results', methods=['GET'])
def get_quality_results():
    return _PROBE_QUERY_API.get_quality_results()

@app.route('/api/v1/quality/stats', methods=['GET'])
def get_quality_stats():
    return _PROBE_QUERY_API.get_quality_stats()

@app.route('/api/v1/governance/default-rules', methods=['GET'])
def get_default_rules():
    return _GOVERNANCE_API.get_default_rules()

@app.route('/api/v1/governance/default-rules', methods=['POST'])
def create_default_rule():
    return _GOVERNANCE_API.create_default_rule()

@app.route('/api/v1/governance/default-rules/<rule_code>', methods=['PUT'])
def update_default_rule(rule_code):
    return _GOVERNANCE_API.update_default_rule(rule_code)

@app.route('/api/v1/governance/default-rules/<rule_code>', methods=['DELETE'])
def delete_default_rule(rule_code):
    return _GOVERNANCE_API.delete_default_rule(rule_code)

@app.route('/api/v1/governance/rules', methods=['GET'])
def get_governance_rules():
    return _GOVERNANCE_API.get_governance_rules()

@app.route('/api/v1/governance/rules', methods=['POST'])
def create_governance_rule():
    return _GOVERNANCE_API.create_governance_rule()

@app.route('/api/v1/governance/rules/<rule_id>', methods=['GET'])
def get_governance_rule_detail(rule_id):
    return _GOVERNANCE_API.get_governance_rule_detail(rule_id)

@app.route('/api/v1/governance/rules/<rule_id>', methods=['PUT'])
def update_governance_rule(rule_id):
    return _GOVERNANCE_API.update_governance_rule(rule_id)

@app.route('/api/v1/governance/rules/<rule_id>', methods=['DELETE'])
def delete_governance_rule(rule_id):
    return _GOVERNANCE_API.delete_governance_rule(rule_id)

@app.route('/api/v1/tag-taxonomy/items', methods=['GET'])
def get_tag_taxonomy_items():
    return _TAG_TAXONOMY_API.get_tag_taxonomy_items()

@app.route('/api/v1/tag-taxonomy/tree', methods=['GET'])
def get_tag_taxonomy_tree():
    return _TAG_TAXONOMY_API.get_tag_taxonomy_tree()

@app.route('/api/v1/tag-taxonomy/items', methods=['POST'])
def create_tag_taxonomy_item():
    return _TAG_TAXONOMY_API.create_tag_taxonomy_item()

@app.route('/api/v1/tag-taxonomy/items/<int:item_id>', methods=['PUT'])
def update_tag_taxonomy_item(item_id):
    return _TAG_TAXONOMY_API.update_tag_taxonomy_item(item_id)

@app.route('/api/v1/tag-taxonomy/items/<int:item_id>', methods=['DELETE'])
def delete_tag_taxonomy_item(item_id):
    return _TAG_TAXONOMY_API.delete_tag_taxonomy_item(item_id)

@app.route('/api/v1/tag-taxonomy/summary', methods=['GET'])
def get_tag_taxonomy_summary():
    return _TAG_TAXONOMY_API.get_tag_taxonomy_summary()

@app.route('/api/v1/tag-taxonomy/template', methods=['GET'])
def download_tag_taxonomy_template():
    return _TAG_TAXONOMY_API.download_tag_taxonomy_template()

@app.route('/api/v1/tag-taxonomy/import', methods=['POST'])
def import_tag_taxonomy_items():
    return _TAG_TAXONOMY_API.import_tag_taxonomy_items()

@app.route('/api/v1/fields/search', methods=['GET'])
def search_fields():
    return _SEARCH_DASHBOARD_API.search_fields()

@app.route('/api/v1/search/history', methods=['GET'])
def get_search_history():
    return _SEARCH_DASHBOARD_API.get_search_history()


@app.route('/api/v1/ai-ask/sessions', methods=['GET'])
@require_login
def list_ai_ask_sessions():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_sessions()


@app.route('/api/v1/ai-ask/sessions', methods=['POST'])
@require_login
def create_ai_ask_session():
    ensure_ai_ask_schema()
    return _AI_ASK_API.create_session()


@app.route('/api/v1/ai-ask/sessions/<session_id>', methods=['GET'])
@require_login
def get_ai_ask_session_detail(session_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.get_session_detail(session_id)


@app.route('/api/v1/ai-ask/sessions/<session_id>', methods=['PUT'])
@require_login
def rename_ai_ask_session(session_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.rename_session(session_id)


@app.route('/api/v1/ai-ask/sessions/<session_id>', methods=['DELETE'])
@require_login
def delete_ai_ask_session(session_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.delete_session(session_id)


@app.route('/api/v1/ai-ask/sessions/<session_id>/messages', methods=['POST'])
@require_login
def send_ai_ask_message(session_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.send_message(session_id)


@app.route('/api/v1/ai-ask/sessions/<session_id>/messages/stream', methods=['POST'])
@require_login
def send_ai_ask_message_stream(session_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.stream_message(session_id)


@app.route('/api/v1/ai-ask/sessions/<session_id>/tasks', methods=['GET'])
@require_login
def list_ai_ask_tasks(session_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_tasks(session_id)


@app.route('/api/v1/ai-ask/sessions/<session_id>/results', methods=['GET'])
@require_login
def list_ai_ask_results(session_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_results(session_id)


@app.route('/api/v1/ai-ask/tasks/<task_id>', methods=['GET'])
@require_login
def get_ai_ask_task_detail(task_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.get_task_detail(task_id)


@app.route('/api/v1/ai-ask/skill-runs/<run_ref>', methods=['GET'])
@require_login
def get_ai_ask_skill_run_detail(run_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.get_skill_run_detail(run_ref)


@app.route('/api/v1/ai-ask/skill-artifacts/<artifact_id>', methods=['GET'])
@require_login
def get_ai_ask_skill_artifact_detail(artifact_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.get_skill_artifact_detail(artifact_id)


@app.route('/api/v1/ai-ask/skill-runs/<run_ref>/rerun', methods=['POST'])
@require_login
def rerun_ai_ask_skill_run(run_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.rerun_skill_run(run_ref)


@app.route('/api/v1/ai-ask/tasks/<task_id>/retry', methods=['POST'])
@require_login
def retry_ai_ask_task(task_id):
    ensure_ai_ask_schema()
    return _AI_ASK_API.retry_task(task_id)


@app.route('/api/v1/cursor-agent/config', methods=['GET'])
@require_login
@require_permission('cursor.agent.use')
def get_cursor_agent_config():
    ensure_cursor_agent_schema()
    return _CURSOR_AGENT_API.get_config()


@app.route('/api/v1/cursor-agent/sessions', methods=['GET'])
@require_login
@require_permission('cursor.agent.use')
def list_cursor_agent_sessions():
    ensure_cursor_agent_schema()
    return _CURSOR_AGENT_API.list_sessions()


@app.route('/api/v1/cursor-agent/sessions', methods=['POST'])
@require_login
@require_permission('cursor.agent.use')
def create_cursor_agent_session():
    ensure_cursor_agent_schema()
    return _CURSOR_AGENT_API.create_session()


@app.route('/api/v1/cursor-agent/sessions/<session_id>', methods=['GET'])
@require_login
@require_permission('cursor.agent.use')
def get_cursor_agent_session_detail(session_id):
    ensure_cursor_agent_schema()
    return _CURSOR_AGENT_API.get_session_detail(session_id)


@app.route('/api/v1/cursor-agent/sessions/<session_id>', methods=['PUT'])
@require_login
@require_permission('cursor.agent.use')
def rename_cursor_agent_session(session_id):
    ensure_cursor_agent_schema()
    return _CURSOR_AGENT_API.rename_session(session_id)


@app.route('/api/v1/cursor-agent/sessions/<session_id>', methods=['DELETE'])
@require_login
@require_permission('cursor.agent.use')
def delete_cursor_agent_session(session_id):
    ensure_cursor_agent_schema()
    return _CURSOR_AGENT_API.delete_session(session_id)


@app.route('/api/v1/cursor-agent/sessions/<session_id>/messages/stream', methods=['POST'])
@require_login
@require_permission('cursor.agent.use')
def stream_cursor_agent_message(session_id):
    ensure_cursor_agent_schema()
    return _CURSOR_AGENT_API.stream_message(session_id)


@app.route('/api/v1/cursor-agent/runs/<run_id>', methods=['GET'])
@require_login
@require_permission('cursor.agent.use')
def get_cursor_agent_run_detail(run_id):
    ensure_cursor_agent_schema()
    return _CURSOR_AGENT_API.get_run_detail(run_id)


@app.route('/api/v1/cursor-agent/runs/<run_id>/cancel', methods=['POST'])
@require_login
@require_permission('cursor.agent.use')
def cancel_cursor_agent_run(run_id):
    ensure_cursor_agent_schema()
    return _CURSOR_AGENT_API.cancel_run(run_id)


@app.route('/api/v1/ai-ask/skills', methods=['GET'])
@require_login
def list_ai_ask_skills():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_skills()


@app.route('/api/v1/ai-ask/skills/<skill_ref>', methods=['GET'])
@require_login
def get_ai_ask_skill_detail(skill_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.get_skill_detail(skill_ref)


@app.route('/api/v1/ai-ask/skills/<skill_ref>', methods=['PUT'])
@require_login
def update_ai_ask_skill(skill_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.update_skill(skill_ref)


@app.route('/api/v1/ai-ask/skills/<skill_ref>/steps', methods=['GET'])
@require_login
def list_ai_ask_skill_steps(skill_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_skill_steps(skill_ref)


@app.route('/api/v1/ai-ask/skills/<skill_ref>/steps/<step_code>', methods=['PUT'])
@require_login
def update_ai_ask_skill_step(skill_ref, step_code):
    ensure_ai_ask_schema()
    return _AI_ASK_API.update_skill_step(skill_ref, step_code)


@app.route('/api/v1/ai-ask/agent-prompts/inventory', methods=['GET'])
@require_login
def ai_ask_agent_prompt_inventory():
    ensure_ai_ask_schema()
    return _AI_ASK_API.agent_prompt_inventory()


@app.route('/api/v1/ai-ask/agent-prompts', methods=['GET'])
@require_login
def list_ai_ask_agent_prompts():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_agent_prompt_assets()


@app.route('/api/v1/ai-ask/agent-prompts/publish-records', methods=['GET'])
@require_login
def list_ai_ask_agent_prompt_publish_records():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_agent_prompt_publish_records()


@app.route('/api/v1/ai-ask/agent-prompts/test-logs', methods=['GET'])
@require_login
def list_ai_ask_agent_prompt_test_logs():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_agent_prompt_test_logs()


@app.route('/api/v1/ai-ask/agent-prompts/invocation-logs', methods=['GET'])
@require_login
def list_ai_ask_agent_prompt_invocation_logs():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_agent_prompt_invocation_logs()


@app.route('/api/v1/ai-ask/agent-prompts/<asset_ref>', methods=['GET'])
@require_login
def get_ai_ask_agent_prompt_detail(asset_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.get_agent_prompt_asset_detail(asset_ref)


@app.route('/api/v1/ai-ask/agent-prompts/<asset_ref>', methods=['PUT'])
@require_login
def update_ai_ask_agent_prompt_detail(asset_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.update_agent_prompt_asset(asset_ref)


@app.route('/api/v1/ai-ask/agent-prompts/<asset_ref>/test', methods=['POST'])
@require_login
def test_ai_ask_agent_prompt(asset_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.test_agent_prompt_asset(asset_ref)


@app.route('/api/v1/ai-ask/agent-prompts/<asset_ref>/publish', methods=['POST'])
@require_login
def publish_ai_ask_agent_prompt(asset_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.publish_agent_prompt_asset(asset_ref)


@app.route('/api/v1/ai-ask/agent-prompts/<asset_ref>/publish-records', methods=['GET'])
@require_login
def list_ai_ask_agent_prompt_publish_records_by_asset(asset_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_agent_prompt_publish_records(asset_ref=asset_ref)


@app.route('/api/v1/ai-ask/agent-prompts/<asset_ref>/test-logs', methods=['GET'])
@require_login
def list_ai_ask_agent_prompt_test_logs_by_asset(asset_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_agent_prompt_test_logs(asset_ref=asset_ref)


@app.route('/api/v1/ai-ask/agent-prompts/<asset_ref>/invocation-logs', methods=['GET'])
@require_login
def list_ai_ask_agent_prompt_invocation_logs_by_asset(asset_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_agent_prompt_invocation_logs(asset_ref=asset_ref)


@app.route('/api/v1/ai-ask/providers', methods=['GET'])
@require_login
def list_ai_ask_providers():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_agent_providers()


@app.route('/api/v1/ai-ask/providers/<provider_ref>', methods=['PUT'])
@require_login
def update_ai_ask_provider(provider_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.update_agent_provider(provider_ref)


@app.route('/api/v1/ai-ask/providers/<provider_ref>/test', methods=['POST'])
@require_login
def test_ai_ask_provider(provider_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.test_agent_provider(provider_ref)


@app.route('/api/v1/ai-ask/skill-bindings', methods=['GET'])
@require_login
def list_ai_ask_skill_bindings():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_skill_provider_bindings()


@app.route('/api/v1/ai-ask/skill-bindings/<skill_ref>', methods=['PUT'])
@require_login
def update_ai_ask_skill_binding(skill_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.update_skill_provider_binding(skill_ref)


@app.route('/api/v1/ai-ask/skill-bindings/<skill_ref>/publish', methods=['POST'])
@require_login
def publish_ai_ask_skill_binding(skill_ref):
    ensure_ai_ask_schema()
    return _AI_ASK_API.publish_skill_provider_binding(skill_ref)


@app.route('/api/v1/ai-ask/provider-invocations', methods=['GET'])
@require_login
def list_ai_ask_provider_invocations():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_provider_invocation_logs()


@app.route('/api/v1/ai-ask/config-releases', methods=['GET'])
@require_login
def list_ai_ask_config_releases():
    ensure_ai_ask_schema()
    return _AI_ASK_API.list_config_releases()


@app.route('/api/v1/ai-ask/history/overview', methods=['GET'])
@require_login
def ai_ask_history_overview():
    ensure_ai_ask_schema()
    return _AI_ASK_API.history_overview()


@app.route('/api/v1/ai-ask/graphs/overview', methods=['GET'])
@require_login
def ai_ask_graphs_overview():
    ensure_ai_ask_schema()
    return _AI_ASK_API.graphs_overview()


@app.route('/api/v1/ai-ask/graphs/view', methods=['GET'])
@require_login
def ai_ask_graphs_view():
    ensure_ai_ask_schema()
    return _AI_ASK_API.graphs_view()


@app.route('/api/v1/ai-ask/graphs/node-detail', methods=['GET'])
@require_login
def ai_ask_graphs_node_detail():
    ensure_ai_ask_schema()
    return _AI_ASK_API.graphs_node_detail()


@app.route('/api/v1/ai-ask/graphs/path', methods=['GET'])
@require_login
def ai_ask_graphs_path():
    ensure_ai_ask_schema()
    return _AI_ASK_API.graphs_path()


@app.route('/api/v1/ai-ask/sessions/<session_id>/attachments', methods=['POST'])
@require_login
def ai_ask_bind_attachment(session_id):
    ensure_ai_ask_schema()
    payload = request.get_json() or {}
    file_path = _safe_str(payload.get('file_path'))
    if not file_path:
        return jsonify({'code': 400, 'message': 'file_path is required'}), 400
    return jsonify({
        'code': 200,
        'message': 'success',
        'data': {
            'session_id': session_id,
            'file_path': file_path
        }
    })

@app.route('/api/v1/dashboard/overview', methods=['GET'])
def get_dashboard_overview():
    return _SEARCH_DASHBOARD_API.get_dashboard_overview()

@app.route('/api/v1/dashboard/recent_activities', methods=['GET'])
def get_recent_activities():
    return _SEARCH_DASHBOARD_API.get_recent_activities()

@app.route('/api/v1/probe/tasks', methods=['GET'])
def get_probe_tasks():
    return _PROBE_TASK_API.get_probe_tasks()

@app.route('/api/v1/probe/tasks', methods=['POST'])
def create_probe_task():
    return _PROBE_TASK_API.create_probe_task()

@app.route('/api/v1/probe/tasks/<task_id>', methods=['GET'])
def get_probe_task_detail(task_id):
    return _PROBE_TASK_API.get_probe_task_detail(task_id)

@app.route('/api/v1/probe/tasks/<task_id>', methods=['DELETE'])
def delete_probe_task(task_id):
    return _PROBE_TASK_API.delete_probe_task(task_id)

@app.route('/api/v1/probe/tasks/<task_id>/retry', methods=['POST'])
def retry_probe_task(task_id):
    return _PROBE_TASK_API.retry_probe_task(task_id)

@app.route('/api/v1/probe/tasks/<task_id>/stop', methods=['POST'])
def stop_probe_task(task_id):
    return _PROBE_TASK_API.stop_probe_task(task_id)

def execute_probe_task_async(task_id):
    import threading

    def run_task():
        with app.app_context():
            task = ProbeTask.query.get(task_id)
            if not task:
                log_task_stage(task_id, 'unknown', 'TASK_NOT_FOUND', 'ProbeTask not found', 'WARN')
                return

            task_type = _safe_str(task.task_type) or 'unknown'
            connector = None
            try:
                clear_task_stop(task.task_id)
                task.status = 'RUNNING'
                task.start_time = beijing_now()
                db.session.commit()
                log_task_stage(task_id, task_type, 'TASK_START', 'task execution started')

                source = DataSource.query.get(task.source_id)
                if not source:
                    raise Exception('DataSource not found')

                config = {
                    'source_type': source.source_type,
                    'host': source.host,
                    'port': source.port,
                    'username': source.username,
                    'password': source.password,
                    'database': source.database,
                    'file_path': source.file_path
                }

                connector = DataSourceConnector(config)
                connector.connect()
                log_task_stage(task_id, task_type, 'CONNECT_OK', 'data source connected')

                engine = DataProbeEngine(connector)
                log_task_stage(task_id, task_type, 'ENGINE_READY', 'probe engine created')

                results = []

                if task.task_type == 'quality':
                    log_task_stage(task_id, task_type, 'QUALITY_START', 'quality probe started')
                    if task.table_id:
                        table = DataSourceTable.query.get(task.table_id)
                        if table:
                            log_task_stage(task_id, task_type, 'TABLE_START', f"{table.schema_name}.{table.table_name}")
                            quality_results = engine.probe_table_quality(table.schema_name, table.table_name)

                            for idx, result in enumerate(quality_results or []):
                                if is_task_stop_requested(task_id):
                                    raise RuntimeError('Task stopped by user')
                                safe_result = _json_safe(result)
                                field = DataSourceField.query.filter_by(
                                    table_id=task.table_id,
                                    field_name=safe_result['field_name']
                                ).first()

                                quality_record = DataQualityResult(
                                    result_id=generate_id('QR'),
                                    source_id=task.source_id,
                                    table_id=task.table_id,
                                    field_id=field.field_id if field else None,
                                    check_type='COMPLETENESS',
                                    check_result=_json_dumps(safe_result),
                                    total_count=safe_result.get('total_count'),
                                    null_count=safe_result.get('null_count'),
                                    unique_count=safe_result.get('unique_count'),
                                    duplicate_count=safe_result.get('duplicate_count'),
                                    completeness_rate=safe_result.get('completeness_rate'),
                                    uniqueness_rate=safe_result.get('uniqueness_rate'),
                                    sample_data=_json_dumps(safe_result.get('sample_values', []))
                                )
                                db.session.add(quality_record)
                                db.session.commit()

                                safe_result['field_name_cn'] = field.field_name_cn if field else None
                                safe_result['data_type'] = field.data_type if field else None
                                results.append(safe_result)
                                if idx == 0 or (idx + 1) % 50 == 0 or (idx + 1) == len(quality_results):
                                    log_task_stage(task_id, task_type, 'QUALITY_PROGRESS', f"{idx+1}/{len(quality_results)}")
                    else:
                        tables = DataSourceTable.query.filter_by(source_id=task.source_id).all()
                        for t_idx, table in enumerate(tables or []):
                            if is_task_stop_requested(task_id):
                                raise RuntimeError('Task stopped by user')
                            if t_idx == 0 or (t_idx + 1) % 10 == 0 or (t_idx + 1) == len(tables):
                                log_task_stage(task_id, task_type, 'TABLE_PROGRESS', f"{t_idx+1}/{len(tables)}")
                            table_results = engine.probe_table_quality(table.schema_name, table.table_name)
                            for result in table_results:
                                safe_result = _json_safe(result)
                                field = DataSourceField.query.filter_by(
                                    table_id=table.table_id,
                                    field_name=safe_result['field_name']
                                ).first()

                                quality_record = DataQualityResult(
                                    result_id=generate_id('QR'),
                                    source_id=task.source_id,
                                    table_id=table.table_id,
                                    field_id=field.field_id if field else None,
                                    table_name=safe_result.get('table_name'),
                                    field_name=safe_result.get('field_name'),
                                    field_name_cn=field.field_name_cn if field else None,
                                    check_type='COMPLETENESS',
                                    check_result=_json_dumps(safe_result),
                                    total_count=safe_result.get('total_count'),
                                    null_count=safe_result.get('null_count'),
                                    unique_count=safe_result.get('unique_count'),
                                    duplicate_count=safe_result.get('duplicate_count'),
                                    completeness_rate=safe_result.get('completeness_rate'),
                                    uniqueness_rate=safe_result.get('uniqueness_rate'),
                                    sample_data=_json_dumps(safe_result.get('sample_values', []))
                                )
                                db.session.add(quality_record)
                                safe_result['field_name_cn'] = field.field_name_cn if field else None
                                safe_result['data_type'] = field.data_type if field else None
                                results.append(safe_result)
                    log_task_stage(task_id, task_type, 'QUALITY_DONE', f"processed_fields={len(results)}")

                elif task.task_type == 'sensitive':
                    log_task_stage(task_id, task_type, 'SENSITIVE_START', 'sensitive probe started')
                    if task.table_id:
                        table = DataSourceTable.query.get(task.table_id)
                        if table:
                            log_task_stage(task_id, task_type, 'TABLE_START', f"{table.schema_name}.{table.table_name}")
                            sensitive_results = engine.probe_all_sensitive_fields(table.schema_name, table.table_name)

                            for idx, result in enumerate(sensitive_results or []):
                                if is_task_stop_requested(task_id):
                                    raise RuntimeError('Task stopped by user')
                                safe_result = _json_safe(result)
                                field = DataSourceField.query.filter_by(
                                    table_id=task.table_id,
                                    field_name=safe_result['field_name']
                                ).first()
                                dimension_details = safe_result.get('dimension_details', {}) or {}

                                detection = SensitiveFieldDetection(
                                    detection_id=generate_id('SD'),
                                    source_id=task.source_id,
                                    table_id=task.table_id,
                                    field_id=field.field_id if field else None,
                                    field_name=safe_result['field_name'],
                                    table_name=safe_result.get('table_name'),
                                    sensitive_type=safe_result.get('type_name') or safe_result['sensitive_type'],
                                    sensitive_level=safe_result['sensitive_level'],
                                    level_name=safe_result.get('level_name'),
                                    total_score=safe_result.get('total_score', 0),
                                    result_type=safe_result.get('result_type'),
                                    match_degree=safe_result.get('match_degree'),
                                    dimension_scores=_json_dumps(safe_result.get('dimension_scores', {})),
                                    detection_rule=_json_dumps(dimension_details),
                                    match_count=dimension_details.get('D3', {}).get('valid_count', 0),
                                    total_count=dimension_details.get('D3', {}).get('total_count', 0),
                                    match_rate=dimension_details.get('D3', {}).get('match_rate', 0),
                                    sample_values=_json_dumps(dimension_details.get('D3', {}).get('sample_values', []))
                                )
                                db.session.add(detection)
                                db.session.commit()

                                if idx == 0 or (idx + 1) % 20 == 0 or (idx + 1) == len(sensitive_results):
                                    log_task_stage(task_id, task_type, 'SENSITIVE_PROGRESS', f"{idx+1}/{len(sensitive_results)}")

                            log_task_stage(task_id, task_type, 'SENSITIVE_TABLE_DONE', f"hits={len(sensitive_results)}")
                    else:
                        tables = DataSourceTable.query.filter_by(source_id=task.source_id).all()
                        for t_idx, table in enumerate(tables or []):
                            if is_task_stop_requested(task_id):
                                raise RuntimeError('Task stopped by user')
                            if t_idx == 0 or (t_idx + 1) % 10 == 0 or (t_idx + 1) == len(tables):
                                log_task_stage(task_id, task_type, 'TABLE_PROGRESS', f"{t_idx+1}/{len(tables)}")
                            table_results = engine.probe_all_sensitive_fields(table.schema_name, table.table_name)
                            results.extend(table_results)
                    log_task_stage(task_id, task_type, 'SENSITIVE_DONE', f"processed_fields={len(results)}")

                if connector:
                    connector.disconnect()
                    connector = None
                log_task_stage(task_id, task_type, 'DISCONNECT_OK', 'data source disconnected')

                task.results = _json_dumps(results)
                task.status = 'SUCCESS'
                task.end_time = beijing_now()
                task.duration = (task.end_time - task.start_time).total_seconds()
                db.session.commit()
                clear_task_stop(task.task_id)
                log_task_stage(task_id, task_type, 'TASK_SUCCESS', f"duration={task.duration:.3f}s")

            except Exception as e:
                is_stop = 'stopped by user' in _safe_str(e).lower() or is_task_stop_requested(task_id)
                db.session.rollback()
                task.status = 'FAILED'
                task.error_message = str(e)
                task.end_time = beijing_now()
                if task.start_time:
                    task.duration = (task.end_time - task.start_time).total_seconds()
                if is_stop:
                    task.status = 'STOPPED'
                    task.error_message = 'Task stopped by user'
                db.session.commit()
                clear_task_stop(task.task_id)
                log_task_stage(task_id, task_type, 'TASK_STOPPED' if is_stop else 'TASK_FAILED', str(e), 'WARN' if is_stop else 'ERROR')
            finally:
                if connector:
                    try:
                        connector.disconnect()
                        log_task_stage(task_id, task_type, 'DISCONNECT_OK', 'data source disconnected')
                    except Exception as disconnect_err:
                        log_task_stage(task_id, task_type, 'DISCONNECT_FAIL', str(disconnect_err), 'WARN')

    thread = threading.Thread(target=run_task)
    thread.daemon = True
    thread.start()
@app.route('/api/v1/code-field/probe-tasks', methods=['GET'])
def get_code_field_probe_tasks():
    return _CODE_FIELD_TASK_API.get_code_field_probe_tasks()

@app.route('/api/v1/code-field/probe-tasks', methods=['POST'])
def create_code_field_probe_task():
    return _CODE_FIELD_TASK_API.create_code_field_probe_task()

@app.route('/api/v1/code-field/probe-tasks/<task_id>', methods=['GET'])
def get_code_field_probe_task_detail(task_id):
    return _CODE_FIELD_TASK_API.get_code_field_probe_task_detail(task_id)

@app.route('/api/v1/code-field/probe-tasks/<task_id>', methods=['DELETE'])
def delete_code_field_probe_task(task_id):
    return _CODE_FIELD_TASK_API.delete_code_field_probe_task(task_id)

@app.route('/api/v1/code-field/probe-tasks/<task_id>/retry', methods=['POST'])
def retry_code_field_probe_task(task_id):
    return _CODE_FIELD_TASK_API.retry_code_field_probe_task(task_id)

@app.route('/api/v1/code-field/ai-backfill/tasks', methods=['POST'])
def create_code_field_ai_backfill_task():
    return _CODE_FIELD_TASK_API.create_code_field_ai_backfill_task()

@app.route('/api/v1/code-field/distinct-sync/tasks', methods=['POST'])
def create_code_field_distinct_sync_task():
    ensure_datasource_field_distinct_schema()
    return _CODE_FIELD_TASK_API.create_code_field_distinct_sync_task()

@app.route('/api/v1/code-field/distinct-sync/tasks/<task_id>', methods=['GET'])
def get_code_field_distinct_sync_task_detail(task_id):
    return _CODE_FIELD_TASK_API.get_code_field_distinct_sync_task_detail(task_id)

def _contains_cjk(text_value):
    return bool(re.search(r'[\u4e00-\u9fff]', _safe_str(text_value)))


def _split_identifier_tokens(text_value):
    raw = _safe_str(text_value)
    if not raw:
        return []
    # Split camelCase/PascalCase before splitting by common separators.
    camel_spaced = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', raw)
    parts = re.split(r'[\s_\-./:]+', camel_spaced)
    tokens = []
    for part in parts:
        token = _safe_str(part).lower()
        if not token:
            continue
        token = re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '', token)
        if not token:
            continue
        tokens.append(token)
    return tokens


def _to_pinyin_variants(text_value):
    text = _safe_str(text_value)
    if not text:
        return '', ''
    if _lazy_pinyin is None:
        return '', ''
    try:
        syllables = [seg.lower() for seg in _lazy_pinyin(text, errors='ignore') if _safe_str(seg)]
    except Exception:
        return '', ''
    if not syllables:
        return '', ''
    full = ''.join(syllables)
    initials = ''.join(seg[0] for seg in syllables if seg)
    return full, initials


def _build_text_variants(text_value, max_items=12):
    text = _safe_str(text_value)
    if not text:
        return []
    variants = []

    def push(token):
        value = _safe_str(token).lower()
        if not value:
            return
        if value in variants:
            return
        variants.append(value)

    push(text)
    compact = re.sub(r'[\s_\-./:]+', '', text.lower())
    if compact and compact != text.lower():
        push(compact)

    split_tokens = _split_identifier_tokens(text)
    for token in split_tokens:
        push(token)
    if split_tokens:
        push(''.join(split_tokens))
        if len(split_tokens) >= 2:
            push(''.join(seg[0] for seg in split_tokens if seg))

    if _contains_cjk(text):
        py_full, py_initials = _to_pinyin_variants(text)
        push(py_full)
        push(py_initials)
    if len(variants) > int(max_items or 12):
        return variants[: int(max_items or 12)]
    return variants


def _collect_lifecycle_field_name_pairs(field_rows=None, metrics_context=None, analysis_input=None, max_items=400):
    rows = []
    seen = set()

    def add_pair(en_name, cn_name=''):
        en_value = _safe_str(en_name)
        cn_value = _safe_str(cn_name)
        key = (en_value.lower(), cn_value.lower())
        if not en_value and not cn_value:
            return
        if key in seen:
            return
        seen.add(key)
        rows.append((en_value, cn_value))
        return len(rows) >= int(max_items or 400)

    for field in (field_rows or []):
        if add_pair(getattr(field, 'field_name', ''), getattr(field, 'field_name_cn', '')):
            return rows

    metrics = metrics_context if isinstance(metrics_context, dict) else {}
    for item in (metrics.get('quality', {}).get('low_field_samples') if isinstance(metrics.get('quality', {}), dict) else []):
        if isinstance(item, dict) and add_pair(item.get('field_name'), ''):
            return rows
    for item in (metrics.get('quality', {}).get('best_field_samples') if isinstance(metrics.get('quality', {}), dict) else []):
        if isinstance(item, dict) and add_pair(item.get('field_name'), ''):
            return rows
    for item in (metrics.get('sensitive', {}).get('top_findings') if isinstance(metrics.get('sensitive', {}), dict) else []):
        if isinstance(item, dict) and add_pair(item.get('field_name'), ''):
            return rows
    for item in (metrics.get('code', {}).get('top_field_details') if isinstance(metrics.get('code', {}), dict) else []):
        if isinstance(item, dict) and add_pair(item.get('field_name'), ''):
            return rows

    snapshot = analysis_input if isinstance(analysis_input, dict) else {}
    for item in snapshot.get('field_distinct_samples', []) if isinstance(snapshot.get('field_distinct_samples'), list) else []:
        if isinstance(item, dict) and add_pair(item.get('field_name'), ''):
            return rows

    return rows


def _build_lifecycle_name_context(table_name, table_name_cn, field_name_pairs=None, max_field_tokens=900):
    table_candidates = []
    for token in _build_text_variants(table_name, max_items=16) + _build_text_variants(table_name_cn, max_items=16):
        if token and token not in table_candidates:
            table_candidates.append(token)

    field_candidates = []
    for en_name, cn_name in (field_name_pairs or []):
        for token in _build_text_variants(en_name, max_items=10) + _build_text_variants(cn_name, max_items=10):
            if not token:
                continue
            if token in field_candidates:
                continue
            field_candidates.append(token)
            if len(field_candidates) >= int(max_field_tokens or 900):
                break
        if len(field_candidates) >= int(max_field_tokens or 900):
            break

    return {
        'table_name_candidates': table_candidates[:80],
        'field_name_candidates': field_candidates[: int(max_field_tokens or 900)]
    }


def _is_ascii_keyword(text_value):
    return bool(re.fullmatch(r'[a-z0-9_]+', _safe_str(text_value).lower()))


def _token_hit_in_blob(token, blob):
    text_token = _safe_str(token).lower()
    text_blob = _safe_str(blob).lower()
    if not text_token or not text_blob:
        return False
    if len(text_token) < 2:
        return False
    if _is_ascii_keyword(text_token):
        if len(text_token) <= 2:
            return False
        pattern = rf'(?<![a-z0-9]){re.escape(text_token)}(?![a-z0-9])'
        return bool(re.search(pattern, text_blob))
    return text_token in text_blob

def _match_token_variants(value):
    token = _safe_str(value)
    if not token:
        return set()

    variants = {token, token.lower()}

    if re.fullmatch(r'[+-]?\d+(\.0+)?', token):
        try:
            normalized_num = str(int(float(token)))
            variants.add(normalized_num)
        except Exception:
            pass

    if re.fullmatch(r'\d+', token):
        variants.add(token.lstrip('0') or '0')

    return {v for v in variants if v}

def _calculate_match_level(match_rate_percent):
    if match_rate_percent >= 80:
        return '高'
    if match_rate_percent >= 50:
        return '中'
    if match_rate_percent >= 20:
        return '低'
    return '无'

def _coerce_match_rate(match_rate):
    if isinstance(match_rate, (int, float)):
        return round(float(match_rate), 2)

    match_rate_str = _safe_str(match_rate)
    if not match_rate_str:
        return 0.0

    if match_rate_str.endswith('%'):
        match_rate_str = match_rate_str[:-1]

    try:
        return round(float(match_rate_str), 2)
    except Exception:
        return 0.0

def _normalize_standard_code_match(match_info):
    if not isinstance(match_info, dict):
        return None

    ai_semantic_raw = match_info.get('ai_semantic_check') if isinstance(match_info.get('ai_semantic_check'), dict) else {}
    ai_semantic_check = {
        'status': _safe_str(ai_semantic_raw.get('status') or 'SKIPPED').upper() or 'SKIPPED',
        'verdict': _safe_str(ai_semantic_raw.get('verdict')).upper(),
        'confidence': _to_confidence_or_none(ai_semantic_raw.get('confidence')),
        'reason': _safe_str(ai_semantic_raw.get('reason')),
        'evidence': _normalize_string_list(ai_semantic_raw.get('evidence'))[:8]
    }

    match_rate = _coerce_match_rate(match_info.get('match_rate'))
    matched_table = _safe_str(match_info.get('matched_table'))
    if matched_table.lower() in ('null', '-'):
        matched_table = ''

    matched = bool(match_info.get('matched'))
    if match_rate > 0 and matched_table:
        matched = True
    if not matched:
        match_rate = 0.0
        matched_table = ''

    semantic_rejected = (
        ai_semantic_check.get('verdict') == 'REJECTED'
        and (ai_semantic_check.get('confidence') is not None)
        and float(ai_semantic_check.get('confidence')) >= float(STANDARD_MATCH_AI_RECHECK_MIN_CONF)
    )
    if semantic_rejected:
        matched = False
        match_rate = 0.0
        matched_table = ''

    normalized = {
        'matched': matched,
        'match_rate': match_rate,
        'match_level': _safe_str(match_info.get('match_level')) if matched else '无',
        'matched_table': matched_table if matched else None,
        'matched_table_id': match_info.get('matched_table_id'),
        'matched_count': int(match_info.get('matched_count') or 0),
        'standard_code_count': int(match_info.get('standard_code_count') or match_info.get('total_samples') or 0),
        'field_distinct_count': int(match_info.get('field_distinct_count') or 0),
        'denominator_count': int(match_info.get('denominator_count') or 0),
        'total_samples': int(match_info.get('total_samples') or 0),
        'details': match_info.get('details') if isinstance(match_info.get('details'), list) else [],
        'ai_semantic_check': ai_semantic_check
    }

    if not normalized['match_level']:
        normalized['match_level'] = _calculate_match_level(normalized['match_rate']) if matched else '无'
    if normalized['denominator_count'] <= 0:
        normalized['denominator_count'] = max(
            normalized['standard_code_count'],
            normalized['field_distinct_count']
        )
    if normalized['total_samples'] == 0 and normalized['standard_code_count'] > 0:
        normalized['total_samples'] = normalized['denominator_count'] or normalized['standard_code_count']

    return normalized

def _build_standard_code_lookup():
    ensure_standard_code_items_schema()
    lookup = []
    code_tables = StandardCodeInfo.query.filter_by(is_enabled=True).all()

    for table in code_tables:
        items = StandardCodeItem.query.filter_by(
            code_table_id=table.code_table_id,
            is_enabled=True
        ).all()
        if not items:
            continue

        value_map = {}
        name_map = {}

        for item in items:
            code_value = _safe_str(item.code_value)
            code_name = _safe_str(item.code_name)

            for variant in _match_token_variants(code_value):
                if variant not in value_map:
                    value_map[variant] = code_value

            for variant in _match_token_variants(code_name):
                if variant not in name_map:
                    name_map[variant] = code_value

        lookup.append({
            'table_id': table.code_table_id,
            'table_name': table.code_name,
            'value_map': value_map,
            'name_map': name_map
        })

    return lookup

def _normalize_enum_values_for_match(enum_values):
    normalized = []
    for enum_val in enum_values or []:
        if isinstance(enum_val, dict):
            enum_value = _safe_str(enum_val.get('enum_value'))
            value_count = enum_val.get('value_count', 0)
        else:
            enum_value = _safe_str(enum_val)
            value_count = 1

        if not enum_value:
            continue
        try:
            value_count = int(value_count)
        except Exception:
            value_count = 0
        if value_count <= 0:
            value_count = 1

        normalized.append({
            'enum_value': enum_value,
            'value_count': value_count
        })

    return normalized

def _calculate_standard_code_match(enum_values, standard_code_lookup):
    normalized_enum_values = _normalize_enum_values_for_match(enum_values)
    field_distinct_values = {v['enum_value'] for v in normalized_enum_values if _safe_str(v.get('enum_value'))}
    if not field_distinct_values or not standard_code_lookup:
        return {
            'matched': False,
            'match_rate': 0.0,
            'match_level': '无',
            'matched_table': None,
            'matched_table_id': None,
            'matched_count': 0,
            'standard_code_count': 0,
            'field_distinct_count': 0,
            'denominator_count': 0,
            'total_samples': 0,
            'details': []
        }

    best_match = {
        'matched': False,
        'match_rate': 0.0,
        'match_level': '无',
        'matched_table': None,
        'matched_table_id': None,
        'matched_count': 0,
        'standard_code_count': 0,
        'field_distinct_count': len(field_distinct_values),
        'denominator_count': 0,
        'total_samples': 0,
        'details': []
    }

    for table in standard_code_lookup:
        standard_code_values = {v for v in table.get('value_map', {}).keys() if _safe_str(v)}
        standard_code_count = len(standard_code_values)
        if standard_code_count <= 0:
            continue

        intersection_values = field_distinct_values.intersection(standard_code_values)
        matched_count = len(intersection_values)
        denominator_count = max(standard_code_count, len(field_distinct_values))
        match_rate = round((matched_count / denominator_count) * 100, 2) if denominator_count > 0 else 0.0
        is_better = match_rate > best_match['match_rate']
        if not is_better and match_rate == best_match['match_rate']:
            is_better = matched_count > best_match['matched_count']

        if is_better:
            best_match = {
                'matched': matched_count > 0,
                'match_rate': match_rate,
                'match_level': _calculate_match_level(match_rate),
                'matched_table': table['table_name'] if matched_count > 0 else None,
                'matched_table_id': table['table_id'] if matched_count > 0 else None,
                'matched_count': matched_count,
                'standard_code_count': standard_code_count,
                'field_distinct_count': len(field_distinct_values),
                'denominator_count': denominator_count,
                'total_samples': denominator_count,
                'details': [
                    {
                        'enum_value': value,
                        'matched_code': value,
                        'match_type': 'value'
                    }
                    for value in sorted(intersection_values)[:50]
                ]
            }

    return best_match

def _collect_standard_match_sample_values(enum_values, enum_samples, max_items=20):
    values = []
    seen = set()
    for source in (enum_values or []):
        token = _safe_str(source.get('enum_value') if isinstance(source, dict) else source)
        if not token:
            continue
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        values.append(token)
        if len(values) >= int(max_items or 20):
            return values
    for source in (enum_samples or []):
        token = _safe_str(source.get('enum_value') if isinstance(source, dict) else source)
        if not token:
            continue
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        values.append(token)
        if len(values) >= int(max_items or 20):
            return values
    return values

def _evaluate_standard_match_ai_recheck_trigger(match_info, sample_values, probe_result=None):
    if not STANDARD_MATCH_AI_RECHECK_ENABLED:
        return {'should_run': False, 'reason': 'AI_RECHECK_DISABLED'}
    normalized = _normalize_standard_code_match(match_info)
    if not isinstance(normalized, dict):
        return {'should_run': False, 'reason': 'INVALID_STANDARD_MATCH'}
    probe = _safe_str(probe_result).upper()
    if probe not in ('CODE_FIELD', 'SUSPECT_CODE_FIELD'):
        return {'should_run': False, 'reason': 'PROBE_RESULT_FILTERED', 'probe_result': probe}
    if not bool(normalized.get('matched')):
        return {'should_run': False, 'reason': 'NOT_MATCHED'}
    match_rate = float(normalized.get('match_rate') or 0)
    min_rate = float(STANDARD_MATCH_AI_RECHECK_MIN_RATE)
    if match_rate < min_rate:
        return {'should_run': False, 'reason': 'MATCH_RATE_LOW', 'match_rate': match_rate, 'min_rate': min_rate}
    return {
        'should_run': True,
        'reason': 'MATCH_RATE_HIT',
        'match_rate': match_rate,
        'min_rate': min_rate,
        'sample_count': len([x for x in (sample_values or []) if _safe_str(x)])
    }


def _should_run_standard_match_ai_recheck(match_info, sample_values, probe_result=None):
    return bool(_evaluate_standard_match_ai_recheck_trigger(match_info, sample_values, probe_result=probe_result).get('should_run'))

def _normalize_semantic_recheck_verdict(value):
    raw = _safe_str(value).strip()
    if not raw:
        return ''
    norm = raw.upper().replace('-', '_').replace(' ', '_')

    direct = {
        'CONFIRMED': 'CONFIRMED',
        'REJECTED': 'REJECTED',
        'UNCERTAIN': 'UNCERTAIN',
    }
    if norm in direct:
        return direct[norm]

    alias_map = {
        'CONFIRM': 'CONFIRMED',
        'MATCH': 'CONFIRMED',
        'MATCHED': 'CONFIRMED',
        'TRUE': 'CONFIRMED',
        'YES': 'CONFIRMED',
        'PASS': 'CONFIRMED',
        'ACCEPT': 'CONFIRMED',
        'REJECT': 'REJECTED',
        'NO': 'REJECTED',
        'FALSE': 'REJECTED',
        'MISMATCH': 'REJECTED',
        'NOT_MATCH': 'REJECTED',
        'DENY': 'REJECTED',
        'UNKNOWN': 'UNCERTAIN',
        'UNSURE': 'UNCERTAIN',
        'MAYBE': 'UNCERTAIN',
        'PARTIAL': 'UNCERTAIN',
    }
    if norm in alias_map:
        return alias_map[norm]

    raw_lower = raw.lower()
    zh_alias = {
        '一致': 'CONFIRMED',
        '匹配': 'CONFIRMED',
        '确认': 'CONFIRMED',
        '是': 'CONFIRMED',
        '通过': 'CONFIRMED',
        '不一致': 'REJECTED',
        '不匹配': 'REJECTED',
        '否': 'REJECTED',
        '拒绝': 'REJECTED',
        '无关': 'REJECTED',
        '不确定': 'UNCERTAIN',
        '未知': 'UNCERTAIN',
        '待确认': 'UNCERTAIN',
        '存疑': 'UNCERTAIN',
    }
    if raw_lower in zh_alias:
        return zh_alias[raw_lower]

    return ''


def _infer_semantic_verdict_from_payload(parsed_obj):
    parsed = parsed_obj if isinstance(parsed_obj, dict) else {}
    verdict = _normalize_semantic_recheck_verdict(parsed.get('verdict'))
    if verdict:
        return verdict
    verdict = _normalize_semantic_recheck_verdict(parsed.get('judgement'))
    if verdict:
        return verdict
    verdict = _normalize_semantic_recheck_verdict(parsed.get('judgment'))
    if verdict:
        return verdict

    for key in ('is_consistent', 'consistent', 'is_match', 'matched', 'is_semantic_consistent'):
        if key not in parsed:
            continue
        val = parsed.get(key)
        if isinstance(val, bool):
            return 'CONFIRMED' if val else 'REJECTED'
        txt = _safe_str(val).strip().lower()
        if txt in ('true', '1', 'yes', 'y', '一致', '匹配'):
            return 'CONFIRMED'
        if txt in ('false', '0', 'no', 'n', '不一致', '不匹配'):
            return 'REJECTED'
        maybe = _normalize_semantic_recheck_verdict(val)
        if maybe:
            return maybe
    return ''

def _infer_standard_match_semantic_with_ai(payload):
    result = {
        'status': 'SKIPPED',
        'verdict': '',
        'confidence': None,
        'reason': '',
        'evidence': [],
        'error': '',
        'raw_output': ''
    }
    if not STANDARD_MATCH_AI_RECHECK_ENABLED:
        result['status'] = 'DISABLED'
        return result
    if not TABLE_TYPE_AI_ENABLED:
        result['status'] = 'DISABLED'
        return result
    if not TABLE_TYPE_AI_API_KEY or not TABLE_TYPE_AI_MODEL or not TABLE_TYPE_AI_OPENAI_URL:
        result['status'] = 'SKIPPED'
        result['error'] = 'Missing AI config'
        return result

    default_system_prompt = (
        '你是一名数据标准治理专家。请判断字段与候选标准代码表是否语义一致。'
        '输出严格JSON，仅包含: verdict, confidence, reason, evidence。'
        'verdict 只能是 CONFIRMED / REJECTED / UNCERTAIN。'
    )
    default_user_prompt = (
        '请根据以下输入判断语义一致性：\n'
        f'{json.dumps(payload, ensure_ascii=False)}\n'
        '若字段值虽匹配但语义明显不同（例如短数字编码被误匹配），应返回REJECTED。'
    )
    runtime = _load_ai_agent_runtime_config(
        'standard_match_recheck',
        default_system_prompt=default_system_prompt,
        default_user_prompt=default_user_prompt,
        template_vars={'payload_json': payload},
        default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
        default_retry=max(1, int(AI_RUNTIME_FALLBACK_RETRY or 1)),
        default_max_tokens=AI_RUNTIME_FALLBACK_STANDARD_RECHECK_MAX_TOKENS,
        default_temperature=0.0,
        default_response_format='json',
    )
    if not bool(runtime.get('enabled')):
        result['status'] = 'DISABLED'
        result['error'] = 'Agent disabled by configuration'
        return result
    runtime_model = _safe_str(runtime.get('model')) or TABLE_TYPE_AI_MODEL

    last_error = ''
    last_content = ''
    max_attempts = max(1, int(runtime.get('retry') or 1))
    for _ in range(max_attempts):
        try:
            content, _resp, _call_meta = _run_ai_call_with_runtime([
                {'role': 'system', 'content': _safe_str(runtime.get('system_prompt')) or default_system_prompt},
                {'role': 'user', 'content': _safe_str(runtime.get('user_prompt')) or default_user_prompt}
            ],
            runtime=runtime,
            default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
            default_max_tokens=AI_RUNTIME_FALLBACK_STANDARD_RECHECK_MAX_TOKENS)
            last_content = _safe_str(content)
            parsed = _extract_json_from_text(content)
            if not isinstance(parsed, dict):
                raise RuntimeError('AI semantic recheck returned non-JSON content')

            verdict = _infer_semantic_verdict_from_payload(parsed)
            if verdict not in ('CONFIRMED', 'REJECTED', 'UNCERTAIN'):
                raise RuntimeError('Invalid verdict from AI semantic recheck')
            confidence = _to_confidence_or_none(parsed.get('confidence'))
            return {
                'status': 'SUCCESS',
                'verdict': verdict,
                'confidence': confidence if confidence is not None else 70.0,
                'reason': _safe_str(parsed.get('reason')),
                'evidence': _normalize_string_list(parsed.get('evidence'))[:8],
                'error': '',
                'raw_output': _truncate_text_for_log(last_content, max_len=3000),
                'model': runtime_model,
                'agent_code': 'standard_match_recheck',
                'prompt_source': _safe_str(runtime.get('source')) or 'fallback',
                'stream_used': bool((_call_meta or {}).get('stream_used'))
            }
        except urllib.error.HTTPError as http_err:
            body = _read_http_error_body(http_err)
            last_error = f'HTTP {http_err.code}: {body[:300]}'
        except urllib.error.URLError as url_err:
            last_error = f'URL error: {url_err}'
        except Exception as err:
            last_error = str(err)

    result['status'] = 'FAILED'
    result['error'] = _safe_str(last_error)[:500]
    result['raw_output'] = _truncate_text_for_log(last_content, max_len=3000)
    result['model'] = runtime_model
    result['agent_code'] = 'standard_match_recheck'
    result['prompt_source'] = _safe_str(runtime.get('source')) or 'fallback'
    return result

def _infer_standard_match_semantic_batch_with_ai(payload):
    result = {
        'status': 'SKIPPED',
        'items': [],
        'error': '',
        'raw_output': ''
    }
    if not STANDARD_MATCH_AI_RECHECK_ENABLED:
        result['status'] = 'DISABLED'
        return result
    if not TABLE_TYPE_AI_ENABLED:
        result['status'] = 'DISABLED'
        return result
    if not TABLE_TYPE_AI_API_KEY or not TABLE_TYPE_AI_MODEL or not TABLE_TYPE_AI_OPENAI_URL:
        result['status'] = 'SKIPPED'
        result['error'] = 'Missing AI config'
        return result
    rows = payload.get('items') if isinstance(payload, dict) and isinstance(payload.get('items'), list) else []
    if not rows:
        result['status'] = 'SKIPPED'
        result['error'] = 'Empty items'
        return result

    default_system_prompt = (
        '你是一名数据标准治理专家。请逐条判断字段与候选标准代码表是否语义一致。'
        '输出严格JSON，仅包含 key: items。items 为数组；每个元素必须包含: '
        'row_id, verdict, confidence, reason, evidence。'
        'verdict 只能是 CONFIRMED / REJECTED / UNCERTAIN。'
    )
    default_user_prompt = (
        '请根据以下输入逐条判断语义一致性：\n'
        f'{json.dumps(payload, ensure_ascii=False)}\n'
        '若字段值虽匹配但语义明显不同（例如短数字编码被误匹配），应返回REJECTED。'
    )
    runtime = _load_ai_agent_runtime_config(
        'standard_match_recheck',
        default_system_prompt=default_system_prompt,
        default_user_prompt=default_user_prompt,
        template_vars={'payload_json': payload},
        default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
        default_retry=max(1, int(AI_RUNTIME_FALLBACK_RETRY or 1)),
        default_max_tokens=AI_RUNTIME_FALLBACK_STANDARD_RECHECK_MAX_TOKENS,
        default_temperature=0.0,
        default_response_format='json',
    )
    if not bool(runtime.get('enabled')):
        result['status'] = 'DISABLED'
        result['error'] = 'Agent disabled by configuration'
        return result
    runtime_model = _safe_str(runtime.get('model')) or TABLE_TYPE_AI_MODEL

    last_error = ''
    last_content = ''
    max_attempts = max(1, int(runtime.get('retry') or 1))
    for _ in range(max_attempts):
        try:
            content, _resp, _call_meta = _run_ai_call_with_runtime(
                [
                    {'role': 'system', 'content': _safe_str(runtime.get('system_prompt')) or default_system_prompt},
                    {'role': 'user', 'content': _safe_str(runtime.get('user_prompt')) or default_user_prompt}
                ],
                runtime=runtime,
                default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
                default_max_tokens=AI_RUNTIME_FALLBACK_STANDARD_RECHECK_MAX_TOKENS
            )
            last_content = _safe_str(content)
            parsed = _extract_json_from_text(content)
            if not isinstance(parsed, dict):
                raise RuntimeError('AI semantic batch recheck returned non-JSON content')
            parsed_items = parsed.get('items') if isinstance(parsed.get('items'), list) else []
            if not parsed_items:
                raise RuntimeError('AI semantic batch recheck returned empty items')
            normalized_items = []
            for item in parsed_items:
                if not isinstance(item, dict):
                    continue
                row_id = _safe_str(item.get('row_id'))
                if not row_id:
                    continue
                verdict = _infer_semantic_verdict_from_payload(item)
                if verdict not in ('CONFIRMED', 'REJECTED', 'UNCERTAIN'):
                    verdict = 'UNCERTAIN'
                normalized_items.append({
                    'row_id': row_id,
                    'verdict': verdict,
                    'confidence': _to_confidence_or_none(item.get('confidence')),
                    'reason': _safe_str(item.get('reason')),
                    'evidence': _normalize_string_list(item.get('evidence'))[:8],
                })
            if not normalized_items:
                raise RuntimeError('AI semantic batch recheck has no valid rows')
            return {
                'status': 'SUCCESS',
                'items': normalized_items,
                'error': '',
                'raw_output': _truncate_text_for_log(last_content, max_len=12000),
                'model': runtime_model,
                'agent_code': 'standard_match_recheck',
                'prompt_source': _safe_str(runtime.get('source')) or 'fallback',
                'stream_used': bool((_call_meta or {}).get('stream_used'))
            }
        except urllib.error.HTTPError as http_err:
            body = _read_http_error_body(http_err)
            last_error = f'HTTP {http_err.code}: {body[:300]}'
        except urllib.error.URLError as url_err:
            last_error = f'URL error: {url_err}'
        except Exception as err:
            last_error = str(err)

    result['status'] = 'FAILED'
    result['error'] = _safe_str(last_error)[:500]
    result['raw_output'] = _truncate_text_for_log(last_content, max_len=12000)
    result['model'] = runtime_model
    result['agent_code'] = 'standard_match_recheck'
    result['prompt_source'] = _safe_str(runtime.get('source')) or 'fallback'
    return result

def _apply_standard_match_semantic_result(match_info, semantic_result):
    base = match_info if isinstance(match_info, dict) else {}
    if not base:
        return base

    verdict = _safe_str((semantic_result or {}).get('verdict')).upper()
    confidence = _to_confidence_or_none((semantic_result or {}).get('confidence'))

    updated = dict(base)
    updated['ai_semantic_check'] = {
        'status': _safe_str((semantic_result or {}).get('status') or 'SKIPPED').upper() or 'SKIPPED',
        'verdict': verdict,
        'confidence': confidence,
        'reason': _safe_str((semantic_result or {}).get('reason')),
        'evidence': _normalize_string_list((semantic_result or {}).get('evidence'))[:8],
        'error': _safe_str((semantic_result or {}).get('error')),
        'raw_output': _safe_str((semantic_result or {}).get('raw_output'))
    }

    reject_hit = verdict == 'REJECTED' and confidence is not None and confidence >= float(STANDARD_MATCH_AI_RECHECK_MIN_CONF)
    if reject_hit:
        updated['matched'] = False
        updated['match_rate'] = 0.0
        updated['match_level'] = '无'
        updated['matched_table'] = None
        updated['matched_table_id'] = None
    return updated

def _disabled_standard_match_semantic_result(reason='AI disabled by task config'):
    return {
        'status': 'DISABLED',
        'verdict': '',
        'confidence': None,
        'reason': _safe_str(reason),
        'evidence': [],
        'error': '',
        'raw_output': ''
    }

def _is_standard_match_filter_hit(match_info, filter_value):
    filter_text = _safe_str(filter_value)
    if not filter_text:
        return True

    normalized_match = _normalize_standard_code_match(match_info) or {
        'matched': False,
        'match_level': '无',
        'matched_table': None
    }
    matched = bool(normalized_match.get('matched'))
    match_level = _safe_str(normalized_match.get('match_level'))
    matched_table = _safe_str(normalized_match.get('matched_table')).lower()

    filter_lower = filter_text.lower()
    if filter_lower in ('matched', 'yes', 'true', '1', '已匹配'):
        return matched
    if filter_lower in ('unmatched', 'no', 'false', '0', '-', '未匹配'):
        return not matched
    if filter_text in ('高', '中', '低', '无'):
        return match_level == filter_text
    if filter_lower in ('high', 'medium', 'low', 'none'):
        en_to_cn = {'high': '高', 'medium': '中', 'low': '低', 'none': '无'}
        return match_level == en_to_cn[filter_lower]

    return filter_lower in matched_table or filter_text in match_level

def _apply_code_field_sort(items, sort_by, sort_order):
    normalized_sort_by = _safe_str(sort_by) or 'probed_at'
    reverse = _safe_str(sort_order).lower() != 'asc'

    probe_result_rank = {
        'CODE_FIELD': 3,
        'SUSPECT_CODE_FIELD': 2,
        'NOT_CODE_FIELD': 1
    }

    def sort_key(item):
        if normalized_sort_by == 'standard_match':
            match_info = item.get('standard_code_match') or {}
            return float(match_info.get('match_rate') or 0)
        if normalized_sort_by == 'enum_count':
            return int(item.get('enum_count') or 0)
        if normalized_sort_by == 'probe_result':
            return probe_result_rank.get(item.get('probe_result'), 0)
        if normalized_sort_by == 'probed_at':
            return _safe_str(item.get('probed_at'))
        return _safe_str(item.get(normalized_sort_by)).lower()

    items.sort(key=sort_key, reverse=reverse)
    return items

@app.route('/api/v1/code-field/results', methods=['GET'])
def get_code_field_results():
    return _CODE_FIELD_QUERY_API.get_code_field_results()

@app.route('/api/v1/code-field/results/<int:result_id>', methods=['GET'])
def get_code_field_result_detail(result_id):
    return _CODE_FIELD_QUERY_API.get_code_field_result_detail(result_id)

@app.route('/api/v1/code-field/stats', methods=['GET'])
def get_code_field_stats():
    return _CODE_FIELD_QUERY_API.get_code_field_stats()

def _parse_json_or_default(raw_value, default_value):
    if raw_value is None:
        return default_value
    if isinstance(raw_value, (dict, list)):
        return raw_value
    try:
        return json.loads(raw_value)
    except Exception:
        return default_value

def _to_float_or_none(raw_value):
    text_value = (raw_value or '').strip()
    if not text_value:
        return None
    try:
        return float(text_value)
    except Exception:
        return None

def _format_datetime(dt):
    return dt.strftime('%Y-%m-%d %H:%M:%S') if dt else None

def _format_percent(value, digits=2):
    if value is None or value == '':
        return ''
    try:
        num = float(value)
        return f"{num:.{digits}f}%"
    except Exception:
        text_value = _safe_str(value)
        return text_value if text_value.endswith('%') else text_value

def _build_comprehensive_report_rows(filters):
    source_id = (filters.get('source_id') or '').strip()
    table_keyword = (filters.get('table_keyword') or '').strip()
    field_keyword = (filters.get('field_keyword') or '').strip()
    sensitive_hit = (filters.get('sensitive_hit') or '').strip().lower()
    sensitive_level = (filters.get('sensitive_level') or '').strip()
    code_probe_result = (filters.get('code_probe_result') or '').strip()
    quality_completeness_min = _to_float_or_none(filters.get('quality_completeness_min'))
    quality_completeness_max = _to_float_or_none(filters.get('quality_completeness_max'))
    quality_uniqueness_min = _to_float_or_none(filters.get('quality_uniqueness_min'))
    quality_uniqueness_max = _to_float_or_none(filters.get('quality_uniqueness_max'))
    standard_match_min = _to_float_or_none(filters.get('standard_match_min'))
    standard_match_max = _to_float_or_none(filters.get('standard_match_max'))

    table_query = DataSourceTable.query
    if source_id:
        table_query = table_query.filter(DataSourceTable.source_id == source_id)
    table_rows = table_query.all()
    table_map, table_meta_by_source_name = _build_table_meta_maps(table_rows)
    source_map = {}
    source_ids_for_name = { _safe_str(t.source_id) for t in table_rows if _safe_str(t.source_id) }
    if source_id:
        source_ids_for_name.add(_safe_str(source_id))
    if source_ids_for_name:
        source_rows = DataSource.query.filter(DataSource.source_id.in_(list(source_ids_for_name))).all()
        source_map = { _safe_str(s.source_id): s for s in source_rows if _safe_str(s.source_id) }

    field_query = DataSourceField.query
    if source_id:
        field_query = field_query.filter(DataSourceField.source_id == source_id)
    field_rows = field_query.all()
    field_meta_map = {}
    field_meta_by_id = {}
    field_meta_by_source_table_field = {}
    for f in field_rows:
        field_key = (f.table_id or '', _safe_str(f.field_name).lower())
        if field_key not in field_meta_map:
            field_meta_map[field_key] = f
        if f.field_id:
            field_meta_by_id[f.field_id] = f
        source_key = _safe_str(f.source_id).lower()
        table_meta = table_map.get(_safe_str(f.table_id))
        table_name_key = _safe_str(table_meta.table_name if table_meta else '').lower()
        field_name_key = _safe_str(f.field_name).lower()
        source_table_field_key = (source_key, table_name_key, field_name_key)
        if source_key and table_name_key and field_name_key and source_table_field_key not in field_meta_by_source_table_field:
            field_meta_by_source_table_field[source_table_field_key] = f

    quality_query = DataQualityResult.query
    if source_id:
        quality_query = quality_query.filter(DataQualityResult.source_id == source_id)
    if table_keyword:
        table_kw = f'%{table_keyword}%'
        quality_query = quality_query.filter(
            or_(
                DataQualityResult.table_name.ilike(table_kw),
                DataQualityResult.table_id.in_(
                    db.session.query(DataSourceTable.table_id).filter(
                        or_(
                            DataSourceTable.table_name.ilike(table_kw),
                            DataSourceTable.table_name_cn.ilike(table_kw)
                        )
                    )
                )
            )
        )
    if field_keyword:
        field_kw = f'%{field_keyword}%'
        quality_query = quality_query.filter(
            or_(
                DataQualityResult.field_name.ilike(field_kw),
                DataQualityResult.field_id.in_(
                    db.session.query(DataSourceField.field_id).filter(
                        or_(
                            DataSourceField.field_name.ilike(field_kw),
                            DataSourceField.field_name_cn.ilike(field_kw)
                        )
                    )
                )
            )
        )

    quality_rows = quality_query.order_by(DataQualityResult.check_time.desc()).all()
    latest_quality_map = {}
    for item in quality_rows:
        resolved_source_id = _safe_str(item.source_id)
        resolved_table_id = _safe_str(item.table_id)
        resolved_field_name = _safe_str(item.field_name)

        if not resolved_field_name and item.field_id:
            field_meta = field_meta_by_id.get(item.field_id)
            if field_meta:
                resolved_field_name = _safe_str(field_meta.field_name)
                if not resolved_table_id:
                    resolved_table_id = _safe_str(field_meta.table_id)

        if not resolved_field_name:
            quality_result = _parse_json_or_default(item.check_result, {})
            resolved_field_name = _safe_str(quality_result.get('field_name'))

        key = (
            resolved_source_id,
            resolved_table_id,
            resolved_field_name.lower()
        )
        if not key[2]:
            continue
        if key in latest_quality_map:
            continue
        latest_quality_map[key] = {
            'row': item,
            'table_id': resolved_table_id,
            'field_name': resolved_field_name
        }

    sensitive_query = SensitiveFieldDetection.query
    if source_id:
        sensitive_query = sensitive_query.filter(SensitiveFieldDetection.source_id == source_id)
    if table_keyword:
        table_kw = f'%{table_keyword}%'
        sensitive_query = sensitive_query.filter(
            or_(
                SensitiveFieldDetection.table_name.ilike(table_kw),
                SensitiveFieldDetection.table_id.in_(
                    db.session.query(DataSourceTable.table_id).filter(
                        or_(
                            DataSourceTable.table_name.ilike(table_kw),
                            DataSourceTable.table_name_cn.ilike(table_kw)
                        )
                    )
                )
            )
        )
    if field_keyword:
        field_kw = f'%{field_keyword}%'
        sensitive_query = sensitive_query.filter(SensitiveFieldDetection.field_name.ilike(field_kw))
    if sensitive_level:
        sensitive_query = sensitive_query.filter(SensitiveFieldDetection.sensitive_level == sensitive_level)

    sensitive_rows = sensitive_query.order_by(SensitiveFieldDetection.detection_time.desc()).all()
    latest_sensitive_by_type = {}
    for item in sensitive_rows:
        key = (
            _safe_str(item.source_id),
            _safe_str(item.table_id),
            _safe_str(item.field_name).lower(),
            _safe_str(item.sensitive_type).lower()
        )
        if not key[2] or not key[3]:
            continue
        if key in latest_sensitive_by_type:
            continue
        latest_sensitive_by_type[key] = item

    sensitive_aggregate_map = {}
    for item in latest_sensitive_by_type.values():
        field_key = (
            _safe_str(item.source_id),
            _safe_str(item.table_id),
            _safe_str(item.field_name).lower()
        )
        details = sensitive_aggregate_map.setdefault(field_key, {
            'details': [],
            'all_samples': set(),
            'latest_time': None
        })
        dimension_scores = _parse_json_or_default(item.dimension_scores, {})
        sample_values = _parse_json_or_default(item.sample_values, [])
        details['details'].append({
            'sensitive_type': item.sensitive_type,
            'sensitive_level': item.sensitive_level,
            'level_name': item.level_name,
            'total_score': float(item.total_score or 0),
            'match_rate': float(item.match_rate or 0),
            'd1': float(dimension_scores.get('D1', 0) or 0),
            'd2': float(dimension_scores.get('D2', 0) or 0),
            'd3': float(dimension_scores.get('D3', 0) or 0),
            'd4': float(dimension_scores.get('D4', 0) or 0),
            'detection_time': _format_datetime(item.detection_time),
            'sample_values': sample_values
        })
        for sample in sample_values:
            token = _safe_str(sample)
            if token:
                details['all_samples'].add(token)
        if details['latest_time'] is None or (item.detection_time and item.detection_time > details['latest_time']):
            details['latest_time'] = item.detection_time

    code_query = db.session.query(CodeFieldProbeResult, ProbeTask).outerjoin(
        ProbeTask, ProbeTask.task_id == CodeFieldProbeResult.task_id
    )
    if source_id:
        code_query = code_query.filter(ProbeTask.source_id == source_id)
    if field_keyword:
        code_query = code_query.filter(CodeFieldProbeResult.field_name.ilike(f'%{field_keyword}%'))
    if table_keyword:
        code_query = code_query.filter(CodeFieldProbeResult.table_name.ilike(f'%{table_keyword}%'))
    if code_probe_result:
        code_query = code_query.filter(CodeFieldProbeResult.probe_result == code_probe_result)

    code_rows = code_query.order_by(CodeFieldProbeResult.probed_at.desc()).all()
    latest_code_map = {}
    for code_item, task in code_rows:
        source_key = _safe_str(task.source_id if task else '')
        table_id_key = _safe_str(task.table_id if task else '')
        field_name_key = _safe_str(code_item.field_name).lower()
        if not field_name_key:
            continue
        key = (source_key, table_id_key, field_name_key)
        if key in latest_code_map:
            continue
        latest_code_map[key] = (code_item, task)

    all_keys = set(latest_quality_map.keys()) | set(sensitive_aggregate_map.keys()) | set(latest_code_map.keys())

    rows = []
    for key in all_keys:
        key_source_id, key_table_id, key_field_name = key
        quality_pack = latest_quality_map.get(key) or {}
        quality_item = quality_pack.get('row')
        quality_table_id = _safe_str(quality_pack.get('table_id'))
        quality_field_name = _safe_str(quality_pack.get('field_name'))
        sensitive_item = sensitive_aggregate_map.get(key)
        code_item_pack = latest_code_map.get(key)
        code_item = code_item_pack[0] if code_item_pack else None
        code_task = code_item_pack[1] if code_item_pack else None

        resolved_source_id = key_source_id or _safe_str(
            (quality_item.source_id if quality_item else None) or (code_task.source_id if code_task else None)
        )
        resolved_table_id = key_table_id or quality_table_id or _safe_str(code_task.table_id if code_task else '')
        preferred_table_name = _safe_str(
            (quality_item.table_name if quality_item else None)
            or (code_item.table_name if code_item else None)
        )
        table_obj = _resolve_table_meta(
            resolved_source_id,
            resolved_table_id,
            preferred_table_name,
            table_map,
            table_meta_by_source_name
        )
        if not resolved_table_id and table_obj:
            resolved_table_id = _safe_str(table_obj.table_id)
        table_name = _safe_str(
            preferred_table_name
            or (table_obj.table_name if table_obj else None)
        )
        table_name_cn = _safe_str(table_obj.table_name_cn if table_obj else '')
        field_name = _safe_str(
            quality_field_name
            or (quality_item.field_name if quality_item else None)
            or (code_item.field_name if code_item else None)
            or key_field_name
        )

        field_meta = field_meta_map.get((resolved_table_id, field_name.lower()))
        if not field_meta and resolved_source_id and table_name and field_name:
            field_meta = field_meta_by_source_table_field.get(
                (resolved_source_id.lower(), table_name.lower(), field_name.lower())
            )
        field_name_cn = _safe_str(field_meta.field_name_cn if field_meta else '')
        data_type = ''

        quality_payload = {
            'total_count': None,
            'null_count': None,
            'unique_count': None,
            'completeness_rate': None,
            'uniqueness_rate': None,
            'is_physical_primary_key': None,
            'min_length': None,
            'max_length': None,
            'check_time': None
        }
        if quality_item:
            quality_result = _parse_json_or_default(quality_item.check_result, {})
            data_type = _safe_str(quality_result.get('data_type'))
            quality_payload.update({
                'total_count': int(quality_item.total_count or 0),
                'null_count': int(quality_item.null_count or 0),
                'unique_count': int(quality_item.unique_count or 0),
                'completeness_rate': round(float(quality_item.completeness_rate or 0), 2),
                'uniqueness_rate': round(float(quality_item.uniqueness_rate or 0), 2),
                'is_physical_primary_key': bool(field_meta.is_primary_key) if field_meta else False,
                'min_length': quality_result.get('min_length', 0),
                'max_length': quality_result.get('max_length', 0),
                'check_time': _format_datetime(quality_item.check_time)
            })

        sensitive_payload = {
            'hit': False,
            'hit_count': 0,
            'best_type': '',
            'best_score': 0.0,
            'best_level': '',
            'last_time': None,
            'details': [],
            'sample_values': []
        }
        if sensitive_item:
            details = sorted(
                sensitive_item['details'],
                key=lambda x: (x.get('total_score', 0), x.get('detection_time') or ''),
                reverse=True
            )
            best_detail = details[0] if details else {}
            sample_values = sorted(list(sensitive_item['all_samples']))[:30]
            sensitive_payload.update({
                'hit': len(details) > 0,
                'hit_count': len(details),
                'best_type': _safe_str(best_detail.get('sensitive_type')),
                'best_score': round(float(best_detail.get('total_score', 0) or 0), 2),
                'best_level': _safe_str(best_detail.get('level_name') or best_detail.get('sensitive_level')),
                'last_time': _format_datetime(sensitive_item.get('latest_time')),
                'details': details,
                'sample_values': sample_values
            })

        code_payload = {
            'result_id': None,
            'probe_result': '',
            'result_sub_type': '',
            'is_nullable': None,
            'total_count': None,
            'distinct_count': None,
            'enum_count': None,
            'standard_match_rate': None,
            'standard_code_match': None,
            'matched_table': '',
            'standard_semantic_verdict': '',
            'standard_semantic_confidence': None,
            'standard_semantic_reason': '',
            'probed_at': None
        }
        if code_item:
            if not data_type:
                data_type = _safe_str(code_item.data_type)
            std_match = _normalize_standard_code_match(code_item.standard_code_match)
            semantic_check = std_match.get('ai_semantic_check') if isinstance(std_match, dict) and isinstance(std_match.get('ai_semantic_check'), dict) else {}
            code_payload.update({
                'result_id': int(code_item.id) if code_item.id is not None else None,
                'probe_result': _safe_str(code_item.probe_result),
                'result_sub_type': _safe_str(code_item.result_sub_type),
                'is_nullable': bool(code_item.is_nullable) if code_item.is_nullable is not None else None,
                'total_count': int(code_item.total_count or 0),
                'distinct_count': int(code_item.distinct_count or 0),
                'enum_count': int(code_item.enum_count or 0),
                'standard_match_rate': round(float(std_match.get('match_rate', 0) if std_match else 0), 2),
                'standard_code_match': std_match,
                'matched_table': _safe_str(std_match.get('matched_table') if std_match else ''),
                'standard_semantic_verdict': _safe_str(semantic_check.get('verdict')).upper(),
                'standard_semantic_confidence': _to_confidence_or_none(semantic_check.get('confidence')),
                'standard_semantic_reason': _safe_str(semantic_check.get('reason')),
                'probed_at': _format_datetime(code_item.probed_at)
            })

        row = {
            'source_id': resolved_source_id,
            'source_name': _safe_str((source_map.get(_safe_str(resolved_source_id)) or {}).source_name) if isinstance(source_map.get(_safe_str(resolved_source_id)), DataSource) else '',
            'table_id': resolved_table_id or _safe_str((quality_item.table_id if quality_item else None) or (code_task.table_id if code_task else None)),
            'table_name': table_name,
            'table_name_cn': table_name_cn,
            'field_name': field_name,
            'field_name_cn': field_name_cn,
            'data_type': data_type,
            'sensitive': sensitive_payload,
            'quality': quality_payload,
            'code_field': code_payload
        }
        rows.append(row)

    def filter_row(item):
        table_name_value = _safe_str(item.get('table_name')).lower()
        table_name_cn_value = _safe_str(item.get('table_name_cn')).lower()
        field_name_value = _safe_str(item.get('field_name')).lower()
        field_name_cn_value = _safe_str(item.get('field_name_cn')).lower()

        if table_keyword:
            token = table_keyword.lower()
            if token not in table_name_value and token not in table_name_cn_value:
                return False
        if field_keyword:
            token = field_keyword.lower()
            if token not in field_name_value and token not in field_name_cn_value:
                return False

        sensitive_info = item.get('sensitive') or {}
        if sensitive_hit == 'hit' and not sensitive_info.get('hit'):
            return False
        if sensitive_hit == 'miss' and sensitive_info.get('hit'):
            return False

        quality_info = item.get('quality') or {}
        completeness_rate = quality_info.get('completeness_rate')
        uniqueness_rate = quality_info.get('uniqueness_rate')

        if quality_completeness_min is not None and (completeness_rate is None or float(completeness_rate) < quality_completeness_min):
            return False
        if quality_completeness_max is not None and (completeness_rate is None or float(completeness_rate) > quality_completeness_max):
            return False
        if quality_uniqueness_min is not None and (uniqueness_rate is None or float(uniqueness_rate) < quality_uniqueness_min):
            return False
        if quality_uniqueness_max is not None and (uniqueness_rate is None or float(uniqueness_rate) > quality_uniqueness_max):
            return False

        code_info = item.get('code_field') or {}
        if code_probe_result and _safe_str(code_info.get('probe_result')) != code_probe_result:
            return False

        std_match_rate = code_info.get('standard_match_rate')
        if standard_match_min is not None and (std_match_rate is None or float(std_match_rate) < standard_match_min):
            return False
        if standard_match_max is not None and (std_match_rate is None or float(std_match_rate) > standard_match_max):
            return False

        return True

    filtered_rows = [r for r in rows if filter_row(r)]
    filtered_rows.sort(key=lambda x: (_safe_str(x.get('table_name')).lower(), _safe_str(x.get('field_name')).lower()))
    return filtered_rows

def _translate_code_probe_result_name(result):
    raw = _safe_str(result)
    if not raw:
        return ''
    mapping = {
        'CODE_FIELD': '代码字段',
        'NOT_CODE_FIELD': '非代码字段',
        'SUSPECT_CODE_FIELD': '疑似代码字段'
    }
    return mapping.get(raw.upper(), raw)

def _translate_code_result_sub_type_name(sub_type):
    raw = _safe_str(sub_type)
    if not raw:
        return ''
    mapping = {
        'STANDARD_CODE': '标准代码',
        'HIGH_ENUM_CODE': '高枚举代码',
        'TRANSLATED_CODE': '翻译后代码',
        'FLAG_FIELD': '标识字段',
        'DATE_TIME_FIELD': '日期时间字段',
        'TIME_INCREMENT_FIELD': '时间增量字段',
        'SEQUENCE_FIELD': '序号字段',
        'UNIQUE_VALUE_FIELD': '唯一值字段',
        'LOGICAL_PRIMARY_KEY_FIELD': '逻辑主键字段',
        'LOGICAL_FOREIGN_KEY_FIELD': '逻辑外键字段',
        'FREE_TEXT_FIELD': '自由文本',
        'MIXED_FIELD': '混合类型',
        'EMPTY_FIELD': '空字段',
        'UNKNOWN': '未知类型'
    }
    return mapping.get(raw.upper(), raw)

@app.route('/api/v1/probe/comprehensive-report', methods=['GET'])
def get_comprehensive_report():
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 50, type=int)
    page = max(1, page)
    per_page = max(1, min(per_page, 500))

    filters = {
        'source_id': request.args.get('source_id', ''),
        'table_keyword': request.args.get('table_keyword', ''),
        'field_keyword': request.args.get('field_keyword', ''),
        'sensitive_hit': request.args.get('sensitive_hit', ''),
        'sensitive_level': request.args.get('sensitive_level', ''),
        'code_probe_result': request.args.get('code_probe_result', ''),
        'quality_completeness_min': request.args.get('quality_completeness_min', ''),
        'quality_completeness_max': request.args.get('quality_completeness_max', ''),
        'quality_uniqueness_min': request.args.get('quality_uniqueness_min', ''),
        'quality_uniqueness_max': request.args.get('quality_uniqueness_max', ''),
        'standard_match_min': request.args.get('standard_match_min', ''),
        'standard_match_max': request.args.get('standard_match_max', '')
    }

    all_rows = _build_comprehensive_report_rows(filters)
    total = len(all_rows)
    pages = (total + per_page - 1) // per_page if total > 0 else 0
    if pages > 0 and page > pages:
        page = pages
    start = (page - 1) * per_page
    end = start + per_page
    page_items = all_rows[start:end]

    return jsonify({
        'code': 200,
        'message': 'success',
        'data': {
            'items': page_items,
            'total': total,
            'page': page,
            'per_page': per_page,
            'pages': pages
        }
    })

@app.route('/api/v1/probe/comprehensive-report/export', methods=['GET'])
def export_comprehensive_report():
    filters = {
        'source_id': request.args.get('source_id', ''),
        'table_keyword': request.args.get('table_keyword', ''),
        'field_keyword': request.args.get('field_keyword', ''),
        'sensitive_hit': request.args.get('sensitive_hit', ''),
        'sensitive_level': request.args.get('sensitive_level', ''),
        'code_probe_result': request.args.get('code_probe_result', ''),
        'quality_completeness_min': request.args.get('quality_completeness_min', ''),
        'quality_completeness_max': request.args.get('quality_completeness_max', ''),
        'quality_uniqueness_min': request.args.get('quality_uniqueness_min', ''),
        'quality_uniqueness_max': request.args.get('quality_uniqueness_max', ''),
        'standard_match_min': request.args.get('standard_match_min', ''),
        'standard_match_max': request.args.get('standard_match_max', ''),
    }

    rows = _build_comprehensive_report_rows(filters)

    code_result_ids = []
    for row in rows:
        code_info = row.get('code_field') or {}
        result_id = code_info.get('result_id')
        if result_id is None:
            continue
        try:
            code_result_ids.append(int(result_id))
        except Exception:
            continue

    enum_values_by_result_id = {}
    if code_result_ids:
        enum_rows = CodeFieldEnumValue.query.filter(
            CodeFieldEnumValue.result_id.in_(list(set(code_result_ids)))
        ).all()
        for enum_item in enum_rows:
            rid = int(enum_item.result_id or 0)
            if rid <= 0:
                continue
            enum_values_by_result_id.setdefault(rid, []).append(enum_item)
        for _, values in enum_values_by_result_id.items():
            values.sort(key=lambda x: int(x.value_count or 0), reverse=True)

    summary_records = []
    detail_records = []
    code_detail_records = []
    for row in rows:
        sensitive_info = row.get('sensitive') or {}
        quality_info = row.get('quality') or {}
        code_info = row.get('code_field') or {}

        best_sensitive_type = _safe_str(sensitive_info.get('best_type'))
        if not best_sensitive_type:
            details = sensitive_info.get('details') or []
            if details:
                best_sensitive_type = _safe_str(details[0].get('sensitive_type'))

        summary_records.append({
            '数据源名称': row.get('source_name'),
            '表名': row.get('table_name'),
            '表中文名': row.get('table_name_cn'),
            '字段名': row.get('field_name'),
            '字段中文名': row.get('field_name_cn'),
            '数据类型': row.get('data_type'),
            '敏感是否命中': '是' if sensitive_info.get('hit') else '否',
            '敏感命中条数': sensitive_info.get('hit_count'),
            '最高得分敏感类型': best_sensitive_type,
            '敏感最高得分': sensitive_info.get('best_score'),
            '敏感最高等级': sensitive_info.get('best_level'),
            '敏感最近时间': sensitive_info.get('last_time'),
            '敏感示例数据': ' | '.join((sensitive_info.get('sample_values') or [])[:10]),
            '质量行数': quality_info.get('total_count'),
            '质量空值数': quality_info.get('null_count'),
            '质量去重数': quality_info.get('unique_count'),
            '质量完整率': _format_percent(quality_info.get('completeness_rate')),
            '质量唯一率': _format_percent(quality_info.get('uniqueness_rate')),
            '质量物理主键': '是' if quality_info.get('is_physical_primary_key') else '否',
            '质量最小长度': quality_info.get('min_length'),
            '质量最大长度': quality_info.get('max_length'),
            '质量最近时间': quality_info.get('check_time'),
            '代码判断结果': _translate_code_probe_result_name(code_info.get('probe_result')),
            '代码子类型': _translate_code_result_sub_type_name(code_info.get('result_sub_type')),
            '代码枚举值数': code_info.get('enum_count'),
            '代码标准匹配率': _format_percent(code_info.get('standard_match_rate')),
            '代码匹配标准类型': code_info.get('matched_table'),
            '代码标准匹配语义复核': _safe_str(code_info.get('standard_semantic_verdict')),
            '代码语义复核置信度': _format_percent(code_info.get('standard_semantic_confidence')),
            '代码语义复核说明': _safe_str(code_info.get('standard_semantic_reason')),
            '代码最近时间': code_info.get('probed_at'),
        })

        for detail in sensitive_info.get('details') or []:
            detail_records.append({
                '数据源名称': row.get('source_name'),
                '表名': row.get('table_name'),
                '字段名': row.get('field_name'),
                '敏感类型': detail.get('sensitive_type'),
                '敏感等级': detail.get('level_name') or detail.get('sensitive_level'),
                '总得分': detail.get('total_score'),
                'D1': detail.get('d1'),
                'D2': detail.get('d2'),
                'D3': detail.get('d3'),
                'D4': detail.get('d4'),
                '匹配率': _format_percent(detail.get('match_rate')),
                '检测时间': detail.get('detection_time'),
                '示例数据': ' | '.join((detail.get('sample_values') or [])[:10]),
            })

        code_result_id = code_info.get('result_id')
        code_result_id_int = None
        try:
            if code_result_id is not None:
                code_result_id_int = int(code_result_id)
        except Exception:
            code_result_id_int = None

        standard_match = code_info.get('standard_code_match') or {}
        match_details = standard_match.get('details') if isinstance(standard_match, dict) else []
        if not isinstance(match_details, list):
            match_details = []
        match_detail_text = '; '.join([
            f"{_safe_str(item.get('enum_value'))}->{_safe_str(item.get('matched_code') or item.get('code_value'))}"
            for item in match_details[:10]
        ])

        enum_rows = enum_values_by_result_id.get(code_result_id_int or 0, [])
        enum_top20 = ' | '.join([
            f"{_safe_str(item.enum_value)}({int(item.value_count or 0)})"
            for item in enum_rows[:20]
        ])

        code_detail_records.append({
            '数据源名称': row.get('source_name'),
            '表名': row.get('table_name'),
            '表中文名': row.get('table_name_cn'),
            '字段名': row.get('field_name'),
            '字段中文名': row.get('field_name_cn'),
            '数据类型': row.get('data_type'),
            '代码结果ID': code_result_id_int,
            '判断结果': _translate_code_probe_result_name(code_info.get('probe_result')),
            '代码子类型': _translate_code_result_sub_type_name(code_info.get('result_sub_type')),
            '可空': '是' if code_info.get('is_nullable') else ('否' if code_info.get('is_nullable') is not None else ''),
            '总记录数': code_info.get('total_count'),
            '去重计数': code_info.get('distinct_count'),
            '枚举值数': code_info.get('enum_count'),
            '匹配率': _format_percent(code_info.get('standard_match_rate')),
            '匹配码表': code_info.get('matched_table'),
            '语义复核结论': _safe_str(code_info.get('standard_semantic_verdict')),
            '语义复核置信度': _format_percent(code_info.get('standard_semantic_confidence')),
            '语义复核说明': _safe_str(code_info.get('standard_semantic_reason')),
            '匹配等级': standard_match.get('match_level') if isinstance(standard_match, dict) else '',
            '交集数': standard_match.get('matched_count') if isinstance(standard_match, dict) else '',
            '标准代码数': standard_match.get('standard_code_count') if isinstance(standard_match, dict) else '',
            '字段去重数': standard_match.get('field_distinct_count') if isinstance(standard_match, dict) else '',
            '匹配明细': match_detail_text,
            '枚举值分布Top20': enum_top20,
            '探查时间': code_info.get('probed_at'),
        })

    summary_df = pd.DataFrame(summary_records)
    detail_df = pd.DataFrame(detail_records)
    code_detail_df = pd.DataFrame(code_detail_records)

    sensitive_hit_count_col = '敏感命中条数'
    best_sensitive_type_col = '最高得分敏感类型'
    if sensitive_hit_count_col in summary_df.columns and best_sensitive_type_col in summary_df.columns:
        columns = list(summary_df.columns)
        columns = [c for c in columns if c != best_sensitive_type_col]
        hit_count_idx = columns.index(sensitive_hit_count_col)
        columns.insert(hit_count_idx + 1, best_sensitive_type_col)
        summary_df = summary_df.reindex(columns=columns)

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        summary_df.to_excel(writer, index=False, sheet_name='综合探查报告')
        detail_df.to_excel(writer, index=False, sheet_name='敏感明细')
        code_detail_df.to_excel(writer, index=False, sheet_name='代码字段明细')
    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name=f'comprehensive_report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )

def _pg_quote_ident(identifier):
    return '"' + _safe_str(identifier).replace('"', '""') + '"'

def _pg_qualified_table(schema_name, table_name):
    table_ident = _pg_quote_ident(table_name)
    schema_ident = _safe_str(schema_name)
    if schema_ident:
        return f'{_pg_quote_ident(schema_ident)}.{table_ident}'
    return table_ident

def _fetch_increment_metrics_for_pg_table(connector, schema_name, table_name, time_field):
    # Legacy PG-only implementation kept for historical reference.
    # Active call sites use _fetch_increment_metrics_for_generic_db_table().
    if not connector or not connector.connection or not time_field:
        return {
            'min_value': None,
            'max_value': None,
            'avg_daily_increment_7d': None,
            'daily_increment_trend_7d': []
        }

    table_ref = _pg_qualified_table(schema_name, table_name)
    field_ident = _pg_quote_ident(time_field)
    cursor = connector.connection.cursor()
    try:
        cursor.execute(f"""
            SELECT
                MIN({field_ident})::text AS min_value,
                MAX({field_ident})::text AS max_value
            FROM {table_ref}
            WHERE {field_ident} IS NOT NULL
        """)
        min_max_row = cursor.fetchone() or (None, None)
        min_value = min_max_row[0]
        max_value = min_max_row[1]

        # 以时间字段的最大日期为锚点回看7天，避免历史表按 CURRENT_DATE 计算导致恒为0
        cursor.execute(f"""
            WITH bounds AS (
                SELECT MAX({field_ident}::date) AS max_d
                FROM {table_ref}
                WHERE {field_ident} IS NOT NULL
            ),
            day_series AS (
                SELECT generate_series(
                    (SELECT max_d FROM bounds) - INTERVAL '6 day',
                    (SELECT max_d FROM bounds),
                    INTERVAL '1 day'
                )::date AS d
                WHERE (SELECT max_d FROM bounds) IS NOT NULL
            ),
            daily AS (
                SELECT
                    {field_ident}::date AS d,
                    COUNT(*)::bigint AS cnt
                FROM {table_ref}
                WHERE {field_ident} IS NOT NULL
                  AND {field_ident}::date >= (SELECT max_d FROM bounds) - INTERVAL '6 day'
                  AND {field_ident}::date <= (SELECT max_d FROM bounds)
                GROUP BY 1
            )
            SELECT ROUND(AVG(COALESCE(daily.cnt, 0))::numeric, 2) AS avg_daily
            FROM day_series
            LEFT JOIN daily USING (d)
        """)
        avg_row = cursor.fetchone() or (None,)
        avg_daily = float(avg_row[0]) if avg_row[0] is not None else None

        cursor.execute(f"""
            WITH bounds AS (
                SELECT MAX({field_ident}::date) AS max_d
                FROM {table_ref}
                WHERE {field_ident} IS NOT NULL
            ),
            day_series AS (
                SELECT generate_series(
                    (SELECT max_d FROM bounds) - INTERVAL '6 day',
                    (SELECT max_d FROM bounds),
                    INTERVAL '1 day'
                )::date AS d
                WHERE (SELECT max_d FROM bounds) IS NOT NULL
            ),
            daily AS (
                SELECT
                    {field_ident}::date AS d,
                    COUNT(*)::bigint AS cnt
                FROM {table_ref}
                WHERE {field_ident} IS NOT NULL
                  AND {field_ident}::date >= (SELECT max_d FROM bounds) - INTERVAL '6 day'
                  AND {field_ident}::date <= (SELECT max_d FROM bounds)
                GROUP BY 1
            )
            SELECT TO_CHAR(day_series.d, 'YYYY-MM-DD') AS d, COALESCE(daily.cnt, 0)::bigint AS cnt
            FROM day_series
            LEFT JOIN daily USING (d)
            ORDER BY day_series.d
        """)
        trend_rows = cursor.fetchall() or []
        trend_points = [{'date': str(row[0]), 'count': int(row[1] or 0)} for row in trend_rows]

        return {
            'min_value': min_value,
            'max_value': max_value,
            'avg_daily_increment_7d': avg_daily,
            'daily_increment_trend_7d': trend_points
        }
    except Exception:
        return {
            'min_value': None,
            'max_value': None,
            'avg_daily_increment_7d': None,
            'daily_increment_trend_7d': []
        }
    finally:
        cursor.close()

def _fetch_increment_metrics_for_generic_db_table(connector, schema_name, table_name, time_field):
    empty_payload = {
        'min_value': None,
        'max_value': None,
        'avg_daily_increment_7d': None,
        'daily_increment_trend_7d': []
    }
    if not connector or not connector.connection or not time_field:
        return empty_payload

    source_type = _safe_str((connector.config or {}).get('source_type')).upper()
    if source_type not in DataSourceConnector.DB_SOURCE_TYPES:
        return empty_payload

    try:
        table_ref = connector._qualified_table_text_quoted(schema_name, table_name, source_type)
        field_ident = connector._quote_identifier(time_field, source_type)
        trend_mode = 'exact'
        cursor = connector.connection.cursor()
        try:
            if source_type in ('POSTGRESQL', 'KINGBASE'):
                cursor.execute(f"""
                    SELECT
                        MIN({field_ident})::text AS min_value,
                        MAX({field_ident})::text AS max_value
                    FROM {table_ref}
                    WHERE {field_ident} IS NOT NULL
                """)
                min_max_row = cursor.fetchone() or (None, None)
                min_value = min_max_row[0]
                max_value = min_max_row[1]

                try:
                    cursor.execute(f"""
                        WITH bounds AS (
                            SELECT MAX({field_ident}::date) AS max_d
                            FROM {table_ref}
                            WHERE {field_ident} IS NOT NULL
                        ),
                        day_series AS (
                            SELECT generate_series(
                                (SELECT max_d FROM bounds) - INTERVAL '6 day',
                                (SELECT max_d FROM bounds),
                                INTERVAL '1 day'
                            )::date AS d
                            WHERE (SELECT max_d FROM bounds) IS NOT NULL
                        ),
                        daily AS (
                            SELECT
                                {field_ident}::date AS d,
                                COUNT(*)::bigint AS cnt
                            FROM {table_ref}
                            WHERE {field_ident} IS NOT NULL
                              AND {field_ident}::date >= (SELECT max_d FROM bounds) - INTERVAL '6 day'
                              AND {field_ident}::date <= (SELECT max_d FROM bounds)
                            GROUP BY 1
                        )
                        SELECT TO_CHAR(day_series.d, 'YYYY-MM-DD') AS d, COALESCE(daily.cnt, 0)::bigint AS cnt
                        FROM day_series
                        LEFT JOIN daily USING (d)
                        ORDER BY day_series.d
                    """)
                    trend_rows = cursor.fetchall() or []
                except Exception:
                    # Fallback: approximate with latest 7 available days when exact 7-day window query fails.
                    trend_mode = 'approx'
                    cursor.execute(f"""
                        SELECT CAST({field_ident} AS DATE) AS d, COUNT(*) AS cnt
                        FROM {table_ref}
                        WHERE {field_ident} IS NOT NULL
                        GROUP BY CAST({field_ident} AS DATE)
                        ORDER BY d DESC
                        LIMIT 7
                    """)
                    raw_rows = cursor.fetchall() or []
                    trend_rows = list(reversed(raw_rows))
            elif source_type == 'MYSQL':
                trend_mode = 'approx'
                cursor.execute(f"""
                    SELECT
                        CAST(MIN({field_ident}) AS CHAR) AS min_value,
                        CAST(MAX({field_ident}) AS CHAR) AS max_value
                    FROM {table_ref}
                    WHERE {field_ident} IS NOT NULL
                """)
                min_max_row = cursor.fetchone() or (None, None)
                min_value = min_max_row[0]
                max_value = min_max_row[1]

                cursor.execute(f"""
                    SELECT DATE({field_ident}) AS d, COUNT(*) AS cnt
                    FROM {table_ref}
                    WHERE {field_ident} IS NOT NULL
                    GROUP BY DATE({field_ident})
                    ORDER BY d DESC
                    LIMIT 7
                """)
                raw_rows = cursor.fetchall() or []
                trend_rows = list(reversed(raw_rows))
            else:
                trend_mode = 'approx'
                cursor.execute(f"""
                    SELECT
                        TO_CHAR(MIN({field_ident}), 'YYYY-MM-DD HH24:MI:SS') AS min_value,
                        TO_CHAR(MAX({field_ident}), 'YYYY-MM-DD HH24:MI:SS') AS max_value
                    FROM {table_ref}
                    WHERE {field_ident} IS NOT NULL
                """)
                min_max_row = cursor.fetchone() or (None, None)
                min_value = min_max_row[0]
                max_value = min_max_row[1]

                cursor.execute(f"""
                    SELECT d, cnt FROM (
                        SELECT
                            TO_CHAR(TRUNC({field_ident}), 'YYYY-MM-DD') AS d,
                            COUNT(*) AS cnt
                        FROM {table_ref}
                        WHERE {field_ident} IS NOT NULL
                        GROUP BY TRUNC({field_ident})
                        ORDER BY TRUNC({field_ident}) DESC
                    )
                    WHERE ROWNUM <= 7
                """)
                raw_rows = cursor.fetchall() or []
                trend_rows = list(reversed(raw_rows))
        finally:
            cursor.close()

        trend_points = []
        for row in trend_rows:
            d_text = _safe_str(row[0]) if row and len(row) > 0 else ''
            cnt_val = int(row[1] or 0) if row and len(row) > 1 else 0
            if d_text:
                trend_points.append({'date': d_text[:10], 'count': cnt_val})

        avg_daily = None
        if trend_points:
            avg_daily = round(
                sum(int(point.get('count') or 0) for point in trend_points) / len(trend_points),
                2
            )

        payload = {
            'min_value': min_value,
            'max_value': max_value,
            'avg_daily_increment_7d': avg_daily,
            'daily_increment_trend_7d': trend_points
        }
        if trend_mode == 'approx':
            payload['note'] = f'increment_metrics_approx_7points_{source_type.lower()}'
        return payload
    except Exception:
        return empty_payload

# Legacy variant kept for historical reference; active logic is defined later.
def _infer_table_business_type_legacy(table_name, table_name_cn, row_count, has_time_increment, physical_pk_count, logical_pk_count, sensitive_field_count):
    table_token = _safe_str(table_name).lower()
    table_cn = _safe_str(table_name_cn)
    count_value = int(row_count or 0)

    dim_score = 0.0
    fact_score = 0.0

    if re.search(r'(dim|dict|dictionary|lookup|code|ref|master)', table_token):
        dim_score += 28
    if any(kw in table_cn for kw in ('维', '码表', '字典', '参照', '主数据')):
        dim_score += 28

    if re.search(r'(fact|dwd|dws|ads|ods|detail|txn|transaction|order|log|record|event)', table_token):
        fact_score += 28
    if any(kw in table_cn for kw in ('事实', '交易', '订单', '流水', '日志', '明细')):
        fact_score += 28

    if has_time_increment:
        fact_score += 24
    if count_value >= 200000:
        fact_score += 18
    elif count_value >= 50000:
        fact_score += 12

    if count_value <= 20000:
        dim_score += 12
    if physical_pk_count > 0:
        dim_score += 12
    if logical_pk_count > 0:
        dim_score += 8
    if sensitive_field_count >= 8:
        fact_score += 8

    total = dim_score + fact_score
    if total <= 0:
        return {'code': 'FACT', 'label': '事实表', 'confidence': 50.0}

    if dim_score >= fact_score:
        confidence = round((dim_score / total) * 100, 2)
        return {'code': 'DIM', 'label': '维表', 'confidence': confidence}
    confidence = round((fact_score / total) * 100, 2)
    return {'code': 'FACT', 'label': '事实表', 'confidence': confidence}

def _table_type_label(table_type_code):
    code = _safe_str(table_type_code).upper()
    if code == 'DIM':
        return '\u7ef4\u8868'
    if code == 'FACT':
        return '\u4e8b\u5b9e\u8868'
    return '-'

def _load_business_taxonomy_entries():
    ensure_tag_taxonomy_schema()
    rows = TagTaxonomyItem.query.filter(
        TagTaxonomyItem.tag_type == 'business',
        TagTaxonomyItem.is_deleted.is_(False),
        TagTaxonomyItem.status == 'enabled'
    ).order_by(
        TagTaxonomyItem.level.asc(),
        TagTaxonomyItem.sort_order.asc(),
        TagTaxonomyItem.id.asc()
    ).all()

    entries = []
    for row in rows:
        tag_code = _safe_str(row.tag_code)
        if not tag_code:
            continue
        include_keywords = _normalize_string_list(parse_json_field(row.include_keywords_json, []))
        synonyms = _normalize_string_list(parse_json_field(row.synonyms_json, []))
        candidates = []
        for token in include_keywords + synonyms + [row.tag_name, row.full_name, row.tag_code]:
            text_value = _safe_str(token)
            if text_value and text_value not in candidates:
                candidates.append(text_value)
        if not candidates:
            continue
        entries.append({
            'tag_code': tag_code,
            'level': int(row.level or 1),
            'keywords': candidates
        })
    return entries

def _infer_rule_business_tags(table_name, table_name_cn, has_time_increment, row_count, sensitive_field_count, logical_foreign_key_count, avg_standard_match_rate):
    del has_time_increment
    del row_count
    del sensitive_field_count
    del logical_foreign_key_count
    del avg_standard_match_rate

    entries = _load_business_taxonomy_entries()
    if not entries:
        return []

    table_candidates = []
    for token in (_safe_str(table_name), _safe_str(table_name_cn)):
        for variant in _build_text_variants(token, max_items=12):
            if variant and variant not in table_candidates:
                table_candidates.append(variant)
    table_blob = ' '.join(table_candidates).lower()
    if not table_blob:
        return []

    scored = []
    for item in entries:
        score = 0.0
        for keyword in _normalize_string_list(item.get('keywords') or []):
            matched = False
            for variant in _build_text_variants(keyword, max_items=10):
                if _token_hit_in_blob(variant, table_blob):
                    matched = True
                    break
            if matched:
                score += 1.0
        if score <= 0:
            continue
        scored.append((score, int(item.get('level') or 1), _safe_str(item.get('tag_code'))))

    scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
    result = []
    for _score, _level, tag_code in scored:
        if tag_code and tag_code not in result:
            result.append(tag_code)
        if len(result) >= 5:
            break
    return result

def _load_lifecycle_taxonomy_entries():
    ensure_tag_taxonomy_schema()
    level1_rows = TagTaxonomyItem.query.filter(
        TagTaxonomyItem.tag_type == 'lifecycle',
        TagTaxonomyItem.level == 1,
        TagTaxonomyItem.is_deleted.is_(False),
        TagTaxonomyItem.status == 'enabled'
    ).all()
    level1_map = {item.id: item for item in level1_rows}
    if not level1_map:
        return []

    level2_rows = TagTaxonomyItem.query.filter(
        TagTaxonomyItem.tag_type == 'lifecycle',
        TagTaxonomyItem.level == 2,
        TagTaxonomyItem.parent_id.in_(list(level1_map.keys())),
        TagTaxonomyItem.is_deleted.is_(False),
        TagTaxonomyItem.status == 'enabled'
    ).order_by(TagTaxonomyItem.sort_order.asc(), TagTaxonomyItem.id.asc()).all()
    level2_map = {item.id: item for item in level2_rows}
    if not level2_map:
        return []

    level3_rows = TagTaxonomyItem.query.filter(
        TagTaxonomyItem.tag_type == 'lifecycle',
        TagTaxonomyItem.level == 3,
        TagTaxonomyItem.parent_id.in_(list(level2_map.keys())),
        TagTaxonomyItem.is_deleted.is_(False),
        TagTaxonomyItem.status == 'enabled'
    ).order_by(TagTaxonomyItem.sort_order.asc(), TagTaxonomyItem.id.asc()).all()

    entries = []
    for leaf in level3_rows:
        level2 = level2_map.get(leaf.parent_id)
        if not level2:
            continue
        level1 = level1_map.get(level2.parent_id)
        if not level1:
            continue
        include_keywords = _normalize_string_list(parse_json_field(leaf.include_keywords_json, []))
        synonyms = _normalize_string_list(parse_json_field(leaf.synonyms_json, []))
        exclude_keywords = _normalize_string_list(parse_json_field(leaf.exclude_keywords_json, []))
        candidates = []
        for token in include_keywords + synonyms + [leaf.tag_name, leaf.full_name, level2.tag_name, level1.tag_name]:
            text_value = _safe_str(token)
            if text_value and text_value not in candidates:
                candidates.append(text_value)

        lv1_name = _safe_str(level1.tag_name)
        lv2_name = _safe_str(level2.tag_name)
        lv3_name = _safe_str(leaf.tag_name)
        full_name = _safe_str(leaf.full_name) or '-'.join([x for x in (lv1_name, lv2_name, lv3_name) if x])
        entries.append({
            'lv1_name': lv1_name,
            'lv2_name': lv2_name,
            'lv3_name': lv3_name,
            'display_name': '-'.join([x for x in (lv2_name, lv3_name) if x]),
            'full_name': full_name,
            'keywords': candidates,
            'exclude_keywords': exclude_keywords
        })
    return entries

def _infer_lifecycle_stage_rule(table_name, table_name_cn, business_tags, metrics_context, lifecycle_entries, lifecycle_name_context=None):
    name_ctx = lifecycle_name_context if isinstance(lifecycle_name_context, dict) else {}
    table_candidates = _normalize_string_list(name_ctx.get('table_name_candidates') or [])
    field_candidates = _normalize_string_list(name_ctx.get('field_name_candidates') or [])
    business_candidates = []
    for token in _normalize_string_list(business_tags):
        for variant in _build_text_variants(token, max_items=8):
            if variant and variant not in business_candidates:
                business_candidates.append(variant)

    table_blob = ' '.join(table_candidates).lower()
    field_blob = ' '.join(field_candidates).lower()
    business_blob = ' '.join(business_candidates).lower()
    metrics_blob = _safe_str(json.dumps(metrics_context or {}, ensure_ascii=False)).lower()
    full_blob = ' '.join([table_blob, field_blob, business_blob, metrics_blob]).strip()

    source_weights = [
        ('table_name', table_blob, 1.75),
        ('field_name', field_blob, 1.35),
        ('business_tag', business_blob, 0.9),
        ('metrics', metrics_blob, 0.35),
    ]

    best = None
    for item in lifecycle_entries or []:
        keywords = _normalize_string_list(item.get('keywords') or [])
        exclude_keywords = _normalize_string_list(item.get('exclude_keywords') or [])
        if not keywords:
            continue

        exclude_hit = False
        for ex_keyword in exclude_keywords:
            for ex_variant in _build_text_variants(ex_keyword, max_items=8):
                if _token_hit_in_blob(ex_variant, full_blob):
                    exclude_hit = True
                    break
            if exclude_hit:
                break
        if exclude_hit:
            continue

        score = 0.0
        evidence = []
        matched_tokens = []
        for keyword in keywords:
            keyword_variants = _build_text_variants(keyword, max_items=10)
            best_token = ''
            best_source = ''
            best_weight = 0.0
            for token in keyword_variants:
                for source_name, source_blob, base_weight in source_weights:
                    if not _token_hit_in_blob(token, source_blob):
                        continue
                    weight = base_weight + (0.2 if len(token) >= 6 else 0.0)
                    if weight > best_weight:
                        best_weight = weight
                        best_token = token
                        best_source = source_name
            if best_weight <= 0:
                continue
            score += best_weight
            if best_token and best_token not in matched_tokens:
                matched_tokens.append(best_token)
            evidence.append(f'{keyword} <- {best_source}:{best_token}')

        if score <= 0:
            continue
        confidence = min(98.0, round(42.0 + score * 10.8, 2))
        if (best is None) or (confidence > best['confidence']):
            best = {
                'lv1': item.get('lv1_name') or '',
                'lv2': item.get('lv2_name') or '',
                'lv3': item.get('lv3_name') or '',
                'full': item.get('full_name') or '',
                'display': item.get('display_name') or '',
                'confidence': confidence,
                'evidence': evidence[:8],
                'matched_tokens': matched_tokens[:12]
            }

    if not best:
        return {
            'lv1': '',
            'lv2': '',
            'lv3': '',
            'full': '',
            'display': '',
            'confidence': None,
            'source': 'RULE',
            'evidence': [],
            'matched_tokens': []
        }
    return {
        'lv1': best['lv1'],
        'lv2': best.get('lv2') or '',
        'lv3': best.get('lv3') or '',
        'full': best['full'],
        'display': best.get('display') or '',
        'confidence': best['confidence'],
        'source': 'RULE',
        'evidence': best.get('evidence') or [],
        'matched_tokens': best.get('matched_tokens') or []
    }

def _infer_lifecycle_stage_with_ai(table_name, table_name_cn, business_tags, metrics_context, lifecycle_entries, rule_result, lifecycle_name_context=None):
    default_result = {
        'status': 'SKIPPED',
        'lv1': '',
        'lv2': '',
        'lv3': '',
        'full': '',
        'display': '',
        'confidence': None,
        'reason': '',
        'evidence': [],
        'matched_tokens': [],
        'model': TABLE_TYPE_AI_MODEL or None,
        'error': '',
        'raw_output': '',
        'request_payload': {}
    }
    if not TABLE_TYPE_AI_ENABLED:
        default_result['status'] = 'DISABLED'
        return default_result
    if not TABLE_TYPE_AI_API_KEY or not TABLE_TYPE_AI_MODEL or not TABLE_TYPE_AI_OPENAI_URL:
        default_result['status'] = 'SKIPPED'
        default_result['error'] = 'Missing AI config'
        return default_result
    if not lifecycle_entries:
        default_result['status'] = 'SKIPPED'
        default_result['error'] = 'No lifecycle taxonomy entries'
        return default_result

    options = []
    option_lines = []
    for item in lifecycle_entries:
        lv1 = _safe_str(item.get('lv1_name'))
        lv2 = _safe_str(item.get('lv2_name'))
        lv3 = _safe_str(item.get('lv3_name'))
        full = _safe_str(item.get('full_name'))
        if not lv1 or not lv2 or not lv3 or not full:
            continue
        display = _safe_str(item.get('display_name')) or f'{lv2}-{lv3}'
        options.append({
            'lv1': lv1,
            'lv2': lv2,
            'lv3': lv3,
            'full': full,
            'display': display,
            'keywords': _normalize_string_list(item.get('keywords') or [])[:40],
        })
        option_lines.append(f'- {full} (display: {display})')
    if not options:
        default_result['status'] = 'SKIPPED'
        default_result['error'] = 'No valid lifecycle options'
        return default_result

    name_ctx = lifecycle_name_context if isinstance(lifecycle_name_context, dict) else {}
    ai_payload = {
        'table_name': _safe_str(table_name),
        'table_name_cn': _safe_str(table_name_cn),
        'table_name_candidates': _normalize_string_list(name_ctx.get('table_name_candidates') or [])[:80],
        'field_name_candidates': _normalize_string_list(name_ctx.get('field_name_candidates') or [])[:600],
        'business_tags': _normalize_string_list(business_tags),
        'metrics': metrics_context or {},
        'rule_suggestion': {
            'lv1': _safe_str((rule_result or {}).get('lv1')),
            'lv2': _safe_str((rule_result or {}).get('lv2')),
            'lv3': _safe_str((rule_result or {}).get('lv3')),
            'full': _safe_str((rule_result or {}).get('full')),
            'display': _safe_str((rule_result or {}).get('display')),
            'confidence': (rule_result or {}).get('confidence'),
            'matched_tokens': _normalize_string_list((rule_result or {}).get('matched_tokens') or [])[:20]
        }
    }
    default_result['request_payload'] = ai_payload

    system_prompt = (
        'You are a senior data-governance analyst. '
        'You must classify the table into exactly one lifecycle stage label from the provided taxonomy. '
        'Lifecycle keyword matching can use table_name and field_name signals, including Chinese/English names, '
        'full-pinyin, and pinyin initials. '
        'Use conservative confidence calibration: confidence >=80 only when multiple strong clues support the same lifecycle stage. '
        'If clues are weak or conflicting, confidence should be <=70. '
        'Return strict JSON only with keys: lv1, lv2, lv3, full, confidence, reason, evidence, matched_tokens. '
        'confidence is 0-100. evidence is an array of up to 5 short clues. '
        'matched_tokens is an array of up to 8 matched terms used by your decision.'
    )
    user_prompt = (
        'Allowed lifecycle labels (must choose one):\n'
        f'{chr(10).join(option_lines)}\n'
        'Input profile JSON:\n'
        f'{json.dumps(ai_payload, ensure_ascii=False)}\n'
        'Output JSON only.'
    )

    agent_runtime = _load_ai_agent_runtime_config(
        'lifecycle_classifier',
        default_system_prompt=system_prompt,
        default_user_prompt=user_prompt,
        template_vars={'payload_json': ai_payload},
        default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
        default_retry=AI_RUNTIME_FALLBACK_RETRY,
        default_max_tokens=4000,
        default_temperature=TABLE_TYPE_AI_TEMPERATURE,
        default_response_format='json',
    )
    max_attempts = max(1, int(agent_runtime.get('retry') or AI_RUNTIME_FALLBACK_RETRY or 1))
    last_error = ''
    last_content = ''
    for _ in range(max_attempts):
        try:
            content, _resp = _call_openai_chat([
                {'role': 'system', 'content': _safe_str(agent_runtime.get('system_prompt')) or system_prompt},
                {'role': 'user', 'content': _safe_str(agent_runtime.get('user_prompt')) or user_prompt}
            ], timeout_sec=int(agent_runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload={
                'max_tokens': int(agent_runtime.get('max_tokens') or 4000)
            })
            last_content = _safe_str(content)
            parsed = _extract_json_from_text(content)
            if not isinstance(parsed, dict):
                raise RuntimeError('AI lifecycle response is not valid JSON object')

            original_coerced = _coerce_lifecycle_ai_parsed(parsed)
            original_evidence = _normalize_string_list(
                original_coerced.get('evidence')
                if isinstance(original_coerced.get('evidence'), list)
                else (parsed.get('evidence') if isinstance(parsed.get('evidence'), list) else [])
            )
            original_reason = _safe_str(original_coerced.get('reason') or parsed.get('reason'))
            original_conf = _to_confidence_or_none(original_coerced.get('confidence') or parsed.get('confidence'))

            coerced = dict(original_coerced)
            matched = _resolve_lifecycle_ai_option(coerced, options)
            repair_used = False
            if not matched:
                repaired = _repair_lifecycle_label_with_ai(last_content, option_lines, ai_payload)
                if isinstance(repaired, dict):
                    coerced = _coerce_lifecycle_ai_parsed(repaired)
                    matched = _resolve_lifecycle_ai_option(coerced, options)
                    repair_used = bool(matched)
                    if matched:
                        parsed = repaired

            ai_evidence_raw = coerced.get('evidence') if coerced.get('evidence') is not None else parsed.get('evidence')
            ai_evidence = _normalize_string_list(ai_evidence_raw if isinstance(ai_evidence_raw, list) else [])
            if len(ai_evidence) < int(LIFECYCLE_AI_MIN_EVIDENCE_COUNT or 0) and original_evidence:
                ai_evidence = original_evidence

            ai_conf = _to_confidence_or_none(coerced.get('confidence') or parsed.get('confidence'))
            if ai_conf is None and original_conf is not None:
                ai_conf = original_conf
            ai_reason = _safe_str(coerced.get('reason') or parsed.get('reason')) or original_reason

            if not matched:
                raise RuntimeError('AI lifecycle label is not in allowed taxonomy')
            ai_matched_tokens = _normalize_string_list(
                coerced.get('matched_tokens')
                if isinstance(coerced.get('matched_tokens'), list)
                else (parsed.get('matched_tokens') if isinstance(parsed.get('matched_tokens'), list) else [])
            )
            return {
                'status': 'SUCCESS',
                'lv1': matched['lv1'],
                'lv2': matched['lv2'],
                'lv3': matched['lv3'],
                'full': matched['full'],
                'display': matched.get('display') or f"{matched['lv2']}-{matched['lv3']}",
                'confidence': ai_conf if ai_conf is not None else 70.0,
                'reason': ai_reason,
                'evidence': ai_evidence[:5],
                'matched_tokens': ai_matched_tokens[:8],
                'repair_used': repair_used,
                'model': TABLE_TYPE_AI_MODEL,
                'error': '',
                'raw_output': _truncate_text_for_log(last_content, max_len=12000),
                'request_payload': ai_payload,
                'ai_judged_at': beijing_now().strftime('%Y-%m-%d %H:%M:%S'),
            }
        except urllib.error.HTTPError as http_err:
            body = ''
            try:
                body = http_err.read().decode('utf-8', errors='ignore')
            except Exception:
                body = ''
            last_error = f'HTTP {http_err.code}: {body[:300]}'
        except urllib.error.URLError as url_err:
            last_error = f'URL error: {url_err}'
        except Exception as err:
            last_error = str(err)

    default_result['status'] = 'FAILED'
    default_result['error'] = last_error[:1000]
    default_result['raw_output'] = _truncate_text_for_log(last_content, max_len=12000)
    return default_result

def _merge_lifecycle_stage_decision(rule_result, ai_result):
    rule = rule_result or {}
    ai = ai_result or {}
    ai_ok = _safe_str(ai.get('status')).upper() == 'SUCCESS' and _safe_str(ai.get('full'))
    ai_conf = _to_confidence_or_none(ai.get('confidence'))
    ai_evidence = _normalize_string_list(ai.get('evidence'))
    ai_evidence_ok = len(ai_evidence) >= int(LIFECYCLE_AI_MIN_EVIDENCE_COUNT or 0)
    ai_judged_at = _safe_str(ai.get('ai_judged_at'))
    ai_common = {
        'ai_status': ai.get('status'),
        'ai_reason': _safe_str(ai.get('reason')),
        'ai_model': _safe_str(ai.get('model')),
        'ai_error': _safe_str(ai.get('error')),
        'ai_raw_output': _safe_str(ai.get('raw_output')),
        'ai_request_payload': ai.get('request_payload') if isinstance(ai.get('request_payload'), dict) else {},
        'ai_evidence': ai_evidence[:5],
        'ai_judged_at': ai_judged_at,
    }
    if ai_ok and ai_conf is not None and ai_conf >= float(LIFECYCLE_AI_PRIMARY_MIN_CONF) and ai_evidence_ok:
        review_status = 'PASS' if ai_conf >= float(LIFECYCLE_REVIEW_MIN_CONF) else 'NEED_REVIEW'
        return {
            'lv1': _safe_str(ai.get('lv1')),
            'lv2': _safe_str(ai.get('lv2')),
            'lv3': _safe_str(ai.get('lv3')),
            'full': _safe_str(ai.get('full')),
            'display': _safe_str(ai.get('display')),
            'confidence': ai_conf,
            'source': 'AI',
            'evidence': ai_evidence[:5],
            'matched_tokens': _normalize_string_list(ai.get('matched_tokens'))[:8],
            'review_status': review_status,
            'fallback_reason': '',
            **ai_common,
        }

    if _safe_str(rule.get('full')):
        fallback_reason = 'AI_UNAVAILABLE'
        if ai_ok and ai_conf is not None and ai_conf < float(LIFECYCLE_AI_PRIMARY_MIN_CONF):
            fallback_reason = 'AI_LOW_CONFIDENCE'
        elif ai_ok and not ai_evidence_ok:
            fallback_reason = 'AI_WEAK_EVIDENCE'
        return {
            'lv1': _safe_str(rule.get('lv1')),
            'lv2': _safe_str(rule.get('lv2')),
            'lv3': _safe_str(rule.get('lv3')),
            'full': _safe_str(rule.get('full')),
            'display': _safe_str(rule.get('display')),
            'confidence': _to_confidence_or_none(rule.get('confidence')),
            'source': 'RULE_FALLBACK',
            'evidence': _normalize_string_list(rule.get('evidence'))[:5],
            'matched_tokens': _normalize_string_list(rule.get('matched_tokens'))[:8],
            'review_status': 'NEED_REVIEW',
            'fallback_reason': fallback_reason,
            **ai_common,
        }

    return {
        'lv1': '',
        'lv2': '',
        'lv3': '',
        'full': '',
        'display': '',
        'confidence': None,
        'source': 'UNKNOWN',
        'evidence': [],
        'matched_tokens': [],
        'review_status': 'NEED_REVIEW',
        'fallback_reason': 'NO_MATCH',
        **ai_common,
    }

def _infer_lifecycle_stage(table_name, table_name_cn, business_tags, metrics_context, lifecycle_entries, lifecycle_name_context=None):
    rule_result = _infer_lifecycle_stage_rule(
        table_name, table_name_cn, business_tags, metrics_context, lifecycle_entries, lifecycle_name_context=lifecycle_name_context
    )
    ai_result = _infer_lifecycle_stage_with_ai(
        table_name, table_name_cn, business_tags, metrics_context, lifecycle_entries, rule_result, lifecycle_name_context=lifecycle_name_context
    )
    return _merge_lifecycle_stage_decision(rule_result, ai_result)

def _infer_lifecycle_stage_rule_only(table_name, table_name_cn, business_tags, metrics_context, lifecycle_entries, lifecycle_name_context=None):
    rule_result = _infer_lifecycle_stage_rule(
        table_name, table_name_cn, business_tags, metrics_context, lifecycle_entries, lifecycle_name_context=lifecycle_name_context
    )
    if _safe_str(rule_result.get('full')):
        return {
            'lv1': _safe_str(rule_result.get('lv1')),
            'lv2': _safe_str(rule_result.get('lv2')),
            'lv3': _safe_str(rule_result.get('lv3')),
            'full': _safe_str(rule_result.get('full')),
            'display': _safe_str(rule_result.get('display')),
            'confidence': _to_confidence_or_none(rule_result.get('confidence')),
            'source': 'RULE_FALLBACK',
            'evidence': _normalize_string_list(rule_result.get('evidence'))[:5],
            'matched_tokens': _normalize_string_list(rule_result.get('matched_tokens'))[:8],
            'review_status': 'NEED_REVIEW',
            'fallback_reason': 'AI_DISABLED_BY_TASK',
            'ai_status': 'DISABLED',
            'ai_reason': 'AI disabled by task config',
            'ai_model': _safe_str(TABLE_TYPE_AI_MODEL),
            'ai_error': '',
            'ai_raw_output': '',
            'ai_request_payload': {}
        }
    return {
        'lv1': '',
        'lv2': '',
        'lv3': '',
        'full': '',
        'display': '',
        'confidence': None,
        'source': 'UNKNOWN',
        'evidence': [],
        'matched_tokens': [],
        'review_status': 'NEED_REVIEW',
        'fallback_reason': 'NO_MATCH',
        'ai_status': 'DISABLED',
        'ai_reason': 'AI disabled by task config',
        'ai_model': _safe_str(TABLE_TYPE_AI_MODEL),
        'ai_error': '',
        'ai_raw_output': '',
        'ai_request_payload': {}
    }

def _infer_table_business_type(table_name, table_name_cn, row_count, has_time_increment, physical_pk_count, logical_pk_count, sensitive_field_count):
    table_token = _safe_str(table_name).lower()
    table_cn = _safe_str(table_name_cn)
    count_value = int(row_count or 0)

    dim_score = 0.0
    fact_score = 0.0
    score_signals = []

    def add_dim(score, signal):
        nonlocal dim_score
        dim_score += float(score)
        score_signals.append({'kind': 'DIM', 'score': float(score), 'signal': signal})

    def add_fact(score, signal):
        nonlocal fact_score
        fact_score += float(score)
        score_signals.append({'kind': 'FACT', 'score': float(score), 'signal': signal})

    dim_patterns = r'(dim|dict|dictionary|lookup|code|ref|master|base|basic|category|type|relation)'
    fact_patterns = r'(fact|dwd|dws|ads|ods|detail|txn|transaction|order|log|record|event|stat|push)'
    dim_cn_keywords = (
        '\u57fa\u7840', '\u57fa\u672c', '\u4e3b\u6570\u636e', '\u5b57\u5178', '\u5206\u7c7b', '\u7c7b\u578b', '\u5173\u7cfb', '\u5c5e\u6027'
    )
    fact_cn_keywords = (
        '\u4e8b\u5b9e', '\u660e\u7ec6', '\u8bb0\u5f55', '\u4ea4\u6613', '\u8ba2\u5355', '\u6d41\u6c34', '\u65e5\u5fd7', '\u7edf\u8ba1', '\u60c5\u51b5', '\u63a8\u9001'
    )

    if re.search(dim_patterns, table_token):
        add_dim(28, 'name_pattern_dim')
    if any(kw in table_cn for kw in dim_cn_keywords):
        add_dim(28, 'name_pattern_dim_cn')

    if re.search(fact_patterns, table_token):
        add_fact(28, 'name_pattern_fact')
    if any(kw in table_cn for kw in fact_cn_keywords):
        add_fact(28, 'name_pattern_fact_cn')

    if has_time_increment:
        add_fact(24, 'has_time_increment')
    if count_value >= 200000:
        add_fact(18, 'row_count_ge_200k')
    elif count_value >= 50000:
        add_fact(12, 'row_count_ge_50k')

    if count_value <= 20000:
        add_dim(12, 'row_count_le_20k')
    if int(physical_pk_count or 0) > 0:
        add_dim(12, 'has_physical_pk')
    if int(logical_pk_count or 0) > 0:
        add_dim(8, 'has_logical_pk')
    if int(sensitive_field_count or 0) >= 8:
        add_fact(8, 'sensitive_field_ge_8')

    total = dim_score + fact_score
    if total <= 0:
        table_type = 'FACT'
        confidence = 50.0
    elif dim_score >= fact_score:
        table_type = 'DIM'
        confidence = round((dim_score / total) * 100, 2)
    else:
        table_type = 'FACT'
        confidence = round((fact_score / total) * 100, 2)

    return {
        'code': table_type,
        'label': _table_type_label(table_type),
        'confidence': confidence,
        'detail': {
            'dim_score': round(dim_score, 2),
            'fact_score': round(fact_score, 2),
            'signals': score_signals
        }
    }

def _json_dumps_compact(value, default_value):
    payload = _json_safe(value if value is not None else default_value)
    try:
        return json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    except Exception:
        return json.dumps(_json_safe(default_value), ensure_ascii=False)

def _extract_json_from_text(raw_text):
    text_value = _safe_str(raw_text)
    if not text_value:
        return None
    try:
        parsed = json.loads(text_value)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    fenced_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text_value, flags=re.S)
    if fenced_match:
        try:
            parsed = json.loads(fenced_match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    start_idx = text_value.find('{')
    end_idx = text_value.rfind('}')
    if start_idx >= 0 and end_idx > start_idx:
        try:
            parsed = json.loads(text_value[start_idx:end_idx + 1])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    # Robust extraction: find a balanced top-level JSON object span, ignoring braces inside strings.
    quote_char = ''
    escaped = False
    brace_depth = 0
    obj_start = -1
    for idx, ch in enumerate(text_value):
        if quote_char:
            if escaped:
                escaped = False
                continue
            if ch == '\\':
                escaped = True
                continue
            if ch == quote_char:
                quote_char = ''
            continue
        if ch in ('"', "'"):
            quote_char = ch
            continue
        if ch == '{':
            if brace_depth == 0:
                obj_start = idx
            brace_depth += 1
            continue
        if ch == '}':
            if brace_depth > 0:
                brace_depth -= 1
                if brace_depth == 0 and obj_start >= 0:
                    candidate = text_value[obj_start:idx + 1]
                    try:
                        parsed = json.loads(candidate)
                        if isinstance(parsed, dict):
                            return parsed
                    except Exception:
                        pass
                    obj_start = -1
    return None

def _normalize_ai_table_type(raw_value):
    token = _safe_str(raw_value).upper()
    if token in ('DIM', 'DIMENSION', 'D'):
        return 'DIM'
    if token in ('FACT', 'F'):
        return 'FACT'
    if token in ('\u7ef4\u8868',):
        return 'DIM'
    if token in ('\u4e8b\u5b9e\u8868',):
        return 'FACT'
    return ''


def _pick_nested_dict_value(data, paths):
    if not isinstance(data, dict):
        return None
    for path in paths:
        if not isinstance(path, (list, tuple)):
            continue
        cur = data
        found = True
        for key in path:
            if not isinstance(cur, dict) or key not in cur:
                found = False
                break
            cur = cur[key]
        if found:
            return cur
    return None


def _coerce_table_type_ai_parsed(parsed):
    if not isinstance(parsed, dict):
        return {}
    table_type_raw = (
        parsed.get('table_type')
        or parsed.get('type')
        or parsed.get('label')
        or parsed.get('predicted_table_type')
        or parsed.get('predictedTableType')
        or _pick_nested_dict_value(parsed, [
            ('tableSummary', 'predictedTableType'),
            ('table_summary', 'predicted_table_type'),
            ('table_summary', 'table_type'),
            ('classification', 'table_type'),
            ('prediction', 'tableType'),
            ('prediction', 'table_type'),
            ('result', 'table_type'),
        ])
    )
    confidence_raw = (
        parsed.get('confidence')
        or parsed.get('prediction_confidence')
        or parsed.get('predictionConfidence')
        or _pick_nested_dict_value(parsed, [
            ('tableSummary', 'predictionConfidence'),
            ('table_summary', 'prediction_confidence'),
            ('classification', 'confidence'),
            ('prediction', 'confidence'),
        ])
    )
    reason_raw = (
        parsed.get('reason')
        or parsed.get('classification_reason')
        or _pick_nested_dict_value(parsed, [
            ('tableSummary', 'reason'),
            ('classification', 'reason'),
            ('prediction', 'reason'),
        ])
    )
    tags_raw = (
        parsed.get('business_tags')
        or parsed.get('tags')
        or parsed.get('businessTags')
        or _pick_nested_dict_value(parsed, [
            ('label_interpretation', 'business_tags'),
            ('businessTags',),
            ('tags',),
        ])
    )
    tags_conf_raw = parsed.get('business_tags_conf') or parsed.get('businessTagsConf')
    tags_reason_raw = parsed.get('business_tags_reason') or parsed.get('businessTagsReason')
    return {
        'table_type': _normalize_ai_table_type(table_type_raw),
        'confidence': _to_confidence_or_none(confidence_raw),
        'reason': _safe_str(reason_raw),
        'business_tags': tags_raw,
        'business_tags_conf': tags_conf_raw,
        'business_tags_reason': tags_reason_raw,
        'coercion_source': 'normalized',
    }


def _flatten_lifecycle_ai_object(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        text_value = _safe_str(value)
        if not text_value:
            return {}
        nested = _extract_json_from_text(text_value)
        return nested if isinstance(nested, dict) else {'label': text_value}
    return {}


def _coerce_lifecycle_ai_parsed(parsed):
    if not isinstance(parsed, dict):
        return {}

    coerced = dict(parsed)
    nested_sources = []
    for key in ('lifecycle', 'lifecycleStage', 'lifecycle_stage', 'stage'):
        raw_value = parsed.get(key)
        if isinstance(raw_value, dict):
            nested_sources.append(raw_value)
        elif isinstance(raw_value, str) and _safe_str(raw_value):
            nested_sources.append(_flatten_lifecycle_ai_object(raw_value))

    label_interp = parsed.get('label_interpretation')
    if isinstance(label_interp, dict):
        nested_sources.append(_flatten_lifecycle_ai_object(label_interp.get('lifecycle')))

    for nested in nested_sources:
        if not isinstance(nested, dict):
            continue
        for field_name in ('lv1', 'lv2', 'lv3', 'full', 'label', 'confidence', 'reason', 'evidence', 'matched_tokens'):
            if field_name in nested and not coerced.get(field_name):
                coerced[field_name] = nested.get(field_name)
        if nested.get('label') and not coerced.get('full'):
            coerced['full'] = nested.get('label')

    for alias_key, target_key in (
        ('stage_lv1', 'lv1'),
        ('stage_lv2', 'lv2'),
        ('stage_lv3', 'lv3'),
        ('lifecycle_label_lv1', 'lv1'),
        ('lifecycle_label_lv2', 'lv2'),
        ('lifecycle_label_lv3', 'lv3'),
        ('lifecycle_label_full', 'full'),
        ('lifecycle_label', 'full'),
    ):
        if coerced.get(alias_key) and not coerced.get(target_key):
            coerced[target_key] = coerced.get(alias_key)

    lifecycle_text = _safe_str(
        coerced.get('full')
        or coerced.get('label')
        or coerced.get('lifecycle')
        or coerced.get('stage')
        or coerced.get('lifecycle_stage')
    )
    if lifecycle_text and '-' in lifecycle_text and not coerced.get('full'):
        coerced['full'] = lifecycle_text
    if lifecycle_text and not coerced.get('lifecycle_token'):
        coerced['lifecycle_token'] = lifecycle_text
    return coerced


def _split_lifecycle_label_tokens(text, max_items=24):
    text_value = _safe_str(text)
    if not text_value:
        return []
    tokens = []
    for part in re.split(r'[-/、，,。\s]+', text_value):
        token = _safe_str(part)
        if len(token) >= 2 and token not in tokens:
            tokens.append(token)
    return tokens[:max_items]


def _lifecycle_label_bigrams(text, max_items=32):
    text_value = _safe_str(text)
    if len(text_value) < 2:
        return []
    grams = []
    for idx in range(len(text_value) - 1):
        gram = text_value[idx:idx + 2]
        if gram not in grams:
            grams.append(gram)
        if len(grams) >= max_items:
            break
    return grams


def _score_lifecycle_semantic_match(coerced, item):
    if not isinstance(coerced, dict) or not isinstance(item, dict):
        return 0
    item_blob_parts = []
    for field_name in ('lv1', 'lv2', 'lv3', 'full', 'display'):
        item_blob_parts.append(_safe_str(item.get(field_name)))
    item_blob_parts.extend(_normalize_string_list(item.get('keywords') or [])[:24])
    item_blob = ' '.join([part for part in item_blob_parts if part]).lower()
    if not item_blob:
        return 0

    score = 0
    ai_texts = [
        _safe_str(coerced.get('lv1')),
        _safe_str(coerced.get('lv2')),
        _safe_str(coerced.get('lv3')),
        _safe_str(coerced.get('full')),
        _safe_str(coerced.get('lifecycle_token')),
    ]
    for text in ai_texts:
        text_value = _safe_str(text)
        if not text_value:
            continue
        text_lower = text_value.lower()
        if text_lower in item_blob:
            score += 42
        for token in _split_lifecycle_label_tokens(text_value):
            token_lower = token.lower()
            if len(token_lower) >= 2 and token_lower in item_blob:
                score += 24
        for gram in _lifecycle_label_bigrams(text_value):
            if gram in item_blob:
                score += 12

    for ai_field, weight in (('lv2', 36), ('lv3', 30)):
        ai_value = _safe_str(coerced.get(ai_field)).lower()
        if len(ai_value) >= 2 and ai_value in item_blob:
            score += weight
    return score


def _score_lifecycle_option_match(token, item):
    if not token or not isinstance(item, dict):
        return 0
    score = 0
    for field_name in ('full', 'display', 'lv3', 'lv2', 'lv1'):
        field_value = _safe_str(item.get(field_name))
        if not field_value:
            continue
        if token == field_value:
            score = max(score, 100)
        elif token in field_value:
            score = max(score, 60 + min(len(token), 20))
        elif field_value in token:
            score = max(score, 40 + min(len(field_value), 20))
    for keyword in _normalize_string_list(item.get('keywords') or [])[:30]:
        keyword_value = _safe_str(keyword)
        if not keyword_value:
            continue
        if token == keyword_value:
            score = max(score, 90)
        elif token in keyword_value or keyword_value in token:
            score = max(score, 55 + min(len(keyword_value), 15))
    return score


def _resolve_lifecycle_ai_option(parsed, options):
    if not isinstance(parsed, dict) or not options:
        return None

    coerced = _coerce_lifecycle_ai_parsed(parsed)
    allowed_full_set = {item['full'] for item in options}
    allowed_pair_map = {(item['lv1'], item['lv2'], item['lv3']): item for item in options}

    ai_lv1 = _safe_str(coerced.get('lv1'))
    ai_lv2 = _safe_str(coerced.get('lv2'))
    ai_lv3 = _safe_str(coerced.get('lv3'))
    ai_full = _safe_str(coerced.get('full'))
    if not ai_full and ai_lv1 and ai_lv2 and ai_lv3:
        matched_pair = allowed_pair_map.get((ai_lv1, ai_lv2, ai_lv3))
        if matched_pair:
            return matched_pair
    if ai_full in allowed_full_set:
        return next((item for item in options if item['full'] == ai_full), None)
    if ai_lv1 and ai_lv2 and ai_lv3:
        matched_triplet = next(
            (item for item in options if item['lv1'] == ai_lv1 and item['lv2'] == ai_lv2 and item['lv3'] == ai_lv3),
            None
        )
        if matched_triplet:
            return matched_triplet

    lifecycle_token = _safe_str(coerced.get('lifecycle_token') or coerced.get('full') or coerced.get('label'))
    if not lifecycle_token:
        return None

    exact_matches = [
        item for item in options
        if lifecycle_token in (item.get('full'), item.get('display'), item.get('lv3'), item.get('lv2'), item.get('lv1'))
    ]
    if len(exact_matches) == 1:
        return exact_matches[0]

    partial_matches = []
    for item in options:
        score = _score_lifecycle_option_match(lifecycle_token, item)
        if score > 0:
            partial_matches.append((score, item))
    if not partial_matches and '-' in lifecycle_token:
        token_parts = [part.strip() for part in lifecycle_token.split('-') if part.strip()]
        if token_parts:
            for item in options:
                item_parts = [
                    _safe_str(item.get('lv1')),
                    _safe_str(item.get('lv2')),
                    _safe_str(item.get('lv3')),
                ]
                overlap = sum(1 for part in token_parts if part in item_parts)
                if overlap >= 2:
                    partial_matches.append((50 + overlap * 15, item))
                elif token_parts[-1] and token_parts[-1] == _safe_str(item.get('lv3')):
                    partial_matches.append((70, item))
    if not partial_matches:
        semantic_matches = []
        for item in options:
            semantic_score = _score_lifecycle_semantic_match(coerced, item)
            if semantic_score >= 36:
                semantic_matches.append((semantic_score, item))
        if semantic_matches:
            semantic_matches.sort(key=lambda row: row[0], reverse=True)
            if len(semantic_matches) == 1 or semantic_matches[0][0] > semantic_matches[1][0]:
                return semantic_matches[0][1]
        return None
    partial_matches.sort(key=lambda row: row[0], reverse=True)
    if len(partial_matches) == 1 or partial_matches[0][0] > partial_matches[1][0]:
        return partial_matches[0][1]
    return None


def _repair_lifecycle_label_with_ai(raw_text, option_lines, ai_payload):
    if not _safe_str(raw_text):
        return None
    if not TABLE_TYPE_AI_API_KEY or not TABLE_TYPE_AI_MODEL or not TABLE_TYPE_AI_OPENAI_URL:
        return None
    system_prompt = (
        '你是生命周期标签结构化助手。请将输入文本映射为严格JSON，且 full 必须完全等于允许标签之一。'
        '不要新增事实；若无法确定，仍选择最接近的允许标签。'
        '输出只能是JSON对象，键包含: lv1, lv2, lv3, full, confidence, reason, evidence, matched_tokens。'
    )
    repair_payload = {
        'table_name': _safe_str((ai_payload or {}).get('table_name')),
        'table_name_cn': _safe_str((ai_payload or {}).get('table_name_cn')),
        'table_name_candidates': _normalize_string_list((ai_payload or {}).get('table_name_candidates') or [])[:40],
        'field_name_candidates': _normalize_string_list((ai_payload or {}).get('field_name_candidates') or [])[:120],
        'business_tags': _normalize_string_list((ai_payload or {}).get('business_tags') or [])[:12],
    }
    user_prompt = (
        '【允许标签】\n'
        f'{chr(10).join(option_lines)}\n'
        '【输入画像】\n'
        f'{json.dumps(repair_payload, ensure_ascii=False)}\n'
        '【原始文本】\n'
        f'{_truncate_text_for_log(raw_text, max_len=12000)}\n'
        '请仅输出严格JSON对象；禁止参考任何规则回退建议，必须独立判断。'
    )
    runtime = _load_ai_agent_runtime_config(
        'lifecycle_classifier',
        default_system_prompt=system_prompt,
        default_user_prompt=user_prompt,
        template_vars={'payload_json': ai_payload},
        default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
        default_retry=1,
        default_max_tokens=2000,
        default_temperature=TABLE_TYPE_AI_TEMPERATURE,
        default_response_format='json',
    )
    try:
        repaired_text, _ = _call_openai_chat([
            {'role': 'system', 'content': _safe_str(runtime.get('system_prompt')) or system_prompt},
            {'role': 'user', 'content': _safe_str(runtime.get('user_prompt')) or user_prompt}
        ], timeout_sec=int(runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload={
            'max_tokens': int(runtime.get('max_tokens') or 2000)
        })
        repaired = _extract_json_from_text(repaired_text)
        return repaired if isinstance(repaired, dict) else None
    except Exception:
        return None

def _to_confidence_or_none(value):
    if value is None or value == '':
        return None
    try:
        parsed = float(value)
    except Exception:
        return None
    return max(0.0, min(100.0, round(parsed, 2)))

def _normalize_business_tags(raw_tags, max_items=5):
    if isinstance(raw_tags, str):
        raw_tags = [segment.strip() for segment in raw_tags.split(',') if segment.strip()]
    if not isinstance(raw_tags, list):
        return []
    normalized = []
    for item in raw_tags:
        tag = _safe_str(item)
        if not tag or tag in normalized:
            continue
        normalized.append(tag)
        if len(normalized) >= max_items:
            break
    return normalized

def _normalize_tag_conf_list(raw_value):
    if isinstance(raw_value, dict):
        raw_value = [{'tag': k, 'confidence': v} for k, v in raw_value.items()]
    if not isinstance(raw_value, list):
        return []
    rows = []
    for item in raw_value:
        if isinstance(item, dict):
            tag = _safe_str(item.get('tag') or item.get('name'))
            conf = _to_confidence_or_none(item.get('confidence'))
        else:
            tag = _safe_str(item)
            conf = None
        if not tag:
            continue
        rows.append({'tag': tag, 'confidence': conf})
        if len(rows) >= 5:
            break
    return rows

def _normalize_tag_reason_list(raw_value):
    if isinstance(raw_value, dict):
        raw_value = [{'tag': k, 'reason': v} for k, v in raw_value.items()]
    if not isinstance(raw_value, list):
        return []
    rows = []
    for item in raw_value:
        if isinstance(item, dict):
            tag = _safe_str(item.get('tag') or item.get('name'))
            reason = _safe_str(item.get('reason') or item.get('why'))
        else:
            tag = _safe_str(item)
            reason = ''
        if not tag:
            continue
        rows.append({'tag': tag, 'reason': reason})
        if len(rows) >= 5:
            break
    return rows

def _build_ai_sensitive_metrics(sensitive_items, min_score=40.0):
    try:
        threshold = float(min_score)
    except Exception:
        threshold = 40.0

    kept_items = []
    for item in (sensitive_items or []):
        try:
            score_value = float(item.total_score or 0)
        except Exception:
            score_value = 0.0
        # AI input uses only strong sensitive hits.
        if score_value <= threshold:
            continue
        kept_items.append(item)

    sensitive_type_distribution = {}
    sensitive_level_distribution = {}
    sensitive_match_rate_values = []
    sensitive_top_findings = []
    sensitive_field_count = len({
        _safe_str(item.field_name).lower()
        for item in kept_items
        if _safe_str(item.field_name)
    })

    for item in kept_items:
        sensitive_type_name = _safe_str(item.sensitive_type)
        if sensitive_type_name:
            sensitive_type_distribution[sensitive_type_name] = sensitive_type_distribution.get(sensitive_type_name, 0) + 1
        sensitive_level_name = _safe_str(item.level_name or item.sensitive_level)
        if sensitive_level_name:
            sensitive_level_distribution[sensitive_level_name] = sensitive_level_distribution.get(sensitive_level_name, 0) + 1
        try:
            sensitive_match_rate_values.append(float(item.match_rate or 0))
        except Exception:
            pass
        sensitive_top_findings.append({
            'field_name': _safe_str(item.field_name),
            'sensitive_type': sensitive_type_name,
            'sensitive_level': sensitive_level_name,
            'match_rate': round(float(item.match_rate or 0), 2),
            'match_count': int(item.match_count or 0),
            'total_count': int(item.total_count or 0),
            'total_score': round(float(item.total_score or 0), 2)
        })

    sensitive_top_findings.sort(
        key=lambda x: (
            float(x.get('total_score') or 0),
            float(x.get('match_rate') or 0),
            int(x.get('match_count') or 0)
        ),
        reverse=True
    )

    avg_sensitive_match_rate = (
        round(sum(sensitive_match_rate_values) / len(sensitive_match_rate_values), 2)
        if sensitive_match_rate_values else None
    )

    return {
        'score_threshold_gt': round(threshold, 2),
        'raw_item_count': len(sensitive_items or []),
        'kept_item_count': len(kept_items),
        'filtered_out_count': max(0, len(sensitive_items or []) - len(kept_items)),
        'sensitive_field_count': sensitive_field_count,
        'type_distribution': sensitive_type_distribution,
        'level_distribution': sensitive_level_distribution,
        'avg_match_rate': avg_sensitive_match_rate,
        'top_findings': sensitive_top_findings[:8]
    }

def _build_table_ai_payload(table, table_fields, metrics_context, rule_result):
    table_field_names = [_safe_str(f.field_name) for f in (table_fields or []) if _safe_str(f.field_name)]
    payload = {
        'source_id': _safe_str(table.source_id),
        'schema_name': _safe_str(table.schema_name),
        'table_name': _safe_str(table.table_name),
        'table_name_cn': _safe_str(table.table_name_cn),
        'field_names': table_field_names[:200],
        'metrics': metrics_context,
        'rule_prediction': {
            'table_type': rule_result.get('code'),
            'confidence': rule_result.get('confidence'),
            'detail': rule_result.get('detail') or {}
        }
    }
    return payload

def _resolve_openai_chat_url():
    base_url = _safe_str(TABLE_TYPE_AI_OPENAI_URL).rstrip('/')
    if not base_url:
        return ''
    if base_url.endswith('/chat/completions'):
        return base_url
    if base_url.endswith('/v1'):
        return f'{base_url}/chat/completions'
    # new-api 等中转：根路径 POST 返回 HTML，真实接口在 /v1/chat/completions
    try:
        from urllib.parse import urlparse
        parsed = urlparse(base_url)
        path = (parsed.path or '').rstrip('/')
        if path in ('', ''):
            return f'{base_url}/v1/chat/completions'
    except Exception:
        pass
    return f'{base_url}/chat/completions'


def _openai_auth_headers():
    """DeepSeek 仅识别 Authorization: Bearer；勿附加其它厂商风格的 api-key 头。"""
    key = _safe_str(TABLE_TYPE_AI_API_KEY)
    return {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {key}',
    }


def _format_ai_http_error(http_code, endpoint, model_name, err_body):
    msg = (
        f"HTTP {http_code} from {endpoint} | "
        f"model={_safe_str(model_name)} | body={_safe_str(err_body)[:1200]}"
    )
    if int(http_code or 0) == 401:
        msg += (
            ' | 提示：请在 https://platform.deepseek.com/api_keys 创建/重置 DeepSeek 官方 API Key，'
            '写入 .env 的 TABLE_TYPE_AI_API_KEY（勿用 Moonshot/讯飞等其它平台的 sk- 密钥），'
            '保存后重启应用。'
        )
    elif int(http_code or 0) == 402:
        msg += ' | 提示：DeepSeek 账户余额不足，请在平台充值后重试。'
    return msg


def _render_ai_prompt_template(template_text, template_vars=None):
    text = _safe_str(template_text)
    if not text:
        return ''
    values = template_vars if isinstance(template_vars, dict) else {}
    rendered = text
    for key, value in values.items():
        key_text = _safe_str(key)
        if not key_text:
            continue
        if isinstance(value, (dict, list)):
            replacement = json.dumps(value, ensure_ascii=False)
        else:
            replacement = _safe_str(value)
        rendered = rendered.replace('{{' + key_text + '}}', replacement)
    return rendered


def _load_ai_agent_runtime_config(
    agent_code,
    *,
    default_system_prompt='',
    default_user_prompt='',
    template_vars=None,
    default_timeout_sec=25,
    default_retry=2,
    default_max_tokens=2000,
    default_temperature=0.0,
    default_response_format='json',
):
    config = {
        'agent_code': _safe_str(agent_code),
        'enabled': True,
        'system_prompt': _safe_str(default_system_prompt),
        'user_prompt': _safe_str(default_user_prompt),
        'timeout_sec': int(default_timeout_sec or 25),
        'retry': max(1, int(default_retry or 1)),
        'max_tokens': max(128, int(default_max_tokens or 2000)),
        'temperature': float(TABLE_TYPE_AI_TEMPERATURE),
        'response_format': _safe_str(default_response_format).lower() or 'json',
        'model': _safe_str(TABLE_TYPE_AI_MODEL),
        'asset_version': 0,
        'asset_id': '',
        'source': 'fallback',
        'runtime_config': {},
    }
    try:
        ensure_ai_ask_schema()
        row = AiAgentPromptAsset.query.filter_by(agent_code=_safe_str(agent_code)).first()
        if not row:
            return config
        if not bool(row.enabled):
            config['enabled'] = False
            config['source'] = 'asset_disabled'
            return config
        if _safe_str(row.status).upper() not in ('ACTIVE', 'DRAFT'):
            config['enabled'] = False
            config['source'] = 'asset_inactive'
            return config

        runtime_cfg = parse_json_field(row.runtime_config_json, {})
        if not isinstance(runtime_cfg, dict):
            runtime_cfg = {}
        # Model source is env-only.
        if 'model' in runtime_cfg:
            runtime_cfg = dict(runtime_cfg)
            runtime_cfg.pop('model', None)

        asset_system_prompt = _safe_str(row.prompt_system)
        system_prompt = asset_system_prompt or config['system_prompt']
        default_system_prompt = _safe_str(default_system_prompt)
        if default_system_prompt:
            default_has_contract = any(
                token in default_system_prompt
                for token in ('table_type', 'lv1', 'lv2', 'lv3', 'business_tags', 'overview', 'extraction_strategy')
            )
            asset_has_contract = any(
                token in asset_system_prompt
                for token in ('table_type', 'lv1', 'lv2', 'lv3', 'business_tags', 'overview', 'extraction_strategy')
            ) if asset_system_prompt else False
            if default_has_contract and not asset_has_contract:
                system_prompt = default_system_prompt
        user_template = _safe_str(row.prompt_user_template)
        user_prompt = _render_ai_prompt_template(user_template, template_vars=template_vars) if user_template else config['user_prompt']
        default_user_prompt = _safe_str(default_user_prompt)
        if default_user_prompt and (not user_template or len(_safe_str(user_prompt)) < 80):
            user_prompt = default_user_prompt

        timeout_sec = int(runtime_cfg.get('timeout_sec') or config['timeout_sec'])
        if int(timeout_sec or 0) <= 0:
            timeout_sec = int(config['timeout_sec'])
        retry = max(1, int(runtime_cfg.get('retry') or config['retry']))
        max_tokens = max(128, int(runtime_cfg.get('max_tokens') or config['max_tokens']))
        temperature = float(config['temperature'])
        response_format = _safe_str(runtime_cfg.get('response_format') or row.response_format or config['response_format']).lower()
        if response_format not in ('json', 'markdown'):
            response_format = config['response_format']

        # Model source is env-only. Ignore per-agent DB/runtime model overrides.
        model_name = _safe_str(config['model']) or config['model']

        config.update({
            'system_prompt': system_prompt,
            'user_prompt': user_prompt,
            'timeout_sec': timeout_sec,
            'retry': retry,
            'max_tokens': max_tokens,
            'temperature': temperature,
            'response_format': response_format,
            'model': model_name,
            'asset_version': int(row.version_no or 0),
            'asset_id': _safe_str(row.asset_id),
            'source': 'asset',
            'runtime_config': dict(runtime_cfg),
        })
    except Exception as e:
        app.logger.warning(f'load ai agent runtime config failed({agent_code}): {e}')
    return config

def _merge_runtime_settings(*configs):
    merged = {}
    for cfg in configs:
        if isinstance(cfg, dict):
            merged.update(cfg)
    return merged

def _runtime_int(cfg, key, default_value, min_value=1, max_value=200000):
    try:
        val = int((cfg or {}).get(key, default_value))
    except Exception:
        val = int(default_value)
    if val < min_value:
        val = min_value
    if val > max_value:
        val = max_value
    return val

def _runtime_float(cfg, key, default_value, min_value=None, max_value=None):
    try:
        val = float((cfg or {}).get(key, default_value))
    except Exception:
        val = float(default_value)
    if min_value is not None:
        val = max(float(min_value), val)
    if max_value is not None:
        val = min(float(max_value), val)
    return val

def _call_openai_chat(messages, timeout_sec=None, temperature=None, extra_payload=None):
    endpoint = _resolve_openai_chat_url()
    if not endpoint:
        raise RuntimeError('AI endpoint is empty')

    temp_value = TABLE_TYPE_AI_TEMPERATURE if temperature is None else temperature
    request_payload = {
        'model': TABLE_TYPE_AI_MODEL,
        'temperature': float(temp_value),
        'messages': messages
    }
    if isinstance(extra_payload, dict):
        for k, v in extra_payload.items():
            request_payload[k] = v
    request_payload['temperature'] = _normalize_temperature_for_model(
        request_payload.get('model'),
        request_payload.get('temperature'),
    )

    headers = _openai_auth_headers()
    timeout_value = int(timeout_sec) if timeout_sec else int(AI_RUNTIME_FALLBACK_TIMEOUT_SEC)
    payload_attempts = [dict(request_payload)]
    if 'max_tokens' in request_payload and 'max_completion_tokens' not in request_payload:
        alt = dict(request_payload)
        alt['max_completion_tokens'] = alt.pop('max_tokens')
        payload_attempts.append(alt)

    raw = ''
    last_error = ''
    for idx, payload in enumerate(payload_attempts):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        request_obj = urllib.request.Request(endpoint, data=body, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(request_obj, timeout=timeout_value) as response:
                raw = response.read().decode('utf-8', errors='ignore')
            last_error = ''
            break
        except urllib.error.HTTPError as http_err:
            err_body = ''
            try:
                err_body = http_err.read().decode('utf-8', errors='ignore')
            except Exception:
                err_body = ''
            last_error = _format_ai_http_error(
                getattr(http_err, 'code', 'ERR'),
                endpoint,
                payload.get('model'),
                err_body,
            )
            if int(getattr(http_err, 'code', 0) or 0) == 400 and idx < len(payload_attempts) - 1:
                app.logger.warning('AI chat request got 400, retrying with max_completion_tokens.')
                continue
            raise RuntimeError(last_error)
        except Exception as req_err:
            raise RuntimeError(f"AI request failed: {_safe_str(req_err)}")

    if last_error:
        raise RuntimeError(last_error)

    response_json = json.loads(raw)
    choices = response_json.get('choices') if isinstance(response_json, dict) else None
    if not isinstance(choices, list) or not choices:
        raise RuntimeError('AI response missing choices')
    message_obj = choices[0].get('message') if isinstance(choices[0], dict) else None
    content = message_obj.get('content') if isinstance(message_obj, dict) else ''
    if not _safe_str(content) and isinstance(message_obj, dict):
        # Non-stream: only fall back to reasoning when there is no final answer body.
        content = message_obj.get('reasoning_content') or content
    if not content and isinstance(choices[0], dict):
        content = choices[0].get('text') or content
    if not content and isinstance(response_json, dict):
        content = response_json.get('output_text') or content
        if not content and isinstance(response_json.get('output'), list):
            parts = []
            for out_item in response_json.get('output'):
                if not isinstance(out_item, dict):
                    continue
                out_content = out_item.get('content')
                if isinstance(out_content, list):
                    for c in out_content:
                        if isinstance(c, dict):
                            parts.append(_safe_str(c.get('text') or c.get('content')))
                else:
                    parts.append(_safe_str(out_content))
            content = '\n'.join([p for p in parts if p]) if parts else content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                parts.append(_safe_str(part.get('text') or part.get('content')))
            else:
                parts.append(_safe_str(part))
        content = '\n'.join([p for p in parts if p])
    return _safe_str(content), response_json


def _call_openai_chat_stream(messages, timeout_sec=None, temperature=None, extra_payload=None, on_delta_fn=None):
    endpoint = _resolve_openai_chat_url()
    if not endpoint:
        raise RuntimeError('AI endpoint is empty')

    temp_value = TABLE_TYPE_AI_TEMPERATURE if temperature is None else temperature
    request_payload = {
        'model': TABLE_TYPE_AI_MODEL,
        'temperature': float(temp_value),
        'messages': messages,
        'stream': True,
    }
    if isinstance(extra_payload, dict):
        for k, v in extra_payload.items():
            request_payload[k] = v
    request_payload['stream'] = True
    request_payload['temperature'] = _normalize_temperature_for_model(
        request_payload.get('model'),
        request_payload.get('temperature'),
    )

    headers = _openai_auth_headers()
    timeout_value = int(timeout_sec) if timeout_sec else int(AI_RUNTIME_FALLBACK_TIMEOUT_SEC)

    payload_attempts = [dict(request_payload)]
    if 'max_tokens' in request_payload and 'max_completion_tokens' not in request_payload:
        alt = dict(request_payload)
        alt['max_completion_tokens'] = alt.pop('max_tokens')
        payload_attempts.append(alt)

    content_chunks = []
    reasoning_chunks = []
    usage_json = {}
    model_name = ''
    last_error = ''

    def _emit_stream_delta_piece(piece_text, piece_kind='content'):
        text = _safe_text_keep_whitespace(piece_text)
        if text == '':
            return
        if piece_kind == 'reasoning':
            reasoning_chunks.append(text)
        else:
            content_chunks.append(text)
        if not callable(on_delta_fn):
            return
        try:
            on_delta_fn(text, piece_kind)
        except TypeError:
            try:
                on_delta_fn(text)
            except Exception:
                pass
        except Exception:
            pass

    for idx, payload in enumerate(payload_attempts):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        request_obj = urllib.request.Request(endpoint, data=body, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(request_obj, timeout=timeout_value) as response:
                while True:
                    line = response.readline()
                    if not line:
                        break
                    line_text = _safe_text_keep_whitespace(line.decode('utf-8', errors='ignore')).strip()
                    if not line_text:
                        continue
                    if not line_text.startswith('data:'):
                        continue
                    data_text = _safe_text_keep_whitespace(line_text[5:]).strip()
                    if not data_text:
                        continue
                    if data_text == '[DONE]':
                        break
                    try:
                        event_json = json.loads(data_text)
                    except Exception:
                        continue
                    if not model_name and isinstance(event_json, dict):
                        model_name = _safe_str(event_json.get('model'))

                    choices = event_json.get('choices') if isinstance(event_json, dict) else None
                    if isinstance(choices, list) and choices:
                        choice0 = choices[0] if isinstance(choices[0], dict) else {}
                        delta_obj = choice0.get('delta') if isinstance(choice0.get('delta'), dict) else {}
                        reasoning_delta = _safe_text_keep_whitespace(delta_obj.get('reasoning_content'))
                        content_delta = _safe_text_keep_whitespace(delta_obj.get('content'))
                        if not content_delta:
                            content_delta = _safe_text_keep_whitespace(delta_obj.get('text'))
                        if reasoning_delta:
                            _emit_stream_delta_piece(reasoning_delta, 'reasoning')
                        if content_delta:
                            _emit_stream_delta_piece(content_delta, 'content')
                        if not reasoning_delta and not content_delta and isinstance(choice0.get('message'), dict):
                            msg_obj = choice0.get('message', {})
                            reasoning_delta = _safe_text_keep_whitespace(msg_obj.get('reasoning_content'))
                            content_delta = _safe_text_keep_whitespace(msg_obj.get('content'))
                            if not content_delta:
                                content_delta = _safe_text_keep_whitespace(msg_obj.get('text'))
                            if reasoning_delta:
                                _emit_stream_delta_piece(reasoning_delta, 'reasoning')
                            if content_delta:
                                _emit_stream_delta_piece(content_delta, 'content')
                        if not reasoning_delta and not content_delta:
                            legacy_delta = _safe_text_keep_whitespace(choice0.get('text'))
                            if legacy_delta:
                                _emit_stream_delta_piece(legacy_delta, 'content')

                    usage_obj = event_json.get('usage') if isinstance(event_json.get('usage'), dict) else None
                    if isinstance(usage_obj, dict):
                        usage_json = usage_obj
            last_error = ''
            break
        except urllib.error.HTTPError as http_err:
            err_body = ''
            try:
                err_body = http_err.read().decode('utf-8', errors='ignore')
            except Exception:
                err_body = ''
            last_error = _format_ai_http_error(
                getattr(http_err, 'code', 'ERR'),
                endpoint,
                payload.get('model'),
                err_body,
            )
            if int(getattr(http_err, 'code', 0) or 0) == 400 and idx < len(payload_attempts) - 1:
                app.logger.warning('AI stream request got 400, retrying with max_completion_tokens.')
                continue
            raise RuntimeError(last_error)
        except Exception as req_err:
            raise RuntimeError(f"AI stream request failed: {_safe_str(req_err)}")

    if last_error:
        raise RuntimeError(last_error)

    full_content = ''.join(content_chunks)
    resp_json = {
        'model': model_name or TABLE_TYPE_AI_MODEL,
        'usage': usage_json if isinstance(usage_json, dict) else {},
        'reasoning_content': ''.join(reasoning_chunks),
    }
    return _safe_str(full_content), resp_json


def _to_bool_like(value, default=False):
    if value is None:
        return bool(default)
    if isinstance(value, bool):
        return value
    text = _safe_str(value).strip().lower()
    if not text:
        return bool(default)
    return text in ('1', 'true', 'yes', 'on')

def _run_ai_call_with_runtime(messages, runtime, default_timeout_sec, default_max_tokens, *, on_delta_fn=None, extra_payload=None):
    rt = runtime if isinstance(runtime, dict) else {}
    rt_cfg = rt.get('runtime_config') if isinstance(rt.get('runtime_config'), dict) else {}
    timeout_sec = int(rt.get('timeout_sec') or default_timeout_sec)
    max_tokens = int(rt.get('max_tokens') or default_max_tokens)
    temperature = float(rt.get('temperature') or 0.0)
    model_name = _safe_str(rt.get('model')) or TABLE_TYPE_AI_MODEL
    stream_enabled = _to_bool_like(rt_cfg.get('stream_enabled'), default=False)
    stream_mode = _safe_str(rt_cfg.get('stream_parse_mode')).lower() or 'strict'

    payload = {
        'model': model_name,
        'max_tokens': max_tokens,
    }
    if isinstance(extra_payload, dict):
        for k, v in extra_payload.items():
            payload[k] = v
    if stream_enabled:
        # Some upstream-compatible endpoints reject response_format in stream mode.
        if isinstance(payload.get('response_format'), dict):
            payload = dict(payload)
            payload.pop('response_format', None)
        content, resp_json = _call_openai_chat_stream(
            messages,
            timeout_sec=timeout_sec,
            temperature=temperature,
            extra_payload=payload,
            on_delta_fn=on_delta_fn,
        )
        return _safe_str(content), resp_json, {'stream_used': True, 'stream_parse_mode': stream_mode}
    content, resp_json = _call_openai_chat(
        messages,
        timeout_sec=timeout_sec,
        temperature=temperature,
        extra_payload=payload,
    )
    return _safe_str(content), resp_json, {'stream_used': False, 'stream_parse_mode': stream_mode}

def _read_http_error_body(http_err):
    body = ''
    try:
        body = http_err.read().decode('utf-8', errors='ignore')
    except Exception:
        body = ''
    return _safe_str(body)

def _infer_table_type_with_ai(ai_payload):
    default_result = {
        'status': 'SKIPPED',
        'table_type': None,
        'confidence': None,
        'reason': '',
        'model': TABLE_TYPE_AI_MODEL or None,
        'error': '',
        'business_tags': [],
        'business_tags_conf': [],
        'business_tags_reason': [],
        'raw_output': '',
        'request_payload': ai_payload if isinstance(ai_payload, dict) else {}
    }

    if not TABLE_TYPE_AI_ENABLED:
        default_result['status'] = 'DISABLED'
        return default_result
    if not TABLE_TYPE_AI_API_KEY or not TABLE_TYPE_AI_MODEL or not TABLE_TYPE_AI_OPENAI_URL:
        default_result['status'] = 'SKIPPED'
        default_result['error'] = 'Missing AI config'
        return default_result

    system_prompt = (
        'You are a senior data-governance analyst for government industry datasets. '
        'Classify each table into exactly one table_type: DIM or FACT. '
        'Also generate 3-5 concise business_tags in Chinese. '
        'Use conservative confidence calibration: only output confidence >=80 when evidence is strong and multi-source consistent. '
        'If evidence is limited or ambiguous, confidence should be <=70. '
        'Return strict JSON only with keys: '
        'table_type, confidence, reason, business_tags, business_tags_conf, business_tags_reason. '
        'business_tags_conf should be an array of {"tag": "...", "confidence": 0-100}. '
        'business_tags_reason should be an array of {"tag": "...", "reason": "..."}.'
    )
    user_prompt = (
        'Input table profile JSON:\n'
        f'{json.dumps(ai_payload, ensure_ascii=False)}\n'
        'Output JSON only.'
    )

    agent_runtime = _load_ai_agent_runtime_config(
        'table_type_classifier',
        default_system_prompt=system_prompt,
        default_user_prompt=user_prompt,
        template_vars={'payload_json': ai_payload},
        default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
        default_retry=AI_RUNTIME_FALLBACK_RETRY,
        default_max_tokens=4000,
        default_temperature=TABLE_TYPE_AI_TEMPERATURE,
        default_response_format='json',
    )
    max_attempts = max(1, int(agent_runtime.get('retry') or AI_RUNTIME_FALLBACK_RETRY or 1))
    last_error = ''
    last_content = ''
    for _ in range(max_attempts):
        try:
            content, _resp = _call_openai_chat([
                {'role': 'system', 'content': _safe_str(agent_runtime.get('system_prompt')) or system_prompt},
                {'role': 'user', 'content': _safe_str(agent_runtime.get('user_prompt')) or user_prompt}
            ], timeout_sec=int(agent_runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload={
                'max_tokens': int(agent_runtime.get('max_tokens') or 4000)
            })
            last_content = _safe_str(content)
            parsed = _extract_json_from_text(content)
            if not isinstance(parsed, dict):
                raise RuntimeError('AI response is not valid JSON object')

            coerced = _coerce_table_type_ai_parsed(parsed)

            ai_type = coerced.get('table_type')
            ai_conf = coerced.get('confidence')
            ai_reason = coerced.get('reason')
            ai_tags = _normalize_business_tags(coerced.get('business_tags') or [])
            ai_tags_conf = _normalize_tag_conf_list(coerced.get('business_tags_conf'))
            ai_tags_reason = _normalize_tag_reason_list(coerced.get('business_tags_reason'))

            if not ai_type:
                raise RuntimeError('AI table_type is empty or invalid')

            return {
                'status': 'SUCCESS',
                'table_type': ai_type,
                'confidence': ai_conf,
                'reason': ai_reason,
                'model': TABLE_TYPE_AI_MODEL,
                'error': '',
                'business_tags': ai_tags,
                'business_tags_conf': ai_tags_conf,
                'business_tags_reason': ai_tags_reason,
                'raw_output': _truncate_text_for_log(last_content, max_len=12000),
                'request_payload': ai_payload if isinstance(ai_payload, dict) else {}
            }
        except urllib.error.HTTPError as http_err:
            body = ''
            try:
                body = http_err.read().decode('utf-8', errors='ignore')
            except Exception:
                body = ''
            last_error = f'HTTP {http_err.code}: {body[:300]}'
        except urllib.error.URLError as url_err:
            last_error = f'URL error: {url_err}'
        except Exception as err:
            last_error = str(err)

    default_result['status'] = 'FAILED'
    default_result['error'] = last_error[:1000]
    default_result['raw_output'] = _truncate_text_for_log(last_content, max_len=12000)
    return default_result

def _filter_ai_business_tags_for_decision(ai_result):
    ai_payload = ai_result if isinstance(ai_result, dict) else {}
    ai_tags = _normalize_business_tags(ai_payload.get('business_tags') or [], max_items=10)
    tag_conf_rows = _normalize_tag_conf_list(ai_payload.get('business_tags_conf'))
    tag_reason_rows = _normalize_tag_reason_list(ai_payload.get('business_tags_reason'))

    conf_map = {}
    for row in tag_conf_rows:
        tag = _safe_str(row.get('tag'))
        conf = _to_confidence_or_none(row.get('confidence'))
        if tag and conf is not None and tag not in conf_map:
            conf_map[tag] = conf

    reason_map = {}
    for row in tag_reason_rows:
        tag = _safe_str(row.get('tag'))
        reason = _safe_str(row.get('reason'))
        if tag and reason and tag not in reason_map:
            reason_map[tag] = reason

    if not ai_tags:
        ai_tags = [tag for tag in conf_map.keys() if tag]

    filtered_tags = []
    dropped_details = []
    for tag in ai_tags:
        conf = conf_map.get(tag)
        reason = reason_map.get(tag, '')
        if conf is None:
            dropped_details.append({'tag': tag, 'reason': 'MISSING_CONFIDENCE'})
            continue
        if conf < float(BUSINESS_TAG_AI_MIN_CONF):
            dropped_details.append({'tag': tag, 'reason': 'LOW_CONFIDENCE', 'confidence': conf})
            continue
        if BUSINESS_TAG_AI_REQUIRE_REASON and not reason:
            dropped_details.append({'tag': tag, 'reason': 'MISSING_REASON', 'confidence': conf})
            continue
        filtered_tags.append(tag)
        if len(filtered_tags) >= int(BUSINESS_TAG_AI_KEEP_TOP_N or 5):
            break

    return {
        'accepted_tags': filtered_tags,
        'dropped': dropped_details,
        'conf_map': conf_map,
        'reason_map': reason_map
    }

def _merge_rule_ai_decision(rule_result, ai_result):
    rule_type = _normalize_ai_table_type(rule_result.get('code')) or 'FACT'
    rule_conf = _to_confidence_or_none(rule_result.get('confidence'))
    if rule_conf is None:
        rule_conf = 50.0

    final_type = rule_type
    final_conf = rule_conf
    decision_source = 'RULE'

    ai_type = _normalize_ai_table_type(ai_result.get('table_type'))
    ai_conf = _to_confidence_or_none(ai_result.get('confidence'))
    ai_ok = ai_result.get('status') == 'SUCCESS' and ai_type in ('DIM', 'FACT')

    if ai_ok:
        ai_conf_safe = ai_conf if ai_conf is not None else 65.0
        if ai_type == rule_type:
            final_type = rule_type
            final_conf = round(max(rule_conf, ai_conf_safe), 2)
            decision_source = 'RULE+AI'
        elif ai_conf_safe >= max(65.0, rule_conf + 8.0):
            final_type = ai_type
            final_conf = round(ai_conf_safe, 2)
            decision_source = 'AI'

    ai_tag_filter = _filter_ai_business_tags_for_decision(ai_result)
    ai_tags = _normalize_business_tags(ai_tag_filter.get('accepted_tags') or [])
    rule_tags = _normalize_business_tags(rule_result.get('business_tags') or [])
    if ai_tags:
        final_tags = ai_tags
        tags_source = 'AI'
    else:
        final_tags = rule_tags
        tags_source = 'RULE'

    return {
        'final_table_type': final_type,
        'final_confidence': round(float(final_conf or 0), 2),
        'decision_source': decision_source,
        'final_business_tags': final_tags,
        'business_tags_source': tags_source
    }

def _normalize_distinct_sample_values(raw_values, limit=10):
    if isinstance(raw_values, (str, bytes)):
        parsed = parse_json_field(raw_values, [])
        values = parsed if isinstance(parsed, list) else [raw_values]
    elif isinstance(raw_values, list):
        values = raw_values
    else:
        values = []

    normalized = []
    seen = set()
    for item in values:
        if isinstance(item, dict):
            value_text = _safe_str(
                item.get('value') or item.get('sample') or item.get('sample_value') or item.get('enum_value')
            )
            if not value_text:
                value_text = _safe_str(_json_dumps(item, ensure_ascii=False))
        elif isinstance(item, (list, tuple, set)):
            value_text = _safe_str(_json_dumps(list(item), ensure_ascii=False))
        else:
            value_text = _safe_str(item)
        if not value_text:
            continue
        if len(value_text) > 120:
            value_text = value_text[:117] + '...'
        key = value_text.lower()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(value_text)
        if len(normalized) >= int(limit or 10):
            break
    return normalized

def _build_table_distinct_samples(table_quality_items, table_sensitive_items, table_code_items, enum_values_by_result_id):
    field_samples = {}

    for item in table_quality_items or []:
        field_name = _safe_str(item.field_name)
        if not field_name:
            continue
        values = _normalize_distinct_sample_values(parse_json_field(item.sample_data, []), limit=3)
        if not values:
            continue
        row = field_samples.setdefault(field_name, {'quality': [], 'sensitive': [], 'code': []})
        row['quality'].extend(values)

    for item in table_sensitive_items or []:
        field_name = _safe_str(item.field_name)
        if not field_name:
            continue
        values = _normalize_distinct_sample_values(parse_json_field(item.sample_values, []), limit=3)
        if not values:
            continue
        row = field_samples.setdefault(field_name, {'quality': [], 'sensitive': [], 'code': []})
        row['sensitive'].extend(values)

    for code_item, _task in table_code_items or []:
        field_name = _safe_str(code_item.field_name)
        if not field_name:
            continue
        values = _normalize_distinct_sample_values(parse_json_field(code_item.enum_samples, []), limit=3)
        if not values:
            result_id = int(code_item.id or 0)
            enum_rows = enum_values_by_result_id.get(result_id, [])
            values = _normalize_distinct_sample_values(
                [_safe_str(ev.enum_value) for ev in enum_rows if _safe_str(ev.enum_value)],
                limit=3
            )
        if not values:
            continue
        row = field_samples.setdefault(field_name, {'quality': [], 'sensitive': [], 'code': []})
        row['code'].extend(values)

    output_rows = []
    for field_name, grouped in field_samples.items():
        quality_values = _normalize_distinct_sample_values(grouped.get('quality') or [], limit=3)
        sensitive_values = _normalize_distinct_sample_values(grouped.get('sensitive') or [], limit=3)
        code_values = _normalize_distinct_sample_values(grouped.get('code') or [], limit=3)
        merged = _normalize_distinct_sample_values(quality_values + sensitive_values + code_values, limit=3)
        if not merged:
            continue
        output_rows.append({
            'field_name': field_name,
            'quality_samples': quality_values,
            'sensitive_samples': sensitive_values,
            'code_enum_samples': code_values,
            'distinct_samples': merged
        })
    output_rows.sort(key=lambda x: _safe_str(x.get('field_name')).lower())
    return output_rows

def _build_field_profile_matrix(quality_low_fields, quality_best_fields, sensitive_top_findings, code_top_field_details, distinct_samples):
    profile_map = {}

    def ensure_profile(field_name):
        token = _safe_str(field_name)
        if not token:
            return None
        key = token.lower()
        if key not in profile_map:
            profile_map[key] = {
                'field_name': token,
                'quality': {},
                'sensitive': {},
                'code': {},
                'distinct_samples': []
            }
        return profile_map[key]

    for row in quality_low_fields or []:
        if not isinstance(row, dict):
            continue
        profile = ensure_profile(row.get('field_name'))
        if not profile:
            continue
        profile['quality']['completeness_rate'] = row.get('completeness_rate')
        profile['quality']['uniqueness_rate'] = row.get('uniqueness_rate')
        profile['quality']['null_count'] = row.get('null_count')
        profile['quality']['total_count'] = row.get('total_count')
        profile['quality']['risk_flag'] = 'LOW_COMPLETENESS'

    for row in quality_best_fields or []:
        if not isinstance(row, dict):
            continue
        profile = ensure_profile(row.get('field_name'))
        if not profile:
            continue
        profile['quality']['completeness_rate'] = row.get('completeness_rate')
        profile['quality']['uniqueness_rate'] = row.get('uniqueness_rate')
        profile['quality'].setdefault('risk_flag', 'HIGH_COMPLETENESS')

    for row in sensitive_top_findings or []:
        if not isinstance(row, dict):
            continue
        profile = ensure_profile(row.get('field_name'))
        if not profile:
            continue
        profile['sensitive'] = {
            'sensitive_type': row.get('sensitive_type'),
            'sensitive_level': row.get('sensitive_level'),
            'total_score': row.get('total_score'),
            'match_rate': row.get('match_rate')
        }

    for row in code_top_field_details or []:
        if not isinstance(row, dict):
            continue
        profile = ensure_profile(row.get('field_name'))
        if not profile:
            continue
        profile['code'] = {
            'probe_result': row.get('probe_result'),
            'result_sub_type': row.get('result_sub_type'),
            'enum_count': row.get('enum_count'),
            'standard_match_rate': row.get('standard_match_rate'),
            'standard_code_type': row.get('standard_code_type'),
            'standard_semantic_verdict': _safe_str(row.get('standard_semantic_verdict')),
            'standard_semantic_confidence': row.get('standard_semantic_confidence'),
            'standard_semantic_reason': _safe_str(row.get('standard_semantic_reason'))
        }

    for row in distinct_samples or []:
        if not isinstance(row, dict):
            continue
        profile = ensure_profile(row.get('field_name'))
        if not profile:
            continue
        values = _normalize_distinct_sample_values(row.get('distinct_samples') or [], limit=3)
        if values:
            profile['distinct_samples'] = values

    def _profile_score(row):
        sensitive_score = float((row.get('sensitive') or {}).get('total_score') or 0)
        quality_row = row.get('quality') or {}
        completeness = quality_row.get('completeness_rate')
        completeness_value = float(completeness) if completeness is not None else None
        quality_risk = (100.0 - completeness_value) if completeness_value is not None else 0.0
        code_row = row.get('code') or {}
        code_score = float(code_row.get('enum_count') or 0) * 0.1
        if _safe_str(code_row.get('standard_semantic_verdict')).upper() == 'REJECTED':
            code_score += 40.0
        return round(sensitive_score + quality_risk + code_score, 3)

    profiles = list(profile_map.values())
    profiles.sort(key=lambda x: (_profile_score(x), _safe_str(x.get('field_name')).lower()), reverse=True)
    return profiles

def _build_business_semantic_ai_ctx():
    return {
        'enabled': TABLE_BUSINESS_SEMANTIC_ENABLED,
        'ai_enabled': TABLE_TYPE_AI_ENABLED,
        'api_key': TABLE_TYPE_AI_API_KEY,
        'model': TABLE_TYPE_AI_MODEL,
        'openai_url': TABLE_TYPE_AI_OPENAI_URL,
        'load_runtime': _load_ai_agent_runtime_config,
        'call_openai': _call_openai_chat,
        'read_http_error': _read_http_error_body,
        'extract_json': _extract_json_from_text,
        'repair_json': _repair_business_semantic_json_with_ai,
        'truncate_log': _truncate_text_for_log,
        'safe_str': _safe_str,
        'timeout_sec': TABLE_BUSINESS_SEMANTIC_TIMEOUT_SEC,
        'max_tokens': AI_RUNTIME_FALLBACK_BUSINESS_SEMANTIC_MAX_TOKENS,
        'retry': AI_RUNTIME_FALLBACK_RETRY,
        'temperature': TABLE_TYPE_AI_TEMPERATURE,
    }


def _infer_business_semantic_with_ai(analysis_input, table_fields=None):
    ai_input = _tbs.build_business_semantic_ai_input(analysis_input, table_fields=table_fields)
    return _tbs.infer_business_semantic_with_ai(ai_input, _build_business_semantic_ai_ctx())


def _infer_analysis_timing_execution_mode(timing):
    timing = timing if isinstance(timing, dict) else {}
    mode = _safe_str(timing.get('execution_mode')).lower()
    if mode in ('parallel', 'sequential'):
        return mode
    main_ms = timing.get('main_report_elapsed_ms')
    semantic_ms = timing.get('business_semantic_elapsed_ms')
    total_ms = timing.get('total_elapsed_ms')
    try:
        main_ms = int(main_ms)
        semantic_ms = int(semantic_ms)
        total_ms = int(total_ms)
    except (TypeError, ValueError):
        return 'sequential'
    if main_ms > 0 and semantic_ms > 0:
        if abs(total_ms - max(main_ms, semantic_ms)) <= 2000:
            return 'parallel'
        if abs(total_ms - (main_ms + semantic_ms)) <= 2000:
            return 'sequential'
    return 'sequential'


def _format_analysis_timing_detail(timing):
    timing = timing if isinstance(timing, dict) else {}
    total_ms = timing.get('total_elapsed_ms')
    if total_ms is None:
        return ''
    try:
        total_s = round(float(total_ms) / 1000, 1)
    except (TypeError, ValueError):
        return ''
    main_ms = timing.get('main_report_elapsed_ms')
    semantic_ms = timing.get('business_semantic_elapsed_ms')
    parts = []
    if main_ms is not None:
        try:
            parts.append(f'主报告 {round(float(main_ms) / 1000, 1)}s')
        except (TypeError, ValueError):
            pass
    if semantic_ms is not None:
        try:
            parts.append(f'语义注释 {round(float(semantic_ms) / 1000, 1)}s')
        except (TypeError, ValueError):
            pass
    if not parts:
        return f'{total_s}s'
    mode = _infer_analysis_timing_execution_mode(timing)
    if mode == 'parallel':
        return f'{total_s}s（并行：{"，".join(parts)}，总用时取较长分支）'
    return f'{total_s}s（{"，".join(parts)}）'


def _merge_comprehensive_analysis_outputs(main_result, semantic_result, *, started_perf=None):
    report_json = main_result.get('report_json') if isinstance(main_result.get('report_json'), dict) else {}
    semantic_payload = semantic_result.get('business_semantic') if isinstance(semantic_result.get('business_semantic'), dict) else {}
    main_ms = int(main_result.get('elapsed_ms') or 0)
    semantic_ms = int(semantic_result.get('elapsed_ms') or 0)
    execution_mode = 'sequential'
    total_ms = main_ms + semantic_ms
    if started_perf is not None:
        total_ms = int((time.perf_counter() - started_perf) * 1000)
        execution_mode = 'parallel'
    finished_at = beijing_now().strftime('%Y-%m-%d %H:%M:%S')
    report_json['business_semantic'] = semantic_payload
    report_json['analysis_timing'] = {
        'total_elapsed_ms': total_ms,
        'main_report_elapsed_ms': main_ms,
        'business_semantic_elapsed_ms': semantic_ms,
        'execution_mode': execution_mode,
        'finished_at': finished_at,
    }
    report_json['protocol_version'] = TABLE_ANALYSIS_PROTOCOL_VERSION
    merged = dict(main_result)
    merged['report_json'] = report_json
    merged['report_text'] = _render_table_comprehensive_report_text(report_json)
    merged['business_semantic'] = semantic_payload
    merged['business_semantic_status'] = semantic_result.get('status')
    merged['business_semantic_model'] = semantic_result.get('model')
    merged['business_semantic_error'] = semantic_result.get('error')
    merged['analysis_elapsed_ms'] = total_ms
    return merged


def _build_table_comprehensive_analysis_input(
    table,
    decision_result,
    lifecycle_result,
    table_type_info,
    ai_result,
    metrics_context,
    quality_low_fields,
    quality_best_fields,
    sensitive_top_findings,
    code_top_field_details,
    distinct_samples
):
    final_business_tags = _normalize_business_tags(decision_result.get('final_business_tags') or [])
    ai_business_reason = _normalize_tag_reason_list(ai_result.get('business_tags_reason'))
    ai_business_conf = _normalize_tag_conf_list(ai_result.get('business_tags_conf'))
    conf_map = {item.get('tag'): item.get('confidence') for item in ai_business_conf if _safe_str(item.get('tag'))}
    reason_map = {item.get('tag'): _safe_str(item.get('reason')) for item in ai_business_reason if _safe_str(item.get('tag'))}

    business_tags = []
    for tag in final_business_tags:
        business_tags.append({
            'tag': tag,
            'confidence': conf_map.get(tag),
            'reason': reason_map.get(tag) or ''
        })

    lifecycle_detail = {
        'label_lv1': _safe_str(lifecycle_result.get('lv1')),
        'label_lv2': _safe_str(lifecycle_result.get('lv2')),
        'label_lv3': _safe_str(lifecycle_result.get('lv3')),
        'label_display': _safe_str(lifecycle_result.get('display')),
        'label_full': _safe_str(lifecycle_result.get('full')),
        'confidence': _to_confidence_or_none(lifecycle_result.get('confidence')),
        'source': _safe_str(lifecycle_result.get('source')) or 'RULE',
        'reason': _safe_str(lifecycle_result.get('ai_reason')),
        'evidence': _normalize_string_list(lifecycle_result.get('evidence'))[:8],
        'matched_tokens': _normalize_string_list(lifecycle_result.get('matched_tokens'))[:20]
    }
    field_profile_matrix = _build_field_profile_matrix(
        quality_low_fields=quality_low_fields,
        quality_best_fields=quality_best_fields,
        sensitive_top_findings=sensitive_top_findings,
        code_top_field_details=code_top_field_details,
        distinct_samples=distinct_samples
    )

    return {
        'protocol_version': TABLE_ANALYSIS_PROTOCOL_VERSION,
        'table_profile': {
            'source_id': _safe_str(table.source_id),
            'table_id': _safe_str(table.table_id),
            'schema_name': _safe_str(table.schema_name),
            'table_name': _safe_str(table.table_name),
            'table_name_cn': _safe_str(table.table_name_cn),
            'row_count': int(metrics_context.get('row_count') or 0),
            'physical_primary_keys': _normalize_string_list(metrics_context.get('physical_primary_keys') or []),
            'logical_primary_keys': _normalize_string_list(metrics_context.get('logical_pk_fields') or []),
            'logical_foreign_keys': _normalize_string_list(metrics_context.get('logical_fk_fields') or []),
            'time_increment_field': _safe_str(metrics_context.get('time_increment_field')),
            'avg_daily_increment_7d': metrics_context.get('avg_daily_increment_7d'),
            'daily_increment_trend_7d': metrics_context.get('daily_increment_trend_7d') or [],
        },
        'four_probe_domains': {
            'table_level': {
                'rule_table_type': _safe_str(table_type_info.get('code')),
                'rule_confidence': _to_confidence_or_none(table_type_info.get('confidence')),
                'ai_table_type': _safe_str(ai_result.get('table_type')),
                'ai_confidence': _to_confidence_or_none(ai_result.get('confidence')),
                'final_table_type': _safe_str(decision_result.get('final_table_type')),
                'final_confidence': _to_confidence_or_none(decision_result.get('final_confidence')),
                'decision_source': _safe_str(decision_result.get('decision_source')),
                'table_signals': (table_type_info.get('detail') or {}).get('signals') or []
            },
            'quality': {
                'summary': (metrics_context.get('quality') if isinstance(metrics_context.get('quality'), dict) else {}),
                'low_field_samples': quality_low_fields[:12],
                'best_field_samples': quality_best_fields[:12]
            },
            'sensitive': {
                'summary': (metrics_context.get('sensitive') if isinstance(metrics_context.get('sensitive'), dict) else {}),
                'top_findings': sensitive_top_findings[:12]
            },
            'code': {
                'summary': (metrics_context.get('code') if isinstance(metrics_context.get('code'), dict) else {}),
                'top_field_details': code_top_field_details[:15]
            }
        },
        'ai_labels': {
            'business_tags': business_tags,
            'lifecycle_label': lifecycle_detail
        },
        'field_distinct_samples': distinct_samples,
        'field_profile_matrix': field_profile_matrix
    }

def _build_table_comprehensive_ai_transport_input(analysis_input):
    payload = analysis_input if isinstance(analysis_input, dict) else {}
    profile = payload.get('table_profile') if isinstance(payload.get('table_profile'), dict) else {}
    domains = payload.get('four_probe_domains') if isinstance(payload.get('four_probe_domains'), dict) else {}
    labels = payload.get('ai_labels') if isinstance(payload.get('ai_labels'), dict) else {}
    field_samples = payload.get('field_distinct_samples') if isinstance(payload.get('field_distinct_samples'), list) else []
    field_profile_matrix = payload.get('field_profile_matrix') if isinstance(payload.get('field_profile_matrix'), list) else []

    table_level = domains.get('table_level') if isinstance(domains.get('table_level'), dict) else {}
    quality = domains.get('quality') if isinstance(domains.get('quality'), dict) else {}
    sensitive = domains.get('sensitive') if isinstance(domains.get('sensitive'), dict) else {}
    code = domains.get('code') if isinstance(domains.get('code'), dict) else {}

    def _short_text(value, max_len=48):
        text_value = _safe_str(value)
        if len(text_value) <= max_len:
            return text_value
        return text_value[:max_len - 3] + '...'

    key_fields = []
    for item in (sensitive.get('top_findings') if isinstance(sensitive.get('top_findings'), list) else [])[:8]:
        if not isinstance(item, dict):
            continue
        field_name = _safe_str(item.get('field_name'))
        if field_name and field_name not in key_fields:
            key_fields.append(field_name)
    for item in (quality.get('low_field_samples') if isinstance(quality.get('low_field_samples'), list) else [])[:8]:
        if not isinstance(item, dict):
            continue
        field_name = _safe_str(item.get('field_name'))
        if field_name and field_name not in key_fields:
            key_fields.append(field_name)
    for item in (code.get('top_field_details') if isinstance(code.get('top_field_details'), list) else [])[:10]:
        if not isinstance(item, dict):
            continue
        field_name = _safe_str(item.get('field_name'))
        if field_name and field_name not in key_fields:
            key_fields.append(field_name)

    selected_samples = []
    for row in field_samples:
        if not isinstance(row, dict):
            continue
        field_name = _safe_str(row.get('field_name'))
        if not field_name:
            continue
        if key_fields and field_name not in key_fields and len(selected_samples) >= 24:
            continue
        distinct_values = row.get('distinct_samples') if isinstance(row.get('distinct_samples'), list) else []
        distinct_values = [_short_text(v) for v in distinct_values if _safe_str(v)][:3]
        if not distinct_values:
            continue
        selected_samples.append({
            'field_name': field_name,
            'distinct_samples': distinct_values
        })
        if len(selected_samples) >= 32:
            break

    selected_profiles = []
    for row in field_profile_matrix:
        if not isinstance(row, dict):
            continue
        field_name = _safe_str(row.get('field_name'))
        if not field_name:
            continue
        quality = row.get('quality') if isinstance(row.get('quality'), dict) else {}
        sensitive_profile = row.get('sensitive') if isinstance(row.get('sensitive'), dict) else {}
        code_profile = row.get('code') if isinstance(row.get('code'), dict) else {}
        selected_profiles.append({
            'field_name': field_name,
            'quality': {
                'completeness_rate': quality.get('completeness_rate'),
                'uniqueness_rate': quality.get('uniqueness_rate'),
                'risk_flag': _safe_str(quality.get('risk_flag'))
            },
            'sensitive': {
                'sensitive_type': _safe_str(sensitive_profile.get('sensitive_type')),
                'sensitive_level': _safe_str(sensitive_profile.get('sensitive_level')),
                'total_score': sensitive_profile.get('total_score'),
                'match_rate': sensitive_profile.get('match_rate')
            },
            'code': {
                'probe_result': _safe_str(code_profile.get('probe_result')),
                'result_sub_type': _safe_str(code_profile.get('result_sub_type')),
                'enum_count': code_profile.get('enum_count'),
                'standard_match_rate': code_profile.get('standard_match_rate'),
                'standard_code_type': _safe_str(code_profile.get('standard_code_type')),
                'standard_semantic_verdict': _safe_str(code_profile.get('standard_semantic_verdict')),
                'standard_semantic_confidence': code_profile.get('standard_semantic_confidence'),
                'standard_semantic_reason': _safe_str(code_profile.get('standard_semantic_reason'))
            },
            'distinct_samples': _normalize_distinct_sample_values(row.get('distinct_samples') or [], limit=3)
        })
        if len(selected_profiles) >= 40:
            break

    extraction_prefill = _tbs.build_extraction_strategy_prefill(profile, {})
    transport = {
        'protocol_version': payload.get('protocol_version') or TABLE_ANALYSIS_PROTOCOL_VERSION,
        'table_profile': {
            'source_id': _safe_str(profile.get('source_id')),
            'schema_name': _safe_str(profile.get('schema_name')),
            'table_name': _safe_str(profile.get('table_name')),
            'table_name_cn': _safe_str(profile.get('table_name_cn')),
            'row_count': int(profile.get('row_count') or 0),
            'physical_primary_keys': _normalize_string_list(profile.get('physical_primary_keys') or []),
            'logical_primary_keys': _normalize_string_list(profile.get('logical_primary_keys') or []),
            'logical_foreign_keys': _normalize_string_list(profile.get('logical_foreign_keys') or []),
            'time_increment_field': _safe_str(profile.get('time_increment_field')),
            'avg_daily_increment_7d': profile.get('avg_daily_increment_7d'),
            'daily_increment_trend_7d': profile.get('daily_increment_trend_7d') or [],
        },
        'extraction_strategy_prefill': extraction_prefill,
        'four_probe_domains': {
            'table_level': {
                'rule_table_type': _safe_str(table_level.get('rule_table_type')),
                'rule_confidence': _to_confidence_or_none(table_level.get('rule_confidence')),
                'ai_table_type': _safe_str(table_level.get('ai_table_type')),
                'ai_confidence': _to_confidence_or_none(table_level.get('ai_confidence')),
                'final_table_type': _safe_str(table_level.get('final_table_type')),
                'final_confidence': _to_confidence_or_none(table_level.get('final_confidence')),
                'decision_source': _safe_str(table_level.get('decision_source')),
                'table_signals': (table_level.get('table_signals') if isinstance(table_level.get('table_signals'), list) else [])[:12]
            },
            'quality': {
                'summary': quality.get('summary') if isinstance(quality.get('summary'), dict) else {},
                'low_field_samples': (quality.get('low_field_samples') if isinstance(quality.get('low_field_samples'), list) else [])[:6],
                'best_field_samples': (quality.get('best_field_samples') if isinstance(quality.get('best_field_samples'), list) else [])[:6]
            },
            'sensitive': {
                'summary': sensitive.get('summary') if isinstance(sensitive.get('summary'), dict) else {},
                'top_findings': (sensitive.get('top_findings') if isinstance(sensitive.get('top_findings'), list) else [])[:8]
            },
            'code': {
                'summary': code.get('summary') if isinstance(code.get('summary'), dict) else {},
                'top_field_details': (code.get('top_field_details') if isinstance(code.get('top_field_details'), list) else [])[:10]
            }
        },
        'ai_labels': {
            'business_tags': (labels.get('business_tags') if isinstance(labels.get('business_tags'), list) else [])[:8],
            'lifecycle_label': labels.get('lifecycle_label') if isinstance(labels.get('lifecycle_label'), dict) else {}
        },
        'field_distinct_samples': selected_samples,
        'field_profile_matrix': selected_profiles
    }
    return transport

def _build_table_comprehensive_fallback_report(analysis_input, fallback_reason='AI_UNAVAILABLE'):
    profile_raw = analysis_input.get('table_profile') if isinstance(analysis_input, dict) else {}
    domains_raw = analysis_input.get('four_probe_domains') if isinstance(analysis_input, dict) else {}
    labels_raw = analysis_input.get('ai_labels') if isinstance(analysis_input, dict) else {}

    profile = profile_raw if isinstance(profile_raw, dict) else {}
    domains = domains_raw if isinstance(domains_raw, dict) else {}
    labels = labels_raw if isinstance(labels_raw, dict) else {}

    table_level_raw = domains.get('table_level')
    quality_raw = domains.get('quality')
    sensitive_raw = domains.get('sensitive')
    code_raw = domains.get('code')

    table_level = table_level_raw if isinstance(table_level_raw, dict) else {}
    quality = quality_raw if isinstance(quality_raw, dict) else {}
    sensitive = sensitive_raw if isinstance(sensitive_raw, dict) else {}
    code = code_raw if isinstance(code_raw, dict) else {}

    lifecycle_raw = labels.get('lifecycle_label')
    lifecycle = lifecycle_raw if isinstance(lifecycle_raw, dict) else {}
    business_tags = labels.get('business_tags') if isinstance(labels.get('business_tags'), list) else []

    quality_summary_raw = quality.get('summary') if isinstance(quality, dict) else {}
    sensitive_summary_raw = sensitive.get('summary') if isinstance(sensitive, dict) else {}
    code_summary_raw = code.get('summary') if isinstance(code, dict) else {}
    quality_summary = quality_summary_raw if isinstance(quality_summary_raw, dict) else {}
    sensitive_summary = sensitive_summary_raw if isinstance(sensitive_summary_raw, dict) else {}
    code_summary = code_summary_raw if isinstance(code_summary_raw, dict) else {}

    return {
        'degrade_reason': _safe_str(fallback_reason),
        'overview': {
            'table_positioning': f"{_safe_str(profile.get('table_name_cn')) or _safe_str(profile.get('table_name'))}为{_table_type_label(table_level.get('final_table_type')) or '待确认'}",
            'core_conclusion': '未获得完整AI响应，使用规则与指标生成基础分析结论。',
            'confidence': _to_confidence_or_none(table_level.get('final_confidence')) or 0
        },
        'domain_analysis': {
            'table_level': {
                'score': _to_confidence_or_none(table_level.get('final_confidence')) or 0,
                'diagnosis': f"表类型={_safe_str(table_level.get('final_table_type')) or '-'}，判定来源={_safe_str(table_level.get('decision_source')) or '-'}",
                'evidence': _normalize_string_list([
                    f"规则类型={_safe_str(table_level.get('rule_table_type')) or '-'}",
                    f"AI类型={_safe_str(table_level.get('ai_table_type')) or '-'}"
                ])
            },
            'quality': {
                'score': float(quality_summary.get('avg_completeness_rate') or 0),
                'diagnosis': '质量侧使用完整率/唯一率进行概览判断。',
                'highlights': _normalize_string_list([
                    f"高完整度字段数={int(quality_summary.get('high_completeness_fields') or 0)}",
                    f"中完整度字段数={int(quality_summary.get('mid_completeness_fields') or 0)}"
                ]),
                'risks': _normalize_string_list([
                    f"低完整度字段数={int(quality_summary.get('low_completeness_fields') or 0)}"
                ])
            },
            'sensitive': {
                'score': float(sensitive_summary.get('avg_match_rate') or 0),
                'diagnosis': '敏感侧基于敏感命中、匹配率与高分命中做风险评估。',
                'highlights': _normalize_string_list([
                    f"敏感字段数={int(sensitive_summary.get('sensitive_field_count') or 0)}"
                ]),
                'risks': []
            },
            'code': {
                'score': float(code_summary.get('avg_standard_match_rate') or 0),
                'diagnosis': (
                    '代码侧基于标准匹配率、代码/疑似代码分布以及标准匹配语义复核结果评估规范性。'
                ),
                'highlights': _normalize_string_list([
                    f"代码字段数={int(code_summary.get('code_field_count') or 0)}",
                    f"疑似代码字段数={int(code_summary.get('suspect_field_count') or 0)}",
                    f"语义复核通过={int(code_summary.get('semantic_confirmed_count') or 0)}"
                ]),
                'risks': _normalize_string_list([
                    f"非代码字段数={int(code_summary.get('non_code_field_count') or 0)}",
                    f"语义复核驳回={int(code_summary.get('semantic_rejected_count') or 0)}",
                    f"语义复核待确认={int(code_summary.get('semantic_uncertain_count') or 0)}"
                ])
            }
        },
        'label_interpretation': {
            'business_tags': [
                {
                    'tag': _safe_str(item.get('tag')),
                    'reason': _safe_str(item.get('reason')),
                    'confidence': _to_confidence_or_none(item.get('confidence')),
                    'evidence': []
                }
                for item in (business_tags if isinstance(business_tags, list) else [])
                if isinstance(item, dict) and _safe_str(item.get('tag'))
            ][:8],
            'lifecycle': {
                'label': _safe_str(lifecycle.get('label_full')),
                'confidence': _to_confidence_or_none(lifecycle.get('confidence')),
                'reason': _safe_str(lifecycle.get('reason')),
                'evidence': _normalize_string_list(lifecycle.get('evidence'))[:8]
            }
        },
        'risk_matrix': [],
        'extraction_strategy': _tbs.build_extraction_strategy_prefill(profile, domains),
        'evidence_mapping': [],
        'comprehensive_conclusion': '综合分析已降级为规则生成版本，请在AI服务可用后重新补判。',
        'protocol_version': TABLE_ANALYSIS_PROTOCOL_VERSION,
    }

def _extract_analysis_report_json_candidate(raw_value, depth=0):
    if depth > 4:
        return None
    if isinstance(raw_value, dict):
        marker_keys = (
            'overview', 'domain_analysis', 'label_interpretation',
            'risk_matrix', 'governance_actions', 'extraction_strategy', 'comprehensive_conclusion'
        )
        if any(key in raw_value for key in marker_keys):
            return raw_value
        for key in ('analysis_report', 'report', 'report_json', 'result', 'data', 'output', 'content', 'text'):
            if key in raw_value:
                nested = _extract_analysis_report_json_candidate(raw_value.get(key), depth + 1)
                if isinstance(nested, dict):
                    return nested
        for nested_value in list(raw_value.values())[:8]:
            nested = _extract_analysis_report_json_candidate(nested_value, depth + 1)
            if isinstance(nested, dict):
                return nested
        return None
    if isinstance(raw_value, list):
        for item in raw_value[:6]:
            nested = _extract_analysis_report_json_candidate(item, depth + 1)
            if isinstance(nested, dict):
                return nested
        return None
    if isinstance(raw_value, str):
        text_value = _safe_str(raw_value)
        if not text_value:
            return None
        direct = _extract_json_from_text(text_value)
        if isinstance(direct, dict):
            nested = _extract_analysis_report_json_candidate(direct, depth + 1)
            return nested if isinstance(nested, dict) else direct
        try:
            parsed_any = json.loads(text_value)
            nested = _extract_analysis_report_json_candidate(parsed_any, depth + 1)
            if isinstance(nested, dict):
                return nested
        except Exception:
            return None
    return None

def _repair_analysis_json_with_ai(raw_text, protocol_spec):
    if not _safe_str(raw_text):
        return None
    if not TABLE_TYPE_AI_API_KEY or not TABLE_TYPE_AI_MODEL or not TABLE_TYPE_AI_OPENAI_URL:
        return None
    system_prompt = (
        '你是JSON结构化助手。请将输入文本重排为严格JSON，遵循给定协议。'
        '不要新增事实；若缺失字段，使用空字符串、空数组或0进行占位。'
        '输出只能是JSON对象。'
    )
    raw_text_value = _safe_str(raw_text)
    # Keep head+tail to preserve structure markers and conclusion when model output is long.
    if len(raw_text_value) > 16000:
        raw_text_compact = f"{raw_text_value[:9000]}\n...[truncated]...\n{raw_text_value[-6000:]}"
    else:
        raw_text_compact = raw_text_value

    user_prompt = (
        '【目标协议】\n'
        f'{json.dumps(protocol_spec, ensure_ascii=False)}\n'
        '【原始文本】\n'
        f'{raw_text_compact}\n'
        '请输出严格JSON对象。'
    )
    runtime = _load_ai_agent_runtime_config(
        'table_analysis_json_repair',
        default_system_prompt=system_prompt,
        default_user_prompt=user_prompt,
        template_vars={},
        default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
        default_retry=1,
        default_max_tokens=AI_RUNTIME_FALLBACK_ANALYSIS_REPAIR_MAX_TOKENS,
        default_temperature=TABLE_TYPE_AI_TEMPERATURE,
        default_response_format='json',
    )
    try:
        repaired_text, _ = _call_openai_chat([
            {'role': 'system', 'content': _safe_str(runtime.get('system_prompt')) or system_prompt},
            {'role': 'user', 'content': _safe_str(runtime.get('user_prompt')) or user_prompt}
        ], timeout_sec=int(runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload={
            'response_format': {'type': 'json_object'},
            'max_tokens': int(runtime.get('max_tokens') or AI_RUNTIME_FALLBACK_ANALYSIS_REPAIR_MAX_TOKENS)
        })
        return _extract_analysis_report_json_candidate(repaired_text)
    except urllib.error.HTTPError as http_err:
        body = _read_http_error_body(http_err).lower()
        if 'response_format' in body or 'json_schema' in body or 'not support' in body:
            try:
                repaired_text, _ = _call_openai_chat([
                    {'role': 'system', 'content': _safe_str(runtime.get('system_prompt')) or system_prompt},
                    {'role': 'user', 'content': _safe_str(runtime.get('user_prompt')) or user_prompt}
                ], timeout_sec=int(runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload={
                    'max_tokens': int(runtime.get('max_tokens') or AI_RUNTIME_FALLBACK_ANALYSIS_REPAIR_MAX_TOKENS)
                })
                return _extract_analysis_report_json_candidate(repaired_text)
            except Exception:
                return None
        return None
    except Exception:
        return None


def _repair_business_semantic_json_with_ai(raw_text, protocol_spec):
    """JSON repair for business_semantic protocol (uses generic JSON extract, not main-report markers)."""
    if not _safe_str(raw_text):
        return None
    if not TABLE_TYPE_AI_API_KEY or not TABLE_TYPE_AI_MODEL or not TABLE_TYPE_AI_OPENAI_URL:
        return None
    system_prompt = (
        '你是JSON结构化助手。请将输入文本重排为严格JSON，遵循给定协议。'
        '输出必须包含 table_semantic 与 field_semantics 字段。'
        '不要新增事实；若缺失字段，使用空字符串、空数组或0进行占位。'
        '输出只能是JSON对象。'
    )
    raw_text_value = _safe_str(raw_text)
    if len(raw_text_value) > 16000:
        raw_text_compact = f"{raw_text_value[:9000]}\n...[truncated]...\n{raw_text_value[-6000:]}"
    else:
        raw_text_compact = raw_text_value
    user_prompt = (
        '【目标协议】\n'
        f'{json.dumps(protocol_spec, ensure_ascii=False)}\n'
        '【原始文本】\n'
        f'{raw_text_compact}\n'
        '请输出严格JSON对象。'
    )
    runtime = _load_ai_agent_runtime_config(
        'table_analysis_json_repair',
        default_system_prompt=system_prompt,
        default_user_prompt=user_prompt,
        template_vars={},
        default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
        default_retry=1,
        default_max_tokens=AI_RUNTIME_FALLBACK_ANALYSIS_REPAIR_MAX_TOKENS,
        default_temperature=TABLE_TYPE_AI_TEMPERATURE,
        default_response_format='json',
    )
    try:
        repaired_text, _ = _call_openai_chat([
            {'role': 'system', 'content': _safe_str(runtime.get('system_prompt')) or system_prompt},
            {'role': 'user', 'content': _safe_str(runtime.get('user_prompt')) or user_prompt}
        ], timeout_sec=int(runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload={
            'response_format': {'type': 'json_object'},
            'max_tokens': int(runtime.get('max_tokens') or AI_RUNTIME_FALLBACK_ANALYSIS_REPAIR_MAX_TOKENS)
        })
        parsed = _extract_json_from_text(repaired_text)
        return parsed if isinstance(parsed, dict) else None
    except urllib.error.HTTPError as http_err:
        body = _read_http_error_body(http_err).lower()
        if 'response_format' in body or 'json_schema' in body or 'not support' in body:
            try:
                repaired_text, _ = _call_openai_chat([
                    {'role': 'system', 'content': _safe_str(runtime.get('system_prompt')) or system_prompt},
                    {'role': 'user', 'content': _safe_str(runtime.get('user_prompt')) or user_prompt}
                ], timeout_sec=int(runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload={
                    'max_tokens': int(runtime.get('max_tokens') or AI_RUNTIME_FALLBACK_ANALYSIS_REPAIR_MAX_TOKENS)
                })
                parsed = _extract_json_from_text(repaired_text)
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                return None
        return None
    except Exception:
        return None


def _normalize_analysis_status_for_display(row_dict):
    if not isinstance(row_dict, dict):
        return row_dict
    status = _safe_str(row_dict.get('analysis_report_status')).upper()
    err_text = _safe_str(row_dict.get('analysis_report_error')).lower()
    report_text = _safe_str(row_dict.get('analysis_report_text'))
    is_degraded_signal = (
        ('degraded to fallback' in err_text) or
        ('non-json' in err_text) or
        ('未获得完整AI响应' in report_text)
    )
    if status == 'SUCCESS' and is_degraded_signal:
        row_dict['analysis_report_status'] = 'DEGRADED'
        if 'degraded to fallback' in err_text or 'non-json' in err_text:
            row_dict['analysis_report_error'] = ''
    row_dict['analysis_report_text'] = _sanitize_analysis_report_text(row_dict.get('analysis_report_text'))
    if not _safe_str(row_dict.get('analysis_report_status')):
        row_dict['analysis_report_status'] = 'SKIPPED'
    return row_dict

def _sanitize_analysis_report_text(report_text):
    text_value = _safe_str(report_text)
    if not text_value:
        return ''
    lines = []
    for line in text_value.splitlines():
        token = _safe_str(line).lower()
        if 'fallback_reason=' in token:
            continue
        if 'ai output is non-json' in token:
            continue
        if 'ai已返回内容但非严格json' in token:
            continue
        if 'ai原始响应摘要=' in token:
            continue
        lines.append(line)
    return '\n'.join(lines)

def _normalize_table_comprehensive_report(report_json, analysis_input):
    fallback = _build_table_comprehensive_fallback_report(analysis_input, fallback_reason='INVALID_AI_OUTPUT')
    if not isinstance(report_json, dict):
        return fallback

    overview = report_json.get('overview') if isinstance(report_json.get('overview'), dict) else {}
    domain_analysis = report_json.get('domain_analysis') if isinstance(report_json.get('domain_analysis'), dict) else {}
    label_interpretation = report_json.get('label_interpretation') if isinstance(report_json.get('label_interpretation'), dict) else {}

    def _norm_score(value, default_value):
        score = _to_confidence_or_none(value)
        if score is None:
            return float(default_value)
        return float(score)

    normalized = {
        'overview': {
            'table_positioning': _safe_str(overview.get('table_positioning')) or fallback['overview']['table_positioning'],
            'core_conclusion': _safe_str(overview.get('core_conclusion')) or fallback['overview']['core_conclusion'],
            'confidence': _norm_score(overview.get('confidence'), fallback['overview']['confidence'])
        },
        'domain_analysis': {},
        'label_interpretation': {
            'business_tags': [],
            'lifecycle': {}
        },
        'risk_matrix': [],
        'extraction_strategy': {},
        'evidence_mapping': [],
        'comprehensive_conclusion': _safe_str(report_json.get('comprehensive_conclusion')) or fallback['comprehensive_conclusion'],
        'protocol_version': TABLE_ANALYSIS_PROTOCOL_VERSION,
    }

    for domain_key in ('table_level', 'quality', 'sensitive', 'code'):
        raw = domain_analysis.get(domain_key) if isinstance(domain_analysis.get(domain_key), dict) else {}
        fb = fallback['domain_analysis'].get(domain_key, {})
        normalized['domain_analysis'][domain_key] = {
            'score': _norm_score(raw.get('score'), fb.get('score', 0)),
            'diagnosis': _safe_str(raw.get('diagnosis')) or _safe_str(fb.get('diagnosis')),
            'highlights': _normalize_string_list(raw.get('highlights'))[:10],
            'risks': _normalize_string_list(raw.get('risks'))[:10],
            'evidence': _normalize_string_list(raw.get('evidence'))[:10]
        }

    raw_business = label_interpretation.get('business_tags') if isinstance(label_interpretation.get('business_tags'), list) else []
    if not raw_business:
        raw_business = fallback['label_interpretation'].get('business_tags') or []
    for item in raw_business[:10]:
        if not isinstance(item, dict):
            continue
        tag = _safe_str(item.get('tag'))
        if not tag:
            continue
        normalized['label_interpretation']['business_tags'].append({
            'tag': tag,
            'reason': _safe_str(item.get('reason')),
            'confidence': _to_confidence_or_none(item.get('confidence')),
            'evidence': _normalize_string_list(item.get('evidence'))[:6]
        })

    raw_lifecycle = label_interpretation.get('lifecycle') if isinstance(label_interpretation.get('lifecycle'), dict) else {}
    fb_lifecycle = fallback['label_interpretation'].get('lifecycle') or {}
    normalized['label_interpretation']['lifecycle'] = {
        'label': _safe_str(raw_lifecycle.get('label')) or _safe_str(fb_lifecycle.get('label')),
        'confidence': _to_confidence_or_none(raw_lifecycle.get('confidence')),
        'reason': _safe_str(raw_lifecycle.get('reason')) or _safe_str(fb_lifecycle.get('reason')),
        'evidence': _normalize_string_list(raw_lifecycle.get('evidence'))[:8]
    }

    risk_rows = report_json.get('risk_matrix') if isinstance(report_json.get('risk_matrix'), list) else []
    for item in risk_rows[:12]:
        if not isinstance(item, dict):
            continue
        severity = _safe_str(item.get('severity')).upper()
        probability = _safe_str(item.get('probability')).upper()
        normalized['risk_matrix'].append({
            'risk': _safe_str(item.get('risk')),
            'severity': severity if severity in ('高', '中', '低') else '中',
            'probability': probability if probability in ('高', '中', '低') else '中',
            'impact': _safe_str(item.get('impact')),
            'evidence': _normalize_string_list(item.get('evidence'))[:6],
            'mitigation': _safe_str(item.get('mitigation'))
        })

    profile = analysis_input.get('table_profile') if isinstance(analysis_input, dict) else {}
    extraction_raw = report_json.get('extraction_strategy') if isinstance(report_json.get('extraction_strategy'), dict) else {}
    if not extraction_raw:
        action_rows_legacy = report_json.get('governance_actions') if isinstance(report_json.get('governance_actions'), list) else []
        if action_rows_legacy:
            extraction_raw = {
                'summary': '；'.join([
                    _safe_str(x.get('action')) for x in action_rows_legacy[:6] if isinstance(x, dict) and _safe_str(x.get('action'))
                ]),
                'risks': [],
            }
    extraction_fb = _tbs.build_extraction_strategy_prefill(profile if isinstance(profile, dict) else {}, {})
    normalized['extraction_strategy'] = {
        'physical_primary_keys': _normalize_string_list(extraction_raw.get('physical_primary_keys') or extraction_fb.get('physical_primary_keys')),
        'logical_primary_keys': _normalize_string_list(extraction_raw.get('logical_primary_keys') or extraction_fb.get('logical_primary_keys')),
        'logical_foreign_keys': _normalize_string_list(extraction_raw.get('logical_foreign_keys') or extraction_fb.get('logical_foreign_keys')),
        'time_increment_field': _safe_str(extraction_raw.get('time_increment_field')) or extraction_fb.get('time_increment_field'),
        'avg_daily_increment_7d': extraction_raw.get('avg_daily_increment_7d') if extraction_raw.get('avg_daily_increment_7d') is not None else extraction_fb.get('avg_daily_increment_7d'),
        'increment_trend_7d': extraction_raw.get('increment_trend_7d') if isinstance(extraction_raw.get('increment_trend_7d'), list) else extraction_fb.get('increment_trend_7d'),
        'recommended_extract_mode': _safe_str(extraction_raw.get('recommended_extract_mode')) or extraction_fb.get('recommended_extract_mode'),
        'incremental_extract': extraction_raw.get('incremental_extract') if isinstance(extraction_raw.get('incremental_extract'), dict) else extraction_fb.get('incremental_extract'),
        'full_extract': extraction_raw.get('full_extract') if isinstance(extraction_raw.get('full_extract'), dict) else extraction_fb.get('full_extract'),
        'dedup_strategy': extraction_raw.get('dedup_strategy') if isinstance(extraction_raw.get('dedup_strategy'), dict) else extraction_fb.get('dedup_strategy'),
        'join_and_relation_hints': _normalize_string_list(extraction_raw.get('join_and_relation_hints'))[:12],
        'risks': _normalize_string_list(extraction_raw.get('risks'))[:10],
        'summary': _safe_str(extraction_raw.get('summary')) or _safe_str(extraction_fb.get('summary')),
    }

    evidence_rows = report_json.get('evidence_mapping') if isinstance(report_json.get('evidence_mapping'), list) else []
    for item in evidence_rows[:20]:
        if not isinstance(item, dict):
            continue
        claim = _safe_str(item.get('claim'))
        if not claim:
            continue
        normalized['evidence_mapping'].append({
            'claim': claim,
            'evidence_from_input': _normalize_string_list(
                item.get('evidence_from_input') or item.get('evidence')
            )[:8]
        })

    if not _safe_str(normalized['extraction_strategy'].get('summary')):
        normalized['extraction_strategy']['summary'] = fallback.get('extraction_strategy', {}).get('summary') or '建议结合主键、时间增量与去重策略制定抽取方案。'
    return normalized

def _render_table_comprehensive_report_text(report_json):
    if not isinstance(report_json, dict):
        return ''
    overview = report_json.get('overview') if isinstance(report_json.get('overview'), dict) else {}
    domain = report_json.get('domain_analysis') if isinstance(report_json.get('domain_analysis'), dict) else {}
    labels = report_json.get('label_interpretation') if isinstance(report_json.get('label_interpretation'), dict) else {}
    lifecycle = labels.get('lifecycle') if isinstance(labels.get('lifecycle'), dict) else {}
    business_tags = labels.get('business_tags') if isinstance(labels.get('business_tags'), list) else []
    risks = report_json.get('risk_matrix') if isinstance(report_json.get('risk_matrix'), list) else []
    extraction = report_json.get('extraction_strategy') if isinstance(report_json.get('extraction_strategy'), dict) else {}
    business_semantic = report_json.get('business_semantic') if isinstance(report_json.get('business_semantic'), dict) else {}
    table_semantic = business_semantic.get('table_semantic') if isinstance(business_semantic.get('table_semantic'), dict) else {}
    field_semantics = business_semantic.get('field_semantics') if isinstance(business_semantic.get('field_semantics'), list) else []
    timing = report_json.get('analysis_timing') if isinstance(report_json.get('analysis_timing'), dict) else {}
    conclusion = _safe_str(report_json.get('comprehensive_conclusion'))

    lines = []
    lines.append(f"一、总体定位：{_safe_str(overview.get('table_positioning')) or '-'}")
    lines.append(f"二、核心结论：{_safe_str(overview.get('core_conclusion')) or '-'}")
    conf_val = _to_confidence_or_none(overview.get('confidence'))
    lines.append(f"三、综合置信度：{_format_percent(conf_val) if conf_val is not None else '-'}")
    timing_detail = _format_analysis_timing_detail(timing)
    if timing_detail:
        lines.append(f"四、AI分析总用时：{timing_detail}")

    lines.append("五、业务语义注释（表级）：")
    lines.append(f"- 业务域：{_safe_str(table_semantic.get('business_domain')) or '-'}")
    lines.append(f"- 表用途：{_safe_str(table_semantic.get('table_purpose')) or '-'}")
    lines.append(f"- 数据粒度：{_safe_str(table_semantic.get('grain')) or '-'}")
    lines.append(f"- 说明：{_safe_str(table_semantic.get('comment')) or '-'}")
    if field_semantics:
        lines.append("六、业务语义注释（字段摘要）：")
        for item in field_semantics[:12]:
            if not isinstance(item, dict):
                continue
            fname = _safe_str(item.get('field_name'))
            if not fname:
                continue
            lines.append(f"- {fname}：{_safe_str(item.get('semantic_comment')) or '-'}")

    lines.append("七、四类探查维度分析：")
    for key, title in (
        ('table_level', '表级判定'),
        ('quality', '数据质量'),
        ('sensitive', '敏感数据'),
        ('code', '代码字段')
    ):
        detail = domain.get(key) if isinstance(domain.get(key), dict) else {}
        score = _to_confidence_or_none(detail.get('score'))
        lines.append(
            f"- {title}: 评分={_format_percent(score) if score is not None else '-'}；诊断={_safe_str(detail.get('diagnosis')) or '-'}"
        )
        highlights = _normalize_string_list(detail.get('highlights'))[:3]
        if highlights:
            lines.append(f"  亮点：{'；'.join(highlights)}")
        risks_local = _normalize_string_list(detail.get('risks'))[:3]
        if risks_local:
            lines.append(f"  风险：{'；'.join(risks_local)}")

    lines.append("八、标签解释：")
    if business_tags:
        business_tag_rows = [x for x in business_tags[:6] if isinstance(x, dict)]
        tag_text = '；'.join([
            f"{_safe_str(x.get('tag'))}(置信度={_format_percent(x.get('confidence')) or '-'}, 理由={_safe_str(x.get('reason')) or '-'})"
            for x in business_tag_rows
        ])
        lines.append(f"- 业务标签：{tag_text or '-'}")
    else:
        lines.append("- 业务标签：-")
    lines.append(
        f"- 生命周期标签：{_safe_str(lifecycle.get('label')) or '-'}（置信度={_format_percent(lifecycle.get('confidence')) or '-'}；理由={_safe_str(lifecycle.get('reason')) or '-'}）"
    )

    lines.append("九、风险矩阵：")
    if risks:
        risk_rows = [item for item in risks[:6] if isinstance(item, dict)]
        for item in risk_rows:
            lines.append(
                f"- {_safe_str(item.get('risk')) or '-'} | 严重性={_safe_str(item.get('severity')) or '-'} | 概率={_safe_str(item.get('probability')) or '-'} | 处置={_safe_str(item.get('mitigation')) or '-'}"
            )
        if not risk_rows:
            lines.append("- -")
    else:
        lines.append("- -")

    lines.append("十、数据抽取策略：")
    if extraction:
        lines.append(f"- 策略摘要：{_safe_str(extraction.get('summary')) or '-'}")
        lines.append(f"- 推荐模式：{_safe_str(extraction.get('recommended_extract_mode')) or '-'}")
        lines.append(f"- 物理主键：{', '.join(_normalize_string_list(extraction.get('physical_primary_keys'))) or '-'}")
        lines.append(f"- 逻辑主键：{', '.join(_normalize_string_list(extraction.get('logical_primary_keys'))) or '-'}")
        lines.append(f"- 逻辑外键：{', '.join(_normalize_string_list(extraction.get('logical_foreign_keys'))) or '-'}")
        lines.append(f"- 时间增量字段：{_safe_str(extraction.get('time_increment_field')) or '-'}")
        risks_ext = _normalize_string_list(extraction.get('risks'))[:5]
        if risks_ext:
            lines.append(f"- 风险：{'；'.join(risks_ext)}")
    else:
        lines.append("- -")

    lines.append(f"十一、结论：{conclusion or '-'}")
    return '\n'.join(lines)

def _infer_table_comprehensive_analysis_with_ai(analysis_input, table_fields=None):
    fallback_report = _build_table_comprehensive_fallback_report(analysis_input, fallback_reason='AI_UNAVAILABLE')
    fallback_text = _render_table_comprehensive_report_text(fallback_report)
    transport_input = _build_table_comprehensive_ai_transport_input(analysis_input)
    default_result = {
        'status': 'SKIPPED',
        'report_json': fallback_report,
        'report_text': fallback_text,
        'model': TABLE_TYPE_AI_MODEL or None,
        'error': '',
        'raw_output': '',
        'request_payload': transport_input
    }

    if not TABLE_TYPE_AI_ENABLED:
        default_result['status'] = 'DISABLED'
        default_result['error'] = 'AI disabled'
        return default_result
    if not TABLE_TYPE_AI_API_KEY or not TABLE_TYPE_AI_MODEL or not TABLE_TYPE_AI_OPENAI_URL:
        default_result['status'] = 'SKIPPED'
        default_result['error'] = 'Missing AI config'
        return default_result

    protocol_spec = {
        'overview': {
            'table_positioning': 'string',
            'core_conclusion': 'string',
            'confidence': '0-100 number'
        },
        'domain_analysis': {
            'table_level': {'score': '0-100', 'diagnosis': 'string', 'highlights': 'string[]', 'risks': 'string[]', 'evidence': 'string[]'},
            'quality': {'score': '0-100', 'diagnosis': 'string', 'highlights': 'string[]', 'risks': 'string[]', 'evidence': 'string[]'},
            'sensitive': {'score': '0-100', 'diagnosis': 'string', 'highlights': 'string[]', 'risks': 'string[]', 'evidence': 'string[]'},
            'code': {'score': '0-100', 'diagnosis': 'string', 'highlights': 'string[]', 'risks': 'string[]', 'evidence': 'string[]'}
        },
        'label_interpretation': {
            'business_tags': [{'tag': 'string', 'confidence': '0-100 number', 'reason': 'string', 'evidence': 'string[]'}],
            'lifecycle': {'label': 'string', 'confidence': '0-100 number', 'reason': 'string', 'evidence': 'string[]'}
        },
        'risk_matrix': [{'risk': 'string', 'severity': '高|中|低', 'probability': '高|中|低', 'impact': 'string', 'evidence': 'string[]', 'mitigation': 'string'}],
        'extraction_strategy': {
            'physical_primary_keys': ['string'],
            'logical_primary_keys': ['string'],
            'logical_foreign_keys': ['string'],
            'time_increment_field': 'string',
            'avg_daily_increment_7d': 'number',
            'increment_trend_7d': [{'date': 'string', 'count': 'number'}],
            'recommended_extract_mode': 'incremental|full|hybrid',
            'incremental_extract': {'enabled': 'boolean', 'watermark_field': 'string', 'predicate': 'string', 'notes': 'string'},
            'full_extract': {'enabled': 'boolean', 'trigger_conditions': ['string'], 'notes': 'string'},
            'dedup_strategy': {'keys': ['string'], 'rule': 'string', 'notes': 'string'},
            'join_and_relation_hints': ['string'],
            'risks': ['string'],
            'summary': 'string',
        },
        'evidence_mapping': [{'claim': 'string', 'evidence_from_input': ['string']}],
        'comprehensive_conclusion': 'string'
    }

    system_prompt = (
        '你是一名资深数据治理专家，请根据输入的表级探查数据生成综合分析报告（协议v2）。'
        '输出必须是严格JSON，且全部使用中文表达。'
        '不得输出Markdown，不得包含JSON以外的任何字符。'
        '分析要覆盖四大探查类型（表级判定、数据质量、敏感数据、代码字段）以及标签解释。'
        '业务语义注释由独立流程生成，不要输出business_semantic字段。'
        '治理建议请使用extraction_strategy（数据抽取策略），结合输入中的主键/外键/时间增量/近7日趋势给出抽取、去重与关联建议。'
        '代码维度分析必须显式结合标准匹配语义复核结论（通过/驳回/待确认）及其证据。'
        '证据必须优先引用输入中的具体字段、指标、distinct样本值。'
    )
    user_prompt = (
        '【输出协议】\n'
        f'{json.dumps(protocol_spec, ensure_ascii=False)}\n'
        '【输入数据】\n'
        f'{json.dumps(transport_input, ensure_ascii=False)}\n'
        '请严格按输出协议返回JSON。'
    )
    runtime = _load_ai_agent_runtime_config(
        'table_analysis_reporter',
        default_system_prompt=system_prompt,
        default_user_prompt=user_prompt,
        template_vars={},
        default_timeout_sec=AI_RUNTIME_FALLBACK_TIMEOUT_SEC,
        default_retry=AI_RUNTIME_FALLBACK_RETRY,
        default_max_tokens=AI_RUNTIME_FALLBACK_ANALYSIS_MAX_TOKENS,
        default_temperature=TABLE_TYPE_AI_TEMPERATURE,
        default_response_format='json',
    )
    max_attempts = max(1, int(runtime.get('retry') or AI_RUNTIME_FALLBACK_RETRY or 1))
    last_error = ''
    last_content = ''
    force_json_supported = True
    pipeline_started = time.perf_counter()

    def _run_semantic_branch():
        with app.app_context():
            if not TABLE_BUSINESS_SEMANTIC_ENABLED:
                return {
                    'status': 'DISABLED', 'business_semantic': _tbs.normalize_business_semantic_output({}, safe_str=_safe_str),
                    'model': TABLE_TYPE_AI_MODEL, 'error': '', 'raw_output': '', 'elapsed_ms': 0,
                }
            return _infer_business_semantic_with_ai(analysis_input, table_fields=table_fields)

    semantic_executor = ThreadPoolExecutor(max_workers=1)
    semantic_future = semantic_executor.submit(_run_semantic_branch)

    main_started = time.perf_counter()
    for _ in range(max_attempts):
        try:
            extra_payload = {'max_tokens': int(runtime.get('max_tokens') or AI_RUNTIME_FALLBACK_ANALYSIS_MAX_TOKENS)}
            if force_json_supported:
                extra_payload['response_format'] = {'type': 'json_object'}
            try:
                content, _resp = _call_openai_chat([
                    {'role': 'system', 'content': _safe_str(runtime.get('system_prompt')) or system_prompt},
                    {'role': 'user', 'content': _safe_str(runtime.get('user_prompt')) or user_prompt}
                ], timeout_sec=int(runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload=extra_payload)
            except urllib.error.HTTPError as http_err_format:
                body_text = _read_http_error_body(http_err_format)
                body_lower = body_text.lower()
                if force_json_supported and (
                    ('response_format' in body_lower) or ('json_schema' in body_lower) or ('not support' in body_lower)
                ):
                    force_json_supported = False
                    content, _resp = _call_openai_chat([
                        {'role': 'system', 'content': _safe_str(runtime.get('system_prompt')) or system_prompt},
                        {'role': 'user', 'content': _safe_str(runtime.get('user_prompt')) or user_prompt}
                    ], timeout_sec=int(runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload={
                        'max_tokens': int(runtime.get('max_tokens') or AI_RUNTIME_FALLBACK_ANALYSIS_MAX_TOKENS)
                    })
                else:
                    raise RuntimeError(f"HTTP {http_err_format.code}: {body_text[:300]}")
            last_content = _safe_str(content)
            parsed = _extract_analysis_report_json_candidate(content)
            if not isinstance(parsed, dict):
                repaired = _repair_analysis_json_with_ai(last_content, protocol_spec)
                if isinstance(repaired, dict):
                    parsed = repaired
            if not isinstance(parsed, dict) and _safe_str(last_content):
                # One additional corrective retry: force the model to reformat its own previous output as strict JSON.
                corrective_system = (
                    f"{system_prompt}"
                    "你上一次输出未通过JSON解析，本次只允许输出一个JSON对象，不得输出任何解释文本。"
                )
                corrective_user = (
                    '【输出协议】\n'
                    f'{json.dumps(protocol_spec, ensure_ascii=False)}\n'
                    '【输入数据】\n'
                    f'{json.dumps(transport_input, ensure_ascii=False)}\n'
                    '【你上一次的输出（需纠偏为严格JSON）】\n'
                    f'{_truncate_text_for_log(last_content, max_len=12000)}\n'
                    '请仅返回严格JSON对象。'
                )
                try:
                    corrective_payload = {'max_tokens': AI_RUNTIME_FALLBACK_ANALYSIS_MAX_TOKENS}
                    corrective_payload = {'max_tokens': int(runtime.get('max_tokens') or AI_RUNTIME_FALLBACK_ANALYSIS_MAX_TOKENS)}
                    if force_json_supported:
                        corrective_payload['response_format'] = {'type': 'json_object'}
                    try:
                        corrected_content, _resp2 = _call_openai_chat([
                            {'role': 'system', 'content': corrective_system},
                            {'role': 'user', 'content': corrective_user}
                        ], timeout_sec=int(runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload=corrective_payload)
                    except urllib.error.HTTPError as http_err_corrective:
                        body_text2 = _read_http_error_body(http_err_corrective)
                        body_lower2 = body_text2.lower()
                        if force_json_supported and (
                            ('response_format' in body_lower2) or ('json_schema' in body_lower2) or ('not support' in body_lower2)
                        ):
                            force_json_supported = False
                            corrected_content, _resp2 = _call_openai_chat([
                                {'role': 'system', 'content': corrective_system},
                                {'role': 'user', 'content': corrective_user}
                            ], timeout_sec=int(runtime.get('timeout_sec') or AI_RUNTIME_FALLBACK_TIMEOUT_SEC), extra_payload={
                                'max_tokens': int(runtime.get('max_tokens') or AI_RUNTIME_FALLBACK_ANALYSIS_MAX_TOKENS)
                            })
                        else:
                            raise
                    last_content = _safe_str(corrected_content)
                    parsed = _extract_analysis_report_json_candidate(corrected_content)
                    if not isinstance(parsed, dict):
                        repaired2 = _repair_analysis_json_with_ai(last_content, protocol_spec)
                        if isinstance(repaired2, dict):
                            parsed = repaired2
                except Exception:
                    pass
            if not isinstance(parsed, dict):
                degraded_report = _build_table_comprehensive_fallback_report(
                    analysis_input,
                    fallback_reason='AI_NON_JSON_RESPONSE'
                )
                semantic_executor.shutdown(wait=False)
                return {
                    'status': 'DEGRADED',
                    'report_json': degraded_report,
                    'report_text': _render_table_comprehensive_report_text(degraded_report),
                    'model': TABLE_TYPE_AI_MODEL,
                    'error': '',
                    'raw_output': _truncate_text_for_log(last_content, max_len=12000),
                    'request_payload': transport_input,
                    'elapsed_ms': int((time.perf_counter() - main_started) * 1000),
                }
            normalized = _normalize_table_comprehensive_report(parsed, analysis_input)
            main_elapsed_ms = int((time.perf_counter() - main_started) * 1000)
            try:
                semantic_result = semantic_future.result(timeout=TABLE_BUSINESS_SEMANTIC_TIMEOUT_SEC + 30)
            except Exception as sem_err:
                semantic_result = {
                    'status': 'FAILED',
                    'business_semantic': _tbs.normalize_business_semantic_output({}, safe_str=_safe_str),
                    'model': TABLE_TYPE_AI_MODEL,
                    'error': _safe_str(sem_err)[:1000],
                    'raw_output': '',
                    'elapsed_ms': 0,
                }
            finally:
                semantic_executor.shutdown(wait=False)
            main_payload = {
                'status': 'SUCCESS',
                'report_json': normalized,
                'report_text': _render_table_comprehensive_report_text(normalized),
                'model': TABLE_TYPE_AI_MODEL,
                'error': '',
                'raw_output': _truncate_text_for_log(last_content, max_len=12000),
                'request_payload': transport_input,
                'elapsed_ms': main_elapsed_ms,
            }
            merged = _merge_comprehensive_analysis_outputs(main_payload, semantic_result, started_perf=pipeline_started)
            if _safe_str(semantic_result.get('status')).upper() not in ('', 'SUCCESS'):
                merged['error'] = _safe_str(semantic_result.get('error'))[:1000]
            return merged
        except urllib.error.HTTPError as http_err:
            body = _read_http_error_body(http_err)
            last_error = f'HTTP {http_err.code}: {body[:300]}'
        except urllib.error.URLError as url_err:
            last_error = f'URL error: {url_err}'
        except TimeoutError as timeout_err:
            last_error = f'Timeout: {timeout_err}'
        except Exception as err:
            last_error = str(err)

    try:
        semantic_executor.shutdown(wait=False)
    except Exception:
        pass
    failed_fallback = _build_table_comprehensive_fallback_report(analysis_input, fallback_reason='AI_FAILED')
    if _safe_str(last_content):
        repaired = _repair_analysis_json_with_ai(last_content, protocol_spec)
        if isinstance(repaired, dict):
            normalized = _normalize_table_comprehensive_report(repaired, analysis_input)
            main_payload = {
                'status': 'SUCCESS',
                'report_json': normalized,
                'report_text': _render_table_comprehensive_report_text(normalized),
                'model': TABLE_TYPE_AI_MODEL or None,
                'error': '',
                'raw_output': _truncate_text_for_log(last_content, max_len=12000),
                'request_payload': transport_input,
                'elapsed_ms': int((time.perf_counter() - pipeline_started) * 1000),
            }
            semantic_result = _infer_business_semantic_with_ai(analysis_input) if TABLE_BUSINESS_SEMANTIC_ENABLED else {
                'status': 'DISABLED',
                'business_semantic': _tbs.normalize_business_semantic_output({}, safe_str=_safe_str),
                'model': TABLE_TYPE_AI_MODEL, 'error': '', 'raw_output': '', 'elapsed_ms': 0,
            }
            return _merge_comprehensive_analysis_outputs(main_payload, semantic_result, started_perf=pipeline_started)
    return {
        'status': 'DEGRADED' if _safe_str(last_content) else 'FAILED',
        'report_json': failed_fallback,
        'report_text': _render_table_comprehensive_report_text(failed_fallback),
        'model': TABLE_TYPE_AI_MODEL or None,
        'error': _safe_str(last_error)[:1000] if not _safe_str(last_content) else '',
        'raw_output': _truncate_text_for_log(last_content, max_len=12000),
        'request_payload': transport_input,
        'elapsed_ms': int((time.perf_counter() - pipeline_started) * 1000),
    }

def _infer_table_comprehensive_analysis_rule_only(analysis_input):
    fallback_report = _build_table_comprehensive_fallback_report(analysis_input, fallback_reason='AI_DISABLED_BY_TASK')
    fallback_text = _render_table_comprehensive_report_text(fallback_report)
    transport_input = _build_table_comprehensive_ai_transport_input(analysis_input)
    return {
        'status': 'DISABLED',
        'report_json': fallback_report,
        'report_text': fallback_text,
        'model': TABLE_TYPE_AI_MODEL or None,
        'error': 'AI disabled by task config',
        'raw_output': '',
        'request_payload': transport_input
    }

def _compute_table_level_report_rows(filters):
    source_id = (filters.get('source_id') or '').strip()
    table_id = (filters.get('table_id') or '').strip()
    table_keyword = (filters.get('table_keyword') or '').strip()
    table_type = (filters.get('table_type') or '').strip().upper()

    table_query = DataSourceTable.query
    if source_id:
        table_query = table_query.filter(DataSourceTable.source_id == source_id)
    if table_id:
        table_query = table_query.filter(DataSourceTable.table_id == table_id)
    if table_keyword:
        token = f'%{table_keyword}%'
        table_query = table_query.filter(
            or_(
                DataSourceTable.table_name.ilike(token),
                DataSourceTable.table_name_cn.ilike(token)
            )
        )
    table_rows = table_query.all()
    if not table_rows:
        return []

    table_map = {row.table_id: row for row in table_rows}
    table_ids = list(table_map.keys())
    table_source_ids = {row.source_id for row in table_rows if row.source_id}

    field_query = DataSourceField.query.filter(DataSourceField.table_id.in_(table_ids))
    if source_id:
        field_query = field_query.filter(DataSourceField.source_id == source_id)
    field_rows = field_query.all()
    fields_by_table = {}
    for f in field_rows:
        fields_by_table.setdefault(f.table_id, []).append(f)

    quality_query = DataQualityResult.query.filter(DataQualityResult.table_id.in_(table_ids))
    if source_id:
        quality_query = quality_query.filter(DataQualityResult.source_id == source_id)
    quality_rows = quality_query.order_by(DataQualityResult.check_time.desc()).all()
    quality_latest_by_field = {}
    for item in quality_rows:
        if not item.table_id:
            continue
        field_name = _safe_str(item.field_name).lower()
        if not field_name and item.field_id:
            field_meta = DataSourceField.query.get(item.field_id)
            if field_meta:
                field_name = _safe_str(field_meta.field_name).lower()
        if not field_name:
            continue
        key = (item.table_id, field_name)
        if key in quality_latest_by_field:
            continue
        quality_latest_by_field[key] = item

    sensitive_query = SensitiveFieldDetection.query.filter(SensitiveFieldDetection.table_id.in_(table_ids))
    if source_id:
        sensitive_query = sensitive_query.filter(SensitiveFieldDetection.source_id == source_id)
    sensitive_rows = sensitive_query.order_by(SensitiveFieldDetection.detection_time.desc()).all()
    sensitive_latest_by_type = {}
    for item in sensitive_rows:
        field_name = _safe_str(item.field_name).lower()
        sensitive_type = _safe_str(item.sensitive_type).lower()
        if not item.table_id or not field_name or not sensitive_type:
            continue
        key = (item.table_id, field_name, sensitive_type)
        if key in sensitive_latest_by_type:
            continue
        sensitive_latest_by_type[key] = item

    code_query = db.session.query(CodeFieldProbeResult, ProbeTask).outerjoin(
        ProbeTask, ProbeTask.task_id == CodeFieldProbeResult.task_id
    ).filter(ProbeTask.table_id.in_(table_ids))
    if source_id:
        code_query = code_query.filter(ProbeTask.source_id == source_id)
    code_rows = code_query.order_by(CodeFieldProbeResult.probed_at.desc()).all()
    code_latest_by_field = {}
    for code_item, task in code_rows:
        table_id_value = _safe_str(task.table_id if task else '')
        field_name = _safe_str(code_item.field_name).lower()
        if not table_id_value or not field_name:
            continue
        key = (table_id_value, field_name)
        if key in code_latest_by_field:
            continue
        code_latest_by_field[key] = (code_item, task)

    enum_values_by_result_id = {}
    code_result_ids = []
    for code_item, _task in code_latest_by_field.values():
        result_id = int(code_item.id or 0)
        if result_id > 0:
            code_result_ids.append(result_id)
    if code_result_ids:
        enum_rows = CodeFieldEnumValue.query.filter(
            CodeFieldEnumValue.result_id.in_(list(set(code_result_ids)))
        ).order_by(
            CodeFieldEnumValue.result_id.asc(),
            CodeFieldEnumValue.value_count.desc(),
            CodeFieldEnumValue.id.asc()
        ).all()
        for enum_row in enum_rows:
            result_id = int(enum_row.result_id or 0)
            enum_values_by_result_id.setdefault(result_id, []).append(enum_row)

    source_map = {}
    if table_source_ids:
        source_rows = DataSource.query.filter(DataSource.source_id.in_(list(table_source_ids))).all()
        source_map = {s.source_id: s for s in source_rows}

    lifecycle_entries = _load_lifecycle_taxonomy_entries()
    connectors = {}
    rows = []
    try:
        for table_id, table in table_map.items():
            table_fields = fields_by_table.get(table_id, [])
            physical_pk_fields = [f.field_name for f in table_fields if f.is_primary_key]
            physical_pk_count = len(physical_pk_fields)

            # 直接按质量结果（同表去重后的字段）聚合，避免因字段元数据差异导致结果全为0
            table_quality_items = [
                item for (tid, _fname), item in quality_latest_by_field.items()
                if tid == table_id
            ]
            quality_field_count = len(table_quality_items)
            avg_completeness = round(sum(float(item.completeness_rate or 0) for item in table_quality_items) / quality_field_count, 2) if quality_field_count else None
            avg_uniqueness = round(sum(float(item.uniqueness_rate or 0) for item in table_quality_items) / quality_field_count, 2) if quality_field_count else None
            high_completeness_fields = sum(1 for item in table_quality_items if float(item.completeness_rate or 0) >= 95)
            mid_completeness_fields = sum(1 for item in table_quality_items if 80 <= float(item.completeness_rate or 0) < 95)
            low_completeness_fields = sum(1 for item in table_quality_items if float(item.completeness_rate or 0) < 80)
            quality_last_time = max((item.check_time for item in table_quality_items), default=None)

            table_sensitive_items = [
                item for key, item in sensitive_latest_by_type.items()
                if key[0] == table_id
            ]
            sensitive_type_distribution = {}
            sensitive_level_distribution = {}
            sensitive_match_rate_values = []
            sensitive_top_findings = []
            sensitive_field_count = len({
                _safe_str(item.field_name).lower()
                for item in table_sensitive_items
                if _safe_str(item.field_name)
            })
            for item in table_sensitive_items:
                sensitive_type_name = _safe_str(item.sensitive_type)
                if sensitive_type_name:
                    sensitive_type_distribution[sensitive_type_name] = sensitive_type_distribution.get(sensitive_type_name, 0) + 1
                sensitive_level_name = _safe_str(item.level_name or item.sensitive_level)
                if sensitive_level_name:
                    sensitive_level_distribution[sensitive_level_name] = sensitive_level_distribution.get(sensitive_level_name, 0) + 1
                try:
                    sensitive_match_rate_values.append(float(item.match_rate or 0))
                except Exception:
                    pass
                sensitive_top_findings.append({
                    'field_name': _safe_str(item.field_name),
                    'sensitive_type': sensitive_type_name,
                    'sensitive_level': sensitive_level_name,
                    'match_rate': round(float(item.match_rate or 0), 2),
                    'match_count': int(item.match_count or 0),
                    'total_count': int(item.total_count or 0),
                    'total_score': round(float(item.total_score or 0), 2)
                })
            sensitive_top_findings.sort(
                key=lambda x: (
                    float(x.get('total_score') or 0),
                    float(x.get('match_rate') or 0),
                    int(x.get('match_count') or 0)
                ),
                reverse=True
            )
            best_sensitive_item = max(
                table_sensitive_items,
                key=lambda x: float(x.total_score or 0),
                default=None
            )
            sensitive_last_time = max((item.detection_time for item in table_sensitive_items), default=None)
            avg_sensitive_match_rate = round(sum(sensitive_match_rate_values) / len(sensitive_match_rate_values), 2) if sensitive_match_rate_values else None
            ai_sensitive_metrics = _build_ai_sensitive_metrics(
                table_sensitive_items,
                min_score=TABLE_TYPE_AI_SENSITIVE_MIN_SCORE
            )
            ai_sensitive_field_count = int(ai_sensitive_metrics.get('sensitive_field_count') or 0)

            table_code_items = [
                value for key, value in code_latest_by_field.items()
                if key[0] == table_id
            ]
            code_field_count = 0
            suspect_field_count = 0
            non_code_field_count = 0
            logical_foreign_key_count = 0
            logical_pk_fields = []
            logical_fk_fields = []
            time_increment_field = ''
            time_increment_probe_time = None
            std_rate_values = []
            code_probe_result_distribution = {}
            code_sub_type_distribution = {}
            standard_code_type_distribution = {}
            semantic_recheck_applied_count = 0
            semantic_confirmed_count = 0
            semantic_rejected_count = 0
            semantic_uncertain_count = 0
            semantic_failed_count = 0
            semantic_skipped_count = 0
            code_top_field_details = []
            code_last_time = None
            for code_item, _task in table_code_items:
                probe_result = _safe_str(code_item.probe_result)
                if probe_result:
                    code_probe_result_distribution[probe_result] = code_probe_result_distribution.get(probe_result, 0) + 1
                if probe_result == 'CODE_FIELD':
                    code_field_count += 1
                elif probe_result == 'SUSPECT_CODE_FIELD':
                    suspect_field_count += 1
                elif probe_result == 'NOT_CODE_FIELD':
                    non_code_field_count += 1

                sub_type = _safe_str(code_item.result_sub_type)
                if sub_type:
                    code_sub_type_distribution[sub_type] = code_sub_type_distribution.get(sub_type, 0) + 1
                if sub_type == 'LOGICAL_PRIMARY_KEY_FIELD':
                    logical_pk_fields.append(_safe_str(code_item.field_name))
                if sub_type == 'LOGICAL_FOREIGN_KEY_FIELD':
                    logical_foreign_key_count += 1
                    logical_fk_fields.append(_safe_str(code_item.field_name))
                if sub_type == 'TIME_INCREMENT_FIELD':
                    if not time_increment_probe_time or (code_item.probed_at and code_item.probed_at > time_increment_probe_time):
                        time_increment_field = _safe_str(code_item.field_name)
                        time_increment_probe_time = code_item.probed_at

                std_info = _normalize_standard_code_match(code_item.standard_code_match)
                std_match_rate = None
                std_matched_type = ''
                std_semantic_verdict = ''
                std_semantic_confidence = None
                std_semantic_reason = ''
                if std_info and std_info.get('match_rate') is not None:
                    try:
                        std_match_rate = float(std_info.get('match_rate'))
                        std_rate_values.append(std_match_rate)
                    except Exception:
                        pass
                if std_info and bool(std_info.get('matched')):
                    std_matched_type = _safe_str(std_info.get('matched_table') or std_info.get('matched_table_id'))
                    if std_matched_type:
                        standard_code_type_distribution[std_matched_type] = standard_code_type_distribution.get(std_matched_type, 0) + 1
                semantic_check = std_info.get('ai_semantic_check') if isinstance(std_info, dict) and isinstance(std_info.get('ai_semantic_check'), dict) else {}
                std_semantic_verdict = _safe_str(semantic_check.get('verdict')).upper()
                std_semantic_confidence = _to_confidence_or_none(semantic_check.get('confidence'))
                std_semantic_reason = _safe_str(semantic_check.get('reason'))
                semantic_status = _safe_str(semantic_check.get('status')).upper()
                if semantic_status:
                    semantic_recheck_applied_count += 1
                if std_semantic_verdict == 'CONFIRMED':
                    semantic_confirmed_count += 1
                elif std_semantic_verdict == 'REJECTED':
                    semantic_rejected_count += 1
                elif std_semantic_verdict == 'UNCERTAIN':
                    semantic_uncertain_count += 1
                elif semantic_status == 'FAILED':
                    semantic_failed_count += 1
                elif semantic_status in ('SKIPPED', 'DISABLED'):
                    semantic_skipped_count += 1

                code_top_field_details.append({
                    'field_name': _safe_str(code_item.field_name),
                    'probe_result': probe_result,
                    'result_sub_type': sub_type,
                    'enum_count': int(code_item.enum_count or 0),
                    'standard_match_rate': round(float(std_match_rate), 2) if std_match_rate is not None else None,
                    'standard_code_type': std_matched_type,
                    'standard_semantic_verdict': std_semantic_verdict,
                    'standard_semantic_confidence': std_semantic_confidence,
                    'standard_semantic_reason': std_semantic_reason
                })
                if not code_last_time or (code_item.probed_at and code_item.probed_at > code_last_time):
                    code_last_time = code_item.probed_at

            logical_pk_fields = sorted({f for f in logical_pk_fields if f})
            logical_fk_fields = sorted({f for f in logical_fk_fields if f})
            avg_std_match_rate = round(sum(std_rate_values) / len(std_rate_values), 2) if std_rate_values else None
            code_top_field_details.sort(
                key=lambda x: (
                    float(x.get('standard_match_rate') or 0),
                    int(x.get('enum_count') or 0)
                ),
                reverse=True
            )

            quality_low_fields = []
            quality_best_fields = []
            for item in table_quality_items:
                field_name_q = _safe_str(item.field_name)
                completeness_q = round(float(item.completeness_rate or 0), 2)
                uniqueness_q = round(float(item.uniqueness_rate or 0), 2)
                if field_name_q:
                    quality_low_fields.append({
                        'field_name': field_name_q,
                        'completeness_rate': completeness_q,
                        'uniqueness_rate': uniqueness_q,
                        'null_count': int(item.null_count or 0),
                        'total_count': int(item.total_count or 0)
                    })
                    quality_best_fields.append({
                        'field_name': field_name_q,
                        'completeness_rate': completeness_q,
                        'uniqueness_rate': uniqueness_q
                    })
            quality_low_fields.sort(
                key=lambda x: (
                    float(x.get('completeness_rate') or 0),
                    float(x.get('uniqueness_rate') or 0)
                )
            )
            quality_best_fields.sort(
                key=lambda x: (
                    float(x.get('completeness_rate') or 0),
                    float(x.get('uniqueness_rate') or 0)
                ),
                reverse=True
            )

            increment_metrics = {
                'min_value': None,
                'max_value': None,
                'avg_daily_increment_7d': None,
                'daily_increment_trend_7d': []
            }
            if time_increment_field:
                source_obj = source_map.get(table.source_id) if table.source_id else None
                source_type_upper = _safe_str(source_obj.source_type).upper() if source_obj else ''
                if source_obj and source_type_upper in DataSourceConnector.DB_SOURCE_TYPES:
                    connector = connectors.get(source_obj.source_id)
                    if connector is None:
                        connector = DataSourceConnector(_build_source_config(source_obj))
                        try:
                            connector.connect()
                            connectors[source_obj.source_id] = connector
                        except Exception:
                            connectors[source_obj.source_id] = None
                            connector = None
                    increment_metrics = _fetch_increment_metrics_for_generic_db_table(
                        connector,
                        table.schema_name,
                        table.table_name,
                        time_increment_field
                    )
                elif source_obj and source_type_upper:
                    increment_metrics['note'] = 'increment_metrics_db_not_supported'

            derived_row_count = int(table.row_count or 0)
            if derived_row_count <= 0 and table_quality_items:
                derived_row_count = int(max((item.total_count or 0) for item in table_quality_items) or 0)
            if derived_row_count <= 0:
                source_obj = source_map.get(table.source_id) if table.source_id else None
                source_type_upper = _safe_str(source_obj.source_type).upper() if source_obj else ''
                if source_obj and source_type_upper in DataSourceConnector.DB_SOURCE_TYPES:
                    connector = connectors.get(source_obj.source_id)
                    if connector is None:
                        connector = DataSourceConnector(_build_source_config(source_obj))
                        try:
                            connector.connect()
                            connectors[source_obj.source_id] = connector
                        except Exception:
                            connectors[source_obj.source_id] = None
                            connector = None
                    if connector:
                        try:
                            derived_row_count = int(connector.get_table_row_count(table.schema_name, table.table_name) or 0)
                        except Exception:
                            pass

            table_type_info = _infer_table_business_type(
                table.table_name,
                table.table_name_cn,
                derived_row_count,
                bool(time_increment_field),
                physical_pk_count,
                len(logical_pk_fields),
                sensitive_field_count
            )
            table_type_info['business_tags'] = _infer_rule_business_tags(
                table.table_name,
                table.table_name_cn,
                bool(time_increment_field),
                derived_row_count,
                sensitive_field_count,
                logical_foreign_key_count,
                avg_std_match_rate
            )

            metrics_context = {
                'row_count': derived_row_count,
                'has_time_increment': bool(time_increment_field),
                'time_increment_field': time_increment_field or None,
                'physical_pk_count': physical_pk_count,
                'physical_primary_keys': physical_pk_fields[:12],
                'logical_pk_count': len(logical_pk_fields),
                'logical_pk_fields': logical_pk_fields[:12],
                'logical_fk_fields': logical_fk_fields[:12],
                'logical_fk_count': logical_foreign_key_count,
                'avg_daily_increment_7d': increment_metrics.get('avg_daily_increment_7d') if time_increment_field else None,
                'daily_increment_trend_7d': increment_metrics.get('daily_increment_trend_7d') if time_increment_field else [],
                # For AI decision, only sensitive hits with score > threshold are fed.
                'sensitive_field_count': ai_sensitive_field_count,
                'sensitive_field_count_raw': sensitive_field_count,
                'quality': {
                    'field_count': quality_field_count,
                    'avg_completeness_rate': avg_completeness,
                    'avg_uniqueness_rate': avg_uniqueness,
                    'high_completeness_fields': high_completeness_fields,
                    'mid_completeness_fields': mid_completeness_fields,
                    'low_completeness_fields': low_completeness_fields,
                    'low_field_samples': quality_low_fields,
                    'best_field_samples': quality_best_fields
                },
                'sensitive': ai_sensitive_metrics,
                'code': {
                    'code_field_count': code_field_count,
                    'suspect_field_count': suspect_field_count,
                    'non_code_field_count': non_code_field_count,
                    'avg_standard_match_rate': avg_std_match_rate,
                    'semantic_recheck_applied_count': semantic_recheck_applied_count,
                    'semantic_confirmed_count': semantic_confirmed_count,
                    'semantic_rejected_count': semantic_rejected_count,
                    'semantic_uncertain_count': semantic_uncertain_count,
                    'semantic_failed_count': semantic_failed_count,
                    'semantic_skipped_count': semantic_skipped_count,
                    'probe_result_distribution': code_probe_result_distribution,
                    'sub_type_distribution': code_sub_type_distribution,
                    'standard_code_type_distribution': standard_code_type_distribution,
                    'top_field_details': code_top_field_details
                }
            }
            ai_payload = _build_table_ai_payload(table, table_fields, metrics_context, table_type_info)
            ai_result = _infer_table_type_with_ai(ai_payload)
            decision_result = _merge_rule_ai_decision(table_type_info, ai_result)
            lifecycle_field_pairs = _collect_lifecycle_field_name_pairs(
                field_rows=table_fields,
                metrics_context=metrics_context,
                analysis_input=None,
                max_items=500
            )
            lifecycle_name_context = _build_lifecycle_name_context(
                table_name=table.table_name,
                table_name_cn=table.table_name_cn,
                field_name_pairs=lifecycle_field_pairs,
                max_field_tokens=900
            )
            lifecycle_result = _infer_lifecycle_stage(
                table.table_name,
                table.table_name_cn,
                decision_result.get('final_business_tags') or table_type_info.get('business_tags') or [],
                metrics_context,
                lifecycle_entries,
                lifecycle_name_context=lifecycle_name_context
            )
            field_distinct_samples = _build_table_distinct_samples(
                table_quality_items,
                table_sensitive_items,
                table_code_items,
                enum_values_by_result_id
            )
            analysis_input_snapshot = _build_table_comprehensive_analysis_input(
                table=table,
                decision_result=decision_result,
                lifecycle_result=lifecycle_result,
                table_type_info=table_type_info,
                ai_result=ai_result,
                metrics_context=metrics_context,
                quality_low_fields=quality_low_fields,
                quality_best_fields=quality_best_fields,
                sensitive_top_findings=sensitive_top_findings,
                code_top_field_details=code_top_field_details,
                distinct_samples=field_distinct_samples
            )
            analysis_result = _infer_table_comprehensive_analysis_with_ai(analysis_input_snapshot, table_fields=table_fields)

            if table_type in ('FACT', 'DIM') and decision_result['final_table_type'] != table_type:
                continue

            judged_at_value = beijing_now()
            row = {
                'source_id': table.source_id,
                'table_id': table.table_id,
                'table_name': table.table_name,
                'table_name_cn': table.table_name_cn,
                'schema_name': table.schema_name,
                'row_count': derived_row_count,
                'table_type': decision_result['final_table_type'],
                'table_type_label': _table_type_label(decision_result['final_table_type']),
                'table_type_confidence': float(decision_result.get('final_confidence') or 0),
                'rule_table_type': table_type_info.get('code'),
                'rule_confidence': table_type_info.get('confidence'),
                'rule_detail': {
                    **(table_type_info.get('detail') or {}),
                    'business_tags': table_type_info.get('business_tags') or [],
                    'lifecycle_decision': {
                        'source': lifecycle_result.get('source'),
                        'confidence': lifecycle_result.get('confidence'),
                        'review_status': lifecycle_result.get('review_status'),
                        'fallback_reason': lifecycle_result.get('fallback_reason'),
                        'ai_status': lifecycle_result.get('ai_status'),
                        'ai_model': lifecycle_result.get('ai_model'),
                        'ai_reason': lifecycle_result.get('ai_reason'),
                        'ai_error': lifecycle_result.get('ai_error'),
                        'ai_evidence': lifecycle_result.get('ai_evidence') or [],
                        'ai_judged_at': lifecycle_result.get('ai_judged_at'),
                        'evidence': lifecycle_result.get('evidence') or [],
                        'matched_tokens': lifecycle_result.get('matched_tokens') or []
                    },
                    'ai_input_snapshot': {
                        'payload': ai_payload,
                        'metrics': metrics_context
                    },
                    'analysis_protocol': {
                        'version': TABLE_ANALYSIS_PROTOCOL_VERSION,
                        'status': analysis_result.get('status'),
                        'model': analysis_result.get('model')
                    }
                },
                'ai_table_type': ai_result.get('table_type'),
                'ai_confidence': ai_result.get('confidence'),
                'ai_reason': ai_result.get('reason'),
                'ai_model': ai_result.get('model'),
                'ai_status': ai_result.get('status'),
                'ai_error': ai_result.get('error'),
                'ai_business_tags': ai_result.get('business_tags') or [],
                'ai_business_tags_conf': ai_result.get('business_tags_conf') or [],
                'ai_business_tags_reason': ai_result.get('business_tags_reason') or [],
                'final_table_type': decision_result.get('final_table_type'),
                'final_confidence': decision_result.get('final_confidence'),
                'decision_source': decision_result.get('decision_source'),
                'judged_at': judged_at_value,
                'final_business_tags': decision_result.get('final_business_tags') or [],
                'business_tags_source': decision_result.get('business_tags_source'),
                'lifecycle_stage_lv1': lifecycle_result.get('lv1'),
                'lifecycle_stage_lv2': lifecycle_result.get('lv2'),
                'lifecycle_stage_full': lifecycle_result.get('full'),
                'lifecycle_confidence': lifecycle_result.get('confidence'),
                'lifecycle_source': lifecycle_result.get('source') or 'RULE',
                'analysis_report_text': analysis_result.get('report_text'),
                'analysis_report_json': analysis_result.get('report_json') or {},
                'analysis_report_status': analysis_result.get('status'),
                'analysis_report_model': analysis_result.get('model'),
                'analysis_report_error': analysis_result.get('error'),
                'analysis_report_generated_at': judged_at_value,
                'analysis_input_snapshot': analysis_input_snapshot,
                'analysis_elapsed_ms': analysis_result.get('analysis_elapsed_ms'),
                'business_semantic_json': analysis_result.get('business_semantic') or (analysis_result.get('report_json') or {}).get('business_semantic') or {},
                'business_semantic_status': analysis_result.get('business_semantic_status'),
                'business_semantic_model': analysis_result.get('business_semantic_model'),
                'business_semantic_error': analysis_result.get('business_semantic_error'),
                'business_semantic_generated_at': judged_at_value,
                'physical_primary_keys': physical_pk_fields,
                'logical_primary_keys': logical_pk_fields,
                'time_increment_field': time_increment_field or None,
                'time_increment_min': increment_metrics.get('min_value'),
                'time_increment_max': increment_metrics.get('max_value'),
                'avg_daily_increment_7d': increment_metrics.get('avg_daily_increment_7d') if time_increment_field else None,
                'daily_increment_trend_7d': increment_metrics.get('daily_increment_trend_7d') if time_increment_field else [],
                'quality_summary': {
                    'field_count': quality_field_count,
                    'avg_completeness_rate': avg_completeness,
                    'avg_uniqueness_rate': avg_uniqueness,
                    'high_completeness_fields': high_completeness_fields,
                    'mid_completeness_fields': mid_completeness_fields,
                    'low_completeness_fields': low_completeness_fields,
                    'last_probe_time': _format_datetime(quality_last_time)
                },
                'sensitive_summary': {
                    'sensitive_field_count': sensitive_field_count,
                    'best_sensitive_type': _safe_str(best_sensitive_item.sensitive_type if best_sensitive_item else ''),
                    'best_sensitive_score': round(float(best_sensitive_item.total_score or 0), 2) if best_sensitive_item else 0.0,
                    'last_probe_time': _format_datetime(sensitive_last_time)
                },
                'code_field_summary': {
                    'code_field_count': code_field_count,
                    'suspect_field_count': suspect_field_count,
                    'non_code_field_count': non_code_field_count,
                    'logical_foreign_key_count': logical_foreign_key_count,
                    'avg_standard_match_rate': avg_std_match_rate,
                    'semantic_recheck_applied_count': semantic_recheck_applied_count,
                    'semantic_confirmed_count': semantic_confirmed_count,
                    'semantic_rejected_count': semantic_rejected_count,
                    'semantic_uncertain_count': semantic_uncertain_count,
                    'semantic_failed_count': semantic_failed_count,
                    'semantic_skipped_count': semantic_skipped_count,
                    'last_probe_time': _format_datetime(code_last_time)
                }
            }
            rows.append(row)
    finally:
        for connector in connectors.values():
            if connector:
                try:
                    connector.disconnect()
                except Exception:
                    pass

    rows.sort(key=lambda x: (_safe_str(x.get('table_name')).lower(), _safe_str(x.get('table_name_cn')).lower()))
    return rows


def _compute_table_level_report_rows_with_stop_guard(filters, stop_requested_fn=None):
    """Compute table-level rows with cooperative stop checks.

    This wrapper keeps original behavior but allows async task loop to abort
    heavy per-table processing promptly when stop is requested.
    """
    source_id = (filters.get('source_id') or '').strip()
    table_id = (filters.get('table_id') or '').strip()
    table_keyword = (filters.get('table_keyword') or '').strip()
    table_type = (filters.get('table_type') or '').strip().upper()
    enable_ai_judgement = _to_bool(filters.get('enable_ai_judgement'), default=True)

    def _check_stop():
        if callable(stop_requested_fn) and stop_requested_fn():
            raise RuntimeError('Task stopped by user')

    table_query = DataSourceTable.query
    if source_id:
        table_query = table_query.filter(DataSourceTable.source_id == source_id)
    if table_id:
        table_query = table_query.filter(DataSourceTable.table_id == table_id)
    if table_keyword:
        token = f'%{table_keyword}%'
        table_query = table_query.filter(
            or_(
                DataSourceTable.table_name.ilike(token),
                DataSourceTable.table_name_cn.ilike(token)
            )
        )
    table_rows = table_query.all()
    if not table_rows:
        return []
    _check_stop()

    table_map = {row.table_id: row for row in table_rows}
    table_ids = list(table_map.keys())
    table_source_ids = {row.source_id for row in table_rows if row.source_id}

    field_query = DataSourceField.query.filter(DataSourceField.table_id.in_(table_ids))
    if source_id:
        field_query = field_query.filter(DataSourceField.source_id == source_id)
    field_rows = field_query.all()
    fields_by_table = {}
    for f in field_rows:
        fields_by_table.setdefault(f.table_id, []).append(f)
    _check_stop()

    quality_query = DataQualityResult.query.filter(DataQualityResult.table_id.in_(table_ids))
    if source_id:
        quality_query = quality_query.filter(DataQualityResult.source_id == source_id)
    quality_rows = quality_query.order_by(DataQualityResult.check_time.desc()).all()
    quality_latest_by_field = {}
    for item in quality_rows:
        field_name = _safe_str(item.field_name).lower()
        if not field_name and item.field_id:
            field_meta = DataSourceField.query.get(item.field_id)
            if field_meta:
                field_name = _safe_str(field_meta.field_name).lower()
        if not item.table_id or not field_name:
            continue
        key = (item.table_id, field_name)
        if key in quality_latest_by_field:
            continue
        quality_latest_by_field[key] = item
    _check_stop()

    sensitive_query = SensitiveFieldDetection.query.filter(SensitiveFieldDetection.table_id.in_(table_ids))
    if source_id:
        sensitive_query = sensitive_query.filter(SensitiveFieldDetection.source_id == source_id)
    sensitive_rows = sensitive_query.order_by(SensitiveFieldDetection.detection_time.desc()).all()
    sensitive_latest_by_type = {}
    for item in sensitive_rows:
        field_name = _safe_str(item.field_name).lower()
        sensitive_type = _safe_str(item.sensitive_type).lower()
        if not item.table_id or not field_name or not sensitive_type:
            continue
        key = (item.table_id, field_name, sensitive_type)
        if key in sensitive_latest_by_type:
            continue
        sensitive_latest_by_type[key] = item
    _check_stop()

    code_query = db.session.query(CodeFieldProbeResult, ProbeTask).outerjoin(
        ProbeTask, ProbeTask.task_id == CodeFieldProbeResult.task_id
    ).filter(ProbeTask.table_id.in_(table_ids))
    if source_id:
        code_query = code_query.filter(ProbeTask.source_id == source_id)
    code_rows = code_query.order_by(CodeFieldProbeResult.probed_at.desc()).all()
    code_latest_by_field = {}
    for code_item, task in code_rows:
        table_id_value = _safe_str(task.table_id if task else '')
        field_name = _safe_str(code_item.field_name).lower()
        if not table_id_value or not field_name:
            continue
        key = (table_id_value, field_name)
        if key in code_latest_by_field:
            continue
        code_latest_by_field[key] = (code_item, task)
    _check_stop()

    enum_values_by_result_id = {}
    code_result_ids = []
    for code_item, _task in code_latest_by_field.values():
        result_id = int(code_item.id or 0)
        if result_id > 0:
            code_result_ids.append(result_id)
    if code_result_ids:
        enum_rows = CodeFieldEnumValue.query.filter(
            CodeFieldEnumValue.result_id.in_(list(set(code_result_ids)))
        ).order_by(
            CodeFieldEnumValue.result_id.asc(),
            CodeFieldEnumValue.value_count.desc(),
            CodeFieldEnumValue.id.asc()
        ).all()
        for enum_row in enum_rows:
            result_id = int(enum_row.result_id or 0)
            enum_values_by_result_id.setdefault(result_id, []).append(enum_row)
    _check_stop()

    source_map = {}
    if table_source_ids:
        source_rows = DataSource.query.filter(DataSource.source_id.in_(list(table_source_ids))).all()
        source_map = {s.source_id: s for s in source_rows}

    lifecycle_entries = _load_lifecycle_taxonomy_entries()
    connectors = {}
    rows = []
    try:
        for table_id, table in table_map.items():
            _check_stop()
            table_fields = fields_by_table.get(table_id, [])
            physical_pk_fields = [f.field_name for f in table_fields if f.is_primary_key]
            physical_pk_count = len(physical_pk_fields)

            table_quality_items = [
                item for (tid, _fname), item in quality_latest_by_field.items()
                if tid == table_id
            ]
            quality_field_count = len(table_quality_items)
            avg_completeness = round(sum(float(item.completeness_rate or 0) for item in table_quality_items) / quality_field_count, 2) if quality_field_count else None
            avg_uniqueness = round(sum(float(item.uniqueness_rate or 0) for item in table_quality_items) / quality_field_count, 2) if quality_field_count else None
            high_completeness_fields = sum(1 for item in table_quality_items if float(item.completeness_rate or 0) >= 95)
            mid_completeness_fields = sum(1 for item in table_quality_items if 80 <= float(item.completeness_rate or 0) < 95)
            low_completeness_fields = sum(1 for item in table_quality_items if float(item.completeness_rate or 0) < 80)
            quality_last_time = max((item.check_time for item in table_quality_items), default=None)

            table_sensitive_items = [
                item for key, item in sensitive_latest_by_type.items()
                if key[0] == table_id
            ]
            sensitive_type_distribution = {}
            sensitive_level_distribution = {}
            sensitive_match_rate_values = []
            sensitive_top_findings = []
            sensitive_field_count = len({
                _safe_str(item.field_name).lower()
                for item in table_sensitive_items
                if _safe_str(item.field_name)
            })
            for item in table_sensitive_items:
                sensitive_type_name = _safe_str(item.sensitive_type)
                if sensitive_type_name:
                    sensitive_type_distribution[sensitive_type_name] = sensitive_type_distribution.get(sensitive_type_name, 0) + 1
                sensitive_level_name = _safe_str(item.level_name or item.sensitive_level)
                if sensitive_level_name:
                    sensitive_level_distribution[sensitive_level_name] = sensitive_level_distribution.get(sensitive_level_name, 0) + 1
                try:
                    sensitive_match_rate_values.append(float(item.match_rate or 0))
                except Exception:
                    pass
                sensitive_top_findings.append({
                    'field_name': _safe_str(item.field_name),
                    'sensitive_type': sensitive_type_name,
                    'sensitive_level': sensitive_level_name,
                    'match_rate': round(float(item.match_rate or 0), 2),
                    'match_count': int(item.match_count or 0),
                    'total_count': int(item.total_count or 0),
                    'total_score': round(float(item.total_score or 0), 2)
                })
            sensitive_top_findings.sort(
                key=lambda x: (
                    float(x.get('total_score') or 0),
                    float(x.get('match_rate') or 0),
                    int(x.get('match_count') or 0)
                ),
                reverse=True
            )
            best_sensitive_item = max(
                table_sensitive_items,
                key=lambda x: float(x.total_score or 0),
                default=None
            )
            sensitive_last_time = max((item.detection_time for item in table_sensitive_items), default=None)
            avg_sensitive_match_rate = round(sum(sensitive_match_rate_values) / len(sensitive_match_rate_values), 2) if sensitive_match_rate_values else None
            ai_sensitive_metrics = _build_ai_sensitive_metrics(
                table_sensitive_items,
                min_score=TABLE_TYPE_AI_SENSITIVE_MIN_SCORE
            )
            ai_sensitive_field_count = int(ai_sensitive_metrics.get('sensitive_field_count') or 0)
            _check_stop()

            table_code_items = [
                value for key, value in code_latest_by_field.items()
                if key[0] == table_id
            ]
            code_field_count = 0
            suspect_field_count = 0
            non_code_field_count = 0
            logical_foreign_key_count = 0
            logical_pk_fields = []
            logical_fk_fields = []
            time_increment_field = ''
            time_increment_probe_time = None
            std_rate_values = []
            code_probe_result_distribution = {}
            code_sub_type_distribution = {}
            standard_code_type_distribution = {}
            semantic_recheck_applied_count = 0
            semantic_confirmed_count = 0
            semantic_rejected_count = 0
            semantic_uncertain_count = 0
            semantic_failed_count = 0
            semantic_skipped_count = 0
            code_top_field_details = []
            code_last_time = None
            for code_item, _task in table_code_items:
                probe_result = _safe_str(code_item.probe_result)
                if probe_result:
                    code_probe_result_distribution[probe_result] = code_probe_result_distribution.get(probe_result, 0) + 1
                if probe_result == 'CODE_FIELD':
                    code_field_count += 1
                elif probe_result == 'SUSPECT_CODE_FIELD':
                    suspect_field_count += 1
                elif probe_result == 'NOT_CODE_FIELD':
                    non_code_field_count += 1

                sub_type = _safe_str(code_item.result_sub_type)
                if sub_type:
                    code_sub_type_distribution[sub_type] = code_sub_type_distribution.get(sub_type, 0) + 1
                if sub_type == 'LOGICAL_PRIMARY_KEY_FIELD':
                    logical_pk_fields.append(_safe_str(code_item.field_name))
                if sub_type == 'LOGICAL_FOREIGN_KEY_FIELD':
                    logical_foreign_key_count += 1
                    logical_fk_fields.append(_safe_str(code_item.field_name))
                if sub_type == 'TIME_INCREMENT_FIELD':
                    if not time_increment_probe_time or (code_item.probed_at and code_item.probed_at > time_increment_probe_time):
                        time_increment_field = _safe_str(code_item.field_name)
                        time_increment_probe_time = code_item.probed_at

                std_info = _normalize_standard_code_match(code_item.standard_code_match)
                std_match_rate = None
                std_matched_type = ''
                std_semantic_verdict = ''
                std_semantic_confidence = None
                std_semantic_reason = ''
                if std_info and std_info.get('match_rate') is not None:
                    try:
                        std_match_rate = float(std_info.get('match_rate'))
                        std_rate_values.append(std_match_rate)
                    except Exception:
                        pass
                if std_info and bool(std_info.get('matched')):
                    std_matched_type = _safe_str(std_info.get('matched_table') or std_info.get('matched_table_id'))
                    if std_matched_type:
                        standard_code_type_distribution[std_matched_type] = standard_code_type_distribution.get(std_matched_type, 0) + 1
                semantic_check = std_info.get('ai_semantic_check') if isinstance(std_info, dict) and isinstance(std_info.get('ai_semantic_check'), dict) else {}
                std_semantic_verdict = _safe_str(semantic_check.get('verdict')).upper()
                std_semantic_confidence = _to_confidence_or_none(semantic_check.get('confidence'))
                std_semantic_reason = _safe_str(semantic_check.get('reason'))
                semantic_status = _safe_str(semantic_check.get('status')).upper()
                if semantic_status:
                    semantic_recheck_applied_count += 1
                if std_semantic_verdict == 'CONFIRMED':
                    semantic_confirmed_count += 1
                elif std_semantic_verdict == 'REJECTED':
                    semantic_rejected_count += 1
                elif std_semantic_verdict == 'UNCERTAIN':
                    semantic_uncertain_count += 1
                elif semantic_status == 'FAILED':
                    semantic_failed_count += 1
                elif semantic_status in ('SKIPPED', 'DISABLED'):
                    semantic_skipped_count += 1

                code_top_field_details.append({
                    'field_name': _safe_str(code_item.field_name),
                    'probe_result': probe_result,
                    'result_sub_type': sub_type,
                    'enum_count': int(code_item.enum_count or 0),
                    'standard_match_rate': round(float(std_match_rate), 2) if std_match_rate is not None else None,
                    'standard_code_type': std_matched_type,
                    'standard_semantic_verdict': std_semantic_verdict,
                    'standard_semantic_confidence': std_semantic_confidence,
                    'standard_semantic_reason': std_semantic_reason
                })
                if not code_last_time or (code_item.probed_at and code_item.probed_at > code_last_time):
                    code_last_time = code_item.probed_at

            logical_pk_fields = sorted({f for f in logical_pk_fields if f})
            logical_fk_fields = sorted({f for f in logical_fk_fields if f})
            avg_std_match_rate = round(sum(std_rate_values) / len(std_rate_values), 2) if std_rate_values else None
            code_top_field_details.sort(
                key=lambda x: (
                    float(x.get('standard_match_rate') or 0),
                    int(x.get('enum_count') or 0)
                ),
                reverse=True
            )
            _check_stop()

            quality_low_fields = []
            quality_best_fields = []
            for item in table_quality_items:
                field_name_q = _safe_str(item.field_name)
                completeness_q = round(float(item.completeness_rate or 0), 2)
                uniqueness_q = round(float(item.uniqueness_rate or 0), 2)
                if field_name_q:
                    quality_low_fields.append({
                        'field_name': field_name_q,
                        'completeness_rate': completeness_q,
                        'uniqueness_rate': uniqueness_q,
                        'null_count': int(item.null_count or 0),
                        'total_count': int(item.total_count or 0)
                    })
                    quality_best_fields.append({
                        'field_name': field_name_q,
                        'completeness_rate': completeness_q,
                        'uniqueness_rate': uniqueness_q
                    })
            quality_low_fields.sort(
                key=lambda x: (
                    float(x.get('completeness_rate') or 0),
                    float(x.get('uniqueness_rate') or 0)
                )
            )
            quality_best_fields.sort(
                key=lambda x: (
                    float(x.get('completeness_rate') or 0),
                    float(x.get('uniqueness_rate') or 0)
                ),
                reverse=True
            )

            increment_metrics = {
                'min_value': None,
                'max_value': None,
                'avg_daily_increment_7d': None,
                'daily_increment_trend_7d': []
            }
            if time_increment_field:
                source_obj = source_map.get(table.source_id) if table.source_id else None
                source_type_upper = _safe_str(source_obj.source_type).upper() if source_obj else ''
                if source_obj and source_type_upper in DataSourceConnector.DB_SOURCE_TYPES:
                    connector = connectors.get(source_obj.source_id)
                    if connector is None:
                        connector = DataSourceConnector(_build_source_config(source_obj))
                        try:
                            connector.connect()
                            connectors[source_obj.source_id] = connector
                        except Exception:
                            connectors[source_obj.source_id] = None
                            connector = None
                    increment_metrics = _fetch_increment_metrics_for_generic_db_table(
                        connector,
                        table.schema_name,
                        table.table_name,
                        time_increment_field
                    )
                elif source_obj and source_type_upper:
                    increment_metrics['note'] = 'increment_metrics_db_not_supported'
            _check_stop()

            derived_row_count = int(table.row_count or 0)
            if derived_row_count <= 0 and table_quality_items:
                derived_row_count = int(max((item.total_count or 0) for item in table_quality_items) or 0)
            if derived_row_count <= 0:
                source_obj = source_map.get(table.source_id) if table.source_id else None
                source_type_upper = _safe_str(source_obj.source_type).upper() if source_obj else ''
                if source_obj and source_type_upper in DataSourceConnector.DB_SOURCE_TYPES:
                    connector = connectors.get(source_obj.source_id)
                    if connector is None:
                        connector = DataSourceConnector(_build_source_config(source_obj))
                        try:
                            connector.connect()
                            connectors[source_obj.source_id] = connector
                        except Exception:
                            connectors[source_obj.source_id] = None
                            connector = None
                    if connector:
                        try:
                            derived_row_count = int(connector.get_table_row_count(table.schema_name, table.table_name) or 0)
                        except Exception:
                            pass
            _check_stop()

            table_type_info = _infer_table_business_type(
                table.table_name,
                table.table_name_cn,
                derived_row_count,
                bool(time_increment_field),
                physical_pk_count,
                len(logical_pk_fields),
                sensitive_field_count
            )
            table_type_info['business_tags'] = _infer_rule_business_tags(
                table.table_name,
                table.table_name_cn,
                bool(time_increment_field),
                derived_row_count,
                sensitive_field_count,
                logical_foreign_key_count,
                avg_std_match_rate
            )

            metrics_context = {
                'row_count': derived_row_count,
                'has_time_increment': bool(time_increment_field),
                'time_increment_field': time_increment_field or None,
                'physical_pk_count': physical_pk_count,
                'physical_primary_keys': physical_pk_fields[:12],
                'logical_pk_count': len(logical_pk_fields),
                'logical_pk_fields': logical_pk_fields[:12],
                'logical_fk_fields': logical_fk_fields[:12],
                'logical_fk_count': logical_foreign_key_count,
                'avg_daily_increment_7d': increment_metrics.get('avg_daily_increment_7d') if time_increment_field else None,
                'daily_increment_trend_7d': increment_metrics.get('daily_increment_trend_7d') if time_increment_field else [],
                'sensitive_field_count': ai_sensitive_field_count,
                'sensitive_field_count_raw': sensitive_field_count,
                'quality': {
                    'field_count': quality_field_count,
                    'avg_completeness_rate': avg_completeness,
                    'avg_uniqueness_rate': avg_uniqueness,
                    'high_completeness_fields': high_completeness_fields,
                    'mid_completeness_fields': mid_completeness_fields,
                    'low_completeness_fields': low_completeness_fields,
                    'low_field_samples': quality_low_fields,
                    'best_field_samples': quality_best_fields
                },
                'sensitive': ai_sensitive_metrics,
                'code': {
                    'code_field_count': code_field_count,
                    'suspect_field_count': suspect_field_count,
                    'non_code_field_count': non_code_field_count,
                    'avg_standard_match_rate': avg_std_match_rate,
                    'semantic_recheck_applied_count': semantic_recheck_applied_count,
                    'semantic_confirmed_count': semantic_confirmed_count,
                    'semantic_rejected_count': semantic_rejected_count,
                    'semantic_uncertain_count': semantic_uncertain_count,
                    'semantic_failed_count': semantic_failed_count,
                    'semantic_skipped_count': semantic_skipped_count,
                    'probe_result_distribution': code_probe_result_distribution,
                    'sub_type_distribution': code_sub_type_distribution,
                    'standard_code_type_distribution': standard_code_type_distribution,
                    'top_field_details': code_top_field_details
                }
            }
            _check_stop()

            ai_payload = _build_table_ai_payload(table, table_fields, metrics_context, table_type_info)
            if enable_ai_judgement:
                ai_result = _infer_table_type_with_ai(ai_payload)
            else:
                ai_result = {
                    'status': 'DISABLED',
                    'table_type': None,
                    'confidence': None,
                    'reason': 'AI disabled by task config',
                    'model': TABLE_TYPE_AI_MODEL or None,
                    'error': '',
                    'business_tags': [],
                    'business_tags_conf': [],
                    'business_tags_reason': [],
                    'raw_output': '',
                    'request_payload': ai_payload if isinstance(ai_payload, dict) else {}
                }
            _check_stop()
            decision_result = _merge_rule_ai_decision(table_type_info, ai_result)
            lifecycle_field_pairs = _collect_lifecycle_field_name_pairs(
                field_rows=table_fields,
                metrics_context=metrics_context,
                analysis_input=None,
                max_items=500
            )
            lifecycle_name_context = _build_lifecycle_name_context(
                table_name=table.table_name,
                table_name_cn=table.table_name_cn,
                field_name_pairs=lifecycle_field_pairs,
                max_field_tokens=900
            )
            if enable_ai_judgement:
                lifecycle_result = _infer_lifecycle_stage(
                    table.table_name,
                    table.table_name_cn,
                    decision_result.get('final_business_tags') or table_type_info.get('business_tags') or [],
                    metrics_context,
                    lifecycle_entries,
                    lifecycle_name_context=lifecycle_name_context
                )
            else:
                lifecycle_result = _infer_lifecycle_stage_rule_only(
                    table.table_name,
                    table.table_name_cn,
                    decision_result.get('final_business_tags') or table_type_info.get('business_tags') or [],
                    metrics_context,
                    lifecycle_entries,
                    lifecycle_name_context=lifecycle_name_context
                )
            field_distinct_samples = _build_table_distinct_samples(
                table_quality_items,
                table_sensitive_items,
                table_code_items,
                enum_values_by_result_id
            )
            analysis_input_snapshot = _build_table_comprehensive_analysis_input(
                table=table,
                decision_result=decision_result,
                lifecycle_result=lifecycle_result,
                table_type_info=table_type_info,
                ai_result=ai_result,
                metrics_context=metrics_context,
                quality_low_fields=quality_low_fields,
                quality_best_fields=quality_best_fields,
                sensitive_top_findings=sensitive_top_findings,
                code_top_field_details=code_top_field_details,
                distinct_samples=field_distinct_samples
            )
            _check_stop()
            if enable_ai_judgement:
                analysis_result = _infer_table_comprehensive_analysis_with_ai(analysis_input_snapshot, table_fields=table_fields)
            else:
                analysis_result = _infer_table_comprehensive_analysis_rule_only(analysis_input_snapshot)
            _check_stop()

            if table_type in ('FACT', 'DIM') and decision_result['final_table_type'] != table_type:
                continue

            judged_at_value = beijing_now()
            row = {
                'source_id': table.source_id,
                'table_id': table.table_id,
                'table_name': table.table_name,
                'table_name_cn': table.table_name_cn,
                'schema_name': table.schema_name,
                'row_count': derived_row_count,
                'table_type': decision_result['final_table_type'],
                'table_type_label': _table_type_label(decision_result['final_table_type']),
                'table_type_confidence': float(decision_result.get('final_confidence') or 0),
                'rule_table_type': table_type_info.get('code'),
                'rule_confidence': table_type_info.get('confidence'),
                'rule_detail': {
                    **(table_type_info.get('detail') or {}),
                    'business_tags': table_type_info.get('business_tags') or [],
                    'lifecycle_decision': {
                        'source': lifecycle_result.get('source'),
                        'confidence': lifecycle_result.get('confidence'),
                        'review_status': lifecycle_result.get('review_status'),
                        'fallback_reason': lifecycle_result.get('fallback_reason'),
                        'ai_status': lifecycle_result.get('ai_status'),
                        'ai_model': lifecycle_result.get('ai_model'),
                        'ai_reason': lifecycle_result.get('ai_reason'),
                        'ai_error': lifecycle_result.get('ai_error'),
                        'ai_evidence': lifecycle_result.get('ai_evidence') or [],
                        'ai_judged_at': lifecycle_result.get('ai_judged_at'),
                        'evidence': lifecycle_result.get('evidence') or [],
                        'matched_tokens': lifecycle_result.get('matched_tokens') or []
                    },
                    'ai_input_snapshot': {
                        'payload': ai_payload,
                        'metrics': metrics_context
                    },
                    'analysis_protocol': {
                        'version': TABLE_ANALYSIS_PROTOCOL_VERSION,
                        'status': analysis_result.get('status'),
                        'model': analysis_result.get('model')
                    }
                },
                'ai_table_type': ai_result.get('table_type'),
                'ai_confidence': ai_result.get('confidence'),
                'ai_reason': ai_result.get('reason'),
                'ai_model': ai_result.get('model'),
                'ai_status': ai_result.get('status'),
                'ai_error': ai_result.get('error'),
                'ai_business_tags': ai_result.get('business_tags') or [],
                'ai_business_tags_conf': ai_result.get('business_tags_conf') or [],
                'ai_business_tags_reason': ai_result.get('business_tags_reason') or [],
                'final_table_type': decision_result.get('final_table_type'),
                'final_confidence': decision_result.get('final_confidence'),
                'decision_source': decision_result.get('decision_source'),
                'judged_at': judged_at_value,
                'final_business_tags': decision_result.get('final_business_tags') or [],
                'business_tags_source': decision_result.get('business_tags_source'),
                'lifecycle_stage_lv1': lifecycle_result.get('lv1'),
                'lifecycle_stage_lv2': lifecycle_result.get('lv2'),
                'lifecycle_stage_full': lifecycle_result.get('full'),
                'lifecycle_confidence': lifecycle_result.get('confidence'),
                'lifecycle_source': lifecycle_result.get('source') or 'RULE',
                'analysis_report_text': analysis_result.get('report_text'),
                'analysis_report_json': analysis_result.get('report_json') or {},
                'analysis_report_status': analysis_result.get('status'),
                'analysis_report_model': analysis_result.get('model'),
                'analysis_report_error': analysis_result.get('error'),
                'analysis_report_generated_at': judged_at_value,
                'analysis_input_snapshot': analysis_input_snapshot,
                'analysis_elapsed_ms': analysis_result.get('analysis_elapsed_ms'),
                'business_semantic_json': analysis_result.get('business_semantic') or (analysis_result.get('report_json') or {}).get('business_semantic') or {},
                'business_semantic_status': analysis_result.get('business_semantic_status'),
                'business_semantic_model': analysis_result.get('business_semantic_model'),
                'business_semantic_error': analysis_result.get('business_semantic_error'),
                'business_semantic_generated_at': judged_at_value,
                'physical_primary_keys': physical_pk_fields,
                'logical_primary_keys': logical_pk_fields,
                'time_increment_field': time_increment_field or None,
                'time_increment_min': increment_metrics.get('min_value'),
                'time_increment_max': increment_metrics.get('max_value'),
                'avg_daily_increment_7d': increment_metrics.get('avg_daily_increment_7d') if time_increment_field else None,
                'daily_increment_trend_7d': increment_metrics.get('daily_increment_trend_7d') if time_increment_field else [],
                'quality_summary': {
                    'field_count': quality_field_count,
                    'avg_completeness_rate': avg_completeness,
                    'avg_uniqueness_rate': avg_uniqueness,
                    'high_completeness_fields': high_completeness_fields,
                    'mid_completeness_fields': mid_completeness_fields,
                    'low_completeness_fields': low_completeness_fields,
                    'last_probe_time': _format_datetime(quality_last_time)
                },
                'sensitive_summary': {
                    'sensitive_field_count': sensitive_field_count,
                    'best_sensitive_type': _safe_str(best_sensitive_item.sensitive_type if best_sensitive_item else ''),
                    'best_sensitive_score': round(float(best_sensitive_item.total_score or 0), 2) if best_sensitive_item else 0.0,
                    'last_probe_time': _format_datetime(sensitive_last_time)
                },
                'code_field_summary': {
                    'code_field_count': code_field_count,
                    'suspect_field_count': suspect_field_count,
                    'non_code_field_count': non_code_field_count,
                    'logical_foreign_key_count': logical_foreign_key_count,
                    'avg_standard_match_rate': avg_std_match_rate,
                    'semantic_recheck_applied_count': semantic_recheck_applied_count,
                    'semantic_confirmed_count': semantic_confirmed_count,
                    'semantic_rejected_count': semantic_rejected_count,
                    'semantic_uncertain_count': semantic_uncertain_count,
                    'semantic_failed_count': semantic_failed_count,
                    'semantic_skipped_count': semantic_skipped_count,
                    'last_probe_time': _format_datetime(code_last_time)
                }
            }
            rows.append(row)
    finally:
        for connector in connectors.values():
            if connector:
                try:
                    connector.disconnect()
                except Exception:
                    pass

    rows.sort(key=lambda x: (_safe_str(x.get('table_name')).lower(), _safe_str(x.get('table_name_cn')).lower()))
    return rows

def _upsert_table_level_results(task_id, source_id, rows):
    ensure_table_level_probe_schema()
    for row in rows:
        quality = row.get('quality_summary') or {}
        sensitive = row.get('sensitive_summary') or {}
        code = row.get('code_field_summary') or {}
        record = TableLevelProbeResult.query.filter_by(
            source_id=source_id,
            table_name=row.get('table_name')
        ).first()
        if not record:
            record = TableLevelProbeResult(
                source_id=source_id,
                table_name=row.get('table_name')
            )
            db.session.add(record)

        record.table_id = row.get('table_id')
        record.table_name_cn = row.get('table_name_cn')
        record.schema_name = row.get('schema_name')
        record.row_count = int(row.get('row_count') or 0)
        record.table_type = row.get('table_type')
        record.table_type_label = row.get('table_type_label')
        record.table_type_confidence = float(row.get('table_type_confidence') or 0)
        record.rule_table_type = row.get('rule_table_type')
        record.rule_confidence = row.get('rule_confidence')
        record.rule_detail_json = _json_dumps_compact(row.get('rule_detail'), {})
        record.ai_table_type = row.get('ai_table_type')
        record.ai_confidence = row.get('ai_confidence')
        record.ai_reason = row.get('ai_reason')
        record.ai_model = row.get('ai_model')
        record.ai_status = row.get('ai_status')
        record.ai_error = row.get('ai_error')
        record.ai_business_tags = _json_dumps_compact(row.get('ai_business_tags'), [])
        record.ai_business_tags_conf = _json_dumps_compact(row.get('ai_business_tags_conf'), [])
        record.ai_business_tags_reason = _json_dumps_compact(row.get('ai_business_tags_reason'), [])
        record.final_table_type = row.get('final_table_type')
        record.final_confidence = row.get('final_confidence')
        record.decision_source = row.get('decision_source')
        judged_at_value = row.get('judged_at')
        if isinstance(judged_at_value, datetime):
            record.judged_at = judged_at_value
        elif _safe_str(judged_at_value):
            try:
                record.judged_at = datetime.strptime(_safe_str(judged_at_value), '%Y-%m-%d %H:%M:%S')
            except Exception:
                record.judged_at = beijing_now()
        else:
            record.judged_at = beijing_now()
        record.final_business_tags = _json_dumps_compact(row.get('final_business_tags'), [])
        record.business_tags_source = row.get('business_tags_source')
        record.lifecycle_stage_lv1 = row.get('lifecycle_stage_lv1')
        record.lifecycle_stage_lv2 = row.get('lifecycle_stage_lv2')
        record.lifecycle_stage_full = row.get('lifecycle_stage_full')
        record.lifecycle_confidence = row.get('lifecycle_confidence')
        record.lifecycle_source = row.get('lifecycle_source')
        record.analysis_report_text = row.get('analysis_report_text')
        record.analysis_report_json = _json_dumps_compact(row.get('analysis_report_json'), {})
        record.analysis_report_status = row.get('analysis_report_status')
        record.analysis_report_model = row.get('analysis_report_model')
        record.analysis_report_error = row.get('analysis_report_error')
        report_generated_at = row.get('analysis_report_generated_at')
        if isinstance(report_generated_at, datetime):
            record.analysis_report_generated_at = report_generated_at
        elif _safe_str(report_generated_at):
            try:
                record.analysis_report_generated_at = datetime.strptime(_safe_str(report_generated_at), '%Y-%m-%d %H:%M:%S')
            except Exception:
                record.analysis_report_generated_at = beijing_now()
        else:
            record.analysis_report_generated_at = beijing_now()
        record.analysis_input_snapshot_json = _json_dumps_compact(row.get('analysis_input_snapshot'), {})
        record.analysis_elapsed_ms = row.get('analysis_elapsed_ms')
        record.business_semantic_json = _json_dumps_compact(row.get('business_semantic_json'), {})
        record.business_semantic_status = row.get('business_semantic_status')
        record.business_semantic_model = row.get('business_semantic_model')
        record.business_semantic_error = row.get('business_semantic_error')
        semantic_generated_at = row.get('business_semantic_generated_at')
        if isinstance(semantic_generated_at, datetime):
            record.business_semantic_generated_at = semantic_generated_at
        elif _safe_str(semantic_generated_at):
            try:
                record.business_semantic_generated_at = datetime.strptime(_safe_str(semantic_generated_at), '%Y-%m-%d %H:%M:%S')
            except Exception:
                record.business_semantic_generated_at = record.analysis_report_generated_at
        record.task_id = task_id
        record.physical_primary_keys = _json_dumps(row.get('physical_primary_keys') or [], ensure_ascii=False)
        record.logical_primary_keys = _json_dumps(row.get('logical_primary_keys') or [], ensure_ascii=False)
        record.time_increment_field = row.get('time_increment_field')
        record.time_increment_min = row.get('time_increment_min')
        record.time_increment_max = row.get('time_increment_max')
        record.avg_daily_increment_7d = row.get('avg_daily_increment_7d')
        record.increment_trend_7d = _json_dumps(row.get('daily_increment_trend_7d') or [], ensure_ascii=False)
        record.sensitive_field_count = int(sensitive.get('sensitive_field_count') or 0)
        record.high_completeness_fields = int(quality.get('high_completeness_fields') or 0)
        record.mid_completeness_fields = int(quality.get('mid_completeness_fields') or 0)
        record.low_completeness_fields = int(quality.get('low_completeness_fields') or 0)
        record.code_field_count = int(code.get('code_field_count') or 0)
        record.suspect_field_count = int(code.get('suspect_field_count') or 0)
        record.non_code_field_count = int(code.get('non_code_field_count') or 0)
        record.logical_foreign_key_count = int(code.get('logical_foreign_key_count') or 0)
        record.avg_standard_match_rate = code.get('avg_standard_match_rate')

        quality_last = quality.get('last_probe_time')
        sensitive_last = sensitive.get('last_probe_time')
        code_last = code.get('last_probe_time')
        record.quality_last_probe_time = datetime.strptime(quality_last, '%Y-%m-%d %H:%M:%S') if quality_last else None
        record.sensitive_last_probe_time = datetime.strptime(sensitive_last, '%Y-%m-%d %H:%M:%S') if sensitive_last else None
        record.code_last_probe_time = datetime.strptime(code_last, '%Y-%m-%d %H:%M:%S') if code_last else None
        record.aggregated_at = beijing_now()
        record.task_id = task_id
    db.session.commit()

def execute_table_level_probe_task_async(task_id):
    def run_task():
        with app.app_context():
            ensure_table_level_probe_schema()
            task = ProbeTask.query.get(task_id)
            if not task:
                log_task_stage(task_id, 'table_level', 'TASK_NOT_FOUND', 'ProbeTask not found', 'WARN')
                return
            try:
                clear_task_stop(task.task_id)
                task.status = 'RUNNING'
                task.start_time = beijing_now()
                db.session.commit()
                log_task_stage(task.task_id, task.task_type, 'TASK_START', 'table-level probe started')

                filters = {
                    'source_id': task.source_id,
                    'table_id': task.table_id or '',
                    'table_keyword': '',
                    'table_type': ''
                }
                task_config = _parse_json_or_default(task.results, {})
                if not isinstance(task_config, dict):
                    task_config = {}
                enable_ai_judgement = _to_bool(task_config.get('enable_ai_judgement'), default=True)
                filters['enable_ai_judgement'] = enable_ai_judgement
                log_task_stage(task.task_id, task.task_type, 'BUILD_ROWS_START', f"source_id={task.source_id}, table_id={task.table_id or ''}")
                if is_task_stop_requested(task.task_id):
                    raise RuntimeError('Task stopped by user')
                rows = _compute_table_level_report_rows_with_stop_guard(
                    filters,
                    stop_requested_fn=lambda: is_task_stop_requested(task.task_id)
                )
                if is_task_stop_requested(task.task_id):
                    raise RuntimeError('Task stopped by user')
                log_task_stage(task.task_id, task.task_type, 'BUILD_ROWS_DONE', f"row_count={len(rows)}")
                _upsert_table_level_results(task.task_id, task.source_id, rows)
                log_task_stage(task.task_id, task.task_type, 'UPSERT_DONE', f"row_count={len(rows)}")

                task.status = 'SUCCESS'
                task.end_time = beijing_now()
                task.duration = (task.end_time - task.start_time).total_seconds() if task.start_time else 0
                task.results = _json_dumps({
                    'table_count': len(rows),
                    'message': 'table-level report generated',
                    'enable_ai_judgement': bool(enable_ai_judgement)
                }, ensure_ascii=False)
                db.session.commit()
                clear_task_stop(task.task_id)
                log_task_stage(task.task_id, task.task_type, 'TASK_SUCCESS', f"duration={task.duration:.3f}s")
            except Exception as e:
                db.session.rollback()
                task = ProbeTask.query.get(task_id)
                if task:
                    is_stop = 'stopped by user' in _safe_str(e).lower() or is_task_stop_requested(task.task_id)
                    task.status = 'STOPPED' if is_stop else 'FAILED'
                    task.error_message = 'Task stopped by user' if is_stop else str(e)
                    task.end_time = beijing_now()
                    task.duration = (task.end_time - task.start_time).total_seconds() if task.start_time else 0
                    db.session.commit()
                    clear_task_stop(task.task_id)
                    log_task_stage(task.task_id, task.task_type, 'TASK_STOPPED' if is_stop else 'TASK_FAILED', str(e), 'WARN' if is_stop else 'ERROR')

    thread = threading.Thread(target=run_task)
    thread.daemon = True
    thread.start()

def _to_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return _safe_str(value).lower() in ('1', 'true', 'yes', 'on')

def _build_table_level_ai_backfill_payload(record):
    rule_detail = _parse_json_or_default(record.rule_detail_json, {})
    if not isinstance(rule_detail, dict):
        rule_detail = {}

    ai_snapshot = rule_detail.get('ai_input_snapshot', {})
    if not isinstance(ai_snapshot, dict):
        ai_snapshot = {}

    payload = ai_snapshot.get('payload')
    metrics = ai_snapshot.get('metrics')
    if not isinstance(metrics, dict):
        metrics = {
            'row_count': int(record.row_count or 0),
            'has_time_increment': bool(_safe_str(record.time_increment_field)),
            'time_increment_field': _safe_str(record.time_increment_field) or None,
            'sensitive_field_count': int(record.sensitive_field_count or 0),
            'quality': {
                'high_completeness_fields': int(record.high_completeness_fields or 0),
                'mid_completeness_fields': int(record.mid_completeness_fields or 0),
                'low_completeness_fields': int(record.low_completeness_fields or 0)
            },
            'code': {
                'code_field_count': int(record.code_field_count or 0),
                'suspect_field_count': int(record.suspect_field_count or 0),
                'non_code_field_count': int(record.non_code_field_count or 0),
                'logical_foreign_key_count': int(record.logical_foreign_key_count or 0),
                'avg_standard_match_rate': float(record.avg_standard_match_rate or 0) if record.avg_standard_match_rate is not None else None
            }
        }

    if not isinstance(payload, dict):
        payload = {
            'source_id': _safe_str(record.source_id),
            'schema_name': _safe_str(record.schema_name),
            'table_name': _safe_str(record.table_name),
            'table_name_cn': _safe_str(record.table_name_cn),
            'field_names': [],
            'metrics': metrics,
            'rule_prediction': {
                'table_type': _safe_str(record.rule_table_type or record.table_type),
                'confidence': float(record.rule_confidence or record.table_type_confidence or 0),
                'detail': rule_detail
            }
        }
    elif not isinstance(payload.get('metrics'), dict):
        payload['metrics'] = metrics

    ai_snapshot['payload'] = payload
    ai_snapshot['metrics'] = payload.get('metrics') if isinstance(payload.get('metrics'), dict) else metrics
    rule_detail['ai_input_snapshot'] = ai_snapshot
    analysis_input = _parse_json_or_default(record.analysis_input_snapshot_json, {})
    if not isinstance(analysis_input, dict) or not analysis_input:
        analysis_input = _parse_json_or_default(rule_detail.get('analysis_input_snapshot'), {})
    if not isinstance(analysis_input, dict):
        analysis_input = {}
    return payload, rule_detail, analysis_input

def _build_table_level_rule_result(record, rule_detail):
    business_tags = []
    if isinstance(rule_detail, dict):
        business_tags = _normalize_business_tags(rule_detail.get('business_tags') or [])

    return {
        'code': _safe_str(record.rule_table_type or record.table_type),
        'confidence': record.rule_confidence if record.rule_confidence is not None else record.table_type_confidence,
        'business_tags': business_tags
    }

def _build_table_level_analysis_input_from_record(record, ai_payload, decision_result, lifecycle_result, analysis_input):
    if isinstance(analysis_input, dict) and analysis_input.get('field_distinct_samples'):
        snapshot = dict(analysis_input)
    else:
        snapshot = {}
    metrics = ai_payload.get('metrics') if isinstance(ai_payload, dict) and isinstance(ai_payload.get('metrics'), dict) else {}
    lifecycle_payload = lifecycle_result if isinstance(lifecycle_result, dict) else {}

    business_tags = _normalize_business_tags(decision_result.get('final_business_tags') or parse_json_field(record.final_business_tags, []))
    lifecycle_full = _safe_str(lifecycle_payload.get('full') or record.lifecycle_stage_full)
    lifecycle_lv1 = _safe_str(lifecycle_payload.get('lv1') or record.lifecycle_stage_lv1)
    lifecycle_lv2 = _safe_str(lifecycle_payload.get('lv2') or record.lifecycle_stage_lv2)
    lifecycle_lv3 = _safe_str(lifecycle_payload.get('lv3'))
    if lifecycle_full:
        full_parts = [_safe_str(x) for x in lifecycle_full.split('-') if _safe_str(x)]
        if len(full_parts) >= 1 and not lifecycle_lv1:
            lifecycle_lv1 = full_parts[0]
        if len(full_parts) >= 2 and not lifecycle_lv2:
            lifecycle_lv2 = full_parts[1]
        if len(full_parts) >= 3 and not lifecycle_lv3:
            lifecycle_lv3 = full_parts[2]
    lifecycle_display = _safe_str(lifecycle_payload.get('display'))
    if not lifecycle_display:
        if lifecycle_lv2 and lifecycle_lv3:
            lifecycle_display = f'{lifecycle_lv2}-{lifecycle_lv3}'
        else:
            lifecycle_display = lifecycle_full
    lifecycle_label_payload = {
        'label_lv1': lifecycle_lv1,
        'label_lv2': lifecycle_lv2,
        'label_lv3': lifecycle_lv3,
        'label_display': lifecycle_display,
        'label_full': lifecycle_full,
        'confidence': _to_confidence_or_none(lifecycle_payload.get('confidence') or record.lifecycle_confidence),
        'source': _safe_str(lifecycle_payload.get('source') or record.lifecycle_source),
        'reason': _safe_str(lifecycle_payload.get('ai_reason')),
        'evidence': _normalize_string_list(lifecycle_payload.get('evidence'))[:8],
        'matched_tokens': _normalize_string_list(lifecycle_payload.get('matched_tokens'))[:20]
    }

    if not snapshot:
        snapshot = {
            'protocol_version': TABLE_ANALYSIS_PROTOCOL_VERSION,
            'table_profile': {
                'source_id': _safe_str(record.source_id),
                'table_id': _safe_str(record.table_id),
                'schema_name': _safe_str(record.schema_name),
                'table_name': _safe_str(record.table_name),
                'table_name_cn': _safe_str(record.table_name_cn),
                'row_count': int(record.row_count or 0),
                'physical_primary_keys': parse_json_field(record.physical_primary_keys, []),
                'logical_primary_keys': parse_json_field(record.logical_primary_keys, []),
                'logical_foreign_keys': [],
                'time_increment_field': _safe_str(record.time_increment_field),
                'avg_daily_increment_7d': record.avg_daily_increment_7d,
                'daily_increment_trend_7d': parse_json_field(record.increment_trend_7d, []),
            },
            'four_probe_domains': {
                'table_level': {
                    'rule_table_type': _safe_str(record.rule_table_type or record.table_type),
                    'rule_confidence': _to_confidence_or_none(record.rule_confidence or record.table_type_confidence),
                    'ai_table_type': _safe_str(record.ai_table_type),
                    'ai_confidence': _to_confidence_or_none(record.ai_confidence),
                    'final_table_type': _safe_str(decision_result.get('final_table_type') or record.final_table_type or record.table_type),
                    'final_confidence': _to_confidence_or_none(decision_result.get('final_confidence') or record.final_confidence or record.table_type_confidence),
                    'decision_source': _safe_str(decision_result.get('decision_source') or record.decision_source)
                },
                'quality': {
                    'summary': metrics.get('quality') if isinstance(metrics.get('quality'), dict) else {
                        'high_completeness_fields': int(record.high_completeness_fields or 0),
                        'mid_completeness_fields': int(record.mid_completeness_fields or 0),
                        'low_completeness_fields': int(record.low_completeness_fields or 0)
                    },
                    'low_field_samples': [],
                    'best_field_samples': []
                },
                'sensitive': {
                    'summary': metrics.get('sensitive') if isinstance(metrics.get('sensitive'), dict) else {
                        'sensitive_field_count': int(record.sensitive_field_count or 0)
                    },
                    'top_findings': []
                },
                'code': {
                    'summary': metrics.get('code') if isinstance(metrics.get('code'), dict) else {
                        'code_field_count': int(record.code_field_count or 0),
                        'suspect_field_count': int(record.suspect_field_count or 0),
                        'non_code_field_count': int(record.non_code_field_count or 0),
                        'logical_foreign_key_count': int(record.logical_foreign_key_count or 0),
                        'avg_standard_match_rate': record.avg_standard_match_rate
                    },
                    'top_field_details': []
                }
            },
            'ai_labels': {
                'business_tags': [{'tag': tag, 'confidence': None, 'reason': ''} for tag in business_tags],
                'lifecycle_label': lifecycle_label_payload
            },
            'field_distinct_samples': [],
            'field_profile_matrix': []
        }
    else:
        snapshot['protocol_version'] = snapshot.get('protocol_version') or 'table_comprehensive_analysis_v1'
        ai_labels = snapshot.get('ai_labels')
        if not isinstance(ai_labels, dict):
            ai_labels = {}
            snapshot['ai_labels'] = ai_labels
        ai_labels['lifecycle_label'] = lifecycle_label_payload
        if not isinstance(snapshot.get('field_profile_matrix'), list):
            snapshot['field_profile_matrix'] = []
    return snapshot

def execute_table_level_ai_backfill_task_async(task_id):
    def run_task():
        with app.app_context():
            ensure_table_level_probe_schema()
            task = ProbeTask.query.get(task_id)
            if not task:
                log_task_stage(task_id, TABLE_LEVEL_AI_BACKFILL_TASK_TYPE, 'TASK_NOT_FOUND', 'ProbeTask not found', 'WARN')
                return
            started_at = beijing_now()
            processed = 0
            committed_rows = 0
            ai_success = 0
            ai_skipped = 0
            ai_failed = 0
            analysis_success = 0
            analysis_skipped = 0
            analysis_failed = 0
            source_id = ''
            table_id = ''
            only_missing = True
            force = False
            limit = 100
            try:
                clear_task_stop(task.task_id)
                task.status = 'RUNNING'
                task.start_time = started_at
                db.session.commit()
                log_task_stage(task.task_id, task.task_type, 'TASK_START', 'table-level AI backfill started')

                task_config = _parse_json_or_default(task.results, {})
                if not isinstance(task_config, dict):
                    task_config = {}

                source_id = _safe_str(task_config.get('source_id') or task.source_id)
                table_id = _safe_str(task_config.get('table_id') or task.table_id)
                only_missing = _to_bool(task_config.get('only_missing'), default=True)
                force = _to_bool(task_config.get('force'), default=False)
                limit = int(task_config.get('limit') or 100)
                limit = max(1, min(limit, 2000))
                log_task_stage(task.task_id, task.task_type, 'CONFIG_READY', f"source_id={source_id}, table_id={table_id}, only_missing={only_missing}, force={force}, limit={limit}")

                query = TableLevelProbeResult.query
                if source_id:
                    query = query.filter(TableLevelProbeResult.source_id == source_id)
                if table_id:
                    query = query.filter(TableLevelProbeResult.table_id == table_id)
                if only_missing and not force:
                    query = query.filter(
                        or_(
                            TableLevelProbeResult.ai_status.is_(None),
                            TableLevelProbeResult.ai_status.in_(['', 'FAILED', 'DISABLED', 'SKIPPED']),
                            TableLevelProbeResult.lifecycle_stage_full.is_(None),
                            TableLevelProbeResult.lifecycle_stage_full == ''
                        )
                    )

                rows = query.order_by(
                    TableLevelProbeResult.aggregated_at.desc(),
                    TableLevelProbeResult.id.desc()
                ).limit(limit).all()
                lifecycle_entries = _load_lifecycle_taxonomy_entries()
                log_task_stage(task.task_id, task.task_type, 'CANDIDATES_READY', f"candidate_count={len(rows)}")

                lifecycle_name_context_cache = {}

                for row in rows:
                    if is_task_stop_requested(task.task_id):
                        raise RuntimeError('Task stopped by user')
                    processed += 1
                    try:
                        row_meta = {
                            'index': processed,
                            'total': len(rows),
                            'source_id': _safe_str(row.source_id),
                            'table_id': _safe_str(row.table_id),
                            'table_name': _safe_str(row.table_name),
                            'schema_name': _safe_str(row.schema_name)
                        }
                        log_task_ai_io(task.task_id, task.task_type, 'ROW_START', row_meta)

                        ai_payload, rule_detail, analysis_input = _build_table_level_ai_backfill_payload(row)
                        log_task_ai_io(task.task_id, task.task_type, 'AI_TABLE_TYPE_INPUT', {
                            **row_meta,
                            'ai_payload': ai_payload
                        })

                        ai_result = _infer_table_type_with_ai(ai_payload)
                        log_task_ai_io(task.task_id, task.task_type, 'AI_TABLE_TYPE_OUTPUT', {
                            **row_meta,
                            'status': ai_result.get('status'),
                            'model': ai_result.get('model'),
                            'table_type': ai_result.get('table_type'),
                            'confidence': ai_result.get('confidence'),
                            'reason': ai_result.get('reason'),
                            'error': ai_result.get('error'),
                            'raw_output': ai_result.get('raw_output')
                        })

                        decision_result = _merge_rule_ai_decision(
                            _build_table_level_rule_result(row, rule_detail),
                            ai_result
                        )
                        cache_key = (
                            _safe_str(row.source_id).lower(),
                            _safe_str(row.table_id).lower(),
                            _safe_str(row.table_name).lower()
                        )
                        lifecycle_name_context = lifecycle_name_context_cache.get(cache_key)
                        if not isinstance(lifecycle_name_context, dict):
                            field_rows = []
                            table_id_value = _safe_str(row.table_id)
                            if table_id_value:
                                query_fields = DataSourceField.query.filter(DataSourceField.table_id == table_id_value)
                                source_id_value = _safe_str(row.source_id)
                                if source_id_value:
                                    query_fields = query_fields.filter(DataSourceField.source_id == source_id_value)
                                field_rows = query_fields.order_by(DataSourceField.field_name.asc()).limit(800).all()
                            elif _safe_str(row.source_id) and _safe_str(row.table_name):
                                table_meta = DataSourceTable.query.filter(
                                    DataSourceTable.source_id == _safe_str(row.source_id),
                                    DataSourceTable.table_name == _safe_str(row.table_name)
                                ).first()
                                if table_meta:
                                    field_rows = DataSourceField.query.filter(
                                        DataSourceField.table_id == _safe_str(table_meta.table_id),
                                        DataSourceField.source_id == _safe_str(row.source_id)
                                    ).order_by(DataSourceField.field_name.asc()).limit(800).all()

                            field_pairs = _collect_lifecycle_field_name_pairs(
                                field_rows=field_rows,
                                metrics_context=ai_payload.get('metrics') if isinstance(ai_payload, dict) else {},
                                analysis_input=analysis_input if isinstance(analysis_input, dict) else {},
                                max_items=500
                            )
                            lifecycle_name_context = _build_lifecycle_name_context(
                                table_name=row.table_name,
                                table_name_cn=row.table_name_cn,
                                field_name_pairs=field_pairs,
                                max_field_tokens=900
                            )
                            lifecycle_name_context_cache[cache_key] = lifecycle_name_context
                        lifecycle_input_payload = {
                            'table_name': row.table_name,
                            'table_name_cn': row.table_name_cn,
                            'business_tags': decision_result.get('final_business_tags') or [],
                            'metrics': ai_payload.get('metrics') if isinstance(ai_payload, dict) else {},
                            'name_context': lifecycle_name_context
                        }
                        log_task_ai_io(task.task_id, task.task_type, 'AI_LIFECYCLE_INPUT', {
                            **row_meta,
                            'lifecycle_payload': lifecycle_input_payload
                        })

                        lifecycle_result = _infer_lifecycle_stage(
                            row.table_name,
                            row.table_name_cn,
                            decision_result.get('final_business_tags') or [],
                            ai_payload.get('metrics') if isinstance(ai_payload, dict) else {},
                            lifecycle_entries,
                            lifecycle_name_context=lifecycle_name_context
                        )
                        log_task_ai_io(task.task_id, task.task_type, 'AI_LIFECYCLE_OUTPUT', {
                            **row_meta,
                            'status': lifecycle_result.get('ai_status'),
                            'model': lifecycle_result.get('ai_model'),
                            'source': lifecycle_result.get('source'),
                            'lifecycle_label': lifecycle_result.get('full'),
                            'confidence': lifecycle_result.get('confidence'),
                            'fallback_reason': lifecycle_result.get('fallback_reason'),
                            'ai_error': lifecycle_result.get('ai_error'),
                            'ai_reason': lifecycle_result.get('ai_reason'),
                            'raw_output': lifecycle_result.get('ai_raw_output'),
                            'request_payload': lifecycle_result.get('ai_request_payload')
                        })

                        rule_detail['lifecycle_decision'] = {
                            'source': lifecycle_result.get('source'),
                            'confidence': lifecycle_result.get('confidence'),
                            'review_status': lifecycle_result.get('review_status'),
                            'fallback_reason': lifecycle_result.get('fallback_reason'),
                            'ai_status': lifecycle_result.get('ai_status'),
                            'ai_model': lifecycle_result.get('ai_model'),
                            'ai_reason': lifecycle_result.get('ai_reason'),
                            'ai_error': lifecycle_result.get('ai_error'),
                            'ai_evidence': lifecycle_result.get('ai_evidence') or [],
                            'ai_judged_at': lifecycle_result.get('ai_judged_at'),
                            'evidence': lifecycle_result.get('evidence') or [],
                            'matched_tokens': lifecycle_result.get('matched_tokens') or []
                        }
                        analysis_input = _build_table_level_analysis_input_from_record(
                            record=row,
                            ai_payload=ai_payload,
                            decision_result=decision_result,
                            lifecycle_result=lifecycle_result,
                            analysis_input=analysis_input
                        )
                        log_task_ai_io(task.task_id, task.task_type, 'AI_ANALYSIS_INPUT', {
                            **row_meta,
                            'analysis_input': analysis_input
                        }, max_len=30000)

                        backfill_field_rows = []
                        table_id_value = _safe_str(row.table_id)
                        if table_id_value:
                            qf = DataSourceField.query.filter(DataSourceField.table_id == table_id_value)
                            sid = _safe_str(row.source_id)
                            if sid:
                                qf = qf.filter(DataSourceField.source_id == sid)
                            backfill_field_rows = qf.order_by(DataSourceField.position.asc()).limit(800).all()

                        analysis_result = _infer_table_comprehensive_analysis_with_ai(
                            analysis_input, table_fields=backfill_field_rows or None
                        )
                        analysis_report_json = analysis_result.get('report_json') if isinstance(analysis_result.get('report_json'), dict) else {}
                        log_task_ai_io(task.task_id, task.task_type, 'AI_BUSINESS_SEMANTIC_OUTPUT', {
                            **row_meta,
                            'status': analysis_result.get('business_semantic_status'),
                            'model': analysis_result.get('business_semantic_model'),
                            'error': analysis_result.get('business_semantic_error'),
                            'elapsed_ms': (analysis_report_json.get('analysis_timing') or {}).get('business_semantic_elapsed_ms'),
                            'field_count': len((analysis_result.get('business_semantic') or {}).get('field_semantics') or []),
                        }, max_len=20000)
                        log_task_ai_io(task.task_id, task.task_type, 'AI_ANALYSIS_OUTPUT', {
                            **row_meta,
                            'status': analysis_result.get('status'),
                            'model': analysis_result.get('model'),
                            'error': analysis_result.get('error'),
                            'degrade_reason': analysis_report_json.get('degrade_reason'),
                            'request_payload': analysis_result.get('request_payload'),
                            'raw_output': analysis_result.get('raw_output'),
                            'report_overview': analysis_report_json.get('overview') if isinstance(analysis_report_json.get('overview'), dict) else {},
                            'report_conclusion': analysis_report_json.get('comprehensive_conclusion')
                        }, max_len=35000)

                        row.ai_table_type = ai_result.get('table_type')
                        row.ai_confidence = ai_result.get('confidence')
                        row.ai_reason = ai_result.get('reason')
                        row.ai_model = ai_result.get('model')
                        row.ai_status = ai_result.get('status')
                        row.ai_error = ai_result.get('error')
                        row.ai_business_tags = _json_dumps_compact(ai_result.get('business_tags'), [])
                        row.ai_business_tags_conf = _json_dumps_compact(ai_result.get('business_tags_conf'), [])
                        row.ai_business_tags_reason = _json_dumps_compact(ai_result.get('business_tags_reason'), [])
                        row.final_table_type = decision_result.get('final_table_type')
                        row.final_confidence = decision_result.get('final_confidence')
                        row.decision_source = decision_result.get('decision_source')
                        row.final_business_tags = _json_dumps_compact(decision_result.get('final_business_tags'), [])
                        row.business_tags_source = decision_result.get('business_tags_source')
                        row.lifecycle_stage_lv1 = lifecycle_result.get('lv1')
                        row.lifecycle_stage_lv2 = lifecycle_result.get('lv2')
                        row.lifecycle_stage_full = lifecycle_result.get('full')
                        row.lifecycle_confidence = lifecycle_result.get('confidence')
                        row.lifecycle_source = lifecycle_result.get('source') or 'RULE'
                        row.analysis_report_text = analysis_result.get('report_text')
                        row.analysis_report_json = _json_dumps_compact(analysis_result.get('report_json'), {})
                        row.analysis_report_status = analysis_result.get('status')
                        row.analysis_report_model = analysis_result.get('model')
                        row.analysis_report_error = analysis_result.get('error')
                        row.analysis_report_generated_at = beijing_now()
                        row.analysis_input_snapshot_json = _json_dumps_compact(analysis_input, {})
                        row.analysis_elapsed_ms = analysis_result.get('analysis_elapsed_ms')
                        row.business_semantic_json = _json_dumps_compact(
                            analysis_result.get('business_semantic') or analysis_report_json.get('business_semantic'), {}
                        )
                        row.business_semantic_status = analysis_result.get('business_semantic_status')
                        row.business_semantic_model = analysis_result.get('business_semantic_model')
                        row.business_semantic_error = analysis_result.get('business_semantic_error')
                        row.business_semantic_generated_at = beijing_now()
                        row.judged_at = beijing_now()
                        row.rule_detail_json = _json_dumps_compact(rule_detail, {})
                        row.aggregated_at = beijing_now()
                        row.task_id = task.task_id

                        ai_status = _safe_str(ai_result.get('status')).upper()
                        if ai_status == 'SUCCESS':
                            ai_success += 1
                        elif ai_status in ('DISABLED', 'SKIPPED'):
                            ai_skipped += 1
                        else:
                            ai_failed += 1

                        analysis_status = _safe_str(analysis_result.get('status')).upper()
                        if analysis_status == 'SUCCESS':
                            analysis_success += 1
                        elif analysis_status in ('DISABLED', 'SKIPPED'):
                            analysis_skipped += 1
                        else:
                            analysis_failed += 1
                    except Exception as row_err:
                        ai_failed += 1
                        analysis_failed += 1
                        row.ai_status = 'FAILED'
                        row.ai_error = _safe_str(row_err)[:1000]
                        row.analysis_report_status = 'FAILED'
                        row.analysis_report_error = _safe_str(row_err)[:1000]
                        row.analysis_report_generated_at = beijing_now()
                        row.judged_at = beijing_now()
                        log_task_ai_io(task.task_id, task.task_type, 'ROW_FAILED', {
                            'index': processed,
                            'total': len(rows),
                            'table_id': _safe_str(row.table_id),
                            'table_name': _safe_str(row.table_name),
                            'error': _safe_str(row_err)[:2000],
                            'traceback': _truncate_text_for_log(traceback.format_exc(), max_len=15000)
                        }, level='ERROR', max_len=35000)
                    try:
                        db.session.commit()
                        committed_rows += 1
                    except Exception as commit_err:
                        db.session.rollback()
                        log_task_ai_io(task.task_id, task.task_type, 'ROW_COMMIT_FAILED', {
                            'index': processed,
                            'total': len(rows),
                            'table_id': _safe_str(row.table_id),
                            'table_name': _safe_str(row.table_name),
                            'error': _safe_str(commit_err)[:2000],
                        }, level='ERROR', max_len=8000)
                        raise RuntimeError(f'Failed to commit table-level AI backfill row: {commit_err}') from commit_err
                    if processed == 1 or processed % 10 == 0 or processed == len(rows):
                        log_task_stage(task.task_id, task.task_type, 'PROGRESS', f"{processed}/{len(rows)}")

                task.status = 'SUCCESS'
                task.end_time = beijing_now()
                task.duration = (task.end_time - task.start_time).total_seconds() if task.start_time else 0
                task.results = _json_dumps({
                    'mode': 'table_level_ai_backfill',
                    'source_id': source_id,
                    'table_id': table_id,
                    'only_missing': only_missing,
                    'force': force,
                    'limit': limit,
                    'processed': processed,
                    'committed_rows': committed_rows,
                    'ai_success': ai_success,
                    'ai_skipped': ai_skipped,
                    'ai_failed': ai_failed,
                    'analysis_success': analysis_success,
                    'analysis_skipped': analysis_skipped,
                    'analysis_failed': analysis_failed
                }, ensure_ascii=False)
                db.session.commit()
                clear_task_stop(task.task_id)
                log_task_stage(
                    task.task_id,
                    task.task_type,
                    'TASK_SUCCESS',
                    f"processed={processed}, committed_rows={committed_rows}, ai_success={ai_success}, ai_skipped={ai_skipped}, ai_failed={ai_failed}, analysis_success={analysis_success}, analysis_skipped={analysis_skipped}, analysis_failed={analysis_failed}"
                )
            except Exception as e:
                db.session.rollback()
                task = ProbeTask.query.get(task_id)
                if task:
                    is_stop = 'stopped by user' in _safe_str(e).lower() or is_task_stop_requested(task.task_id)
                    task.status = 'STOPPED' if is_stop else 'FAILED'
                    task.error_message = 'Task stopped by user' if is_stop else str(e)
                    task.end_time = beijing_now()
                    task.duration = (task.end_time - started_at).total_seconds()
                    if committed_rows > 0:
                        task.results = _json_dumps({
                            'mode': 'table_level_ai_backfill',
                            'source_id': source_id,
                            'table_id': table_id,
                            'only_missing': only_missing,
                            'force': force,
                            'limit': limit,
                            'processed': processed,
                            'committed_rows': committed_rows,
                            'ai_success': ai_success,
                            'ai_skipped': ai_skipped,
                            'ai_failed': ai_failed,
                            'analysis_success': analysis_success,
                            'analysis_skipped': analysis_skipped,
                            'analysis_failed': analysis_failed,
                            'partial': True,
                            'interrupted': is_stop,
                        }, ensure_ascii=False)
                    db.session.commit()
                    clear_task_stop(task.task_id)
                    log_task_stage(
                        task.task_id,
                        task.task_type,
                        'TASK_STOPPED' if is_stop else 'TASK_FAILED',
                        f"{str(e)}; committed_rows={committed_rows}",
                        'WARN' if is_stop else 'ERROR',
                    )

    thread = threading.Thread(target=run_task)
    thread.daemon = True
    thread.start()

@app.route('/api/v1/probe/table-level/ai-backfill/tasks', methods=['POST'])
def create_table_level_ai_backfill_task():
    return _TABLE_LEVEL_API.create_table_level_ai_backfill_task()

@app.route('/api/v1/probe/table-level/tasks', methods=['POST'])
def create_table_level_probe_task():
    return _TABLE_LEVEL_API.create_table_level_probe_task()

@app.route('/api/v1/probe/table-level/tasks', methods=['GET'])
def get_table_level_probe_tasks():
    return _TABLE_LEVEL_API.get_table_level_probe_tasks()

@app.route('/api/v1/probe/table-level-report', methods=['GET'])
def get_table_level_report():
    return _TABLE_LEVEL_API.get_table_level_report()

@app.route('/api/v1/probe/table-level-report/export', methods=['GET'])
def export_table_level_report():
    return _TABLE_LEVEL_API.export_table_level_report()

@app.route('/api/v1/probe/table-level-report/analysis', methods=['GET'])
def get_table_level_report_analysis():
    return _TABLE_LEVEL_API.get_table_level_report_analysis()

@app.route('/api/v1/probe/table-level-report/analysis/export', methods=['GET'])
def export_table_level_report_analysis():
    return _TABLE_LEVEL_API.export_table_level_report_analysis()

@app.route('/api/v1/probe/table-level-report/analysis/export-batch', methods=['POST'])
def export_table_level_report_analysis_batch():
    return _TABLE_LEVEL_API.export_table_level_report_analysis_batch()

@app.route('/api/v1/probe/table-level-report/drilldown', methods=['GET'])
def get_table_level_report_drilldown():
    return _TABLE_LEVEL_API.get_table_level_report_drilldown()

@app.route('/api/v1/standard-codes/meta', methods=['GET'])
def get_standard_code_meta():
    return _STANDARD_CODE_API.get_standard_code_meta()

@app.route('/api/v1/standard-codes/template', methods=['GET'])
def download_standard_code_template():
    return _STANDARD_CODE_API.download_standard_code_template()
def _import_standard_codes_from_excel_multi_type():
    ensure_standard_code_items_schema()

    encoding_rule = (request.form.get('encoding_rule') or '').strip()
    description = (request.form.get('description') or '').strip()
    excel_file = request.files.get('file')

    if not excel_file:
        return jsonify({'code': 400, 'message': 'Excel file is required'}), 400

    filename = excel_file.filename or ''
    file_ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if file_ext not in ('xlsx', 'xls'):
        return jsonify({'code': 400, 'message': 'Only xlsx/xls files are supported'}), 400

    try:
        df = pd.read_excel(excel_file, dtype=str)
    except Exception as e:
        return jsonify({'code': 400, 'message': f'Failed to read excel: {e}'}), 400

    if df is None or df.empty:
        return jsonify({'code': 400, 'message': 'Excel file has no valid rows'}), 400

    alias_map = {
        'code_type': ['标准代码名称*', '标准代码名称', 'code_type'],
        'english_name': ['标准代码英文标识*', '标准代码英文标识', 'english_name', 'code_type_en'],
        'code_number': ['代码值*', '代码值', 'code_value', 'code_number'],
        'code_name': ['代码名称*', '代码名称', 'code_name'],
        'parent_code': ['父级编码', 'parent_code'],
        'code_description': ['代码说明', 'code_description', 'description'],
        'category': ['分类', 'category'],
        'standard_status': ['标准状态', 'status', 'standard_status'],
        'is_enabled': ['是否启用', 'is_enabled', 'enabled'],
        'sort_order': ['排序', 'sort_order']
    }

    def norm_col_name(value):
        return _safe_str(value).replace(' ', '').replace('\u3000', '').replace('*', '').lower()

    normalized_columns = {norm_col_name(col): col for col in df.columns}

    resolved_cols = {}
    for target, aliases in alias_map.items():
        for alias in aliases:
            key = norm_col_name(alias)
            if key in normalized_columns:
                resolved_cols[target] = normalized_columns[key]
                break

    required_cols = ['code_type', 'english_name', 'code_number', 'code_name']
    missing_required = [col for col in required_cols if col not in resolved_cols]
    if missing_required:
        return jsonify({'code': 400, 'message': f'Missing required columns: {", ".join(missing_required)}'}), 400

    def safe_str(value):
        if value is None:
            return ''
        if isinstance(value, float) and pd.isna(value):
            return ''
        value_str = str(value).strip()
        return '' if value_str.lower() == 'nan' else value_str

    def parse_enabled(value, default=True):
        normalized = safe_str(value).lower()
        if not normalized:
            return default
        if normalized in ('1', 'true', 'yes', 'y', 'on', '是', '启用', '有效', 'active'):
            return True
        if normalized in ('0', 'false', 'no', 'n', 'off', '否', '停用', '无效', 'inactive'):
            return False
        return default

    grouped_tables = {}
    for idx, row in df.iterrows():
        row_data = {}
        for col_key, resolved_col in resolved_cols.items():
            row_data[col_key] = safe_str(row.get(resolved_col))

        if not any(v for v in row_data.values()):
            continue

        missing_row_required = [col for col in required_cols if not row_data.get(col)]
        if missing_row_required:
            return jsonify({
                'code': 400,
                'message': f'第{idx + 2}行缺少必填字段: {", ".join(missing_row_required)}'
            }), 400

        row_enabled = parse_enabled(row_data.get('is_enabled'), default=True)
        group_key = (
            row_data.get('code_type'),
            row_data.get('english_name'),
            row_data.get('category') or '默认分类',
            row_data.get('standard_status') or '生效',
            row_enabled
        )
        if group_key not in grouped_tables:
            grouped_tables[group_key] = {
                'code_type': group_key[0],
                'english_name': group_key[1],
                'category': group_key[2],
                'standard_status': group_key[3],
                'is_enabled': group_key[4],
                'items': []
            }

        group_items = grouped_tables[group_key]['items']
        sort_order_raw = row_data.get('sort_order', '')
        if sort_order_raw:
            try:
                sort_order = int(float(sort_order_raw))
            except Exception:
                sort_order = len(group_items)
        else:
            sort_order = len(group_items)

        group_items.append({
            'code_type': row_data.get('code_type'),
            'code_value': row_data.get('code_number'),
            'code_name': row_data.get('code_name'),
            'parent_code': row_data.get('parent_code', ''),
            'code_description': row_data.get('code_description', ''),
            'is_enabled': row_enabled,
            'sort_order': sort_order
        })

    if not grouped_tables:
        return jsonify({'code': 400, 'message': 'No valid code rows found in excel'}), 400

    created_code_infos = []
    imported_count = 0
    for _, group in grouped_tables.items():
        code_table_id = generate_id('SCT')
        code_info = StandardCodeInfo(
            code_table_id=code_table_id,
            category=group['category'] or None,
            code_name=group['code_type'],
            english_name=group['english_name'] or None,
            encoding_rule=encoding_rule or None,
            description=description or None,
            standard_status=group['standard_status'] or None,
            is_enabled=group['is_enabled'],
            creator=g.user_id
        )
        db.session.add(code_info)

        for item in group['items']:
            db.session.add(StandardCodeItem(
                code_table_id=code_table_id,
                code_type=item['code_type'],
                code_value=item['code_value'],
                code_name=item['code_name'] or None,
                parent_code=item['parent_code'] or None,
                code_description=item['code_description'] or None,
                is_enabled=item['is_enabled'],
                sort_order=item['sort_order']
            ))

        code_info.item_count = len(group['items'])
        imported_count += len(group['items'])
        created_code_infos.append(code_info)

    db.session.commit()

    first_code_info = created_code_infos[0] if created_code_infos else None
    return jsonify({
        'code': 200,
        'message': 'success',
        'data': {
            'code_info': first_code_info.to_dict() if first_code_info else None,
            'code_infos': [c.to_dict() for c in created_code_infos],
            'created_table_count': len(created_code_infos),
            'imported_count': imported_count
        }
    })

@app.route('/api/v1/standard-codes/import-excel', methods=['POST'])
def import_standard_codes_from_excel():
    return _STANDARD_CODE_API.import_standard_codes_from_excel()
@app.route('/api/v1/standard-codes', methods=['GET'])
def get_standard_codes():
    return _STANDARD_CODE_API.get_standard_codes()

@app.route('/api/v1/standard-codes', methods=['POST'])
def create_standard_code():
    return _STANDARD_CODE_API.create_standard_code()

@app.route('/api/v1/standard-codes/<code_table_id>', methods=['GET'])
def get_standard_code_detail(code_table_id):
    return _STANDARD_CODE_API.get_standard_code_detail(code_table_id)

@app.route('/api/v1/standard-codes/<code_table_id>', methods=['PUT'])
def update_standard_code(code_table_id):
    return _STANDARD_CODE_API.update_standard_code(code_table_id)

@app.route('/api/v1/standard-codes/<code_table_id>', methods=['DELETE'])
def delete_standard_code(code_table_id):
    return _STANDARD_CODE_API.delete_standard_code(code_table_id)

@app.route('/api/v1/standard-codes/<code_table_id>/items', methods=['GET'])
def get_standard_code_items(code_table_id):
    return _STANDARD_CODE_API.get_standard_code_items(code_table_id)

@app.route('/api/v1/standard-codes/items/batch', methods=['POST'])
def batch_add_code_items():
    return _STANDARD_CODE_API.batch_add_code_items()

def execute_code_field_probe_task_async(task_id):
    import threading
    import traceback

    def run_task():
        with app.app_context():
            task_type = 'code_field'
            log_task_stage(task_id, task_type, 'TASK_START', 'code-field probe thread started')
            task = ProbeTask.query.filter_by(task_id=task_id).first()
            if not task:
                log_task_stage(task_id, task_type, 'TASK_NOT_FOUND', 'ProbeTask not found', 'WARN')
                return

            connector = None
            try:
                clear_task_stop(task.task_id)
                task.status = 'RUNNING'
                task.start_time = beijing_now()
                db.session.commit()
                log_task_stage(task.task_id, task_type, 'RUNNING', 'task status changed to RUNNING')

                source = DataSource.query.filter_by(source_id=task.source_id).first()
                if not source:
                    raise Exception(f'DataSource {task.source_id} not found')
                source_type = _safe_str(source.source_type).upper()
                if source_type not in DataSourceConnector.DB_SOURCE_TYPES:
                    raise Exception(f'Code-field probe does not support source_type={source_type}')

                log_task_stage(task.task_id, task_type, 'SOURCE_READY', f"source_id={task.source_id}, source_type={source.source_type}")

                task_results_config = {}
                if task.results:
                    try:
                        parsed_results = json.loads(task.results)
                        if isinstance(parsed_results, dict):
                            task_results_config = parsed_results
                    except Exception:
                        task_results_config = {}

                task_name = task_results_config.get('task_name')
                table_id = task_results_config.get('table_id') or task.table_id
                database_name = task_results_config.get('database_name')
                table_name = task_results_config.get('table_name')
                table_name_cn = ''
                params = task_results_config.get('params_config', {})
                enable_ai_judgement = _to_bool(task_results_config.get('enable_ai_judgement'), default=True)
                if not isinstance(params, dict):
                    params = {}

                table_meta = None
                if table_id:
                    table_meta = DataSourceTable.query.filter_by(
                        table_id=table_id,
                        source_id=task.source_id
                    ).first()
                    if table_meta:
                        if not database_name:
                            database_name = table_meta.schema_name
                        if not table_name:
                            table_name = table_meta.table_name
                if not table_meta and _safe_str(task.source_id) and _safe_str(table_name):
                    table_meta = DataSourceTable.query.filter_by(
                        source_id=task.source_id,
                        table_name=table_name
                    ).first()
                if table_meta:
                    table_name_cn = _safe_str(table_meta.table_name_cn)

                if not table_name:
                    raise Exception('table_name is required for code-field probe task')

                log_task_stage(task.task_id, task_type, 'CONFIG_READY', f"database={database_name}, table={table_name}")

                field_name_cn_map = {}
                if table_meta and _safe_str(table_meta.table_id):
                    field_rows = DataSourceField.query.filter_by(table_id=table_meta.table_id).all()
                    for field_row in field_rows:
                        field_key = _safe_str(field_row.field_name).lower()
                        field_cn = _safe_str(field_row.field_name_cn)
                        if field_key and field_cn and field_key not in field_name_cn_map:
                            field_name_cn_map[field_key] = field_cn

                from app.code_field_engine import CodeFieldProbeEngine

                config = {
                    'source_type': source.source_type,
                    'host': source.host,
                    'port': source.port,
                    'username': source.username,
                    'password': source.password,
                    'database': source.database,
                    'file_path': source.file_path
                }

                connector = DataSourceConnector(config)
                connector.connect()
                log_task_stage(task.task_id, task_type, 'CONNECT_OK', 'data source connected')

                engine = CodeFieldProbeEngine(connector, db.session)

                if is_task_stop_requested(task.task_id):
                    raise RuntimeError('Task stopped by user')
                log_task_stage(task.task_id, task_type, 'PROBE_START', f"{database_name}.{table_name}")
                results = engine.probe_table_code_fields(database_name, table_name, params)
                log_task_stage(task.task_id, task_type, 'PROBE_DONE', f"field_count={len(results)}")

                CodeFieldProbeResult.query.filter_by(task_id=task_id).delete()
                semantic_recheck_calls = 0
                semantic_result_by_field = {}
                if enable_ai_judgement:
                    eligible_rows = []
                    skip_reason_counter = {}
                    for result in results:
                        safe_result = _json_safe(result)
                        standard_match_info = safe_result.get('standard_code_match') if isinstance(safe_result.get('standard_code_match'), dict) else None
                        if not isinstance(standard_match_info, dict) or not standard_match_info:
                            reason_key = 'INVALID_STANDARD_MATCH'
                            skip_reason_counter[reason_key] = int(skip_reason_counter.get(reason_key) or 0) + 1
                            continue
                        if not bool(standard_match_info.get('matched')):
                            reason_key = 'NOT_MATCHED'
                            skip_reason_counter[reason_key] = int(skip_reason_counter.get(reason_key) or 0) + 1
                            continue
                        enum_values = safe_result.get('enum_values') if isinstance(safe_result.get('enum_values'), list) else []
                        enum_samples = safe_result.get('enum_samples') if isinstance(safe_result.get('enum_samples'), list) else []
                        sample_values = _collect_standard_match_sample_values(
                            enum_values=enum_values,
                            enum_samples=enum_samples,
                            max_items=int(STANDARD_MATCH_AI_RECHECK_MAX_SAMPLES)
                        )
                        trigger = _evaluate_standard_match_ai_recheck_trigger(
                            standard_match_info,
                            sample_values,
                            probe_result=safe_result.get('probe_result')
                        )
                        if not bool(trigger.get('should_run')):
                            reason_key = _safe_str(trigger.get('reason')) or 'TRIGGER_FALSE'
                            skip_reason_counter[reason_key] = int(skip_reason_counter.get(reason_key) or 0) + 1
                            continue
                        eligible_rows.append({
                            'safe_result': safe_result,
                            'standard_match_info': standard_match_info,
                            'sample_values': sample_values
                        })
                    max_calls = int(STANDARD_MATCH_AI_RECHECK_MAX_CALLS_PER_TASK)
                    if len(eligible_rows) > max_calls:
                        overflow = len(eligible_rows) - max_calls
                        skip_reason_counter['MAX_CALLS_LIMIT'] = int(skip_reason_counter.get('MAX_CALLS_LIMIT') or 0) + overflow
                        eligible_rows = eligible_rows[:max_calls]
                    log_task_stage(
                        task.task_id,
                        task_type,
                        'AI_RECHECK_TRIGGER_STATS',
                        f"total={len(results)}, eligible={len(eligible_rows)}, reasons={json.dumps(skip_reason_counter, ensure_ascii=False)}"
                    )

                    batch_size = 30
                    for batch_start in range(0, len(eligible_rows), batch_size):
                        if is_task_stop_requested(task.task_id):
                            raise RuntimeError('Task stopped by user')
                        batch_rows = eligible_rows[batch_start: batch_start + batch_size]
                        batch_items = []
                        for item in batch_rows:
                            safe_result = item['safe_result']
                            standard_match_info = item['standard_match_info']
                            sample_values = item['sample_values']
                            field_name_value = _safe_str(safe_result.get('field_name'))
                            field_name_cn = field_name_cn_map.get(field_name_value.lower(), '')
                            row_id = f"{_safe_str(table_name).lower()}::{field_name_value.lower()}"
                            batch_items.append({
                                'row_id': row_id,
                                'table_name': _safe_str(table_name),
                                'table_name_cn': table_name_cn,
                                'field_name': field_name_value,
                                'field_name_cn': field_name_cn,
                                'data_type': _safe_str(safe_result.get('data_type')),
                                'probe_result': _safe_str(safe_result.get('probe_result')),
                                'result_sub_type': _safe_str(safe_result.get('result_sub_type')),
                                'standard_match': {
                                    'matched_table': _safe_str(standard_match_info.get('matched_table')),
                                    'match_rate': _coerce_match_rate(standard_match_info.get('match_rate')),
                                    'matched_count': int(standard_match_info.get('matched_count') or 0),
                                    'standard_code_count': int(standard_match_info.get('standard_code_count') or 0),
                                    'field_distinct_count': int(standard_match_info.get('field_distinct_count') or safe_result.get('distinct_count') or 0)
                                },
                                'sample_values': sample_values[: int(STANDARD_MATCH_AI_RECHECK_MAX_SAMPLES)]
                            })
                        batch_payload = {
                            'table_name': _safe_str(table_name),
                            'table_name_cn': table_name_cn,
                            'items': batch_items
                        }
                        batch_result = _infer_standard_match_semantic_batch_with_ai(batch_payload)
                        if _safe_str(batch_result.get('status')).upper() != 'SUCCESS':
                            log_task_ai_io(task.task_id, task_type, 'AI_STANDARD_MATCH_RECHECK_BATCH', {
                                'status': batch_result.get('status'),
                                'error': batch_result.get('error'),
                                'batch_start': batch_start,
                                'batch_size': len(batch_rows),
                            }, max_len=12000)
                            continue
                        result_items = batch_result.get('items') if isinstance(batch_result.get('items'), list) else []
                        for result_item in result_items:
                            if not isinstance(result_item, dict):
                                continue
                            row_id = _safe_str(result_item.get('row_id'))
                            if not row_id:
                                continue
                            field_key = row_id.split('::', 1)[-1]
                            semantic_result_by_field[field_key] = {
                                'status': 'SUCCESS',
                                'verdict': _safe_str(result_item.get('verdict')).upper(),
                                'confidence': _to_confidence_or_none(result_item.get('confidence')),
                                'reason': _safe_str(result_item.get('reason')),
                                'evidence': _normalize_string_list(result_item.get('evidence'))[:8],
                                'error': '',
                                'raw_output': ''
                            }
                            semantic_recheck_calls += 1

                for idx, result in enumerate(results):
                    if is_task_stop_requested(task.task_id):
                        raise RuntimeError('Task stopped by user')
                    safe_result = _json_safe(result)
                    standard_match_info = safe_result.get('standard_code_match') if isinstance(safe_result.get('standard_code_match'), dict) else None
                    if (not enable_ai_judgement) and standard_match_info:
                        safe_result['standard_code_match'] = _apply_standard_match_semantic_result(
                            standard_match_info,
                            _disabled_standard_match_semantic_result()
                        )
                    if enable_ai_judgement and standard_match_info:
                        field_name_value = _safe_str(safe_result.get('field_name')).lower()
                        semantic_result = semantic_result_by_field.get(field_name_value)
                        if isinstance(semantic_result, dict):
                            safe_result['standard_code_match'] = _apply_standard_match_semantic_result(
                                standard_match_info,
                                semantic_result
                            )
                    probe_result = CodeFieldProbeResult(
                        task_id=task_id,
                        database_name=database_name,
                        table_name=table_name,
                        params_config=_json_dumps(params),
                        field_name=safe_result['field_name'],
                        data_type=safe_result.get('data_type'),
                        is_nullable=safe_result.get('is_nullable', True),
                        probe_result=safe_result['probe_result'],
                        result_sub_type=safe_result.get('result_sub_type'),
                        enum_count=safe_result.get('enum_count', 0),
                        enum_samples=safe_result.get('enum_samples', []),
                        judgment_details=safe_result.get('judgment_details', {}),
                        standard_code_match=safe_result.get('standard_code_match'),
                        total_count=safe_result.get('total_count', 0),
                        distinct_count=safe_result.get('distinct_count', 0)
                    )
                    db.session.add(probe_result)
                    db.session.flush()

                    for enum_val in safe_result.get('enum_values', []):
                        enum_record = CodeFieldEnumValue(
                            result_id=probe_result.id,
                            enum_value=enum_val.get('enum_value'),
                            value_count=enum_val.get('value_count', 0),
                            value_frequency=enum_val.get('value_frequency', 0),
                            value_length=enum_val.get('value_length', 0),
                            value_type=enum_val.get('value_type')
                        )
                        db.session.add(enum_record)
                    if idx == 0 or (idx + 1) % 20 == 0 or (idx + 1) == len(results):
                        log_task_stage(task.task_id, task_type, 'SAVE_PROGRESS', f"{idx+1}/{len(results)}")

                task.status = 'SUCCESS'
                task.end_time = beijing_now()
                task.duration = (task.end_time - task.start_time).total_seconds()
                task.results = _json_dumps({
                    'task_name': task_name,
                    'database_name': database_name,
                    'table_name': table_name,
                    'table_id': table_id,
                    'params_config': params,
                    'enable_ai_judgement': bool(enable_ai_judgement),
                    'result_summary': f'探查完成，共发现{len(results)}个字段'
                })
                db.session.commit()
                clear_task_stop(task.task_id)
                log_task_stage(task.task_id, task_type, 'TASK_SUCCESS', f"duration={task.duration:.3f}s")

            except Exception as e:
                is_stop = 'stopped by user' in _safe_str(e).lower() or is_task_stop_requested(task_id)
                log_task_stage(task_id, task_type, 'TASK_STOPPED' if is_stop else 'TASK_FAILED', str(e), 'WARN' if is_stop else 'ERROR')
                log_task_stage(task_id, task_type, 'TRACEBACK', traceback.format_exc(), 'ERROR')
                db.session.rollback()
                task.status = 'STOPPED' if is_stop else 'FAILED'
                task.error_message = 'Task stopped by user' if is_stop else str(e)
                task.end_time = beijing_now()
                if task.start_time:
                    task.duration = (task.end_time - task.start_time).total_seconds()
                db.session.commit()
                clear_task_stop(task.task_id)
            finally:
                if connector:
                    try:
                        connector.disconnect()
                        log_task_stage(task_id, task_type, 'DISCONNECT_OK', 'data source disconnected')
                    except Exception:
                        pass

    thread = threading.Thread(target=run_task)
    thread.daemon = True
    thread.start()

def execute_code_field_ai_backfill_task_async(task_id):
    import threading
    import traceback

    def run_task():
        with app.app_context():
            task = ProbeTask.query.get(task_id)
            if not task:
                log_task_stage(task_id, CODE_FIELD_AI_BACKFILL_TASK_TYPE, 'TASK_NOT_FOUND', 'ProbeTask not found', 'WARN')
                return
            started_at = beijing_now()
            try:
                clear_task_stop(task.task_id)
                task.status = 'RUNNING'
                task.start_time = started_at
                db.session.commit()
                log_task_stage(task.task_id, task.task_type, 'TASK_START', 'code-field AI backfill started')

                task_config = _parse_json_or_default(task.results, {})
                if not isinstance(task_config, dict):
                    task_config = {}

                source_id = _safe_str(task_config.get('source_id') or task.source_id)
                table_id = _safe_str(task_config.get('table_id') or task.table_id)
                table_name = _safe_str(task_config.get('table_name'))
                only_missing = _to_bool(task_config.get('only_missing'), default=True)
                force = _to_bool(task_config.get('force'), default=False)
                limit = int(task_config.get('limit') or 200)
                limit = max(1, min(limit, 2000))

                if not source_id:
                    raise Exception('source_id is required for code-field AI backfill')

                log_task_stage(
                    task.task_id,
                    task.task_type,
                    'CONFIG_READY',
                    f"source_id={source_id}, table_id={table_id}, table_name={table_name}, only_missing={only_missing}, force={force}, limit={limit}"
                )

                source = DataSource.query.filter_by(source_id=source_id).first()
                if not source:
                    raise Exception(f'DataSource {source_id} not found')
                source_type = _safe_str(source.source_type).upper()
                if source_type not in DataSourceConnector.DB_SOURCE_TYPES:
                    raise Exception(f'Code-field probe does not support source_type={source_type}')

                table_meta = None
                if table_id:
                    table_meta = DataSourceTable.query.filter_by(
                        table_id=table_id,
                        source_id=source_id
                    ).first()
                if (not table_meta) and table_name:
                    table_meta = DataSourceTable.query.filter_by(
                        source_id=source_id,
                        table_name=table_name
                    ).first()
                if table_meta:
                    table_id = _safe_str(table_meta.table_id) or table_id
                    table_name = _safe_str(table_meta.table_name) or table_name

                field_name_cn_map = {}
                if table_meta and _safe_str(table_meta.table_id):
                    field_rows = DataSourceField.query.filter_by(table_id=table_meta.table_id).all()
                    for field_row in field_rows:
                        field_key = _safe_str(field_row.field_name).lower()
                        field_cn = _safe_str(field_row.field_name_cn)
                        if field_key and field_cn and field_key not in field_name_cn_map:
                            field_name_cn_map[field_key] = field_cn

                base_query = CodeFieldProbeResult.query.join(
                    ProbeTask, CodeFieldProbeResult.task_id == ProbeTask.task_id
                ).filter(
                    ProbeTask.source_id == source_id,
                    ProbeTask.task_type == 'code_field'
                )
                if table_id:
                    base_query = base_query.filter(ProbeTask.table_id == table_id)
                elif table_name:
                    base_query = base_query.filter(CodeFieldProbeResult.table_name == table_name)

                all_rows = base_query.order_by(
                    CodeFieldProbeResult.probed_at.desc(),
                    CodeFieldProbeResult.id.desc()
                ).all()

                dedup_rows = []
                seen_keys = set()
                for row in all_rows:
                    table_key = _safe_str(row.table_name).lower()
                    field_key = _safe_str(row.field_name).lower()
                    if not table_key or not field_key:
                        continue
                    key = (table_key, field_key)
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)
                    dedup_rows.append(row)
                    if len(dedup_rows) >= limit:
                        break

                if only_missing and not force:
                    candidates = []
                    for row in dedup_rows:
                        std = _normalize_standard_code_match(row.standard_code_match)
                        if not isinstance(std, dict):
                            continue
                        semantic = std.get('ai_semantic_check') if isinstance(std.get('ai_semantic_check'), dict) else {}
                        sem_status = _safe_str(semantic.get('status')).upper()
                        if not std.get('matched'):
                            continue
                        if sem_status in ('', 'SKIPPED', 'FAILED', 'DISABLED'):
                            candidates.append(row)
                    dedup_rows = candidates

                log_task_stage(task.task_id, task.task_type, 'CANDIDATES_READY', f"candidate_count={len(dedup_rows)}")

                processed = 0
                ai_success = 0
                ai_skipped = 0
                ai_failed = 0
                reviewed_calls = 0

                eligible_rows = []
                skip_reason_counter = {}
                for row in dedup_rows:
                    standard_match_info = _normalize_standard_code_match(row.standard_code_match)
                    if not isinstance(standard_match_info, dict) or not standard_match_info:
                        ai_skipped += 1
                        reason_key = 'INVALID_STANDARD_MATCH'
                        skip_reason_counter[reason_key] = int(skip_reason_counter.get(reason_key) or 0) + 1
                        continue
                    if not bool(standard_match_info.get('matched')):
                        ai_skipped += 1
                        reason_key = 'NOT_MATCHED'
                        skip_reason_counter[reason_key] = int(skip_reason_counter.get(reason_key) or 0) + 1
                        continue
                    enum_samples = row.enum_samples if isinstance(row.enum_samples, list) else []
                    sample_values = _collect_standard_match_sample_values(
                        enum_values=[],
                        enum_samples=enum_samples,
                        max_items=int(STANDARD_MATCH_AI_RECHECK_MAX_SAMPLES)
                    )
                    trigger = _evaluate_standard_match_ai_recheck_trigger(
                        standard_match_info,
                        sample_values,
                        probe_result=row.probe_result
                    )
                    if not bool(trigger.get('should_run')):
                        ai_skipped += 1
                        reason_key = _safe_str(trigger.get('reason')) or 'TRIGGER_FALSE'
                        skip_reason_counter[reason_key] = int(skip_reason_counter.get(reason_key) or 0) + 1
                        continue
                    eligible_rows.append({
                        'row': row,
                        'standard_match_info': standard_match_info,
                        'sample_values': sample_values
                    })

                max_calls = int(STANDARD_MATCH_AI_RECHECK_MAX_CALLS_PER_TASK)
                if len(eligible_rows) > max_calls:
                    overflow = len(eligible_rows) - max_calls
                    ai_skipped += overflow
                    skip_reason_counter['MAX_CALLS_LIMIT'] = int(skip_reason_counter.get('MAX_CALLS_LIMIT') or 0) + overflow
                    eligible_rows = eligible_rows[:max_calls]

                log_task_stage(
                    task.task_id,
                    task.task_type,
                    'AI_RECHECK_TRIGGER_STATS',
                    f"total={len(dedup_rows)}, eligible={len(eligible_rows)}, skipped={ai_skipped}, reasons={json.dumps(skip_reason_counter, ensure_ascii=False)}"
                )

                batch_size = 30
                for batch_start in range(0, len(eligible_rows), batch_size):
                    if is_task_stop_requested(task.task_id):
                        raise RuntimeError('Task stopped by user')
                    batch_rows = eligible_rows[batch_start: batch_start + batch_size]
                    processed += len(batch_rows)
                    try:
                        batch_items = []
                        row_map = {}
                        for item in batch_rows:
                            row = item['row']
                            standard_match_info = item['standard_match_info']
                            sample_values = item['sample_values']
                            field_name_value = _safe_str(row.field_name)
                            field_name_cn = field_name_cn_map.get(field_name_value.lower(), '')
                            row_id = f"{_safe_str(row.table_name).lower()}::{field_name_value.lower()}"
                            batch_items.append({
                                'row_id': row_id,
                                'table_name': _safe_str(row.table_name),
                                'table_name_cn': _safe_str(table_meta.table_name_cn) if table_meta else '',
                                'field_name': field_name_value,
                                'field_name_cn': field_name_cn,
                                'data_type': _safe_str(row.data_type),
                                'probe_result': _safe_str(row.probe_result),
                                'result_sub_type': _safe_str(row.result_sub_type),
                                'standard_match': {
                                    'matched_table': _safe_str(standard_match_info.get('matched_table')),
                                    'match_rate': _coerce_match_rate(standard_match_info.get('match_rate')),
                                    'matched_count': int(standard_match_info.get('matched_count') or 0),
                                    'standard_code_count': int(standard_match_info.get('standard_code_count') or 0),
                                    'field_distinct_count': int(standard_match_info.get('field_distinct_count') or row.distinct_count or 0)
                                },
                                'sample_values': sample_values[: int(STANDARD_MATCH_AI_RECHECK_MAX_SAMPLES)]
                            })
                            row_map[row_id] = item
                        batch_payload = {
                            'table_name': _safe_str(table_name),
                            'table_name_cn': _safe_str(table_meta.table_name_cn) if table_meta else '',
                            'items': batch_items
                        }
                        batch_result = _infer_standard_match_semantic_batch_with_ai(batch_payload)
                        batch_status = _safe_str(batch_result.get('status')).upper()
                        if batch_status != 'SUCCESS':
                            for item in batch_rows:
                                row = item['row']
                                ai_failed += 1
                                log_task_ai_io(task.task_id, task.task_type, 'AI_STANDARD_MATCH_RECHECK', {
                                    'table_name': _safe_str(row.table_name),
                                    'field_name': _safe_str(row.field_name),
                                    'status': batch_result.get('status'),
                                    'error': batch_result.get('error'),
                                    'mode': 'batch',
                                }, max_len=12000)
                            continue
                        result_items = batch_result.get('items') if isinstance(batch_result.get('items'), list) else []
                        result_map = {}
                        for result_item in result_items:
                            if not isinstance(result_item, dict):
                                continue
                            rid = _safe_str(result_item.get('row_id'))
                            if rid:
                                result_map[rid] = result_item

                        for batch_item in batch_rows:
                            row = batch_item['row']
                            standard_match_info = batch_item['standard_match_info']
                            row_id = f"{_safe_str(row.table_name).lower()}::{_safe_str(row.field_name).lower()}"
                            parsed = result_map.get(row_id)
                            if not isinstance(parsed, dict):
                                ai_failed += 1
                                log_task_ai_io(task.task_id, task.task_type, 'AI_STANDARD_MATCH_RECHECK', {
                                    'table_name': _safe_str(row.table_name),
                                    'field_name': _safe_str(row.field_name),
                                    'status': 'FAILED',
                                    'error': 'Batch result missing row_id'
                                }, max_len=12000)
                                continue
                            semantic_result = {
                                'status': 'SUCCESS',
                                'verdict': _safe_str(parsed.get('verdict')).upper(),
                                'confidence': _to_confidence_or_none(parsed.get('confidence')),
                                'reason': _safe_str(parsed.get('reason')),
                                'evidence': _normalize_string_list(parsed.get('evidence'))[:8],
                                'error': '',
                                'raw_output': ''
                            }
                            merged_match = _apply_standard_match_semantic_result(standard_match_info, semantic_result)
                            row.standard_code_match = merged_match
                            row.probed_at = beijing_now()
                            reviewed_calls += 1
                            ai_success += 1
                            log_task_ai_io(task.task_id, task.task_type, 'AI_STANDARD_MATCH_RECHECK', {
                                'table_name': _safe_str(row.table_name),
                                'field_name': _safe_str(row.field_name),
                                'matched_table': _safe_str(standard_match_info.get('matched_table')),
                                'match_rate': _coerce_match_rate(standard_match_info.get('match_rate')),
                                'sample_values': batch_item.get('sample_values') or [],
                                'status': semantic_result.get('status'),
                                'verdict': semantic_result.get('verdict'),
                                'confidence': semantic_result.get('confidence'),
                                'reason': semantic_result.get('reason'),
                                'error': semantic_result.get('error'),
                                'mode': 'batch'
                            }, max_len=12000)
                    except Exception as row_err:
                        ai_failed += len(batch_rows)
                        log_task_ai_io(task.task_id, task.task_type, 'ROW_FAILED', {
                            'processed': processed,
                            'total': len(dedup_rows),
                            'batch_start': batch_start,
                            'batch_size': len(batch_rows),
                            'error': _safe_str(row_err)[:2000],
                            'traceback': _truncate_text_for_log(traceback.format_exc(), max_len=12000)
                        }, level='ERROR', max_len=22000)

                    if processed == 1 or processed % 20 == 0 or processed >= len(eligible_rows):
                        log_task_stage(task.task_id, task.task_type, 'PROGRESS', f"{processed}/{len(eligible_rows)}")

                db.session.commit()

                task.status = 'SUCCESS'
                task.end_time = beijing_now()
                task.duration = (task.end_time - task.start_time).total_seconds() if task.start_time else 0
                task.results = _json_dumps({
                    'mode': 'code_field_ai_backfill',
                    'source_id': source_id,
                    'table_id': table_id,
                    'table_name': table_name,
                    'only_missing': bool(only_missing),
                    'force': bool(force),
                    'limit': int(limit),
                    'processed': processed,
                    'reviewed_calls': reviewed_calls,
                    'ai_success': ai_success,
                    'ai_skipped': ai_skipped,
                    'ai_failed': ai_failed
                }, ensure_ascii=False)
                db.session.commit()
                clear_task_stop(task.task_id)
                log_task_stage(
                    task.task_id,
                    task.task_type,
                    'TASK_SUCCESS',
                    f"processed={processed}, reviewed_calls={reviewed_calls}, ai_success={ai_success}, ai_skipped={ai_skipped}, ai_failed={ai_failed}"
                )
            except Exception as e:
                db.session.rollback()
                task = ProbeTask.query.get(task_id)
                if task:
                    is_stop = 'stopped by user' in _safe_str(e).lower() or is_task_stop_requested(task.task_id)
                    task.status = 'STOPPED' if is_stop else 'FAILED'
                    task.error_message = 'Task stopped by user' if is_stop else str(e)
                    task.end_time = beijing_now()
                    task.duration = (task.end_time - started_at).total_seconds()
                    db.session.commit()
                    clear_task_stop(task.task_id)
                    log_task_stage(task.task_id, task.task_type, 'TASK_STOPPED' if is_stop else 'TASK_FAILED', str(e), 'WARN' if is_stop else 'ERROR')

    thread = threading.Thread(target=run_task)
    thread.daemon = True
    thread.start()

def execute_code_field_distinct_sync_task_async(task_id):
    import threading
    import traceback
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def run_task():
        with app.app_context():
            task = ProbeTask.query.get(task_id)
            if not task:
                log_task_stage(task_id, CODE_FIELD_DISTINCT_SYNC_TASK_TYPE, 'TASK_NOT_FOUND', 'ProbeTask not found', 'WARN')
                return

            connector = None
            processed_fields = 0
            success_fields = 0
            failed_fields = 0
            inserted_values_total = 0
            deleted_values_total = 0
            final_status = 'UNKNOWN'
            try:
                ensure_datasource_field_distinct_schema()
                clear_task_stop(task.task_id)
                task.status = 'RUNNING'
                task.start_time = beijing_now()
                db.session.commit()
                log_task_stage(task.task_id, task.task_type, 'TASK_START', 'code-field distinct sync started')

                task_config = _parse_json_or_default(task.results, {})
                if not isinstance(task_config, dict):
                    task_config = {}

                source_id = _safe_str(task_config.get('source_id') or task.source_id)
                table_ids = task_config.get('table_ids') if isinstance(task_config.get('table_ids'), list) else []
                sub_types = task_config.get('result_sub_types') if isinstance(task_config.get('result_sub_types'), list) else []
                distinct_values_per_field = int(task_config.get('distinct_values_per_field') or 0)
                if distinct_values_per_field > 0:
                    distinct_values_per_field = max(1, min(distinct_values_per_field, 50000))

                table_ids = [str(x or '').strip() for x in table_ids if str(x or '').strip()]
                sub_types = [str(x or '').strip().upper() for x in sub_types if str(x or '').strip()]

                if not source_id:
                    raise Exception('source_id is required')

                source = DataSource.query.filter_by(source_id=source_id).first()
                if not source:
                    raise Exception(f'DataSource {source_id} not found')

                source_type = _safe_str(source.source_type).upper()
                if source_type not in DataSourceConnector.DB_SOURCE_TYPES:
                    raise Exception(f'Code-field distinct sync does not support source_type={source_type}')

                connector_config = {
                    'source_type': source.source_type,
                    'host': source.host,
                    'port': source.port,
                    'username': source.username,
                    'password': source.password,
                    'database': source.database,
                    'file_path': source.file_path
                }
                connector = DataSourceConnector(connector_config)
                connector.connect()
                log_task_stage(task.task_id, task.task_type, 'CONNECT_OK', 'data source connected')

                cf_query = db.session.query(
                    CodeFieldProbeResult,
                    ProbeTask,
                    DataSourceField,
                    DataSourceTable
                ).join(
                    ProbeTask, CodeFieldProbeResult.task_id == ProbeTask.task_id
                ).join(
                    DataSourceTable,
                    and_(
                        DataSourceTable.source_id == source_id,
                        func.lower(DataSourceTable.table_name) == func.lower(CodeFieldProbeResult.table_name)
                    )
                ).join(
                    DataSourceField,
                    and_(
                        DataSourceField.source_id == source_id,
                        DataSourceField.table_id == DataSourceTable.table_id,
                        func.lower(DataSourceField.field_name) == func.lower(CodeFieldProbeResult.field_name)
                    )
                ).filter(
                    ProbeTask.source_id == source_id,
                    ProbeTask.task_type == 'code_field'
                )
                if table_ids:
                    cf_query = cf_query.filter(DataSourceField.table_id.in_(table_ids))
                if sub_types:
                    cf_query = cf_query.filter(func.upper(CodeFieldProbeResult.result_sub_type).in_(sub_types))

                cf_rows = cf_query.order_by(
                    CodeFieldProbeResult.probed_at.desc(),
                    CodeFieldProbeResult.id.desc()
                ).yield_per(2000)

                field_candidates = []
                seen_field_id = set()
                for row, _task_row, field_row, table_ref in cf_rows:
                    if is_task_stop_requested(task.task_id):
                        raise RuntimeError('Task stopped by user')
                    field_id = _safe_str(field_row.field_id)
                    if not field_id or field_id in seen_field_id:
                        continue
                    seen_field_id.add(field_id)

                    if _safe_str(table_ref.table_type).upper() not in ('TABLE', 'BASE TABLE'):
                        continue

                    field_candidates.append({
                        'field_id': field_id,
                        'table_id': _safe_str(field_row.table_id),
                        'table_name': _safe_str(table_ref.table_name),
                        'schema_name': _safe_str(table_ref.schema_name),
                        'field_name': _safe_str(field_row.field_name),
                    })

                log_task_stage(task.task_id, task.task_type, 'FIELDS_READY', f"candidate_fields={len(field_candidates)}")

                batch_size = 2000
                commit_every_fields = CODE_FIELD_DISTINCT_COMMIT_EVERY_FIELDS
                fetch_size = CODE_FIELD_DISTINCT_FETCH_SIZE_BY_SOURCE.get(source_type, CODE_FIELD_DISTINCT_FETCH_SIZE_DEFAULT)
                workers = max(1, min(CODE_FIELD_DISTINCT_SYNC_WORKERS, len(field_candidates) if field_candidates else 1))

                log_task_stage(
                    task.task_id,
                    task.task_type,
                    'SYNC_CONFIG',
                    f"workers={workers}, commit_every_fields={commit_every_fields}, fetch_size={fetch_size}"
                )

                total_fields = len(field_candidates)
                committed_cursor = 0

                def _fetch_field_distinct_values(item):
                    local_connector = None
                    temp_path = None
                    try:
                        local_connector = DataSourceConnector(connector_config)
                        local_connector.connect()
                        schema_name_local = _safe_str(item.get('schema_name'))
                        table_name_local = _safe_str(item.get('table_name'))
                        field_name_local = _safe_str(item.get('field_name'))
                        field_id_local = _safe_str(item.get('field_id'))
                        if not field_id_local or not table_name_local or not field_name_local:
                            return {'ok': False, 'item': item, 'error': 'invalid field candidate'}
                        tmp = tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n', delete=False)
                        temp_path = tmp.name
                        value_count = 0
                        for raw_val in local_connector.iter_field_distinct_values(
                            schema_name_local,
                            table_name_local,
                            field_name_local,
                            fetch_size=fetch_size
                        ):
                            if is_task_stop_requested(task.task_id):
                                raise RuntimeError('Task stopped by user')
                            val_text_local = _safe_str(raw_val)
                            if not val_text_local:
                                continue
                            tmp.write(val_text_local + '\n')
                            value_count += 1
                            if distinct_values_per_field > 0 and value_count >= distinct_values_per_field:
                                break
                        tmp.flush()
                        tmp.close()
                        return {'ok': True, 'item': item, 'values_file': temp_path, 'values_count': value_count}
                    except Exception as ex:
                        if temp_path:
                            try:
                                os.remove(temp_path)
                            except Exception:
                                pass
                        return {'ok': False, 'item': item, 'error': _safe_str(ex)}
                    finally:
                        if local_connector:
                            try:
                                local_connector.disconnect()
                            except Exception:
                                pass

                if total_fields > 0:
                    with ThreadPoolExecutor(max_workers=workers) as pool:
                        future_map = {pool.submit(_fetch_field_distinct_values, item): item for item in field_candidates}
                        for idx, future in enumerate(as_completed(future_map), start=1):
                            if is_task_stop_requested(task.task_id):
                                raise RuntimeError('Task stopped by user')
                            result = future.result()
                            item = result.get('item') if isinstance(result, dict) else {}
                            schema_name = _safe_str(item.get('schema_name'))
                            table_name = _safe_str(item.get('table_name'))
                            field_name = _safe_str(item.get('field_name'))
                            field_id = _safe_str(item.get('field_id'))
                            if not field_id or not table_name or not field_name:
                                continue

                            processed_fields += 1
                            if result.get('ok'):
                                values_file = _safe_str(result.get('values_file'))
                                try:
                                    with db.session.begin_nested():
                                        deleted = db.session.query(DataSourceFieldDistinctValue).filter(
                                            DataSourceFieldDistinctValue.field_id == field_id
                                        ).delete(synchronize_session=False)
                                        deleted_values_total += int(deleted or 0)
                                        if values_file:
                                            with open(values_file, 'r', encoding='utf-8') as vf:
                                                payloads = []
                                                for line in vf:
                                                    vv = _safe_str(line)
                                                    if not vv:
                                                        continue
                                                    payloads.append({'field_id': field_id, 'field_value': vv})
                                                    if len(payloads) >= batch_size:
                                                        db.session.execute(
                                                            text(
                                                                "INSERT INTO datasource_fields_distinct_values(field_id, field_value, create_time) "
                                                                "VALUES (:field_id, :field_value, NOW())"
                                                            ),
                                                            payloads
                                                        )
                                                        inserted_values_total += len(payloads)
                                                        payloads = []
                                                if payloads:
                                                    db.session.execute(
                                                        text(
                                                            "INSERT INTO datasource_fields_distinct_values(field_id, field_value, create_time) "
                                                            "VALUES (:field_id, :field_value, NOW())"
                                                        ),
                                                        payloads
                                                    )
                                                    inserted_values_total += len(payloads)
                                    success_fields += 1
                                except Exception as write_exc:
                                    failed_fields += 1
                                    log_task_stage(
                                        task.task_id,
                                        task.task_type,
                                        'FIELD_FAILED',
                                        f"{schema_name}.{table_name}.{field_name}: {_safe_str(write_exc)[:300]}",
                                        'WARN'
                                    )
                                finally:
                                    if values_file:
                                        try:
                                            os.remove(values_file)
                                        except Exception:
                                            pass
                            else:
                                failed_fields += 1
                                log_task_stage(
                                    task.task_id,
                                    task.task_type,
                                    'FIELD_FAILED',
                                    f"{schema_name}.{table_name}.{field_name}: {_safe_str(result.get('error'))[:300]}",
                                    'WARN'
                                )

                            need_commit = (
                                (processed_fields - committed_cursor) >= commit_every_fields
                                or processed_fields == total_fields
                            )
                            if need_commit:
                                db.session.commit()
                                committed_cursor = processed_fields

                            if idx == 1 or idx % 20 == 0 or idx == total_fields:
                                log_task_stage(
                                    task.task_id,
                                    task.task_type,
                                    'SYNC_PROGRESS',
                                    (
                                        f"{idx}/{total_fields}, committed_fields={committed_cursor}, "
                                        f"success={success_fields}, failed={failed_fields}, inserted={inserted_values_total}"
                                    )
                                )
                else:
                    log_task_stage(task.task_id, task.task_type, 'SYNC_PROGRESS', '0/0, nothing to sync')

                ended_at = beijing_now()
                task.status = 'SUCCESS'
                task.end_time = ended_at
                task.duration = (task.end_time - task.start_time).total_seconds() if task.start_time else 0
                task.error_message = None
                task.results = _json_dumps({
                    'mode': 'code_field_distinct_sync',
                    'source_id': source_id,
                    'table_ids': table_ids,
                    'result_sub_types': sub_types,
                    'distinct_values_per_field': int(distinct_values_per_field or 0),
                    'summary': {
                        'candidate_fields': len(field_candidates),
                        'processed_fields': int(processed_fields),
                        'success_fields': int(success_fields),
                        'failed_fields': int(failed_fields),
                        'deleted_values': int(deleted_values_total),
                        'inserted_values': int(inserted_values_total),
                    }
                }, ensure_ascii=False)
                db.session.commit()
                clear_task_stop(task.task_id)
                final_status = 'SUCCESS'
                log_task_stage(
                    task.task_id,
                    task.task_type,
                    'TASK_SUCCESS',
                    (
                        f"duration={task.duration:.3f}s, status={final_status}, "
                        f"processed_fields={processed_fields}, inserted_values={inserted_values_total}, failed_fields={failed_fields}"
                    )
                )

            except Exception as e:
                db.session.rollback()
                is_stop = 'stopped by user' in _safe_str(e).lower() or is_task_stop_requested(task_id)
                task = ProbeTask.query.get(task_id)
                if task:
                    task.status = 'STOPPED' if is_stop else 'FAILED'
                    task.error_message = 'Task stopped by user' if is_stop else str(e)
                    task.end_time = beijing_now()
                    task.duration = (task.end_time - task.start_time).total_seconds() if task.start_time else 0
                    db.session.commit()
                    clear_task_stop(task.task_id)
                final_status = 'STOPPED' if is_stop else 'FAILED'
                log_task_stage(task_id, CODE_FIELD_DISTINCT_SYNC_TASK_TYPE, 'TASK_STOPPED' if is_stop else 'TASK_FAILED', str(e), 'WARN' if is_stop else 'ERROR')
                log_task_stage(task_id, CODE_FIELD_DISTINCT_SYNC_TASK_TYPE, 'TRACEBACK', traceback.format_exc(), 'ERROR')
            finally:
                if connector:
                    try:
                        connector.disconnect()
                        log_task_stage(task_id, CODE_FIELD_DISTINCT_SYNC_TASK_TYPE, 'DISCONNECT_OK', 'data source disconnected')
                    except Exception:
                        pass
                if final_status != 'UNKNOWN':
                    log_task_stage(
                        task_id,
                        CODE_FIELD_DISTINCT_SYNC_TASK_TYPE,
                        'TASK_FINAL_SUMMARY',
                        (
                            f"status={final_status}, processed_fields={processed_fields}, "
                            f"inserted_values={inserted_values_total}, failed_fields={failed_fields}"
                        )
                    )

    thread = threading.Thread(target=run_task)
    thread.daemon = True
    thread.start()


def execute_ai_ask_task_async(task_id):
    def run_task():
        with app.app_context():
            try:
                ensure_datasource_field_distinct_schema()
                ensure_ai_ask_schema()
                if _AI_ASK_API is not None:
                    _AI_ASK_API.execute_task_async(task_id)
            except Exception as e:
                app.logger.error(f"AI ask async task failed for {task_id}: {e}", exc_info=True)

    thread = threading.Thread(target=run_task)
    thread.daemon = True
    thread.start()

if __name__ == '__main__':
    import run_app
    run_app._run_dev_server()

