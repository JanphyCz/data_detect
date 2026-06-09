# -*- coding: utf-8 -*-
"""Reproduce parse failures for three batch files."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / '.env')

CASES = [
    ('DBAT-20260604-6DA76CE2', 'DFIL-20260604-3886F2EB'),
    ('DBAT-20260604-EAF9F9D5', 'DFIL-20260604-BE99A0F3'),
    ('DBAT-20260604-C07F19CA', 'DFIL-20260604-535345BE'),
]


def main():
    from app import create_app
    from app.models import DocParseFile
    from app.doc_parse_engine import parse_single_file
    from app.handlers.doc_parse_handlers import DocParseHandler

    app = create_app()
    with app.app_context():
        h = DocParseHandler(
            cfg=app.config,
            db=__import__('app.models', fromlist=['db']).db,
            generate_id=lambda p: 'x',
            log_task_stage=lambda *a, **k: None,
        )
        for bid, fid in CASES:
            row = DocParseFile.query.get(fid)
            print(f'\n=== {bid} / {fid} ===')
            resolved = h._resolve_storage_path(row)
            old = row.storage_path
            print('old_path exists', os.path.isfile(old), old)
            print('resolved exists', os.path.isfile(resolved), resolved)
            for label, path in [('old', old), ('resolved', resolved)]:
                if not path or not os.path.isfile(path):
                    continue
                parsed = parse_single_file(
                    path,
                    mineru_url=os.environ.get('MINERU_SERVICE_URL', ''),
                    ocr_enabled=True,
                    tessdata_prefix=os.environ.get('TESSDATA_PREFIX', ''),
                )
                print(f'  parse[{label}] engine={parsed.get("engine")} ocr_len={len(parsed.get("ocr_text") or "")} err={(parsed.get("error") or "")[:120]}')


if __name__ == '__main__':
    main()
