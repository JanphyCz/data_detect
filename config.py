import os
from urllib.parse import quote
from dotenv import load_dotenv

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_ENV_PATH = os.path.join(_BASE_DIR, '.env')

# 本地 .env 优先于系统环境变量，避免旧的 TABLE_TYPE_AI_API_KEY 覆盖新配置
load_dotenv(_ENV_PATH, override=True)


def _sanitize_secret(value):
    """Strip whitespace/quotes/BOM from API keys copied from web consoles."""
    text = str(value or '').strip()
    if not text:
        return ''
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "'"):
        text = text[1:-1].strip()
    return text.lstrip('\ufeff').strip()


def _as_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'data-detection-secret-key-2026'
    
    DB_TYPE = os.environ.get('DB_TYPE', 'Postgre')
    DB_URL = os.environ.get('DB_URL', 'localhost')
    DB_PORT = int(os.environ.get('DB_PORT', '5432'))
    DB_ACCOUNT = os.environ.get('DB_ACCOUNT', 'postgres')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', '')
    DB_NAME = os.environ.get('DB_NAME', 'data_detect')

    DATABASE_URL = os.environ.get('DATABASE_URL')
    SQLALCHEMY_DATABASE_URI = (
        DATABASE_URL
        or f'postgresql://{DB_ACCOUNT}:{quote(DB_PASSWORD, safe="")}@{DB_URL}:{DB_PORT}/{DB_NAME}'
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_POOL_SIZE = int(os.environ.get('SQLALCHEMY_POOL_SIZE', '5'))
    SQLALCHEMY_MAX_OVERFLOW = int(os.environ.get('SQLALCHEMY_MAX_OVERFLOW', '10'))
    SQLALCHEMY_POOL_TIMEOUT_SEC = int(os.environ.get('SQLALCHEMY_POOL_TIMEOUT_SEC', '30'))
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
        'pool_size': SQLALCHEMY_POOL_SIZE,
        'max_overflow': SQLALCHEMY_MAX_OVERFLOW,
        'pool_timeout': SQLALCHEMY_POOL_TIMEOUT_SEC,
        'pool_recycle': int(os.environ.get('SQLALCHEMY_POOL_RECYCLE_SEC', '1800')),
    }
    
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
    # 单次 HTTP 请求体上限（文件智能解析批量上传依赖此值，建议 ≥ 单批理论总大小）
    FLASK_MAX_CONTENT_LENGTH_MB = int(os.environ.get('FLASK_MAX_CONTENT_LENGTH_MB', '1024'))
    MAX_CONTENT_LENGTH = max(16, FLASK_MAX_CONTENT_LENGTH_MB) * 1024 * 1024
    
    FLASK_HOST = os.environ.get('FLASK_HOST', '0.0.0.0')
    FLASK_PORT = int(os.environ.get('FLASK_PORT', '16897'))
    FLASK_DEBUG = _as_bool(os.environ.get('FLASK_DEBUG'), default=False)
    # 开发时在终端打印每次 /api/ 请求（方法、路径、状态码、耗时）
    FLASK_API_REQUEST_LOG = _as_bool(os.environ.get('FLASK_API_REQUEST_LOG'), default=True)

    ITEMS_PER_PAGE = 10

    # AI table-type + business-tags settings (OpenAI-compatible endpoint)
    TABLE_TYPE_AI_ENABLED = _as_bool(os.environ.get('TABLE_TYPE_AI_ENABLED'), default=True)
    TABLE_TYPE_AI_API_KEY = _sanitize_secret(
        os.environ.get('TABLE_TYPE_AI_API_KEY')
        or os.environ.get('LLM_API_KEY')
        or ''
    )
    TABLE_TYPE_AI_MODEL = _sanitize_secret(
        os.environ.get('TABLE_TYPE_AI_MODEL')
        or os.environ.get('LLM_MODEL')
        or 'deepseek-v4-pro'
    )
    TABLE_TYPE_AI_OPENAI_URL = _sanitize_secret(
        os.environ.get('TABLE_TYPE_AI_OPENAI_URL')
        or os.environ.get('LLM_OPENAI_URL')
        or 'https://api.deepseek.com'
    )
    TABLE_TYPE_AI_TEMPERATURE = float(os.environ.get('TABLE_TYPE_AI_TEMPERATURE', '0.0'))
    TABLE_TYPE_AI_ANTHROPIC_URL = (
        os.environ.get('TABLE_TYPE_AI_ANTHROPIC_URL')
        or os.environ.get('LLM_ANTHROPIC_URL')
        or ''
    )
    TABLE_TYPE_AI_SENSITIVE_MIN_SCORE = float(os.environ.get('TABLE_TYPE_AI_SENSITIVE_MIN_SCORE', '40'))
    TABLE_BUSINESS_SEMANTIC_ENABLED = _as_bool(os.environ.get('TABLE_BUSINESS_SEMANTIC_ENABLED', 'true'), default=True)
    TABLE_BUSINESS_SEMANTIC_MAX_TOKENS = int(os.environ.get('TABLE_BUSINESS_SEMANTIC_MAX_TOKENS', '8000'))
    TABLE_BUSINESS_SEMANTIC_TIMEOUT_SEC = int(os.environ.get('TABLE_BUSINESS_SEMANTIC_TIMEOUT_SEC', '500'))
    TABLE_ANALYSIS_PROTOCOL_VERSION = os.environ.get('TABLE_ANALYSIS_PROTOCOL_VERSION', 'table_comprehensive_analysis_v2')
    # AI Ask (chat) multi-turn context and long text limits
    AI_ASK_RESPONSE_FORMAT = os.environ.get('AI_ASK_RESPONSE_FORMAT', 'markdown')
    AI_ASK_INPUT_MAX_CHARS = int(os.environ.get('AI_ASK_INPUT_MAX_CHARS', '12000'))
    AI_ASK_SUMMARY_MAX_CHARS = int(os.environ.get('AI_ASK_SUMMARY_MAX_CHARS', '4000'))
    AI_ASK_MARKDOWN_MAX_CHARS = int(os.environ.get('AI_ASK_MARKDOWN_MAX_CHARS', '32000'))
    AI_ASK_CONTEXT_MAX_MESSAGES = int(os.environ.get('AI_ASK_CONTEXT_MAX_MESSAGES', '20'))
    AI_ASK_CONTEXT_MAX_CHARS = int(os.environ.get('AI_ASK_CONTEXT_MAX_CHARS', '60000'))
    # AI provider (pluggable execution engine)
    AGENT_PROVIDER_DEFAULT = os.environ.get('AGENT_PROVIDER_DEFAULT', 'local')
    DIFY_BASE_URL = os.environ.get('DIFY_BASE_URL', '')
    DIFY_API_KEY = os.environ.get('DIFY_API_KEY', '')
    DIFY_RESPONSE_MODE = os.environ.get('DIFY_RESPONSE_MODE', 'blocking')
    BUSINESS_TAG_AI_MIN_CONF = float(os.environ.get('BUSINESS_TAG_AI_MIN_CONF', '72'))
    BUSINESS_TAG_AI_KEEP_TOP_N = int(os.environ.get('BUSINESS_TAG_AI_KEEP_TOP_N', '5'))
    BUSINESS_TAG_AI_REQUIRE_REASON = _as_bool(os.environ.get('BUSINESS_TAG_AI_REQUIRE_REASON', 'true'), default=True)
    LIFECYCLE_AI_PRIMARY_MIN_CONF = float(os.environ.get('LIFECYCLE_AI_PRIMARY_MIN_CONF', '70'))
    LIFECYCLE_REVIEW_MIN_CONF = float(os.environ.get('LIFECYCLE_REVIEW_MIN_CONF', '80'))
    LIFECYCLE_AI_MIN_EVIDENCE_COUNT = int(os.environ.get('LIFECYCLE_AI_MIN_EVIDENCE_COUNT', '2'))
    STANDARD_MATCH_AI_RECHECK_ENABLED = _as_bool(os.environ.get('STANDARD_MATCH_AI_RECHECK_ENABLED', 'true'), default=True)
    STANDARD_MATCH_AI_RECHECK_MIN_RATE = float(os.environ.get('STANDARD_MATCH_AI_RECHECK_MIN_RATE', '80'))
    STANDARD_MATCH_AI_RECHECK_MIN_CONF = float(os.environ.get('STANDARD_MATCH_AI_RECHECK_MIN_CONF', '75'))
    STANDARD_MATCH_AI_RECHECK_SHORT_CODE_LEN = int(os.environ.get('STANDARD_MATCH_AI_RECHECK_SHORT_CODE_LEN', '4'))
    STANDARD_MATCH_AI_RECHECK_MAX_SAMPLES = int(os.environ.get('STANDARD_MATCH_AI_RECHECK_MAX_SAMPLES', '20'))
    STANDARD_MATCH_AI_RECHECK_MAX_CALLS_PER_TASK = int(os.environ.get('STANDARD_MATCH_AI_RECHECK_MAX_CALLS_PER_TASK', '30'))
    # Code-field distinct sync performance knobs
    CODE_FIELD_DISTINCT_SYNC_WORKERS = int(os.environ.get('CODE_FIELD_DISTINCT_SYNC_WORKERS', '2'))
    CODE_FIELD_DISTINCT_COMMIT_EVERY_FIELDS = int(os.environ.get('CODE_FIELD_DISTINCT_COMMIT_EVERY_FIELDS', '10'))
    CODE_FIELD_DISTINCT_FETCH_SIZE_DEFAULT = int(os.environ.get('CODE_FIELD_DISTINCT_FETCH_SIZE_DEFAULT', '2000'))
    CODE_FIELD_DISTINCT_FETCH_SIZE_POSTGRESQL = int(os.environ.get('CODE_FIELD_DISTINCT_FETCH_SIZE_POSTGRESQL', '5000'))
    CODE_FIELD_DISTINCT_FETCH_SIZE_KINGBASE = int(os.environ.get('CODE_FIELD_DISTINCT_FETCH_SIZE_KINGBASE', '5000'))
    CODE_FIELD_DISTINCT_FETCH_SIZE_MYSQL = int(os.environ.get('CODE_FIELD_DISTINCT_FETCH_SIZE_MYSQL', '4000'))
    CODE_FIELD_DISTINCT_FETCH_SIZE_ORACLE = int(os.environ.get('CODE_FIELD_DISTINCT_FETCH_SIZE_ORACLE', '2000'))
    CODE_FIELD_DISTINCT_FETCH_SIZE_DAMENG = int(os.environ.get('CODE_FIELD_DISTINCT_FETCH_SIZE_DAMENG', '2000'))

    # Auth / RBAC settings (compatible by default: existing APIs remain unchanged)
    AUTH_ENABLED = _as_bool(os.environ.get('AUTH_ENABLED', 'true'), default=True)
    AUTH_COMPAT_X_USER_ID = _as_bool(os.environ.get('AUTH_COMPAT_X_USER_ID', 'true'), default=True)
    AUTH_ENFORCE_EXISTING_APIS = _as_bool(os.environ.get('AUTH_ENFORCE_EXISTING_APIS', 'true'), default=True)
    AUTH_ACCESS_TOKEN_EXPIRES_SEC = int(os.environ.get('AUTH_ACCESS_TOKEN_EXPIRES_SEC', '7200'))
    AUTH_REFRESH_TOKEN_EXPIRES_SEC = int(os.environ.get('AUTH_REFRESH_TOKEN_EXPIRES_SEC', '604800'))
    AUTH_INIT_ADMIN_USERNAME = os.environ.get('AUTH_INIT_ADMIN_USERNAME', 'admin')
    AUTH_INIT_ADMIN_DISPLAY_NAME = os.environ.get('AUTH_INIT_ADMIN_DISPLAY_NAME', '系统管理员')
    AUTH_INIT_ADMIN_PASSWORD = os.environ.get('AUTH_INIT_ADMIN_PASSWORD', 'Admin@123456')

    # 文件智能解析
    DOC_PARSE_MAX_WORKERS = int(os.environ.get('DOC_PARSE_MAX_WORKERS', '8'))
    DOC_PARSE_FILE_CONCURRENCY_PER_BATCH = int(os.environ.get('DOC_PARSE_FILE_CONCURRENCY_PER_BATCH', '32'))
    # 单文件解析遇瞬时错误时的最大尝试次数（含首次）
    DOC_PARSE_MAX_RETRIES = int(os.environ.get('DOC_PARSE_MAX_RETRIES', '3'))
    # 批次首轮并行结束后，对仍失败且属瞬时错误的文件自动串行重试轮数
    DOC_PARSE_AUTO_RETRY_SWEEP = int(os.environ.get('DOC_PARSE_AUTO_RETRY_SWEEP', '2'))
    DOC_PARSE_MAX_FILE_MB = int(os.environ.get('DOC_PARSE_MAX_FILE_MB', '50'))
    DOC_PARSE_MAX_FILES_PER_BATCH = int(os.environ.get('DOC_PARSE_MAX_FILES_PER_BATCH', '100'))
    DOC_AI_REVIEW_MAX_FILES_PER_BATCH = int(os.environ.get('DOC_AI_REVIEW_MAX_FILES_PER_BATCH', '100'))
    DOC_PARSE_UPLOAD_ROOT = os.environ.get(
        'DOC_PARSE_UPLOAD_ROOT',
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads', 'doc_parse'),
    )
    MINERU_SERVICE_URL = os.environ.get('MINERU_SERVICE_URL', '').strip()
    MINERU_TIMEOUT_SEC = int(os.environ.get('MINERU_TIMEOUT_SEC', '300'))
    DOC_PARSE_PDF_ENGINE = os.environ.get('DOC_PARSE_PDF_ENGINE', 'auto')
    DOC_PARSE_OCR_ENABLED = _as_bool(os.environ.get('DOC_PARSE_OCR_ENABLED', 'true'), default=True)
    DOC_PARSE_OCR_MAX_PAGES = int(os.environ.get('DOC_PARSE_OCR_MAX_PAGES', '50'))
    DOC_PARSE_IMAGE_AUTO_ORIENT = _as_bool(
        os.environ.get('DOC_PARSE_IMAGE_AUTO_ORIENT', 'true'),
        default=True,
    )
    DOC_PARSE_IMAGE_ORIENT_MODE = os.environ.get(
        'DOC_PARSE_IMAGE_ORIENT_MODE',
        'exif_only',
    ).strip().lower()
    DOC_PARSE_IMAGE_ORIENT_PROBE_MIN_CHARS = int(
        os.environ.get('DOC_PARSE_IMAGE_ORIENT_PROBE_MIN_CHARS', '30')
    )
    TESSDATA_PREFIX = os.environ.get('TESSDATA_PREFIX', '').strip()
    DOC_AI_REVIEW_MAX_WORKERS = int(os.environ.get('DOC_AI_REVIEW_MAX_WORKERS', '6'))
    DOC_AI_REVIEW_MIN_CONFIDENCE = float(os.environ.get('DOC_AI_REVIEW_MIN_CONFIDENCE', '0.75'))
    DOC_AI_REVIEW_TIMEOUT_SEC = int(os.environ.get('DOC_AI_REVIEW_TIMEOUT_SEC', '600'))
    DOC_AI_REVIEW_MAX_RETRIES = int(os.environ.get('DOC_AI_REVIEW_MAX_RETRIES', '2'))
    DOC_AI_REVIEW_MAX_TOKENS = int(os.environ.get('DOC_AI_REVIEW_MAX_TOKENS', '4096'))
    # 0 表示不截断，发送完整 OCR；>0 时仅作可选上限（字符数）
    DOC_AI_REVIEW_OCR_MAX_CHARS = int(os.environ.get('DOC_AI_REVIEW_OCR_MAX_CHARS', '0'))
    DOC_AI_REVIEW_MODEL = os.environ.get('DOC_AI_REVIEW_MODEL', '').strip()
    # 复核模板类型：规则层保护（文件名/OCR 标题权重）
    DOC_AI_REVIEW_OCR_HEADER_CHARS = int(os.environ.get('DOC_AI_REVIEW_OCR_HEADER_CHARS', '2500'))
    DOC_AI_REVIEW_TEMPLATE_PRESERVE_SCORE = float(os.environ.get('DOC_AI_REVIEW_TEMPLATE_PRESERVE_SCORE', '6.0'))
    DOC_AI_REVIEW_TEMPLATE_MARGIN = float(os.environ.get('DOC_AI_REVIEW_TEMPLATE_MARGIN', '3.0'))
    # 复核纠正模板后自动按新模板重抽字段（字段级 AI 复核在其后执行）
    DOC_AI_REVIEW_REEXTRACT_ON_TEMPLATE_CORRECT = _as_bool(
        os.environ.get('DOC_AI_REVIEW_REEXTRACT_ON_TEMPLATE_CORRECT', 'true'),
        default=True,
    )
    # 0 表示不限制；>0 时仅当 template_review.confidence 达阈值才重抽
    DOC_AI_REVIEW_TEMPLATE_CORRECT_MIN_CONF = float(
        os.environ.get('DOC_AI_REVIEW_TEMPLATE_CORRECT_MIN_CONF', '0')
    )
    # 复核后对日期(YYYY-MM-DD)、金额(万元数值)做格式统一
    DOC_AI_REVIEW_FORMAT_NORMALIZE = _as_bool(
        os.environ.get('DOC_AI_REVIEW_FORMAT_NORMALIZE', 'true'),
        default=True,
    )

    # 解析阶段模板匹配（规则 + 低置信时 LLM）
    DOC_TEMPLATE_MATCH_ENABLED = _as_bool(os.environ.get('DOC_TEMPLATE_MATCH_ENABLED', 'true'), default=True)
    DOC_TEMPLATE_MATCH_USE_LLM = _as_bool(os.environ.get('DOC_TEMPLATE_MATCH_USE_LLM', 'true'), default=True)
    DOC_TEMPLATE_MATCH_MIN_CONF = float(os.environ.get('DOC_TEMPLATE_MATCH_MIN_CONF', '0.75'))
    DOC_TEMPLATE_MATCH_MIN_MARGIN = float(os.environ.get('DOC_TEMPLATE_MATCH_MIN_MARGIN', '0.15'))
    DOC_TEMPLATE_MATCH_ACCEPT_CONF = float(os.environ.get('DOC_TEMPLATE_MATCH_ACCEPT_CONF', '0.5'))
    DOC_TEMPLATE_MATCH_OCR_HEAD_CHARS = int(os.environ.get('DOC_TEMPLATE_MATCH_OCR_HEAD_CHARS', '4000'))
    DOC_TEMPLATE_MATCH_HEADER_CHARS = int(os.environ.get('DOC_TEMPLATE_MATCH_HEADER_CHARS', '2500'))
    DOC_TEMPLATE_MATCH_TIMEOUT_SEC = int(os.environ.get('DOC_TEMPLATE_MATCH_TIMEOUT_SEC', '120'))
    DOC_TEMPLATE_MATCH_MAX_TOKENS = int(os.environ.get('DOC_TEMPLATE_MATCH_MAX_TOKENS', '1024'))
    DOC_TEMPLATE_MATCH_TEMPERATURE = float(os.environ.get('DOC_TEMPLATE_MATCH_TEMPERATURE', '0.1'))
    DOC_TEMPLATE_MATCH_MODEL = os.environ.get('DOC_TEMPLATE_MATCH_MODEL', '').strip()
    DOC_EXTRACT_HEADER_CHARS = int(os.environ.get('DOC_EXTRACT_HEADER_CHARS', '2500'))
    # PDF 表格附录：页数上限与表格抽取引擎顺序（逗号分隔）
    DOC_PARSE_PDF_MAX_PAGES = int(os.environ.get('DOC_PARSE_PDF_MAX_PAGES', '200'))
    DOC_TABLE_MIN_CHARS_PER_PAGE = int(
        os.environ.get('DOC_TABLE_MIN_CHARS_PER_PAGE', '200')
    )
    DOC_PARSE_TABLE_EXTRACT_ENABLED = _as_bool(
        os.environ.get('DOC_PARSE_TABLE_EXTRACT_ENABLED', 'true'),
        default=True,
    )
    DOC_PARSE_TABLE_ENGINE = os.environ.get('DOC_PARSE_TABLE_ENGINE', 'pdfplumber,mineru,text')
    DOC_TABLE_APPENDIX_TITLE_PATTERN = os.environ.get(
        'DOC_TABLE_APPENDIX_TITLE_PATTERN',
        r'表\s*[A-Za-z]?\d+(?:\.\d+)*\s*.+?数据元',
    )
    DOC_AI_REVIEW_TABLE_BATCH_ROWS = int(os.environ.get('DOC_AI_REVIEW_TABLE_BATCH_ROWS', '30'))
    DOC_AI_REVIEW_TABLE_ENABLED = _as_bool(
        os.environ.get('DOC_AI_REVIEW_TABLE_ENABLED', 'true'),
        default=True,
    )
    # 附录表：单文件单次 LLM 基于 OCR 复核全部抽取单元格（防捏造）
    DOC_AI_REVIEW_TABLE_LLM_ENABLED = _as_bool(
        os.environ.get('DOC_AI_REVIEW_TABLE_LLM_ENABLED', 'true'),
        default=True,
    )
    DOC_AI_REVIEW_TABLE_LLM_MAX_TOKENS = int(os.environ.get('DOC_AI_REVIEW_TABLE_LLM_MAX_TOKENS', '16384'))
    DOC_AI_REVIEW_TABLE_LLM_MAX_RETRIES = int(os.environ.get('DOC_AI_REVIEW_TABLE_LLM_MAX_RETRIES', '2'))
    DOC_AI_REVIEW_TABLE_LLM_MAX_ROWS = int(os.environ.get('DOC_AI_REVIEW_TABLE_LLM_MAX_ROWS', '0'))
    DOC_AI_REVIEW_TABLE_LLM_MODEL = os.environ.get('DOC_AI_REVIEW_TABLE_LLM_MODEL', '').strip()
    DOC_AI_REVIEW_TABLE_RULE_FALLBACK = _as_bool(
        os.environ.get('DOC_AI_REVIEW_TABLE_RULE_FALLBACK', 'true'),
        default=True,
    )
    DOC_TABLE_EXTRACT_STRATEGY = os.environ.get('DOC_TABLE_EXTRACT_STRATEGY', 'rule').strip().lower()
    DOC_TABLE_LLM_EXTRACT_ENABLED = _as_bool(
        os.environ.get('DOC_TABLE_LLM_EXTRACT_ENABLED', 'true'),
        default=True,
    )
    DOC_TABLE_LLM_CHUNK_CHARS = int(os.environ.get('DOC_TABLE_LLM_CHUNK_CHARS', '12000'))
    DOC_TABLE_LLM_CHUNK_OVERLAP = int(os.environ.get('DOC_TABLE_LLM_CHUNK_OVERLAP', '800'))
    DOC_TABLE_LLM_MAX_ELEMENTS = int(os.environ.get('DOC_TABLE_LLM_MAX_ELEMENTS', '80'))
    DOC_TABLE_LLM_MAX_TOKENS = int(os.environ.get('DOC_TABLE_LLM_MAX_TOKENS', '8192'))
    DOC_TABLE_LLM_MAX_RETRIES = int(os.environ.get('DOC_TABLE_LLM_MAX_RETRIES', '2'))
    DOC_TABLE_LLM_MODEL = os.environ.get('DOC_TABLE_LLM_MODEL', '').strip()
    DOC_TABLE_LLM_TIMEOUT_SEC = int(os.environ.get('DOC_TABLE_LLM_TIMEOUT_SEC', '600'))

    # Cursor Agent 助手（Cloud SDK）
    CURSOR_API_KEY = _sanitize_secret(os.environ.get('CURSOR_API_KEY') or '')
    CURSOR_AGENT_ENABLED = _as_bool(os.environ.get('CURSOR_AGENT_ENABLED', 'false'), default=False)
    CURSOR_AGENT_REPO_URL = os.environ.get('CURSOR_AGENT_REPO_URL', '').strip()
    CURSOR_AGENT_REPO_BRANCH = os.environ.get('CURSOR_AGENT_REPO_BRANCH', 'main').strip()
    CURSOR_AGENT_MODEL = os.environ.get('CURSOR_AGENT_MODEL', 'composer-2.5').strip()
    CURSOR_AGENT_TIMEOUT_SEC = int(os.environ.get('CURSOR_AGENT_TIMEOUT_SEC', '1800'))
    CURSOR_AGENT_AUTO_CREATE_PR = _as_bool(os.environ.get('CURSOR_AGENT_AUTO_CREATE_PR', 'false'), default=False)
    CURSOR_AGENT_SKIP_REVIEWER_REQUEST = _as_bool(
        os.environ.get('CURSOR_AGENT_SKIP_REVIEWER_REQUEST', 'true'),
        default=True,
    )
