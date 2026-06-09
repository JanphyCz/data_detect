# -*- coding: utf-8 -*-
"""Inspect failed files in doc-parse batches (one-off diagnostic)."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env')
except Exception:
    pass

BATCH_IDS = [
    'DBAT-20260604-6DA76CE2',
    'DBAT-20260604-EAF9F9D5',
    'DBAT-20260604-C07F19CA',
]


def main():
    from app import create_app
    from app.models import DocParseBatch, DocParseFile

    app = create_app()
    with app.app_context():
        upload_root = app.config.get('DOC_PARSE_UPLOAD_ROOT', '')
        print(f'DOC_PARSE_UPLOAD_ROOT={upload_root}')
        for bid in BATCH_IDS:
            batch = DocParseBatch.query.get(bid)
            print(f'\n=== {bid} ===')
            if not batch:
                print('  batch not found')
                continue
            print(f'  status={batch.status} success={batch.success_count} failed={batch.failed_count}')
            failed = DocParseFile.query.filter_by(batch_id=bid, status='FAILED').all()
            print(f'  failed_files={len(failed)}')
            for f in failed:
                sp = f.storage_path or ''
                exists = os.path.isfile(sp)
                alt = os.path.join(upload_root, bid, os.path.basename(sp)) if upload_root else ''
                alt_exists = os.path.isfile(alt) if alt else False
                meta = {}
                try:
                    meta = json.loads(f.parse_meta_json or '{}')
                except Exception:
                    pass
                print(f'  file_id={f.file_id}')
                print(f'  name={f.original_name}')
                print(f'  type={f.file_type} ocr_len={len(f.ocr_text or "")}')
                print(f'  storage_path={sp}')
                print(f'  exists={exists} alt_exists={alt_exists} alt={alt}')
                print(f'  parse_error={f.parse_error}')
                print(f'  parse_meta={json.dumps(meta, ensure_ascii=False)[:500]}')


if __name__ == '__main__':
    main()
