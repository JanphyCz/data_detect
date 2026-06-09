# -*- coding: utf-8 -*-
"""Inspect batch DBAT-20260604-5427CBC7 failures."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / '.env')

BID = 'DBAT-20260604-5427CBC7'


def main():
    from app import create_app
    from app.models import DocParseBatch, DocParseFile

    app = create_app()
    upload_root = app.config.get('DOC_PARSE_UPLOAD_ROOT', '')
    with app.app_context():
        batch = DocParseBatch.query.get(BID)
        print(f'batch={BID} upload_root={upload_root}')
        if not batch:
            print('batch not found')
            return
        print(f'status={batch.status} total={batch.total_files} ok={batch.success_count} fail={batch.failed_count}')
        files = DocParseFile.query.filter_by(batch_id=BID).order_by(DocParseFile.status).all()
        print(f'files={len(files)}')
        for f in files:
            sp = f.storage_path or ''
            alt = os.path.join(upload_root, BID, f'{f.file_id}.{f.file_type}') if upload_root else ''
            alt2 = os.path.join(upload_root, BID, os.path.basename(sp)) if sp else ''
            exists = os.path.isfile(sp)
            ex_alt = os.path.isfile(alt) if alt else False
            ex_alt2 = os.path.isfile(alt2) if alt2 else False
            meta = {}
            try:
                meta = json.loads(f.parse_meta_json or '{}')
            except Exception:
                pass
            ocr = f.ocr_text or ''
            print('\n---')
            print(f'id={f.file_id} name={f.original_name}')
            print(f' type={f.file_type} status={f.status} size={f.file_size}')
            print(f' storage_exists={exists} alt_id={ex_alt} alt_base={ex_alt2}')
            print(f' ocr_len={len(ocr)} engine={meta.get("engine")}')
            if ocr:
                print(f' ocr_hex={ocr.encode("utf-8").hex()[:80]} ocr_repr={repr(ocr[:120])}')
            print(f' err={(f.parse_error or "")[:250]}')
            if meta.get('ocr_quality_hint'):
                print(f' hint={meta.get("ocr_quality_hint")[:200]}')
            if meta.get('image_orientation'):
                print(f' orient={meta.get("image_orientation")}')


if __name__ == '__main__':
    main()
