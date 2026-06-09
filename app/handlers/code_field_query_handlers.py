from flask import jsonify, request

from app.models import (
    CodeFieldEnumValue,
    CodeFieldProbeResult,
    DataSource,
    DataSourceField,
    DataSourceTable,
    ProbeTask,
)


class CodeFieldQueryHandler:
    def __init__(
        self,
        safe_str_fn,
        normalize_standard_code_match_fn,
        is_standard_match_filter_hit_fn,
        apply_code_field_sort_fn,
        build_table_meta_maps_fn,
    ):
        self._safe_str = safe_str_fn
        self._normalize_standard_code_match = normalize_standard_code_match_fn
        self._is_standard_match_filter_hit = is_standard_match_filter_hit_fn
        self._apply_code_field_sort = apply_code_field_sort_fn
        self._build_table_meta_maps = build_table_meta_maps_fn

    def get_code_field_results(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        task_id = request.args.get('task_id', '')
        source_id = request.args.get('source_id', '')
        schema_name = request.args.get('schema_name', '')
        table_name = request.args.get('table_name', '')
        table_name_cn = request.args.get('table_name_cn', '')
        probe_result = request.args.get('probe_result', '')
        result_sub_type = request.args.get('result_sub_type', '')
        field_name = request.args.get('field_name', '')
        standard_match = request.args.get('standard_match', '')
        sort_by = request.args.get('sort_by', 'probed_at')
        sort_order = request.args.get('sort_order', 'desc')

        query = CodeFieldProbeResult.query

        if task_id:
            query = query.filter(CodeFieldProbeResult.task_id == task_id)
        if probe_result:
            query = query.filter(CodeFieldProbeResult.probe_result == probe_result)
        if result_sub_type:
            query = query.filter(CodeFieldProbeResult.result_sub_type == result_sub_type)
        if field_name:
            query = query.filter(CodeFieldProbeResult.field_name.ilike(f'%{field_name}%'))

        result_rows = query.order_by(CodeFieldProbeResult.probed_at.desc()).all()

        if per_page <= 0:
            per_page = 20
        if page <= 0:
            page = 1

        task_map = {}
        source_map = {}
        table_map = {}
        table_meta_by_source_name = {}
        task_ids = {r.task_id for r in result_rows if r.task_id}
        if task_ids:
            tasks = ProbeTask.query.filter(ProbeTask.task_id.in_(task_ids)).all()
            task_map = {t.task_id: t for t in tasks}

            source_ids = {self._safe_str(t.source_id) for t in tasks if self._safe_str(t.source_id)}
            if source_ids:
                sources = DataSource.query.filter(DataSource.source_id.in_(list(source_ids))).all()
                source_map = {self._safe_str(s.source_id): s for s in sources if self._safe_str(s.source_id)}

            table_ids = {t.table_id for t in tasks if t.table_id}
            if table_ids:
                tables = DataSourceTable.query.filter(DataSourceTable.table_id.in_(table_ids)).all()
                table_map = {t.table_id: t for t in tables}
                _, table_meta_by_source_name = self._build_table_meta_maps(tables)
            else:
                table_meta_by_source_name = {}

            source_ids = {self._safe_str(t.source_id) for t in tasks if self._safe_str(t.source_id)}
            table_name_candidates = {self._safe_str(r.table_name) for r in result_rows if self._safe_str(r.table_name)}
            if source_ids and table_name_candidates:
                candidate_tables = DataSourceTable.query.filter(
                    DataSourceTable.source_id.in_(list(source_ids)),
                    DataSourceTable.table_name.in_(list(table_name_candidates))
                ).all()
                for table in candidate_tables:
                    if table.table_id and table.table_id not in table_map:
                        table_map[table.table_id] = table
                _, extra_by_source_name = self._build_table_meta_maps(candidate_tables)
                table_meta_by_source_name.update(extra_by_source_name)

        field_meta_by_table_field = {}
        table_ids_for_field_lookup = [table_id for table_id in table_map.keys() if self._safe_str(table_id)]
        field_name_candidates = {self._safe_str(r.field_name) for r in result_rows if self._safe_str(r.field_name)}
        if table_ids_for_field_lookup and field_name_candidates:
            field_rows = DataSourceField.query.filter(
                DataSourceField.table_id.in_(table_ids_for_field_lookup),
                DataSourceField.field_name.in_(list(field_name_candidates))
            ).all()
            field_meta_by_table_field = {
                (f.table_id, self._safe_str(f.field_name).lower()): f
                for f in field_rows
                if self._safe_str(f.table_id) and self._safe_str(f.field_name)
            }

        enriched_items = []
        latest_key_set = set()
        for result_row in result_rows:
            row_dict = result_row.to_dict()
            task = task_map.get(result_row.task_id)
            table_meta = table_map.get(task.table_id) if task and task.table_id else None
            if not table_meta:
                source_key = self._safe_str((task.source_id if task else '') or row_dict.get('source_id')).lower()
                table_name_key = self._safe_str(row_dict.get('table_name')).lower()
                if source_key and table_name_key:
                    table_meta = table_meta_by_source_name.get((source_key, table_name_key))

            row_dict['table_name'] = self._safe_str(row_dict.get('table_name')) or (
                self._safe_str(table_meta.table_name) if table_meta else ''
            )
            row_dict['table_id'] = self._safe_str(
                (table_meta.table_id if table_meta else '') or (task.table_id if task else '')
            )
            row_dict['table_name_cn'] = self._safe_str(table_meta.table_name_cn) if table_meta else ''
            row_dict['source_id'] = self._safe_str((task.source_id if task else '') or row_dict.get('source_id'))
            source_meta = source_map.get(row_dict['source_id']) if row_dict.get('source_id') else None
            row_dict['source_name'] = self._safe_str(source_meta.source_name) if source_meta else ''
            row_dict['schema_name'] = self._safe_str(
                (table_meta.schema_name if table_meta else '') or row_dict.get('database_name')
            )
            field_name_key = self._safe_str(row_dict.get('field_name')).lower()
            if table_meta and field_name_key:
                field_meta = field_meta_by_table_field.get((table_meta.table_id, field_name_key))
                row_dict['field_name_cn'] = self._safe_str(field_meta.field_name_cn) if field_meta else ''
            else:
                row_dict['field_name_cn'] = ''

            row_dict['standard_code_match'] = self._normalize_standard_code_match(row_dict.get('standard_code_match'))

            source_key = self._safe_str(row_dict.get('source_id')).lower()
            table_key = self._safe_str(row_dict.get('table_name')).lower()
            if not table_key and task and task.table_id:
                table_key = f"table_id:{self._safe_str(task.table_id).lower()}"
            field_key = self._safe_str(row_dict.get('field_name')).lower()

            dedup_key = (source_key, table_key, field_key)
            if table_key and field_key:
                if dedup_key in latest_key_set:
                    continue
                latest_key_set.add(dedup_key)

            enriched_items.append(row_dict)

        filter_table_name = self._safe_str(table_name).lower()
        filter_table_name_cn = self._safe_str(table_name_cn).lower()
        filter_field_name = self._safe_str(field_name).lower()
        filter_source_id = self._safe_str(source_id).lower()
        filter_schema_name = self._safe_str(schema_name).lower()
        filtered_items = []
        for item in enriched_items:
            if filter_source_id and self._safe_str(item.get('source_id')).lower() != filter_source_id:
                continue
            if filter_schema_name and self._safe_str(item.get('schema_name')).lower() != filter_schema_name:
                continue
            if filter_table_name and filter_table_name not in self._safe_str(item.get('table_name')).lower():
                continue
            if filter_table_name_cn and filter_table_name_cn not in self._safe_str(item.get('table_name_cn')).lower():
                continue
            if filter_field_name and filter_field_name not in self._safe_str(item.get('field_name')).lower():
                continue
            if probe_result and self._safe_str(item.get('probe_result')) != probe_result:
                continue
            if result_sub_type and self._safe_str(item.get('result_sub_type')) != result_sub_type:
                continue
            if not self._is_standard_match_filter_hit(item.get('standard_code_match'), standard_match):
                continue
            filtered_items.append(item)

        self._apply_code_field_sort(filtered_items, sort_by, sort_order)

        total = len(filtered_items)
        pages = (total + per_page - 1) // per_page if total > 0 else 0
        if pages > 0 and page > pages:
            page = pages
        start = (page - 1) * per_page
        page_items = filtered_items[start:start + per_page]

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': page_items,
                'total': total,
                'page': page,
                'per_page': per_page,
                'pages': pages
            }
        })

    def get_code_field_result_detail(self, result_id):
        result = CodeFieldProbeResult.query.get(result_id)
        if not result:
            return jsonify({'code': 404, 'message': 'Result not found'}), 404

        enum_values = CodeFieldEnumValue.query.filter_by(result_id=result_id).all()
        enum_payload = [e.to_dict() for e in enum_values]

        task = ProbeTask.query.filter_by(task_id=result.task_id).first() if result.task_id else None
        table_meta = None
        if task and task.table_id:
            table_meta = DataSourceTable.query.filter_by(table_id=task.table_id).first()

        result_payload = result.to_dict()
        result_payload['table_name'] = self._safe_str(result_payload.get('table_name')) or (
            self._safe_str(table_meta.table_name) if table_meta else ''
        )
        result_payload['table_id'] = self._safe_str((table_meta.table_id if table_meta else '') or (task.table_id if task else ''))
        result_payload['table_name_cn'] = self._safe_str(table_meta.table_name_cn) if table_meta else ''
        source_meta = None
        if task and task.source_id:
            source_meta = DataSource.query.filter_by(source_id=task.source_id).first()
        result_payload['source_name'] = self._safe_str(source_meta.source_name) if source_meta else ''
        field_meta = None
        if table_meta and self._safe_str(result.field_name):
            field_meta = DataSourceField.query.filter_by(
                table_id=table_meta.table_id,
                field_name=result.field_name
            ).first()
        result_payload['field_name_cn'] = self._safe_str(field_meta.field_name_cn) if field_meta else ''

        result_payload['standard_code_match'] = self._normalize_standard_code_match(result_payload.get('standard_code_match'))

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'result': result_payload,
                'enum_values': enum_payload
            }
        })

    def get_code_field_stats(self):
        task_id = request.args.get('task_id', '')
        source_id = request.args.get('source_id', '')
        schema_name = request.args.get('schema_name', '')

        query = CodeFieldProbeResult.query
        if task_id:
            query = query.filter(CodeFieldProbeResult.task_id == task_id)
        result_rows = query.order_by(CodeFieldProbeResult.probed_at.desc()).all()

        task_ids = {r.task_id for r in result_rows if r.task_id}
        task_map = {}
        table_map = {}
        if task_ids:
            tasks = ProbeTask.query.filter(ProbeTask.task_id.in_(task_ids)).all()
            task_map = {t.task_id: t for t in tasks}
            table_ids = {t.table_id for t in tasks if t.table_id}
            if table_ids:
                table_rows = DataSourceTable.query.filter(DataSourceTable.table_id.in_(table_ids)).all()
                table_map = {t.table_id: t for t in table_rows}

        dedup_rows = []
        seen_keys = set()
        source_filter = self._safe_str(source_id).lower()
        schema_filter = self._safe_str(schema_name).lower()
        for row in result_rows:
            task = task_map.get(row.task_id)
            source_val = self._safe_str(task.source_id if task else '')
            table_meta = table_map.get(task.table_id) if task and task.table_id else None
            schema_val = self._safe_str((table_meta.schema_name if table_meta else '') or row.database_name)

            if source_filter and source_val.lower() != source_filter:
                continue
            if schema_filter and schema_val.lower() != schema_filter:
                continue

            source_key = self._safe_str(task.source_id if task else '').lower()
            table_key = self._safe_str(task.table_id if task else '').lower() or self._safe_str(row.table_name).lower()
            field_key = self._safe_str(row.field_name).lower()
            dedup_key = (source_key, table_key, field_key)
            if table_key and field_key:
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
            dedup_rows.append(row)

        total = len(dedup_rows)
        code_fields = sum(1 for r in dedup_rows if self._safe_str(r.probe_result) == 'CODE_FIELD')
        not_code_fields = sum(1 for r in dedup_rows if self._safe_str(r.probe_result) == 'NOT_CODE_FIELD')
        suspect_fields = sum(1 for r in dedup_rows if self._safe_str(r.probe_result) == 'SUSPECT_CODE_FIELD')

        type_distribution = {}
        for row in dedup_rows:
            key = self._safe_str(row.result_sub_type)
            if not key:
                continue
            type_distribution[key] = type_distribution.get(key, 0) + 1

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'total': total,
                'code_fields': code_fields,
                'not_code_fields': not_code_fields,
                'suspect_fields': suspect_fields,
                'type_distribution': type_distribution
            }
        })
