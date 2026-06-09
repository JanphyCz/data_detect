"""结构化结果：字段级展平、筛选与导出。"""

import json
from datetime import datetime

from sqlalchemy import or_

from app.doc_template_presets import normalize_template_schema, template_display_label
from app.models import DocParseFile, DocTemplate

FIELD_GROUP_LABELS = {'common': '通用', 'specific': '专项', 'table': '附录数据元'}
FIELD_GROUP_COMMON = '通用'
FIELD_GROUP_SPECIFIC = '专项'
FIELD_GROUP_TABLE = '附录数据元'

# 归入「通用字段」的业务列（展示优先 AI 纠正值）
COMMON_FIELD_CODES = ('_template_match', 'doc_number', 'project_code', 'project_name', 'approval_date')
COMMON_FIELD_ORDER = {
    '_template_match': 0,
    'doc_number': 1,
    'project_code': 2,
    'project_name': 3,
    'approval_date': 4,
}
COMMON_FIELD_NAMES = {
    '_template_match': '匹配模板类型',
    'doc_number': '批复文号',
    'project_code': '项目代码',
    'project_name': '项目名称',
    'approval_date': '批复日期',
}

# 筛选仍按 field_code 匹配
FILE_FILTER_CODES = ('doc_number', 'project_code', 'project_name', 'approval_date')


def _safe_str(value):
    if value is None:
        return ''
    return str(value).strip()


def _parse_extracted(raw_json):
    if not raw_json:
        return {}, []
    try:
        raw = json.loads(raw_json) if isinstance(raw_json, str) else raw_json
    except Exception:
        return {}, []
    if not isinstance(raw, dict):
        return {}, []

    fields = raw.get('fields') if isinstance(raw.get('fields'), dict) else {}
    if not fields:
        grouped = raw.get('fields_grouped') or {}
        if isinstance(grouped, dict):
            for part in (grouped.get('common') or {}, grouped.get('specific') or {}):
                if isinstance(part, dict):
                    fields.update(part)
    details = raw.get('field_details') if isinstance(raw.get('field_details'), list) else []
    return fields, details


def _field_meta_map(schema_def):
    schema = normalize_template_schema(schema_def)
    meta = {}
    for item in schema.get('fields') or []:
        if not isinstance(item, dict) or not item.get('code'):
            continue
        code = item['code']
        meta[code] = {
            'field_name': item.get('name') or item.get('label') or code,
            'field_group': FIELD_GROUP_LABELS.get(item.get('group'), item.get('group') or ''),
        }
    if int(schema.get('schema_version') or 1) >= 2:
        for group_key, label in FIELD_GROUP_LABELS.items():
            group = schema.get(group_key)
            if not isinstance(group, dict):
                continue
            for code, gmeta in group.items():
                if code in meta or not isinstance(gmeta, dict):
                    continue
                meta[code] = {
                    'field_name': gmeta.get('label') or code,
                    'field_group': label,
                }
    return meta


def _review_field_map(review_dict):
    out = {}
    if not review_dict:
        return out
    for fr in review_dict.get('field_reviews') or []:
        if not isinstance(fr, dict):
            continue
        code = fr.get('code')
        if code:
            out[code] = fr
    return out


def _build_template_match_row(
    file_row,
    *,
    original_template_type,
    corrected_template_type,
    review_by_code,
    review_tpl,
    review_dict,
    batch_id,
    file_attrs,
    latest_parse_time,
    latest_review_time,
    template_name,
    template_id,
):
    tpl_fr = review_by_code.get('_template_match') or {}
    corr_val = _safe_str(tpl_fr.get('corrected_value'))
    if not corr_val:
        corr_val = _safe_str(corrected_template_type)
    is_corrected = bool(tpl_fr.get('is_corrected'))
    if not is_corrected and corr_val and corr_val != _safe_str(original_template_type):
        is_corrected = True
    if isinstance(review_tpl, dict) and review_tpl.get('is_corrected') and not is_corrected:
        is_corrected = True
    return {
        'row_id': f'{file_row.file_id}:_template_match',
        'file_id': file_row.file_id,
        'batch_id': batch_id,
        'file_name': file_row.original_name,
        'file_status': file_row.status,
        'template_id': template_id,
        'template_type': corrected_template_type if is_corrected and corr_val else original_template_type,
        'original_template_type': original_template_type,
        'corrected_template_type': corrected_template_type,
        'template_name': template_name,
        'field_group': FIELD_GROUP_COMMON,
        'field_code': '_template_match',
        'field_name': COMMON_FIELD_NAMES['_template_match'],
        'field_value': _safe_str(original_template_type),
        'doc_number': file_attrs.get('doc_number', ''),
        'project_code': file_attrs.get('project_code', ''),
        'project_name': file_attrs.get('project_name', ''),
        'approval_date': file_attrs.get('approval_date', ''),
        'review_status': (
            _safe_str(tpl_fr.get('field_status'))
            or (_safe_str(review_dict.get('overall_status')) if review_dict else '')
        ),
        'field_confidence': tpl_fr.get('confidence'),
        'is_corrected': is_corrected,
        'corrected_value': corr_val,
        'review_reason': _safe_str(tpl_fr.get('reason')),
        'issue_type': _safe_str(tpl_fr.get('issue_type')),
        'latest_parse_time': latest_parse_time,
        'latest_review_time': latest_review_time,
    }


def _column_label(col_code: str, aliases: dict) -> str:
    names = aliases.get(col_code) if isinstance(aliases, dict) else None
    if names and isinstance(names, list) and names[0]:
        return _safe_str(names[0])
    return col_code


