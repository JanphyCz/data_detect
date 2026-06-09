# -*- coding: utf-8 -*-
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / '.env')

BID = 'DBAT-20260604-5427CBC7'
FIDS = [
    'DFIL-20260604-6EC4CB34',
    'DFIL-20260604-9977F46A',
    'DFIL-20260604-C52F7FF3',
]
MODES = [
    ('off', False, 'off'),
    ('exif_only', True, 'exif_only'),
    ('exif_then_probe', True, 'exif_then_probe'),
]


def cjk_count(text):
    return len(re.findall(r'[\u4e00-\u9fff]', text or ''))


def main():
    from app import create_app
    from app.models import DocParseFile
    from app.doc_parse_engine import parse_single_file

    app = create_app()
    tess = os.environ.get('TESSDATA_PREFIX', '')
    with app.app_context():
        for fid in FIDS:
            row = DocParseFile.query.get(fid)
            p = ROOT / 'uploads' / 'doc_parse' / BID / f'{fid}.jpg'
            print(f'\n======== {fid} ========')
            print('name', row.original_name)
            for label, auto, mode in MODES:
                r = parse_single_file(
                    str(p),
                    ocr_enabled=True,
                    tessdata_prefix=tess,
                    image_auto_orient=auto,
                    image_orient_mode=mode,
                )
                t = r.get('ocr_text') or ''
                print(
                    f'  [{label}] engine={r.get("engine")} len={len(t)} cjk={cjk_count(t)} '
                    f'orient={r.get("image_orientation")} err={(r.get("error") or "")[:60]}'
                )
                if cjk_count(t) >= 8:
                    m = re.search(r'[\u4e00-\u9fff]{4,}.*', t, re.S)
                    if m:
                        print('    sample', repr(m.group(0)[:80]))


if __name__ == '__main__':
    main()
