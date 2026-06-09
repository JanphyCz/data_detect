"""结构化结果表：按文件+字段同步抽取值与 AI 纠正值。"""

from datetime import datetime

from app.doc_structured_results import (
    _parse_dt,
    field_display_value,
    flatten_file_to_field_rows,
)
from app.models import DocAiReviewResult, DocParseFile, DocStructuredFieldResult, DocTemplate, db


def _latest_review_dict(file_id):
    row = (
        DocAiReviewResult.query.filter_by(file_id=file_id)
        .order_by(DocAiReviewResult.update_time.desc())
        .first()
    )
    return row.to_dict() if row else None


def sync_structured_field_results(file_id, *, review_dict=None, review_batch_id=''):
    """将单文件字段级结构化结果写入 doc_structured_field_result。"""
    file_row = DocParseFile.query.get(file_id)
    if not file_row:
        return 0

    tpl_dict = {}
    if file_row.template_id:
        tpl_row = DocTemplate.query.get(file_row.template_id)
        if tpl_row:
            tpl_dict = tpl_row.to_dict()

    if review_dict is None:
        review_dict = _latest_review_dict(file_id)
    if review_dict and not review_batch_id:
        review_batch_id = review_dict.get('review_batch_id') or ''

    field_rows = flatten_file_to_field_rows(file_row, tpl_dict=tpl_dict, review_dict=review_dict)
    if not field_rows:
        DocStructuredFieldResult.query.filter_by(file_id=file_id).delete(synchronize_session=False)
        db.session.commit()
        return 0

    parse_dt = _parse_dt(file_row.update_time or file_row.create_time)
    review_dt = _parse_dt(review_dict.get('update_time')) if isinstance(review_dict, dict) else None

    existing = {
        r.field_code: r
        for r in DocStructuredFieldResult.query.filter_by(file_id=file_id).all()
    }
    seen_codes = set()
    upsert_count = 0

    for row in field_rows:
        code = row.get('field_code')
        if not code:
            continue
        seen_codes.add(code)
        result_id = f'{file_id}:{code}'
        rec = existing.get(code)
        if rec is None:
            rec = DocStructuredFieldResult(result_id=result_id, file_id=file_id, field_code=code)
            db.session.add(rec)

        rec.batch_id = file_row.batch_id
        rec.file_name = row.get('file_name') or file_row.original_name
        rec.template_id = file_row.template_id
        rec.template_type = row.get('template_type') or ''
        rec.field_name = row.get('field_name') or code
        rec.field_group = row.get('field_group') or ''
        rec.extracted_value = row.get('field_value') or ''
        rec.corrected_value = row.get('corrected_value') or ''
        rec.display_value = field_display_value(row)
        rec.is_corrected = bool(row.get('is_corrected'))
        rec.review_status = row.get('review_status') or ''
        rec.issue_type = row.get('issue_type') or ''
        rec.field_confidence = row.get('field_confidence')
        rec.review_reason = row.get('review_reason') or ''
        rec.review_batch_id = review_batch_id or None
        rec.latest_parse_time = parse_dt
        rec.latest_review_time = review_dt
        upsert_count += 1

    for code, rec in existing.items():
        if code not in seen_codes:
            db.session.delete(rec)

    db.session.commit()
    return upsert_count