def flatten_table_rows_to_field_rows(file_row, *, tpl_dict=None, review_dict=None):
    """将附录表行展平为字段级记录（供结构化结果与复核展示）。"""
    from app.doc_template_presets import get_extraction_mode, get_table_column_config
    from app.models import DocParseTable, DocParseTableRow

    tpl_dict = tpl_dict or {}
    if get_extraction_mode(tpl_dict) != 'table_registry':
        return []

    col_cfg = get_table_column_config(tpl_dict)
    canonical = col_cfg.get('canonical') or []
    aliases = col_cfg.get('aliases') or {}

    template_type = template_display_label(tpl_dict) if tpl_dict else '未匹配'
    template_name = _safe_str(tpl_dict.get('template_name')) or template_type
    latest_parse_time = _format_dt_display(
        getattr(file_row, 'update_time', None) or getattr(file_row, 'create_time', None)
    )
    latest_review_time = (
        _format_dt_display(review_dict.get('update_time')) if isinstance(review_dict, dict) else ''
    )
    overall_st = (
        _safe_str(review_dict.get('overall_status')) if isinstance(review_dict, dict) else ''
    )

    rows_out = []
    tables = (
        DocParseTable.query.filter_by(file_id=file_row.file_id)
        .order_by(DocParseTable.table_id.asc())
        .all()
    )
    for tbl in tables:
        table_rows = (
            DocParseTableRow.query.filter_by(table_record_id=tbl.table_record_id)
            .order_by(DocParseTableRow.row_index.asc())
            .all()
        )
        tbl_title = _safe_str(tbl.title) or tbl.table_id
        for row_orm in table_rows:
            cell = row_orm.to_dict()
            extracted = cell.get('extracted_cells') or {}
            corrected = cell.get('corrected_cells') or {}
            if isinstance(extracted, str):
                try:
                    extracted = json.loads(extracted)
                except Exception:
                    extracted = {}
            if isinstance(corrected, str):
                try:
                    corrected = json.loads(corrected)
                except Exception:
                    corrected = {}
            row_idx = int(row_orm.row_index or 0)
            row_st = _safe_str(row_orm.review_status) or overall_st
            row_reason = _safe_str(row_orm.review_reason)
            for col in canonical:
                ext_val = _safe_str(extracted.get(col))
                corr_val = _safe_str(corrected.get(col))
                if not ext_val and not corr_val:
                    continue
                col_label = _column_label(col, aliases)
                code = f'table:{tbl.table_id}:{row_idx}:{col}'
                cell_corrected = bool(corr_val and corr_val != ext_val)
                rows_out.append({
                    'row_id': f'{file_row.file_id}:{code}',
                    'file_id': file_row.file_id,
                    'batch_id': file_row.batch_id,
                    'file_name': file_row.original_name,
                    'file_status': file_row.status,
                    'template_id': file_row.template_id,
                    'template_type': template_type,
                    'original_template_type': template_type,
                    'corrected_template_type': template_type,
                    'template_name': template_name,
                    'field_group': FIELD_GROUP_TABLE,
                    'field_code': code,
                    'field_name': f'{tbl_title} 第{row_idx + 1}行 {col_label}',
                    'field_value': ext_val,
                    'corrected_value': corr_val,
                    'review_status': row_st,
                    'field_confidence': review_dict.get('overall_confidence') if isinstance(review_dict, dict) else None,
                    'is_corrected': cell_corrected,
                    'review_reason': row_reason,
                    'issue_type': 'table_cell_review' if row_st in ('WARN', 'FAIL') else 'ok',
                    'latest_parse_time': latest_parse_time,
                    'latest_review_time': latest_review_time,
                })
    return rows_out


def flatten_file_to_field_rows(file_row, *, tpl_dict=None, review_dict=None):
    """将单个解析文件展平为字段级记录列表。"""
    tpl_dict = tpl_dict or {}
    table_rows = flatten_table_rows_to_field_rows(file_row, tpl_dict=tpl_dict, review_dict=review_dict)
    fields, details = _parse_extracted(file_row.extracted_fields_json)
    if not fields and not table_rows and not tpl_dict and not file_row.template_id:
        return []
    if not fields:
        fields = {}

    meta_map = _field_meta_map(tpl_dict.get('field_schema'))
    detail_map = {}
    for d in details:
        if isinstance(d, dict) and d.get('code'):
            detail_map[d['code']] = d

    template_type = template_display_label(tpl_dict) if tpl_dict else ''
    if not template_type:
        template_type = '未匹配'
    template_name = _safe_str(tpl_dict.get('template_name')) or template_type
    review_tpl = review_dict.get('template_review') if isinstance(review_dict, dict) else {}
    original_template_type = template_type
    corrected_template_type = original_template_type
    if isinstance(review_tpl, dict):
        corrected_template_type = _safe_str(
            review_tpl.get('corrected_template_type') or review_tpl.get('corrected_value')
        ) or original_template_type
        if review_tpl.get('is_corrected') and corrected_template_type:
            template_type = corrected_template_type
    file_attrs = {code: _safe_str(fields.get(code)) for code in FILE_FILTER_CODES}
    review_by_code = _review_field_map(review_dict)
    latest_parse_time = _format_dt_display(
        getattr(file_row, 'update_time', None) or getattr(file_row, 'create_time', None)
    )
    latest_review_time = (
        _format_dt_display(review_dict.get('update_time')) if isinstance(review_dict, dict) else ''
    )

    rows = [_build_template_match_row(
        file_row,
        original_template_type=original_template_type,
        corrected_template_type=corrected_template_type,
        review_by_code=review_by_code,
        review_tpl=review_tpl,
        review_dict=review_dict,
        batch_id=file_row.batch_id,
        file_attrs=file_attrs,
        latest_parse_time=latest_parse_time,
        latest_review_time=latest_review_time,
        template_name=template_name,
        template_id=file_row.template_id,
    )]

    for code, value in fields.items():
        if code == '_template_match':
            continue
        meta = meta_map.get(code) or {}
        detail = detail_map.get(code) or {}
        fr = review_by_code.get(code) or {}
        conf = fr.get('confidence')
        field_group = meta.get('field_group') or detail.get('group') or ''
        if code in COMMON_FIELD_CODES or code in FILE_FILTER_CODES:
            field_group = FIELD_GROUP_COMMON
        rows.append({
            'row_id': f'{file_row.file_id}:{code}',
            'file_id': file_row.file_id,
            'batch_id': file_row.batch_id,
            'file_name': file_row.original_name,
            'file_status': file_row.status,
            'template_id': file_row.template_id,
            'template_type': template_type,
            'original_template_type': original_template_type,
            'corrected_template_type': corrected_template_type,
            'template_name': template_name,
            'field_group': field_group,
            'field_code': code,
            'field_name': (
                _safe_str(fr.get('name'))
                or meta.get('field_name')
                or detail.get('name')
                or code
            ),
            'field_value': _safe_str(value),
            'doc_number': file_attrs.get('doc_number', ''),
            'project_code': file_attrs.get('project_code', ''),
            'project_name': file_attrs.get('project_name', ''),
            'approval_date': file_attrs.get('approval_date', ''),
            'review_status': (
                _safe_str(fr.get('field_status'))
                or (_safe_str(review_dict.get('overall_status')) if review_dict else '')
            ),
            'field_confidence': conf,
            'is_corrected': bool(fr.get('is_corrected')),
            'corrected_value': _safe_str(fr.get('corrected_value')),
            'review_reason': _safe_str(fr.get('reason')),
            'issue_type': _safe_str(fr.get('issue_type')),
            'latest_parse_time': latest_parse_time,
            'latest_review_time': latest_review_time,
        })
    if table_rows:
        rows.extend(table_rows)
    return rows


