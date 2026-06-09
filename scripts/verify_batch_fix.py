# -*- coding: utf-8 -*-
"""Verify parse+match fixes for three failed batch files."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / '.env')

CASES = [
    'DFIL-20260604-3886F2EB',
    'DFIL-20260604-BE99A0F3',
    'DFIL-20260604-535345BE',
]


def main():
    from app import create_app
    from app.models import DocParseFile, DocTemplate
    from app.doc_parse_engine import parse_single_file
    from app.doc_template_matcher import resolve_template
    from app.doc_template_presets import get_extraction_mode

    app = create_app()
    with app.app_context():
        templates = [t.to_dict() for t in DocTemplate.query.filter_by(status='ACTIVE').all()]
        for fid in CASES:
            row = DocParseFile.query.get(fid)
            p = ROOT / 'uploads' / 'doc_parse' / row.batch_id / f'{row.file_id}.{row.file_type}'
            print(f'\n=== {fid} ===')
            parsed = parse_single_file(
                str(p),
                ocr_enabled=True,
                tessdata_prefix=os.environ.get('TESSDATA_PREFIX', ''),
            )
            print('parse', parsed.get('engine'), 'ocr_len', len(parsed.get('ocr_text') or ''), 'err', (parsed.get('error') or '')[:100])
            if not parsed.get('ocr_text') and parsed.get('error'):
                continue
            res = resolve_template(
                templates,
                filename=row.original_name,
                ocr_text=parsed.get('ocr_text') or '',
                auto_match=True,
                cfg=app.config,
                llm_call_fn=None,
            )
            tpl = res.get('template') or {}
            print('match', tpl.get('template_code'), 'mode', get_extraction_mode(tpl), 'conf', res.get('confidence'))


if __name__ == '__main__':
    main()
