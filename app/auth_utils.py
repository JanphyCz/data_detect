import hashlib
import uuid
from datetime import datetime

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash


AUTH_TOKEN_SALT = 'data-detection-auth-v1'


def generate_entity_id(prefix):
    return f'{prefix}-{uuid.uuid4().hex[:12].upper()}'


def hash_password(raw_password):
    return generate_password_hash(str(raw_password or ''), method='pbkdf2:sha256', salt_length=16)


def verify_password(password_hash, raw_password):
    if not password_hash:
        return False
    return check_password_hash(password_hash, str(raw_password or ''))


def _serializer(secret_key):
    return URLSafeTimedSerializer(str(secret_key or ''), salt=AUTH_TOKEN_SALT)


def issue_access_token(secret_key, payload):
    return _serializer(secret_key).dumps(dict(payload or {}))


def verify_timed_token(secret_key, token, max_age_sec):
    if not token:
        return None, 'missing_token'
    try:
        payload = _serializer(secret_key).loads(token, max_age=int(max_age_sec or 0))
        if not isinstance(payload, dict):
            return None, 'invalid_payload'
        return payload, None
    except SignatureExpired:
        return None, 'token_expired'
    except BadSignature:
        return None, 'invalid_token'
    except Exception:
        return None, 'invalid_token'


def sha256_text(text):
    return hashlib.sha256(str(text or '').encode('utf-8')).hexdigest()


def utc_now():
    return datetime.utcnow()


def parse_bearer_token(authorization_header):
    header = str(authorization_header or '').strip()
    if not header:
        return ''
    if header.lower().startswith('bearer '):
        return header[7:].strip()
    return ''


def normalize_permission_set(perm_values):
    normalized = set()
    for item in perm_values or []:
        code = str(item or '').strip()
        if code:
            normalized.add(code)
    return normalized


def has_permission(user_perm_values, required_perm):
    required = str(required_perm or '').strip()
    if not required:
        return True

    perms = normalize_permission_set(user_perm_values)
    if '*' in perms or required in perms:
        return True

    required_parts = required.split('.')
    for perm in perms:
        if perm.endswith('.*'):
            prefix = perm[:-2]
            if required == prefix or required.startswith(prefix + '.'):
                return True
        elif required.endswith('.*'):
            prefix = required[:-2]
            if perm == prefix or perm.startswith(prefix + '.'):
                return True

    if len(required_parts) > 1:
        root_star = required_parts[0] + '.*'
        if root_star in perms:
            return True
    return False
