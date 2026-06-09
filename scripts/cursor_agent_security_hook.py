"""Cursor Agent 安全 Hook：拦截危险 shell 与敏感路径读取。"""
import json
import re
import sys

_DANGEROUS = re.compile(
    r'(?i)(?:^|\s)(rm\s+-rf|rm\s+-r\s|curl\s+http|wget\s+|nc\s+|ssh\s+|chmod\s+777)'
)
_DENY_NAMES = {'.env', 'credentials.json', 'secrets.json'}


def _denied_path(token: str) -> bool:
    t = str(token or '').strip().replace('\\', '/')
    if not t:
        return False
    name = t.split('/')[-1].lower()
    if name in _DENY_NAMES or name.startswith('.env'):
        return True
    return name.endswith(('.pem', '.key', '.p12'))


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    command = str(payload.get('command') or payload.get('cmd') or '')
    if _DANGEROUS.search(command):
        print(json.dumps({'permission': 'deny', 'userMessage': 'Dangerous shell command blocked'}))
        return
    for token in command.split():
        if _denied_path(token):
            print(json.dumps({'permission': 'deny', 'userMessage': 'Sensitive path read blocked'}))
            return
    print(json.dumps({'permission': 'allow'}))


if __name__ == '__main__':
    main()