def field_display_value(row):
    """展示/导出用：未纠正取抽取值，已纠正取 AI 纠正值。"""
    extracted = _safe_str(row.get('field_value'))
    corrected = _safe_str(row.get('corrected_value'))
    if row.get('is_corrected') and corrected:
        return corrected
    return extracted


field_result_value_for_export = field_display_value

FIELD_GROUP_SORT = {
    '通用': 0, '附录数据元': 1, '专项': 2,
    'common': 0, 'table': 1, 'specific': 2,
}
REVIEW_STATUS_RANK = {'FAIL': 3, 'WARN': 2, 'PASS': 1}


def _field_column_key(field_group, field_code):
    return f'{field_group or ""}|{field_code or ""}'


def _aggregate_review_status(statuses):
    best = ''
    best_rank = 0
    for st in statuses:
        text = _safe_str(st).upper()
        if not text:
            continue
        rank = REVIEW_STATUS_RANK.get(text, 0)
        if rank > best_rank:
            best_rank = rank
            best = text
    return best


def _field_cell_title(row):
    parts = []
    ext = _safe_str(row.get('field_value'))
    corr = _safe_str(row.get('corrected_value'))
    if ext:
        parts.append(f'抽取:{ext}')
    if row.get('is_corrected') and corr and corr != ext:
        parts.append(f'纠正:{corr}')
    elif row.get('is_corrected'):
        parts.append('AI已纠正')
    st = _safe_str(row.get('review_status'))
    if st:
        parts.append(f'复核:{st}')
    issue = _safe_str(row.get('issue_type'))
    if issue and issue not in ('ok', 'table_cell_review', 'table_review'):
        parts.append(f'问题:{issue}')
    conf = row.get('field_confidence')
    if conf is not None and conf != '':
        try:
            n = float(conf)
            pct = (n * 100 if n <= 1 else n)
            parts.append(f'置信度:{pct:.0f}%')
        except (TypeError, ValueError):
            pass
    reason = _safe_str(row.get('review_reason'))
    if reason:
        parts.append(reason)
    return '；'.join(parts)


def pivot_field_rows_to_files(field_rows):
    """字段级行转文件级宽表：通用/专项分组列，值为复核后最终值。"""
    columns_index = {}
    files_map = {}

    for row in field_rows or []:
        code = row.get('field_code')
        if not code:
            continue
        fg = _safe_str(row.get('field_group'))
        if code in COMMON_FIELD_CODES or code in FILE_FILTER_CODES:
            fg = FIELD_GROUP_COMMON
        elif fg in ('common',):
            fg = FIELD_GROUP_COMMON
        elif fg in ('specific',):
            fg = FIELD_GROUP_SPECIFIC
        elif fg in ('table', FIELD_GROUP_TABLE, '附录数据元'):
            fg = FIELD_GROUP_TABLE
        fn = _safe_str(row.get('field_name')) or COMMON_FIELD_NAMES.get(code) or code
        key = _field_column_key(fg, code)
        if key not in columns_index:
            sort_group = FIELD_GROUP_SORT.get(fg, 99)
            sort_order = COMMON_FIELD_ORDER.get(code, 1000)
            columns_index[key] = {
                'key': key,
                'field_group': fg,
                'field_name': fn,
                'field_code': code,
                'sort_group': sort_group,
                'sort_order': sort_order,
            }

        fid = row.get('file_id')
        if not fid:
            continue
        if fid not in files_map:
            files_map[fid] = {
                'file_id': fid,
                'batch_id': row.get('batch_id'),
                'file_name': row.get('file_name'),
                'file_status': row.get('file_status'),
                'template_id': row.get('template_id'),
                'template_name': row.get('template_name'),
                'latest_parse_time': row.get('latest_parse_time'),
                'latest_review_time': row.get('latest_review_time'),
                'field_values': {},
                'field_titles': {},
                '_review_statuses': [],
            }
        frec = files_map[fid]
        display = field_display_value(row)
        frec['field_values'][key] = display
        title = _field_cell_title(row)
        if title:
            frec['field_titles'][key] = title
        st = _safe_str(row.get('review_status'))
        if st:
            frec['_review_statuses'].append(st)

    field_columns = sorted(
        columns_index.values(),
        key=lambda c: (
            c.get('sort_group', 99),
            c.get('sort_order', 1000),
            c.get('field_name') or '',
            c.get('field_code') or '',
        ),
    )
    field_column_groups = build_field_column_groups(field_columns)
    files = []
    for frec in files_map.values():
        frec['overall_review_status'] = _aggregate_review_status(frec.pop('_review_statuses', []))
        files.append(frec)
    files.sort(key=lambda x: x.get('latest_parse_time') or '', reverse=True)
    return files, field_columns, field_column_groups


def build_field_column_groups(field_columns):
    common = []
    table_cols = []
    specific = []
    for col in field_columns or []:
        fg = col.get('field_group') or ''
        if fg == FIELD_GROUP_COMMON or col.get('sort_group') == 0:
            common.append(col)
        elif fg == FIELD_GROUP_TABLE or col.get('sort_group') == 1:
            table_cols.append(col)
        else:
            specific.append(col)
    groups = []
    if common:
        groups.append({
            'group_key': 'common',
            'group_label': '通用字段',
            'columns': common,
        })
    if table_cols:
        groups.append({
            'group_key': 'table',
            'group_label': FIELD_GROUP_TABLE,
            'columns': table_cols,
        })
    if specific:
        groups.append({
            'group_key': 'specific',
            'group_label': '专项字段',
            'columns': specific,
        })
    return groups


def file_matches_field_keyword(file_rec, field_keyword=''):
    keyword = _safe_str(field_keyword)
    if not keyword:
        return True
    parts = [
        file_rec.get('file_name'),
    ]
    for val in (file_rec.get('field_values') or {}).values():
        parts.append(val)
    return _text_match(' '.join(_safe_str(p) for p in parts if p is not None), keyword)


