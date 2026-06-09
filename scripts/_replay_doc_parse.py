import json
from pathlib import Path

transcript = Path(
    r'C:\Users\Administrator\.cursor\projects\d-Thinvent-02-DataDetection-V-02-DataDetection'
    r'\agent-transcripts\7bcbb032-1339-4300-81ae-f714b5cc6b0d\7bcbb032-1339-4300-81ae-f714b5cc6b0d.jsonl'
)
out = Path(r'd:\Thinvent\02_DataDetection_V\02_DataDetection\static\js\doc_parse.js')

content = None
applied = 0
skipped = 0

with transcript.open(encoding='utf-8') as f:
    for line in f:
        try:
            obj = json.loads(line)
        except Exception:
            continue
        for part in obj.get('message', {}).get('content', []) or []:
            if part.get('type') != 'tool_use':
                continue
            name = part.get('name')
            inp = part.get('input') or {}
            p = (inp.get('path') or '').replace('\\', '/')
            if not p.endswith('doc_parse.js'):
                continue
            if name == 'Write':
                content = inp.get('contents') or content
                applied += 1
            elif name == 'StrReplace' and content is not None:
                old = inp.get('old_string')
                new = inp.get('new_string')
                if old is None or new is None:
                    continue
                if old not in content:
                    skipped += 1
                    continue
                content = content.replace(old, new, 1)
                applied += 1

if content is None:
    raise SystemExit('no content')

out.write_text(content, encoding='utf-8', newline='\n')
print(f'applied={applied} skipped={skipped} len={len(content)}')
