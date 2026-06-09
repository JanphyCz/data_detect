import json
from pathlib import Path

transcript = Path(
    r'C:\Users\Administrator\.cursor\projects\d-Thinvent-02-DataDetection-V-02-DataDetection'
    r'\agent-transcripts\7bcbb032-1339-4300-81ae-f714b5cc6b0d\7bcbb032-1339-4300-81ae-f714b5cc6b0d.jsonl'
)
out = Path(r'd:\Thinvent\02_DataDetection_V\02_DataDetection\static\js\doc_parse.js')

best = None
best_len = 0
with transcript.open(encoding='utf-8') as f:
    for line in f:
        try:
            obj = json.loads(line)
        except Exception:
            continue
        for part in obj.get('message', {}).get('content', []) or []:
            if part.get('type') != 'tool_use' or part.get('name') != 'Write':
                continue
            inp = part.get('input') or {}
            p = (inp.get('path') or '').replace('\\', '/')
            if not p.endswith('doc_parse.js'):
                continue
            c = inp.get('contents') or ''
            if len(c) > best_len:
                best_len = len(c)
                best = c

if not best:
    raise SystemExit('no Write found')

out.write_text(best, encoding='utf-8', newline='\n')
print(f'restored {best_len} chars -> {out}')
