"""Cursor Agent 输出脱敏与路径安全策略。"""
import re
from pathlib import PurePosixPath

_REDACT = '[REDACTED]'

_DENY_READ_PATHS = {
    '.env',
    '.env.local',
    '.env.production',
    'credentials.json',
    'secrets.json',
}

_DENY_READ_SUFFIXES = (
    '.pem',
    '.key',
    '.p12',
)

_SECRET_PATTERNS = [
    re.compile(r'(?i)(api[_-]?key|secret|password|passwd|token|authorization)\s*[:=]\s*[^\s\'"]+'),
    re.compile(r'(?i)Bearer\s+[A-Za-z0-9._\-+/=]{8,}'),
    re.compile(r'sk-[A-Za-z0-9]{8,}'),
    re.compile(r'cursor_[A-Za-z0-9]{8,}'),
    re.compile(r'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+'),
    re.compile(r'-----BEGIN [A-Z ]+ PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+ PRIVATE KEY-----'),
    re.compile(r'(?i)(postgresql|mysql|mongodb)://[^\s\'"]+'),
]

_DANGEROUS_COMMAND_RE = re.compile(
    r'(?i)(?:^|\s)(rm\s+-rf|rm\s+-r\s|curl\s+http|wget\s+|nc\s+|ssh\s+|chmod\s+777|>\s*/etc/)'
)


def is_denied_read_path(path: str) -> bool:
    text = str(path or '').strip().replace('\\', '/')
    if not text:
        return False
    name = PurePosixPath(text).name.lower()
    if name in _DENY_READ_PATHS:
        return True
    if name.startswith('.env'):
        return True
    return any(name.endswith(suffix) for suffix in _DENY_READ_SUFFIXES)


def is_allowed_write_path(path: str, session_id: str) -> bool:
    text = str(path or '').strip().replace('\\', '/').lstrip('/')
    if not text:
        return False
    sandbox_prefix = f'agent-output/{session_id}/'
    return text.startswith(sandbox_prefix) or text == f'agent-output/{session_id}'


def is_dangerous_shell_command(command: str) -> bool:
    return bool(_DANGEROUS_COMMAND_RE.search(str(command or '')))


def sanitize_text(text: str) -> tuple[str, int]:
    raw = '' if text is None else str(text)
    if not raw:
        return raw, 0
    redaction_count = 0
    sanitized = raw
    for pattern in _SECRET_PATTERNS:
        def _repl(match):
            nonlocal redaction_count
            redaction_count += 1
            return _REDACT

        sanitized, n = pattern.subn(_repl, sanitized)
        redaction_count += n
    return sanitized, redaction_count


def build_security_policy_summary() -> dict:
    return {
        'file_modify_existing': False,
        'file_delete_existing': False,
        'file_create_sandbox_only': True,
        'sandbox_path_pattern': 'agent-output/{session_id}/',
        'deny_env_read': True,
        'db_delete_forbidden': True,
        'output_redaction': True,
    }