def _filter_field_rows_by_file_scope(field_rows, *, field_keyword='', field_code=''):
    """按字段关键词/code 命中文件后，保留该文件全部字段行供宽表展开。"""
    matching_ids = None
    if field_keyword:
        matching_ids = {
            r['file_id']
            for r in field_rows
            if row_matches_query(r, field_keyword=field_keyword, field_code=field_code)
        }
    elif field_code:
        matching_ids = {r['file_id'] for r in field_rows if r.get('field_code') == field_code}
    if matching_ids is not None:
        return [r for r in field_rows if r['file_id'] in matching_ids]
    return field_rows


def query_structured_file_rows(
    db_session,
    *,
    batch_id='',
    template_id='',
    template_category='',
    filename_keyword='',
    file_status='SUCCESS',
    doc_number='',
    project_code='',
    project_name='',
    approval_date='',
    field_keyword='',
    field_code='',
    latest_reviews_fn=None,
    max_files=2000,
):
    """查询并返回文件级宽表行（全量，由调用方分页）及动态列定义。"""
    params = dict(
        batch_id=batch_id,
        template_id=template_id,
        template_category=template_category,
        filename_keyword=filename_keyword,
        file_status=file_status,
        doc_number=doc_number,
        project_code=project_code,
        project_name=project_name,
        approval_date=approval_date,
        field_keyword='',
        field_code=field_code,
        latest_reviews_fn=latest_reviews_fn,
        max_files=max_files,
    )
    all_field_rows = query_structured_field_rows(db_session, **params)
    all_field_rows = _filter_field_rows_by_file_scope(
        all_field_rows, field_keyword=field_keyword, field_code=field_code,
    )
    files, field_columns, field_column_groups = pivot_field_rows_to_files(all_field_rows)
    return files, field_columns, field_column_groups


def summarize_file_rows(files, *, field_row_count=0, corrected_field_count=0):
    file_ids = {f['file_id'] for f in files}
    reviewed = {
        f['file_id'] for f in files
        if _safe_str(f.get('overall_review_status'))
    }
    return {
        'file_count': len(file_ids),
        'field_rows': field_row_count,
        'reviewed_file_count': len(reviewed),
        'corrected_field_count': corrected_field_count,
    }


def summarize_from_field_rows(field_rows):
    files, _, _ = pivot_field_rows_to_files(field_rows)
    corrected = sum(1 for r in field_rows if r.get('is_corrected'))
    return summarize_file_rows(files, field_row_count=len(field_rows), corrected_field_count=corrected)


def _format_dt_display(value):
    dt = _parse_dt(value)
    if dt:
        return dt.strftime('%Y-%m-%d %H:%M:%S')
    return _safe_str(value)


