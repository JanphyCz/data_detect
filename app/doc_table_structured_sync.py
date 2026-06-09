"""附录表格结果同步到 doc_parse_table / doc_parse_table_row。"""

import json

from app.models import DocParseFile, DocParseTable, DocParseTableRow, db


def sync_table_results(file_id, tables_payload, *, generate_id_fn=None):
    """将 extract_tables 结果写入表级/行级存储。"""
    file_row = DocParseFile.query.get(file_id)
    if not file_row or not isinstance(tables_payload, dict):
        return 0

    tables = tables_payload.get('tables') or []
    DocParseTableRow.query.filter_by(file_id=file_id).delete(synchronize_session=False)
    DocParseTable.query.filter_by(file_id=file_id).delete(synchronize_session=False)

    upsert = 0
    for tbl in tables:
        if not isinstance(tbl, dict):
            continue
        table_id = str(tbl.get('table_id') or '').strip() or 'unknown'
        table_record_id = f'{file_id}:{table_id}'
        page_range = tbl.get('page_range') or []
        page_start = page_range[0] if page_range else None
        page_end = page_range[-1] if page_range else page_start
        rec = DocParseTable(
            table_record_id=table_record_id,
            file_id=file_id,
            batch_id=file_row.batch_id,
            table_id=table_id,
            title=str(tbl.get('title') or ''),
            row_count=int(tbl.get('row_count') or 0),
            page_start=page_start,
            page_end=page_end,
            extract_method=str(tbl.get('extract_method') or ''),
            review_status='',
            quality_json=json.dumps(tbl.get('quality') or {}, ensure_ascii=False),
        )
        db.session.add(rec)
        rows = tbl.get('rows') or []
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            row_record_id = f'{table_record_id}:{idx}'
            cells_json = json.dumps(row, ensure_ascii=False)
            db.session.add(
                DocParseTableRow(
                    row_record_id=row_record_id,
                    file_id=file_id,
                    table_record_id=table_record_id,
                    row_index=idx,
                    cells_json=cells_json,
                    extracted_cells_json=cells_json,
                    corrected_cells_json='{}',
                    is_corrected=False,
                    review_status='',
                    review_reason='',
                )
            )
        upsert += 1

    db.session.commit()
    return upsert
