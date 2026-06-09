# -*- coding: utf-8 -*-
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / '.env')

FID = 'DFIL-20260604-535345BE'
BID = 'DBAT-20260604-C07F19CA'


def main():
    from app import create_app
    from app.models import DocParseFile
    from app.doc_parse_engine import parse_single_file, _parse_office_file, _parse_with_markitdown, _parse_docx_python_docx

    app = create_app()
    with app.app_context():
        row = DocParseFile.query.get(FID)
        p = ROOT / 'uploads' / 'doc_parse' / BID / f'{FID}.docx'
        print('path', p, 'exists', p.is_file())
        print('db ocr_len', len(row.ocr_text or ''))
        print('db ocr preview', repr((row.ocr_text or '')[:500]))
        print('status', row.status, 'engine meta', (row.parse_meta_json or '')[:300])

        for name, fn in [
            ('markitdown', lambda: _parse_with_markitdown(str(p))),
            ('python-docx', lambda: _parse_docx_python_docx(str(p))),
            ('office_chain', lambda: _parse_office_file(str(p))),
            ('parse_single', lambda: parse_single_file(str(p), ocr_enabled=True)),
        ]:
            r = fn()
            t = r.get('ocr_text') or ''
            print(f'\n--- {name} engine={r.get("engine")} len={len(t)} err={(r.get("error") or "")[:80]}')
            print(' preview', repr(t[:400]))

        try:
            from docx import Document
            doc = Document(str(p))
            paras = [x.text for x in doc.paragraphs if (x.text or '').strip()]
            print('\n--- python-docx paragraphs', len(paras))
            for line in paras[:8]:
                print(' ', repr(line[:120]))
            print(' tables', len(doc.tables))
            for ti, table in enumerate(doc.tables[:2]):
                for row_cells in table.rows[:3]:
                    print('  row', [c.text[:40] for c in row_cells.cells])
        except Exception as exc:
            print('docx read err', exc)

        import zipfile
        with zipfile.ZipFile(str(p)) as zf:
            media = [n for n in zf.namelist() if n.startswith('word/media/')]
            print('\n--- zip media', len(media), media[:10])


if __name__ == '__main__':
    main()