def _parse_dt(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    text = _safe_str(value)
    if not text:
        return None
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.strptime(text[:19], fmt)
        except Exception:
            continue
    return None


def _file_effective_activity_time(file_row, review_dict=None):
    """取解析更新时间与最新复核时间的较大值，用于同文件名去重。"""
    candidates = []
    for attr in ('update_time', 'create_time'):
        dt = _parse_dt(getattr(file_row, attr, None))
        if dt:
            candidates.append(dt)
    if isinstance(review_dict, dict):
        dt = _parse_dt(review_dict.get('update_time'))
        if dt:
            candidates.append(dt)
    return max(candidates) if candidates else datetime.min


def _dedupe_files_by_latest_activity(files, reviews_map):
    """同一 original_name 仅保留解析/复核综合时间最新的一条文件记录。"""
    winners = {}
    for file_row in files:
        key = _safe_str(file_row.original_name) or file_row.file_id
        review = reviews_map.get(file_row.file_id) if reviews_map else None
        activity = _file_effective_activity_time(file_row, review)
        prev = winners.get(key)
        if prev is None or activity > prev[0]:
            winners[key] = (activity, file_row)
    return [item[1] for item in winners.values()]


def _text_match(haystack, needle):
    needle = _safe_str(needle)
    if not needle:
        return True
    return needle.lower() in _safe_str(haystack).lower()


def file_matches_business_filters(fields, *, doc_number='', project_code='', project_name='', approval_date=''):
    if doc_number and not _text_match(fields.get('doc_number'), doc_number):
        return False
    if project_code and not _text_match(fields.get('project_code'), project_code):
        return False
    if project_name and not _text_match(fields.get('project_name'), project_name):
        return False
    if approval_date and not _text_match(fields.get('approval_date'), approval_date):
        return False
    return True


def row_matches_query(row, *, field_keyword='', field_code=''):
    if field_code and row.get('field_code') != field_code:
        return False
    if field_keyword:
        display = field_display_value(row)
        blob = (
            f"{row.get('field_name')} {row.get('field_value')} {row.get('corrected_value')} "
            f"{display} {row.get('field_code')}"
        )
        if not _text_match(blob, field_keyword):
            return False
    return True


def query_structured_field_rows(
    db_session,
    *,
    batch_id='',
    template_id='',
    template_category='',
    filename_keyword='',
    file_status='SUCCESS',
    doc_number='',
    project_code='',
    project_name='',
    approval_date='',
    field_keyword='',
    field_code='',
    latest_reviews_fn=None,
    max_files=2000,
):
    """查询并返回全部匹配的字段级行（由调用方分页）。"""
    query = db_session.query(DocParseFile)
    if file_status:
        query = query.filter(DocParseFile.status == file_status.upper())
    if batch_id:
        query = query.filter(DocParseFile.batch_id == batch_id)
    if template_id:
        query = query.filter(DocParseFile.template_id == template_id)
    if filename_keyword:
        query = query.filter(DocParseFile.original_name.ilike(f'%{filename_keyword}%'))

    if template_category:
        tpl_ids = [
            t.template_id for t in db_session.query(DocTemplate).filter(
                or_(
                    DocTemplate.category.ilike(f'%{template_category}%'),
                    DocTemplate.template_name.ilike(f'%{template_category}%'),
                )
            ).all()
        ]
        if not tpl_ids:
            return []
        query = query.filter(DocParseFile.template_id.in_(tpl_ids))

    files = query.order_by(DocParseFile.update_time.desc()).limit(max_files).all()
    if not files:
        return []

    tpl_ids = {f.template_id for f in files if f.template_id}
    templates_by_id = {}
    if tpl_ids:
        for t in db_session.query(DocTemplate).filter(DocTemplate.template_id.in_(list(tpl_ids))).all():
            templates_by_id[t.template_id] = t.to_dict()

    file_ids = [f.file_id for f in files]
    reviews_map = latest_reviews_fn(file_ids) if latest_reviews_fn else {}
    files = _dedupe_files_by_latest_activity(files, reviews_map)

    all_rows = []
    for f in files:
        fields, _ = _parse_extracted(f.extracted_fields_json)
        if not fields and not f.template_id:
            continue
        tpl = templates_by_id.get(f.template_id) or {}
        review = reviews_map.get(f.file_id)
        file_field_rows = flatten_file_to_field_rows(f, tpl_dict=tpl, review_dict=review)
        display_map = {r['field_code']: field_display_value(r) for r in file_field_rows}
        if not file_matches_business_filters(
            display_map,
            doc_number=doc_number,
            project_code=project_code,
            project_name=project_name,
            approval_date=approval_date,
        ):
            continue
        for row in file_field_rows:
            if row_matches_query(row, field_keyword=field_keyword, field_code=field_code):
                all_rows.append(row)
    return all_rows


def summarize_field_rows(rows):
    file_ids = {r['file_id'] for r in rows}
    reviewed_files = {r['file_id'] for r in rows if r.get('review_status')}
    corrected = sum(1 for r in rows if r.get('is_corrected'))
    return {
        'field_rows': len(rows),
        'file_count': len(file_ids),
        'reviewed_file_count': len(reviewed_files),
        'corrected_field_count': corrected,
    }


SUMMARY_FIELD_CODES = (
    '_template_match', 'doc_number', 'project_code', 'project_name', 'approval_date',
)


def build_schema_field_columns(template_dict):
    """按模板 Schema 生成稳定列定义（非数据并集）。"""
    schema = normalize_template_schema((template_dict or {}).get('field_schema') or {})
    meta_map = _field_meta_map(schema)
    columns = [{
        'key': _field_column_key(FIELD_GROUP_COMMON, '_template_match'),
        'field_group': FIELD_GROUP_COMMON,
        'field_name': COMMON_FIELD_NAMES['_template_match'],
        'field_code': '_template_match',
        'sort_group': 0,
        'sort_order': COMMON_FIELD_ORDER['_template_match'],
    }]
    seen = {'_template_match'}

    if int(schema.get('schema_version') or 1) >= 2:
        for group_key, default_fg in (('common', FIELD_GROUP_COMMON), ('specific', FIELD_GROUP_SPECIFIC)):
            group = schema.get(group_key)
            if not isinstance(group, dict):
                continue
            for idx, code in enumerate(group.keys()):
                if code in seen:
                    continue
                seen.add(code)
                meta = meta_map.get(code) or {}
                fg = FIELD_GROUP_COMMON if code in COMMON_FIELD_CODES or code in FILE_FILTER_CODES else default_fg
                columns.append({
                    'key': _field_column_key(fg, code),
                    'field_group': fg,
                    'field_name': meta.get('field_name') or COMMON_FIELD_NAMES.get(code) or code,
                    'field_code': code,
                    'sort_group': FIELD_GROUP_SORT.get(fg, 99),
                    'sort_order': COMMON_FIELD_ORDER.get(code, 1000 + idx),
                })
    else:
        for idx, item in enumerate(schema.get('fields') or []):
            if not isinstance(item, dict):
                continue
            code = item.get('code')
            if not code or code in seen:
                continue
            seen.add(code)
            fg = FIELD_GROUP_LABELS.get(item.get('group'), item.get('group') or FIELD_GROUP_SPECIFIC)
            if code in COMMON_FIELD_CODES or code in FILE_FILTER_CODES:
                fg = FIELD_GROUP_COMMON
            columns.append({
                'key': _field_column_key(fg, code),
                'field_group': fg,
                'field_name': item.get('name') or item.get('label') or code,
                'field_code': code,
                'sort_group': FIELD_GROUP_SORT.get(fg, 99),
                'sort_order': COMMON_FIELD_ORDER.get(code, 1000 + idx),
            })

    columns.sort(key=lambda c: (
        c.get('sort_group', 99),
        c.get('sort_order', 1000),
        c.get('field_name') or '',
        c.get('field_code') or '',
    ))
    return columns, build_field_column_groups(columns)


def pivot_field_rows_to_files_with_schema(field_rows, schema_columns):
    """按固定 Schema 列 pivot，忽略未定义字段。"""
    schema_keys = {c['key'] for c in (schema_columns or [])}
    columns_index = {c['key']: c for c in (schema_columns or [])}
    files_map = {}

    for row in field_rows or []:
        code = row.get('field_code')
        if not code:
            continue
        fg = _safe_str(row.get('field_group'))
        if code in COMMON_FIELD_CODES or code in FILE_FILTER_CODES:
            fg = FIELD_GROUP_COMMON
        elif fg in ('common',):
            fg = FIELD_GROUP_COMMON
        elif fg in ('specific',):
            fg = FIELD_GROUP_SPECIFIC
        elif fg in ('table', FIELD_GROUP_TABLE, '附录数据元'):
            fg = FIELD_GROUP_TABLE
        key = _field_column_key(fg, code)
        if key not in schema_keys:
            continue

        fid = row.get('file_id')
        if not fid:
            continue
        if fid not in files_map:
            files_map[fid] = {
                'file_id': fid,
                'batch_id': row.get('batch_id'),
                'file_name': row.get('file_name'),
                'file_status': row.get('file_status'),
                'template_id': row.get('template_id'),
                'template_name': row.get('template_name'),
                'latest_parse_time': row.get('latest_parse_time'),
                'latest_review_time': row.get('latest_review_time'),
                'field_values': {},
                'field_titles': {},
                '_review_statuses': [],
            }
        frec = files_map[fid]
        display = field_display_value(row)
        frec['field_values'][key] = display
        title = _field_cell_title(row)
        if title:
            frec['field_titles'][key] = title
        st = _safe_str(row.get('review_status'))
        if st:
            frec['_review_statuses'].append(st)

    field_columns = sorted(
        columns_index.values(),
        key=lambda c: (
            c.get('sort_group', 99),
            c.get('sort_order', 1000),
            c.get('field_name') or '',
            c.get('field_code') or '',
        ),
    )
    field_column_groups = build_field_column_groups(field_columns)
    files = []
    for frec in files_map.values():
        frec['overall_review_status'] = _aggregate_review_status(frec.pop('_review_statuses', []))
        for col in field_columns:
            frec['field_values'].setdefault(col['key'], '')
        files.append(frec)
    files.sort(key=lambda x: x.get('latest_parse_time') or '', reverse=True)
    return files, field_columns, field_column_groups


def _structured_orm_to_field_row(rec):
    return {
        'row_id': rec.result_id,
        'file_id': rec.file_id,
        'batch_id': rec.batch_id,
        'file_name': rec.file_name,
        'template_id': rec.template_id,
        'template_type': rec.template_type or '',
        'field_group': rec.field_group or '',
        'field_code': rec.field_code,
        'field_name': rec.field_name or rec.field_code,
        'field_value': rec.extracted_value or '',
        'corrected_value': rec.corrected_value or '',
        'is_corrected': bool(rec.is_corrected),
        'review_status': rec.review_status or '',
        'issue_type': rec.issue_type or '',
        'field_confidence': rec.field_confidence,
        'review_reason': rec.review_reason or '',
        'latest_parse_time': _format_dt_display(rec.latest_parse_time),
        'latest_review_time': _format_dt_display(rec.latest_review_time),
    }


def _load_structured_rows_by_file(db_session, file_ids):
    if not file_ids:
        return {}
    from app.models import DocStructuredFieldResult

    rows = (
        db_session.query(DocStructuredFieldResult)
        .filter(DocStructuredFieldResult.file_id.in_(list(file_ids)))
        .all()
    )
    by_file = {}
    for rec in rows:
        by_file.setdefault(rec.file_id, []).append(_structured_orm_to_field_row(rec))
    return by_file


def _load_field_rows_for_files(db_session, files, *, templates_by_id, reviews_map):
    """优先读 doc_structured_field_result，缺失时回退 flatten。"""
    file_ids = [f.file_id for f in files]
    structured_by_file = _load_structured_rows_by_file(db_session, file_ids)
    all_rows = []
    for file_row in files:
        cached = structured_by_file.get(file_row.file_id)
        if cached:
            for row in cached:
                row.setdefault('file_status', file_row.status)
                row.setdefault('template_name', (templates_by_id.get(file_row.template_id) or {}).get('template_name', ''))
            all_rows.extend(cached)
            continue
        tpl = templates_by_id.get(file_row.template_id) or {}
        review = reviews_map.get(file_row.file_id)
        all_rows.extend(flatten_file_to_field_rows(file_row, tpl_dict=tpl, review_dict=review))
    return all_rows


def _build_parse_file_query(db_session, *, batch_id='', template_id='', template_category='',
                            filename_keyword='', file_status='SUCCESS'):
    from app.models import DocParseFile, DocTemplate

    query = db_session.query(DocParseFile)
    if file_status:
        query = query.filter(DocParseFile.status == file_status.upper())
    if batch_id:
        query = query.filter(DocParseFile.batch_id == batch_id)
    if template_id:
        query = query.filter(DocParseFile.template_id == template_id)
    if filename_keyword:
        query = query.filter(DocParseFile.original_name.ilike(f'%{filename_keyword}%'))
    if template_category:
        tpl_ids = [
            t.template_id for t in db_session.query(DocTemplate).filter(
                or_(
                    DocTemplate.category.ilike(f'%{template_category}%'),
                    DocTemplate.template_name.ilike(f'%{template_category}%'),
                )
            ).all()
        ]
        if not tpl_ids:
            return None
        query = query.filter(DocParseFile.template_id.in_(tpl_ids))
    return query.order_by(DocParseFile.update_time.desc())


def _file_ids_from_structured_filters(db_session, *, doc_number='', project_code='',
                                      project_name='', approval_date='', field_keyword=''):
    """通过 doc_structured_field_result 筛选 file_id（DB 侧）。"""
    from app.models import DocStructuredFieldResult

    file_ids = None
    code_filters = (
        ('doc_number', doc_number),
        ('project_code', project_code),
        ('project_name', project_name),
        ('approval_date', approval_date),
    )
    for code, val in code_filters:
        needle = _safe_str(val)
        if not needle:
            continue
        ids = {
            r[0] for r in db_session.query(DocStructuredFieldResult.file_id).filter(
                DocStructuredFieldResult.field_code == code,
                DocStructuredFieldResult.display_value.ilike(f'%{needle}%'),
            ).all()
        }
        file_ids = ids if file_ids is None else (file_ids & ids)

    keyword = _safe_str(field_keyword)
    if keyword:
        ids = {
            r[0] for r in db_session.query(DocStructuredFieldResult.file_id).filter(
                or_(
                    DocStructuredFieldResult.field_name.ilike(f'%{keyword}%'),
                    DocStructuredFieldResult.display_value.ilike(f'%{keyword}%'),
                    DocStructuredFieldResult.extracted_value.ilike(f'%{keyword}%'),
                    DocStructuredFieldResult.corrected_value.ilike(f'%{keyword}%'),
                    DocStructuredFieldResult.field_code.ilike(f'%{keyword}%'),
                )
            ).all()
        }
        file_ids = ids if file_ids is None else (file_ids & ids)
    return file_ids


def _collect_matching_files(db_session, *, latest_reviews_fn=None, max_files=2000, **params):
    from app.models import DocParseFile

    query = _build_parse_file_query(
        db_session,
        batch_id=params.get('batch_id') or '',
        template_id=params.get('template_id') or '',
        template_category=params.get('template_category') or '',
        filename_keyword=params.get('filename_keyword') or '',
        file_status=params.get('file_status') or '',
    )
    if query is None:
        return [], {}, {}

    structured_ids = _file_ids_from_structured_filters(
        db_session,
        doc_number=params.get('doc_number') or '',
        project_code=params.get('project_code') or '',
        project_name=params.get('project_name') or '',
        approval_date=params.get('approval_date') or '',
        field_keyword=params.get('field_keyword') or '',
    )
    if structured_ids is not None:
        if not structured_ids:
            has_structured_filters = any([
                params.get('doc_number'), params.get('project_code'),
                params.get('project_name'), params.get('approval_date'),
                params.get('field_keyword'),
            ])
            if has_structured_filters:
                from app.models import DocStructuredFieldResult
                if db_session.query(DocStructuredFieldResult).count() == 0:
                    structured_ids = None
                else:
                    return [], {}, {}
            else:
                return [], {}, {}
        if structured_ids is not None:
            query = query.filter(DocParseFile.file_id.in_(list(structured_ids)))

    files = query.limit(max_files).all()
    if not files:
        return [], {}, {}

    tpl_ids = {f.template_id for f in files if f.template_id}
    templates_by_id = {}
    if tpl_ids:
        from app.models import DocTemplate
        for t in db_session.query(DocTemplate).filter(DocTemplate.template_id.in_(list(tpl_ids))).all():
            templates_by_id[t.template_id] = t.to_dict()

    file_ids = [f.file_id for f in files]
    reviews_map = latest_reviews_fn(file_ids) if latest_reviews_fn else {}
    files = _dedupe_files_by_latest_activity(files, reviews_map)

    needs_memory_filter = any([
        params.get('doc_number'), params.get('project_code'),
        params.get('project_name'), params.get('approval_date'),
        params.get('field_keyword'),
    ]) and structured_ids is None

    if needs_memory_filter:
        kept = []
        for f in files:
            tpl = templates_by_id.get(f.template_id) or {}
            review = reviews_map.get(f.file_id)
            field_rows = _load_field_rows_for_files(
                db_session, [f], templates_by_id={f.template_id: tpl}, reviews_map={f.file_id: review},
            )
            display_map = {r['field_code']: field_display_value(r) for r in field_rows}
            if not file_matches_business_filters(
                display_map,
                doc_number=params.get('doc_number') or '',
                project_code=params.get('project_code') or '',
                project_name=params.get('project_name') or '',
                approval_date=params.get('approval_date') or '',
            ):
                continue
            if params.get('field_keyword') and not file_matches_field_keyword(
                {'file_name': f.original_name, 'field_values': display_map},
                field_keyword=params.get('field_keyword') or '',
            ):
                continue
            kept.append(f)
        files = kept

    return files, templates_by_id, reviews_map


def _summary_item_from_rows(file_row, field_rows, review_dict):
    display_map = {r['field_code']: field_display_value(r) for r in field_rows if r.get('field_code')}
    review_st = ''
    if isinstance(review_dict, dict):
        review_st = _safe_str(review_dict.get('overall_status'))
    if not review_st:
        review_st = _aggregate_review_status([r.get('review_status') for r in field_rows])
    latest_parse = _format_dt_display(file_row.update_time or file_row.create_time)
    latest_review = _format_dt_display(review_dict.get('update_time')) if isinstance(review_dict, dict) else ''
    for row in field_rows:
        if row.get('latest_parse_time'):
            latest_parse = row.get('latest_parse_time')
        if row.get('latest_review_time'):
            latest_review = row.get('latest_review_time')
    return {
        'file_id': file_row.file_id,
        'batch_id': file_row.batch_id,
        'file_name': file_row.original_name,
        'template_id': file_row.template_id,
        'template_type': display_map.get('_template_match') or '',
        'doc_number': display_map.get('doc_number') or '',
        'project_code': display_map.get('project_code') or '',
        'project_name': display_map.get('project_name') or '',
        'approval_date': display_map.get('approval_date') or '',
        'overall_review_status': review_st,
        'latest_parse_time': latest_parse,
        'latest_review_time': latest_review,
    }


def _build_summary_items_for_files(field_rows, page_files, reviews_map):
    summary_codes = set(SUMMARY_FIELD_CODES)
    rows_by_file = {}
    for row in field_rows:
        code = row.get('field_code')
        if code in summary_codes:
            rows_by_file.setdefault(row['file_id'], []).append(row)
    summary_items = []
    for file_row in page_files:
        frs = rows_by_file.get(file_row.file_id)
        if frs is None:
            frs = [r for r in field_rows if r.get('file_id') == file_row.file_id]
        summary_items.append(
            _summary_item_from_rows(file_row, frs, reviews_map.get(file_row.file_id)),
        )
    return summary_items


def _paginate_list(items, page, per_page):
    total = len(items)
    pages = max(1, (total + per_page - 1) // per_page) if total else 1
    page = max(1, min(page, pages))
    start = (page - 1) * per_page
    return items[start:start + per_page], total, page, pages


def query_structured_summary_files(
    db_session,
    *,
    page=1,
    per_page=50,
    latest_reviews_fn=None,
    max_files=2000,
    **params,
):
    use_fast_db_page = not any([
        params.get('doc_number'), params.get('project_code'),
        params.get('project_name'), params.get('approval_date'),
        params.get('field_keyword'),
    ])

    if use_fast_db_page:
        from app.models import DocTemplate

        query = _build_parse_file_query(
            db_session,
            batch_id=params.get('batch_id') or '',
            template_id=params.get('template_id') or '',
            template_category=params.get('template_category') or '',
            filename_keyword=params.get('filename_keyword') or '',
            file_status=params.get('file_status') or '',
        )
        if query is None:
            return [], 0, page, 1
        total = query.count()
        pages = max(1, (total + per_page - 1) // per_page) if total else 1
        page = max(1, min(page, pages))
        page_files = query.offset((page - 1) * per_page).limit(per_page).all()
        if not page_files:
            return [], total, page, pages
        tpl_ids = {f.template_id for f in page_files if f.template_id}
        templates_by_id = {}
        if tpl_ids:
            for t in db_session.query(DocTemplate).filter(DocTemplate.template_id.in_(list(tpl_ids))).all():
                templates_by_id[t.template_id] = t.to_dict()
        file_ids = [f.file_id for f in page_files]
        reviews_map = latest_reviews_fn(file_ids) if latest_reviews_fn else {}
        field_rows = _load_field_rows_for_files(
            db_session, page_files, templates_by_id=templates_by_id, reviews_map=reviews_map,
        )
        summary_items = _build_summary_items_for_files(field_rows, page_files, reviews_map)
        return summary_items, total, page, pages

    files, templates_by_id, reviews_map = _collect_matching_files(
        db_session, latest_reviews_fn=latest_reviews_fn, max_files=max_files, **params,
    )
    if not files:
        return [], 0, page, 1

    field_rows = _load_field_rows_for_files(
        db_session, files, templates_by_id=templates_by_id, reviews_map=reviews_map,
    )
    summary_items = _build_summary_items_for_files(field_rows, files, reviews_map)
    summary_items.sort(key=lambda x: x.get('latest_parse_time') or '', reverse=True)
    items, total, page, pages = _paginate_list(summary_items, page, per_page)
    return items, total, page, pages


def query_structured_wide_files(
    db_session,
    *,
    template_dict,
    page=1,
    per_page=50,
    latest_reviews_fn=None,
    max_files=2000,
    **params,
):
    schema_columns, schema_groups = build_schema_field_columns(template_dict)
    use_fast_db_page = not any([
        params.get('doc_number'), params.get('project_code'),
        params.get('project_name'), params.get('approval_date'),
        params.get('field_keyword'),
    ])

    if use_fast_db_page:
        from app.models import DocTemplate

        query = _build_parse_file_query(
            db_session,
            batch_id=params.get('batch_id') or '',
            template_id=params.get('template_id') or '',
            template_category=params.get('template_category') or '',
            filename_keyword=params.get('filename_keyword') or '',
            file_status=params.get('file_status') or '',
        )
        if query is None:
            return [], schema_columns, schema_groups, 0, page, 1
        total = query.count()
        pages = max(1, (total + per_page - 1) // per_page) if total else 1
        page = max(1, min(page, pages))
        page_files = query.offset((page - 1) * per_page).limit(per_page).all()
        if not page_files:
            return [], schema_columns, schema_groups, total, page, pages
        tpl_ids = {f.template_id for f in page_files if f.template_id}
        templates_by_id = {}
        if tpl_ids:
            for t in db_session.query(DocTemplate).filter(DocTemplate.template_id.in_(list(tpl_ids))).all():
                templates_by_id[t.template_id] = t.to_dict()
        reviews_map = latest_reviews_fn([f.file_id for f in page_files]) if latest_reviews_fn else {}
        field_rows = _load_field_rows_for_files(
            db_session, page_files, templates_by_id=templates_by_id, reviews_map=reviews_map,
        )
        wide_files, field_columns, field_column_groups = pivot_field_rows_to_files_with_schema(
            field_rows, schema_columns,
        )
        wide_map = {f['file_id']: f for f in wide_files}
        ordered = []
        for file_row in page_files:
            rec = wide_map.get(file_row.file_id)
            if rec is None:
                rec = _summary_item_from_rows(
                    file_row,
                    [r for r in field_rows if r.get('file_id') == file_row.file_id],
                    reviews_map.get(file_row.file_id),
                )
                rec['field_values'] = {c['key']: '' for c in schema_columns}
                rec['field_titles'] = {}
            ordered.append(rec)
        return ordered, field_columns, field_column_groups, total, page, pages

    files, templates_by_id, reviews_map = _collect_matching_files(
        db_session, latest_reviews_fn=latest_reviews_fn, max_files=max_files, **params,
    )
    if not files:
        return [], schema_columns, schema_groups, 0, page, 1

    field_rows = _load_field_rows_for_files(
        db_session, files, templates_by_id=templates_by_id, reviews_map=reviews_map,
    )
    wide_files, field_columns, field_column_groups = pivot_field_rows_to_files_with_schema(
        field_rows, schema_columns,
    )
    wide_map = {f['file_id']: f for f in wide_files}
    ordered = []
    for file_row in files:
        rec = wide_map.get(file_row.file_id)
        if rec is None:
            rec = _summary_item_from_rows(
                file_row,
                [r for r in field_rows if r.get('file_id') == file_row.file_id],
                reviews_map.get(file_row.file_id),
            )
            rec['field_values'] = {c['key']: '' for c in schema_columns}
            rec['field_titles'] = {}
        ordered.append(rec)
    ordered.sort(key=lambda x: x.get('latest_parse_time') or '', reverse=True)
    items, total, page, pages = _paginate_list(ordered, page, per_page)
    return items, field_columns, field_column_groups, total, page, pages


def summarize_structured_query(db_session, *, latest_reviews_fn=None, max_files=2000, **params):
    """轻量统计：优先基于 doc_structured_field_result。"""
    from app.models import DocStructuredFieldResult

    files, templates_by_id, reviews_map = _collect_matching_files(
        db_session, latest_reviews_fn=latest_reviews_fn, max_files=max_files, **params,
    )
    file_ids = [f.file_id for f in files]
    field_rows_count = 0
    corrected_count = 0
    if file_ids:
        q = db_session.query(DocStructuredFieldResult).filter(
            DocStructuredFieldResult.file_id.in_(file_ids)
        )
        field_rows_count = q.count()
        corrected_count = q.filter(DocStructuredFieldResult.is_corrected.is_(True)).count()
        if field_rows_count == 0:
            field_rows = _load_field_rows_for_files(
                db_session, files, templates_by_id=templates_by_id, reviews_map=reviews_map,
            )
            field_rows_count = len(field_rows)
            corrected_count = sum(1 for r in field_rows if r.get('is_corrected'))
    reviewed = {
        fid for fid, rev in (reviews_map or {}).items()
        if isinstance(rev, dict) and _safe_str(rev.get('overall_status'))
    }
    return {
        'file_count': len(file_ids),
        'field_rows': field_rows_count,
        'reviewed_file_count': len(reviewed),
        'corrected_field_count': corrected_count,
    }


def get_structured_file_field_detail(db_session, file_id, *, latest_reviews_fn=None):
    from app.models import DocParseFile, DocTemplate

    file_row = db_session.query(DocParseFile).get(file_id)
    if not file_row:
        return None
    tpl_dict = {}
    if file_row.template_id:
        tpl_row = db_session.query(DocTemplate).get(file_row.template_id)
        if tpl_row:
            tpl_dict = tpl_row.to_dict()
    reviews_map = latest_reviews_fn([file_id]) if latest_reviews_fn else {}
    review_dict = reviews_map.get(file_id)
    field_rows = _load_field_rows_for_files(
        db_session,
        [file_row],
        templates_by_id={file_row.template_id: tpl_dict} if file_row.template_id else {},
        reviews_map={file_id: review_dict} if review_dict else {},
    )
    groups_map = {}
    for row in field_rows:
        fg = _safe_str(row.get('field_group')) or '其他'
        if row.get('field_code') in COMMON_FIELD_CODES:
            fg = FIELD_GROUP_COMMON
        groups_map.setdefault(fg, []).append({
            'field_code': row.get('field_code'),
            'field_name': row.get('field_name') or row.get('field_code'),
            'display_value': field_display_value(row),
            'extracted_value': _safe_str(row.get('field_value')),
            'corrected_value': _safe_str(row.get('corrected_value')),
            'is_corrected': bool(row.get('is_corrected')),
            'review_status': _safe_str(row.get('review_status')),
            'title': _field_cell_title(row),
        })
    group_order = [FIELD_GROUP_COMMON, FIELD_GROUP_TABLE, FIELD_GROUP_SPECIFIC, '其他']
    field_groups = []
    for label in group_order:
        if label in groups_map:
            field_groups.append({'group_label': label, 'fields': groups_map.pop(label)})
    for label, fields in groups_map.items():
        field_groups.append({'group_label': label, 'fields': fields})
    summary = _summary_item_from_rows(file_row, field_rows, review_dict)
    summary['template_name'] = tpl_dict.get('template_name') or ''
    return {
        **summary,
        'field_groups': field_groups,
    }
