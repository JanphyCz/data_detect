import json
from datetime import datetime

from flask import jsonify, request
from sqlalchemy import func, or_

from app.models import (
    DataQualityResult,
    DataSourceField,
    DataSourceTable,
    GovernanceRule,
    SensitiveFieldDetection,
    SensitiveRuleDefault,
    db,
)


class ProbeQueryHandler:
    def __init__(
        self,
        safe_str_fn,
        dedup_latest_rows_fn,
        quality_latest_key_fn,
        sensitive_latest_key_fn,
        build_table_meta_maps_fn,
        resolve_table_meta_fn,
    ):
        self._safe_str = safe_str_fn
        self._dedup_latest_rows = dedup_latest_rows_fn
        self._quality_latest_key = quality_latest_key_fn
        self._sensitive_latest_key = sensitive_latest_key_fn
        self._build_table_meta_maps = build_table_meta_maps_fn
        self._resolve_table_meta = resolve_table_meta_fn

    def get_sensitive_detections(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        source_id = request.args.get('source_id', '')
        schema_name = (request.args.get('schema_name', '') or '').strip().lower()
        sensitive_type = request.args.get('sensitive_type', '')
        sensitive_level = request.args.get('sensitive_level', '')
        page = max(1, page)
        per_page = max(1, min(per_page, 1000))

        query = SensitiveFieldDetection.query

        if source_id:
            query = query.filter(SensitiveFieldDetection.source_id == source_id)
        if sensitive_type:
            query = query.filter(SensitiveFieldDetection.sensitive_type == sensitive_type)
        if sensitive_level:
            query = query.filter(SensitiveFieldDetection.sensitive_level == sensitive_level)

        all_rows = query.order_by(
            SensitiveFieldDetection.detection_time.desc(),
            SensitiveFieldDetection.detection_id.desc()
        ).all()
        dedup_rows = self._dedup_latest_rows(all_rows, self._sensitive_latest_key)

        table_id_set = {self._safe_str(r.table_id) for r in dedup_rows if self._safe_str(r.table_id)}
        table_name_pairs = {
            (self._safe_str(r.source_id).lower(), self._safe_str(r.table_name).lower())
            for r in dedup_rows
            if not self._safe_str(r.table_id) and self._safe_str(r.source_id) and self._safe_str(r.table_name)
        }
        table_rows = []
        if table_id_set:
            table_rows.extend(DataSourceTable.query.filter(DataSourceTable.table_id.in_(list(table_id_set))).all())
        if table_name_pairs:
            table_name_candidates = list({pair[1] for pair in table_name_pairs})
            candidate_rows = DataSourceTable.query.filter(
                func.lower(DataSourceTable.table_name).in_(table_name_candidates)
            ).all()
            for table in candidate_rows:
                pair_key = (self._safe_str(table.source_id).lower(), self._safe_str(table.table_name).lower())
                if pair_key in table_name_pairs:
                    table_rows.append(table)
        table_by_id, table_by_source_name = self._build_table_meta_maps(table_rows)

        filtered_rows = dedup_rows
        if schema_name:
            schema_filtered = []
            for row in dedup_rows:
                table_meta = self._resolve_table_meta(
                    row.source_id,
                    row.table_id,
                    row.table_name,
                    table_by_id,
                    table_by_source_name
                )
                row_schema = self._safe_str(table_meta.schema_name if table_meta else '').lower()
                if row_schema == schema_name:
                    schema_filtered.append(row)
            filtered_rows = schema_filtered

        total = len(filtered_rows)
        pages = (total + per_page - 1) // per_page if total > 0 else 0
        if pages > 0 and page > pages:
            page = pages
        start = (page - 1) * per_page
        page_rows = filtered_rows[start:start + per_page]

        field_id_set = {self._safe_str(r.field_id) for r in page_rows if self._safe_str(r.field_id)}
        field_name_set = {self._safe_str(r.field_name) for r in page_rows if self._safe_str(r.field_name)}
        field_meta_by_id = {}
        field_meta_by_table_field = {}
        if field_id_set:
            field_rows = DataSourceField.query.filter(DataSourceField.field_id.in_(list(field_id_set))).all()
            field_meta_by_id = {f.field_id: f for f in field_rows if self._safe_str(f.field_id)}
        table_ids_for_field_lookup = list(table_by_id.keys())
        if table_ids_for_field_lookup and field_name_set:
            fallback_field_rows = DataSourceField.query.filter(
                DataSourceField.table_id.in_(table_ids_for_field_lookup),
                DataSourceField.field_name.in_(list(field_name_set))
            ).all()
            field_meta_by_table_field = {
                (f.table_id, self._safe_str(f.field_name).lower()): f
                for f in fallback_field_rows
                if self._safe_str(f.table_id) and self._safe_str(f.field_name)
            }

        items = []
        for row in page_rows:
            item = row.to_dict()
            table_meta = self._resolve_table_meta(
                row.source_id,
                row.table_id,
                item.get('table_name'),
                table_by_id,
                table_by_source_name
            )
            if table_meta:
                if not self._safe_str(item.get('table_name')):
                    item['table_name'] = table_meta.table_name
                item['table_name_cn'] = self._safe_str(table_meta.table_name_cn)
                item['schema_name'] = self._safe_str(table_meta.schema_name)
            else:
                item['table_name_cn'] = self._safe_str(item.get('table_name_cn'))
                item['schema_name'] = self._safe_str(item.get('schema_name'))

            resolved_field_name = self._safe_str(item.get('field_name') or row.field_name)
            field_meta = field_meta_by_id.get(self._safe_str(row.field_id))
            if not field_meta and table_meta and resolved_field_name:
                field_meta = field_meta_by_table_field.get((table_meta.table_id, resolved_field_name.lower()))

            current_field_cn = self._safe_str(item.get('field_name_cn'))
            if not current_field_cn and field_meta:
                current_field_cn = self._safe_str(field_meta.field_name_cn)
            item['field_name_cn'] = current_field_cn
            items.append(item)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': items,
                'total': total,
                'page': page,
                'per_page': per_page,
                'pages': pages
            }
        })

    def get_sensitive_detection_detail(self, detection_id):
        try:
            detection = SensitiveFieldDetection.query.get(detection_id)
            if not detection:
                return jsonify({'code': 404, 'message': '妫€娴嬭褰曚笉瀛樺湪'}), 404

            payload = detection.to_dict()
            table_meta = DataSourceTable.query.filter_by(table_id=detection.table_id).first() if detection.table_id else None
            if table_meta:
                if not self._safe_str(payload.get('table_name')):
                    payload['table_name'] = table_meta.table_name
                payload['table_name_cn'] = self._safe_str(table_meta.table_name_cn)
            else:
                payload['table_name_cn'] = ''

            field_meta = DataSourceField.query.filter_by(field_id=detection.field_id).first() if detection.field_id else None
            if not field_meta and table_meta and detection.field_name:
                field_meta = DataSourceField.query.filter_by(
                    table_id=table_meta.table_id,
                    field_name=detection.field_name
                ).first()
            payload['field_name_cn'] = self._safe_str(field_meta.field_name_cn) if field_meta else self._safe_str(payload.get('field_name_cn'))

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': payload
            })
        except Exception as e:
            return jsonify({'code': 500, 'message': str(e)}), 500

    def get_sensitive_stats(self):
        source_id = request.args.get('source_id', '')
        schema_name = (request.args.get('schema_name', '') or '').strip().lower()

        query = SensitiveFieldDetection.query
        if source_id:
            query = query.filter(SensitiveFieldDetection.source_id == source_id)
        all_rows = query.order_by(
            SensitiveFieldDetection.detection_time.desc(),
            SensitiveFieldDetection.detection_id.desc()
        ).all()
        dedup_rows = self._dedup_latest_rows(all_rows, self._sensitive_latest_key)

        if schema_name:
            table_id_set = {self._safe_str(r.table_id) for r in dedup_rows if self._safe_str(r.table_id)}
            table_name_pairs = {
                (self._safe_str(r.source_id).lower(), self._safe_str(r.table_name).lower())
                for r in dedup_rows
                if not self._safe_str(r.table_id) and self._safe_str(r.source_id) and self._safe_str(r.table_name)
            }
            table_rows = []
            if table_id_set:
                table_rows.extend(DataSourceTable.query.filter(DataSourceTable.table_id.in_(list(table_id_set))).all())
            if table_name_pairs:
                table_name_candidates = list({pair[1] for pair in table_name_pairs})
                candidate_rows = DataSourceTable.query.filter(
                    func.lower(DataSourceTable.table_name).in_(table_name_candidates)
                ).all()
                for table in candidate_rows:
                    pair_key = (self._safe_str(table.source_id).lower(), self._safe_str(table.table_name).lower())
                    if pair_key in table_name_pairs:
                        table_rows.append(table)
            table_by_id, table_by_source_name = self._build_table_meta_maps(table_rows)
            schema_filtered_rows = []
            for row in dedup_rows:
                table_meta = self._resolve_table_meta(
                    row.source_id,
                    row.table_id,
                    row.table_name,
                    table_by_id,
                    table_by_source_name
                )
                row_schema = self._safe_str(table_meta.schema_name if table_meta else '').lower()
                if row_schema == schema_name:
                    schema_filtered_rows.append(row)
            dedup_rows = schema_filtered_rows

        total = len(dedup_rows)
        extreme_high = sum(1 for r in dedup_rows if self._safe_str(r.result_type) in ('EXTREME_HIGH', 'confirmed'))
        high = sum(1 for r in dedup_rows if self._safe_str(r.result_type) in ('HIGH', 'suspected'))
        medium = sum(1 for r in dedup_rows if self._safe_str(r.result_type) == 'MEDIUM')
        low = sum(1 for r in dedup_rows if self._safe_str(r.result_type) == 'LOW')
        extreme_low = sum(1 for r in dedup_rows if self._safe_str(r.result_type) in ('EXTREME_LOW', 'non_sensitive'))
        desensitized = sum(1 for r in dedup_rows if bool(r.is_desensitized))

        type_distribution = {}
        for row in dedup_rows:
            type_name = self._safe_str(row.sensitive_type)
            if not type_name:
                continue
            type_distribution[type_name] = type_distribution.get(type_name, 0) + 1

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'total': total,
                'extreme_high': extreme_high,
                'high': high,
                'medium': medium,
                'low': low,
                'extreme_low': extreme_low,
                'desensitized': desensitized,
                'not_desensitized': total - desensitized,
                'type_distribution': type_distribution
            }
        })

    def get_sensitive_types(self):
        try:
            default_rules = SensitiveRuleDefault.query.filter_by(is_active=True).all()
            custom_rules = GovernanceRule.query.filter_by(status='ACTIVE').all()

            types = []
            for rule in default_rules:
                types.append({
                    'type_code': rule.rule_code,
                    'type_name': rule.rule_name,
                    'type': 'default'
                })
            for rule in custom_rules:
                types.append({
                    'type_code': rule.rule_id,
                    'type_name': rule.rule_name,
                    'type': 'custom'
                })

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': types
            })
        except Exception as e:
            return jsonify({'code': 500, 'message': str(e)}), 500

    def get_quality_results(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        source_id = request.args.get('source_id', '')
        schema_name = (request.args.get('schema_name', '') or '').strip().lower()
        table_id = request.args.get('table_id', '')
        field_name = (request.args.get('field_name', '') or '').strip()
        table_name = (request.args.get('table_name', '') or '').strip()
        sort_field = (request.args.get('sort_field', 'check_time') or 'check_time').strip()
        sort_order = (request.args.get('sort_order', 'desc') or 'desc').strip().lower()

        page = max(1, page)
        per_page = max(1, min(per_page, 1000))

        query = DataQualityResult.query

        if source_id:
            query = query.filter(DataQualityResult.source_id == source_id)
        if table_id:
            query = query.filter(DataQualityResult.table_id == table_id)
        if field_name:
            field_kw = f'%{field_name}%'
            matched_field_ids = db.session.query(DataSourceField.field_id).filter(
                or_(
                    DataSourceField.field_name.ilike(field_kw),
                    DataSourceField.field_name_cn.ilike(field_kw)
                )
            )
            query = query.filter(
                or_(
                    DataQualityResult.field_name.ilike(field_kw),
                    DataQualityResult.field_id.in_(matched_field_ids)
                )
            )
        if table_name:
            table_kw = f'%{table_name}%'
            matched_table_ids = db.session.query(DataSourceTable.table_id).filter(
                or_(
                    DataSourceTable.table_name.ilike(table_kw),
                    DataSourceTable.table_name_cn.ilike(table_kw)
                )
            )
            query = query.filter(
                or_(
                    DataQualityResult.table_name.ilike(table_kw),
                    DataQualityResult.table_id.in_(matched_table_ids)
                )
            )

        all_rows = query.order_by(
            DataQualityResult.check_time.desc(),
            DataQualityResult.result_id.desc()
        ).all()
        dedup_rows = self._dedup_latest_rows(all_rows, self._quality_latest_key)

        table_id_set = {r.table_id for r in dedup_rows if r.table_id}
        table_name_pairs = {
            (self._safe_str(r.source_id).lower(), self._safe_str(r.table_name).lower())
            for r in dedup_rows
            if not self._safe_str(r.table_id) and self._safe_str(r.source_id) and self._safe_str(r.table_name)
        }
        field_id_set = {r.field_id for r in dedup_rows if r.field_id}
        field_name_set = {r.field_name for r in dedup_rows if r.field_name}
        table_rows = []
        if table_id_set:
            table_rows.extend(DataSourceTable.query.filter(DataSourceTable.table_id.in_(table_id_set)).all())
        if table_name_pairs:
            table_name_candidates = list({pair[1] for pair in table_name_pairs})
            candidate_rows = DataSourceTable.query.filter(
                func.lower(DataSourceTable.table_name).in_(table_name_candidates)
            ).all()
            for table in candidate_rows:
                pair_key = (self._safe_str(table.source_id).lower(), self._safe_str(table.table_name).lower())
                if pair_key in table_name_pairs:
                    table_rows.append(table)

        table_by_id, table_by_source_name = self._build_table_meta_maps(table_rows)
        table_name_map = {table_id: t.table_name for table_id, t in table_by_id.items()}
        table_name_cn_map = {table_id: self._safe_str(t.table_name_cn) for table_id, t in table_by_id.items()}

        field_name_map = {}
        field_cn_map = {}
        field_pk_map = {}
        if field_id_set:
            field_rows = DataSourceField.query.filter(DataSourceField.field_id.in_(field_id_set)).all()
            field_name_map = {f.field_id: f.field_name for f in field_rows}
            field_cn_map = {f.field_id: self._safe_str(f.field_name_cn) for f in field_rows}
            field_pk_map = {f.field_id: bool(f.is_primary_key) for f in field_rows}
        fallback_field_pk_by_table_name = {}
        fallback_field_cn_by_table_name = {}
        table_ids_for_field_lookup = list(table_by_id.keys())
        if table_ids_for_field_lookup and field_name_set:
            fallback_field_rows = DataSourceField.query.filter(
                DataSourceField.table_id.in_(table_ids_for_field_lookup),
                DataSourceField.field_name.in_(field_name_set)
            ).all()
            fallback_field_pk_by_table_name = {
                (f.table_id, self._safe_str(f.field_name).lower()): bool(f.is_primary_key) for f in fallback_field_rows
            }
            fallback_field_cn_by_table_name = {
                (f.table_id, self._safe_str(f.field_name).lower()): self._safe_str(f.field_name_cn) for f in fallback_field_rows
            }

        items = []
        for r in dedup_rows:
            check_result = json.loads(r.check_result) if r.check_result else {}
            table_meta = self._resolve_table_meta(
                r.source_id,
                r.table_id,
                r.table_name,
                table_by_id,
                table_by_source_name
            )
            resolved_table_name = r.table_name or (table_meta.table_name if table_meta else table_name_map.get(r.table_id))
            resolved_table_name_cn = self._safe_str(table_meta.table_name_cn) if table_meta else self._safe_str(table_name_cn_map.get(r.table_id))
            resolved_field_name = r.field_name or field_name_map.get(r.field_id)
            if not resolved_field_name:
                resolved_field_name = self._safe_str(check_result.get('field_name'))
            resolved_field_key = self._safe_str(resolved_field_name).lower()
            is_physical_pk = bool(field_pk_map.get(r.field_id, False))
            resolved_table_id = self._safe_str(r.table_id) or self._safe_str(table_meta.table_id if table_meta else '')
            if not is_physical_pk and resolved_table_id and resolved_field_key:
                is_physical_pk = bool(fallback_field_pk_by_table_name.get((resolved_table_id, resolved_field_key), False))
            resolved_field_name_cn = self._safe_str(check_result.get('field_name_cn')) or self._safe_str(field_cn_map.get(r.field_id))
            if not resolved_field_name_cn and resolved_table_id and resolved_field_key:
                resolved_field_name_cn = self._safe_str(fallback_field_cn_by_table_name.get((resolved_table_id, resolved_field_key)))
            items.append({
                'result_id': r.result_id,
                'source_id': r.source_id,
                'schema_name': self._safe_str(table_meta.schema_name) if table_meta else self._safe_str(check_result.get('schema_name')),
                'table_id': resolved_table_id or r.table_id,
                'table_name': resolved_table_name,
                'table_name_cn': resolved_table_name_cn,
                'field_id': r.field_id,
                'field_name': resolved_field_name,
                'field_name_cn': resolved_field_name_cn,
                'check_type': r.check_type,
                'check_result': check_result,
                'data_type': check_result.get('data_type'),
                'total_count': r.total_count,
                'valid_count': r.valid_count,
                'invalid_count': r.invalid_count,
                'null_count': r.null_count,
                'unique_count': r.unique_count,
                'duplicate_count': r.duplicate_count,
                'completeness_rate': round(r.completeness_rate, 2) if r.completeness_rate else 0,
                'uniqueness_rate': round(r.uniqueness_rate, 2) if r.uniqueness_rate else 0,
                'is_physical_primary_key': is_physical_pk,
                'validity_rate': round(r.validity_rate, 2) if r.validity_rate else 0,
                'min_length': check_result.get('min_length', 0),
                'max_length': check_result.get('max_length', 0),
                'sample_data': json.loads(r.sample_data) if r.sample_data else [],
                'check_time': r.check_time.strftime('%Y-%m-%d %H:%M:%S') if r.check_time else None,
                '_check_time_raw': r.check_time
            })

        if schema_name:
            items = [
                item for item in items
                if self._safe_str(item.get('schema_name')).lower() == schema_name
            ]

        sortable_fields = {
            'field_name': lambda x: self._safe_str(x.get('field_name')).lower(),
            'table_name': lambda x: self._safe_str(x.get('table_name')).lower(),
            'total_count': lambda x: int(x.get('total_count') or 0),
            'null_count': lambda x: int(x.get('null_count') or 0),
            'unique_count': lambda x: int(x.get('unique_count') or 0),
            'completeness_rate': lambda x: float(x.get('completeness_rate') or 0),
            'uniqueness_rate': lambda x: float(x.get('uniqueness_rate') or 0),
            'check_time': lambda x: x.get('_check_time_raw') or datetime.min
        }
        sort_key_fn = sortable_fields.get(sort_field, sortable_fields['check_time'])
        reverse = sort_order != 'asc'
        items.sort(key=sort_key_fn, reverse=reverse)

        total = len(items)
        pages = (total + per_page - 1) // per_page if total > 0 else 0
        if pages > 0 and page > pages:
            page = pages
        start = (page - 1) * per_page
        page_items = items[start:start + per_page]
        for item in page_items:
            if '_check_time_raw' in item:
                del item['_check_time_raw']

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

    def get_quality_stats(self):
        source_id = request.args.get('source_id', '')
        schema_name = (request.args.get('schema_name', '') or '').strip().lower()
        table_id = request.args.get('table_id', '')

        query = DataQualityResult.query
        if source_id:
            query = query.filter(DataQualityResult.source_id == source_id)
        if table_id:
            query = query.filter(DataQualityResult.table_id == table_id)

        all_rows = query.order_by(
            DataQualityResult.check_time.desc(),
            DataQualityResult.result_id.desc()
        ).all()
        dedup_rows = self._dedup_latest_rows(all_rows, self._quality_latest_key)

        if schema_name:
            table_id_set = {r.table_id for r in dedup_rows if r.table_id}
            table_name_pairs = {
                (self._safe_str(r.source_id).lower(), self._safe_str(r.table_name).lower())
                for r in dedup_rows
                if not self._safe_str(r.table_id) and self._safe_str(r.source_id) and self._safe_str(r.table_name)
            }
            table_rows = []
            if table_id_set:
                table_rows.extend(DataSourceTable.query.filter(DataSourceTable.table_id.in_(table_id_set)).all())
            if table_name_pairs:
                table_name_candidates = list({pair[1] for pair in table_name_pairs})
                candidate_rows = DataSourceTable.query.filter(
                    func.lower(DataSourceTable.table_name).in_(table_name_candidates)
                ).all()
                for table in candidate_rows:
                    pair_key = (self._safe_str(table.source_id).lower(), self._safe_str(table.table_name).lower())
                    if pair_key in table_name_pairs:
                        table_rows.append(table)
            table_by_id, table_by_source_name = self._build_table_meta_maps(table_rows)
            filtered_rows = []
            for row in dedup_rows:
                table_meta = self._resolve_table_meta(
                    row.source_id,
                    row.table_id,
                    row.table_name,
                    table_by_id,
                    table_by_source_name
                )
                if self._safe_str(table_meta.schema_name if table_meta else '').lower() == schema_name:
                    filtered_rows.append(row)
            dedup_rows = filtered_rows

        total_fields = len(dedup_rows)
        table_keys = set()
        completeness_values = []
        uniqueness_values = []
        for row in dedup_rows:
            table_key = self._safe_str(row.table_id).lower() or self._safe_str(row.table_name).lower()
            if table_key:
                table_keys.add(table_key)
            if row.completeness_rate is not None:
                completeness_values.append(float(row.completeness_rate or 0))
            if row.uniqueness_rate is not None:
                uniqueness_values.append(float(row.uniqueness_rate or 0))

        total_tables = len(table_keys)
        avg_completeness = (sum(completeness_values) / len(completeness_values)) if completeness_values else 0
        avg_uniqueness = (sum(uniqueness_values) / len(uniqueness_values)) if uniqueness_values else 0

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'avg_completeness': round(float(avg_completeness or 0), 2),
                'avg_uniqueness': round(float(avg_uniqueness or 0), 2),
                'total_tables': int(total_tables or 0),
                'total_fields': int(total_fields or 0)
            }
        })
