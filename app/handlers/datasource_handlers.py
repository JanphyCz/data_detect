import json

from flask import g, jsonify, request
from sqlalchemy import func, text

from app.data_connector import DataSourceConnector
from app.models import (
    DataQualityResult,
    DataSource,
    DataSourceField,
    DataSourceFieldDistinctValue,
    DataSourceTable,
    ExceptionRecord,
    FieldLineage,
    ProbeTask,
    RuleExecutionLog,
    SensitiveFieldDetection,
    TableLevelProbeResult,
    beijing_now,
    db,
    TableRelation,
)


class DataSourceApiHandler:
    DB_SOURCE_TYPES = {'POSTGRESQL', 'MYSQL', 'ORACLE', 'KINGBASE', 'DAMENG'}

    def __init__(self, generate_id_fn):
        self._generate_id = generate_id_fn

    @staticmethod
    def build_source_config(source):
        return {
            'source_type': source.source_type,
            'host': source.host,
            'port': source.port,
            'username': source.username,
            'password': source.password,
            'database': source.database,
            'file_path': source.file_path,
        }

    @staticmethod
    def _safe_str(value):
        if value is None:
            return ''
        value_str = str(value).strip()
        if value_str.lower() in ('nan', 'none'):
            return ''
        return value_str

    @classmethod
    def _is_database_source_type(cls, source_type):
        return str(source_type or '').strip().upper() in cls.DB_SOURCE_TYPES

    @staticmethod
    def _is_physical_table_type(table_type):
        tt = str(table_type or '').strip().upper()
        return tt in ('TABLE', 'BASE TABLE')

    @staticmethod
    def _normalize_distinct_value(value):
        if value is None:
            return ''
        text = str(value).strip()
        if not text:
            return ''
        return text

    @classmethod
    def _normalize_field_type_for_source(cls, source_type, raw_type):
        return DataSourceConnector.normalize_data_type(
            source_type,
            raw_type,
            char_len=None,
            num_precision=None,
            num_scale=None,
            udt_name=None,
        )

    def _sync_table_distinct_values(self, *, connector, source_id, table, logger):
        if not table or not self._is_physical_table_type(getattr(table, 'table_type', None)):
            return {'field_count': 0, 'value_count': 0, 'warnings': []}

        fields = DataSourceField.query.filter_by(
            source_id=source_id,
            table_id=table.table_id,
        ).order_by(DataSourceField.position.asc(), DataSourceField.field_name.asc()).all()
        if not fields:
            return {'field_count': 0, 'value_count': 0, 'warnings': []}

        # Rebuild per table on every metadata sync to keep values complete and fresh.
        field_ids = [self._safe_str(getattr(f, 'field_id', '')) for f in fields if self._safe_str(getattr(f, 'field_id', ''))]
        if field_ids:
            DataSourceFieldDistinctValue.query.filter(
                DataSourceFieldDistinctValue.field_id.in_(field_ids)
            ).delete(synchronize_session=False)
            db.session.flush()

        warnings = []
        total_rows_written = 0
        table_field_count = 0
        db_type = str(getattr(connector, '_source_type', lambda: '')() or '').strip().upper()
        schema_name = self._safe_str(getattr(table, 'schema_name', ''))
        table_name = self._safe_str(getattr(table, 'table_name', ''))
        field_values_batch = []
        batch_size = 2000

        def flush_batch():
            nonlocal field_values_batch, total_rows_written
            if not field_values_batch:
                return
            if db_type in ('POSTGRESQL', 'KINGBASE'):
                result = db.session.execute(
                    text(
                        "INSERT INTO datasource_fields_distinct_values(field_id, field_value, create_time) "
                        "VALUES (:field_id, :field_value, NOW())"
                    ),
                    field_values_batch,
                )
                total_rows_written += int(getattr(result, 'rowcount', 0) or 0)
            else:
                # Generic fallback for non-PostgreSQL app DB engines.
                for payload in field_values_batch:
                    exists = DataSourceFieldDistinctValue.query.filter_by(
                        field_id=payload['field_id'],
                        field_value=payload['field_value'],
                    ).first()
                    if exists:
                        continue
                    db.session.add(
                        DataSourceFieldDistinctValue(
                            field_id=payload['field_id'],
                            field_value=payload['field_value'],
                        )
                    )
                    total_rows_written += 1
            db.session.flush()
            field_values_batch = []

        for field in fields:
            field_name = self._safe_str(getattr(field, 'field_name', ''))
            field_id = self._safe_str(getattr(field, 'field_id', ''))
            if not field_name or not field_id:
                continue
            table_field_count += 1
            try:
                seen_values = set()
                for raw_val in connector.iter_field_distinct_values(schema_name, table_name, field_name):
                    norm_val = self._normalize_distinct_value(raw_val)
                    if not norm_val or norm_val in seen_values:
                        continue
                    seen_values.add(norm_val)
                    field_values_batch.append({'field_id': field_id, 'field_value': norm_val})
                    if len(field_values_batch) >= batch_size:
                        flush_batch()
            except Exception as exc:
                try:
                    if connector and connector.connection:
                        connector.connection.rollback()
                except Exception:
                    pass
                warnings.append({
                    'table_name': table_name,
                    'schema_name': schema_name,
                    'field_name': field_name,
                    'stage': 'distinct_values',
                    'message': self._safe_str(exc)[:300],
                })
                logger.warning(
                    "Failed to sync distinct values for %s.%s.%s: %s",
                    schema_name or '-',
                    table_name or '-',
                    field_name or '-',
                    exc,
                )

        flush_batch()
        return {
            'field_count': table_field_count,
            'value_count': total_rows_written,
            'warnings': warnings,
        }

    def get_datasources(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        source_type = request.args.get('source_type', '')
        status = request.args.get('status', '')
        keyword = request.args.get('keyword', '')

        query = DataSource.query

        if source_type:
            query = query.filter(DataSource.source_type == source_type)
        if status:
            query = query.filter(DataSource.status == status)
        if keyword:
            query = query.filter(DataSource.source_name.ilike(f'%{keyword}%'))

        pagination = query.order_by(DataSource.create_time.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': [ds.to_dict() for ds in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages,
            },
        })

    def create_datasource(self):
        try:
            data = request.get_json()
            print(f"Received data: {data}")

            if not data:
                return jsonify({'code': 400, 'message': 'No data provided'}), 400

            source_type = self._safe_str(data.get('source_type')).upper()
            if not source_type:
                return jsonify({'code': 400, 'message': 'source_type is required'}), 400

            if self._is_database_source_type(source_type):
                required = {
                    'host': self._safe_str(data.get('host')),
                    'username': self._safe_str(data.get('username')),
                    'password': self._safe_str(data.get('password')),
                    'database': self._safe_str(data.get('database')),
                }
                missing = [k for k, v in required.items() if not v]
                if missing:
                    return jsonify({'code': 400, 'message': f"Missing required DB fields: {', '.join(missing)}"}), 400
            elif source_type in ('EXCEL', 'CSV'):
                if not self._safe_str(data.get('file_path')):
                    return jsonify({'code': 400, 'message': 'file_path is required for file datasource'}), 400
            else:
                return jsonify({'code': 400, 'message': f'Unsupported source_type: {source_type}'}), 400

            source = DataSource(
                source_id=self._generate_id('DS'),
                source_name=data.get('source_name'),
                source_type=source_type,
                host=data.get('host'),
                port=data.get('port'),
                username=data.get('username'),
                password=data.get('password'),
                database=data.get('database'),
                file_path=data.get('file_path'),
                connection_params=json.dumps(data.get('connection_params', {})),
                status='ACTIVE',
                creator=g.user_id,
                description=data.get('description'),
            )

            db.session.add(source)
            db.session.commit()

            print(f"Created datasource: {source.source_id}")

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': source.to_dict(),
            })
        except Exception as e:
            print(f"Error creating datasource: {str(e)}")
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def get_datasource(self, source_id):
        source = DataSource.query.get(source_id)
        if not source:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        result = source.to_dict()
        tables = DataSourceTable.query.filter_by(source_id=source_id).all()
        result['tables'] = [t.to_dict() for t in tables]

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': result,
        })

    def update_datasource(self, source_id):
        source = DataSource.query.get(source_id)
        if not source:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        data = request.get_json()

        if 'source_name' in data:
            source.source_name = data['source_name']
        if 'host' in data:
            source.host = data['host']
        if 'port' in data:
            source.port = data['port']
        if 'username' in data:
            source.username = data['username']
        if 'password' in data:
            source.password = data['password']
        if 'database' in data:
            source.database = data['database']
        if 'file_path' in data:
            source.file_path = data['file_path']
        if 'description' in data:
            source.description = data['description']

        db.session.commit()

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': source.to_dict(),
        })

    def delete_datasource(self, source_id):
        source = DataSource.query.get(source_id)
        if not source:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        DataQualityResult.query.filter_by(source_id=source_id).delete()
        SensitiveFieldDetection.query.filter_by(source_id=source_id).delete()
        RuleExecutionLog.query.filter_by(source_id=source_id).delete()
        TableRelation.query.filter_by(source_id=source_id).delete()
        FieldLineage.query.filter_by(source_id=source_id).delete()
        ExceptionRecord.query.filter_by(source_id=source_id).delete()
        ProbeTask.query.filter_by(source_id=source_id).delete()
        db.session.query(DataSourceFieldDistinctValue).filter(
            DataSourceFieldDistinctValue.field_id.in_(
                db.session.query(DataSourceField.field_id).filter(DataSourceField.source_id == source_id)
            )
        ).delete(synchronize_session=False)
        DataSourceField.query.filter_by(source_id=source_id).delete()
        DataSourceTable.query.filter_by(source_id=source_id).delete()

        db.session.delete(source)
        db.session.commit()

        return jsonify({
            'code': 200,
            'message': 'success',
        })

    def test_datasource_connection(self, source_id):
        source = DataSource.query.get(source_id)
        if not source:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        connector = DataSourceConnector(self.build_source_config(source))
        result = connector.test_connection()

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': result,
        })

    def test_new_connection(self):
        data = request.get_json()

        config = {
            'source_type': data.get('source_type'),
            'host': data.get('host'),
            'port': data.get('port'),
            'username': data.get('username'),
            'password': data.get('password'),
            'database': data.get('database'),
            'file_path': data.get('file_path'),
        }

        try:
            connector = DataSourceConnector(config)
            result = connector.test_connection()

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': result,
            })
        except Exception as e:
            return jsonify({
                'code': 500,
                'message': str(e),
                'data': {'success': False, 'message': str(e)},
            })

    def sync_datasource_metadata(self, source_id, logger):
        source = DataSource.query.get(source_id)
        if not source:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        connector = None
        try:
            connector = DataSourceConnector(self.build_source_config(source))
            connector.connect()

            tables = connector.get_tables()
            table_count = 0
            field_count = 0
            warnings = []

            for table_info in tables:
                table_name = table_info['table_name']
                schema_name = table_info.get('schema_name')
                table_name_cn = (table_info.get('table_name_cn') or '').strip() or None
                table_name_cn_short = table_name_cn[:100] if table_name_cn else None
                table_desc = (table_info.get('description') or '').strip() or None
                resolved_row_count = int(table_info.get('row_count') or 0)
                if self._is_database_source_type(source.source_type):
                    try:
                        resolved_row_count = int(connector.get_table_row_count(schema_name, table_name) or 0)
                    except Exception:
                        try:
                            if connector and connector.connection:
                                connector.connection.rollback()
                        except Exception:
                            pass
                        warnings.append({
                            'table_name': table_name,
                            'schema_name': schema_name,
                            'stage': 'row_count',
                            'message': 'failed to get row count',
                        })
                        resolved_row_count = int(table_info.get('row_count') or 0)

                existing_table = DataSourceTable.query.filter_by(
                    source_id=source_id,
                    table_name=table_name,
                    schema_name=schema_name,
                ).first()

                if existing_table:
                    table = existing_table
                    table.table_type = table_info.get('table_type', 'TABLE')
                    table.row_count = resolved_row_count
                    table.table_name_cn = table_name_cn_short or table.table_name_cn
                    table.description = table_desc or table.description
                    table.last_update_time = beijing_now()
                else:
                    table = DataSourceTable(
                        table_id=self._generate_id('TBL'),
                        source_id=source_id,
                        table_name=table_name,
                        table_name_cn=table_name_cn_short,
                        schema_name=schema_name,
                        table_type=table_info.get('table_type', 'TABLE'),
                        row_count=resolved_row_count,
                        description=table_desc,
                    )
                    db.session.add(table)
                    db.session.flush()
                table_count += 1

                try:
                    if self._is_database_source_type(source.source_type):
                        fields = connector.get_table_fields(schema_name, table_name)
                    else:
                        fields = connector._get_file_fields(table_name)
                except Exception as e:
                    try:
                        if connector and connector.connection:
                            connector.connection.rollback()
                    except Exception:
                        pass
                    logger.warning(f"Failed to get fields for {schema_name}.{table_name}: {e}")
                    warnings.append({
                        'table_name': table_name,
                        'schema_name': schema_name,
                        'stage': 'fields',
                        'message': str(e),
                    })
                    continue

                for field_info in fields:
                    field_name = field_info['field_name']
                    field_name_cn = (field_info.get('field_name_cn') or '').strip() or None
                    field_name_cn_short = field_name_cn[:100] if field_name_cn else None
                    field_desc = (field_info.get('description') or '').strip() or None

                    existing_field = DataSourceField.query.filter_by(
                        source_id=source_id,
                        table_id=table.table_id,
                        field_name=field_name,
                    ).first()

                    if existing_field:
                        existing_field.data_type = field_info.get('data_type')
                        existing_field.is_primary_key = field_info.get('is_primary_key', False)
                        existing_field.is_nullable = field_info.get('is_nullable', True)
                        existing_field.default_value = field_info.get('default_value')
                        existing_field.field_name_cn = field_name_cn_short or existing_field.field_name_cn
                        existing_field.description = field_desc or existing_field.description
                        existing_field.position = field_info.get('position', 0)
                    else:
                        field = DataSourceField(
                            field_id=self._generate_id('FLD'),
                            table_id=table.table_id,
                            source_id=source_id,
                            field_name=field_name,
                            field_name_cn=field_name_cn_short,
                            data_type=field_info.get('data_type'),
                            is_primary_key=field_info.get('is_primary_key', False),
                            is_nullable=field_info.get('is_nullable', True),
                            default_value=field_info.get('default_value'),
                            description=field_desc,
                            position=field_info.get('position', 0),
                        )
                        db.session.add(field)
                    field_count += 1

            source.last_sync_time = beijing_now()
            db.session.commit()

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': {
                    'table_count': table_count,
                    'field_count': field_count,
                    'distinct_field_count': 0,
                    'distinct_value_count': 0,
                    'warnings': warnings,
                },
            })
        except Exception as e:
            db.session.rollback()
            logger.error(f"sync_datasource_metadata failed source_id={source_id}: {e}", exc_info=True)
            return jsonify({
                'code': 500,
                'message': str(e),
            }), 500
        finally:
            if connector:
                try:
                    connector.disconnect()
                except Exception:
                    pass

    def build_datasource_table_payload(self, source_id, include_fields=True):
        tables = DataSourceTable.query.filter_by(source_id=source_id).order_by(DataSourceTable.table_name.asc()).all()
        if not tables:
            return []

        table_ids = [self._safe_str(t.table_id) for t in tables if self._safe_str(t.table_id)]

        fields_by_table_id = {}
        if table_ids:
            field_rows = DataSourceField.query.filter(
                DataSourceField.source_id == source_id,
                DataSourceField.table_id.in_(table_ids),
            ).order_by(DataSourceField.table_id.asc(), DataSourceField.position.asc(), DataSourceField.field_name.asc()).all()

            for field in field_rows:
                table_key = self._safe_str(field.table_id)
                if not table_key:
                    continue
                fields_by_table_id.setdefault(table_key, []).append(field)

        source = DataSource.query.get(source_id)
        source_type = self._safe_str(source.source_type if source else '').upper()

        field_count_by_table_id = {table_id: len(fields) for table_id, fields in fields_by_table_id.items()}

        quality_row_count_by_table_id = {}
        quality_id_rows = db.session.query(
            DataQualityResult.table_id,
            func.max(DataQualityResult.total_count),
        ).filter(
            DataQualityResult.source_id == source_id,
            DataQualityResult.table_id.isnot(None),
        ).group_by(DataQualityResult.table_id).all()
        for table_id, row_count in quality_id_rows:
            table_key = self._safe_str(table_id)
            if not table_key:
                continue
            quality_row_count_by_table_id[table_key] = int(row_count or 0)

        quality_row_count_by_table_name = {}
        quality_name_rows = db.session.query(
            DataQualityResult.table_name,
            func.max(DataQualityResult.total_count),
        ).filter(
            DataQualityResult.source_id == source_id,
            DataQualityResult.table_name.isnot(None),
        ).group_by(DataQualityResult.table_name).all()
        for table_name, row_count in quality_name_rows:
            table_name_key = self._safe_str(table_name).lower()
            if not table_name_key:
                continue
            current_value = int(quality_row_count_by_table_name.get(table_name_key) or 0)
            quality_row_count_by_table_name[table_name_key] = max(current_value, int(row_count or 0))

        table_level_row_count_by_table_id = {}
        table_level_row_count_by_schema_name = {}
        table_level_rows = TableLevelProbeResult.query.filter_by(source_id=source_id).order_by(
            TableLevelProbeResult.aggregated_at.desc()
        ).all()
        for item in table_level_rows:
            row_count_value = int(item.row_count or 0)
            if row_count_value <= 0:
                continue

            table_id_key = self._safe_str(item.table_id)
            if table_id_key and table_id_key not in table_level_row_count_by_table_id:
                table_level_row_count_by_table_id[table_id_key] = row_count_value

            schema_table_key = (
                self._safe_str(item.schema_name).lower(),
                self._safe_str(item.table_name).lower(),
            )
            if schema_table_key[1] and schema_table_key not in table_level_row_count_by_schema_name:
                table_level_row_count_by_schema_name[schema_table_key] = row_count_value

            table_name_key = self._safe_str(item.table_name).lower()
            if table_name_key and ('', table_name_key) not in table_level_row_count_by_schema_name:
                table_level_row_count_by_schema_name[('', table_name_key)] = row_count_value

        result = []
        for table in tables:
            table_dict = table.to_dict()
            table_id_key = self._safe_str(table.table_id)
            fields = fields_by_table_id.get(table_id_key, [])

            field_count = int(field_count_by_table_id.get(table_id_key) or 0)
            table_dict['field_count'] = field_count

            resolved_row_count = int(table.row_count or 0)
            if resolved_row_count <= 0:
                if table_id_key:
                    resolved_row_count = max(
                        resolved_row_count,
                        int(table_level_row_count_by_table_id.get(table_id_key) or 0),
                        int(quality_row_count_by_table_id.get(table_id_key) or 0),
                    )

            if resolved_row_count <= 0:
                schema_table_key = (
                    self._safe_str(table.schema_name).lower(),
                    self._safe_str(table.table_name).lower(),
                )
                resolved_row_count = max(
                    resolved_row_count,
                    int(table_level_row_count_by_schema_name.get(schema_table_key) or 0),
                )

            if resolved_row_count <= 0:
                table_name_key = self._safe_str(table.table_name).lower()
                resolved_row_count = max(
                    resolved_row_count,
                    int(table_level_row_count_by_schema_name.get(('', table_name_key)) or 0),
                    int(quality_row_count_by_table_name.get(table_name_key) or 0),
                )

            table_dict['row_count'] = int(resolved_row_count or 0)

            if include_fields:
                table_dict['fields'] = []
                for f in fields:
                    row = f.to_dict()
                    row['data_type'] = self._normalize_field_type_for_source(source_type, row.get('data_type'))
                    table_dict['fields'].append(row)

            result.append(table_dict)

        return result

    def get_datasource_tables(self, source_id):
        result = self.build_datasource_table_payload(source_id, include_fields=True)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': result,
        })

    def get_table_detail(self, table_id):
        table = DataSourceTable.query.get(table_id)
        if not table:
            return jsonify({'code': 404, 'message': 'Table not found'}), 404

        fields = DataSourceField.query.filter_by(table_id=table_id).order_by(DataSourceField.position).all()
        source = DataSource.query.get(table.source_id) if table and table.source_id else None
        source_type = self._safe_str(source.source_type if source else '').upper()

        result = table.to_dict()
        result['fields'] = []
        for f in fields:
            row = f.to_dict()
            row['data_type'] = self._normalize_field_type_for_source(source_type, row.get('data_type'))
            result['fields'].append(row)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': result,
        })

    def get_table_sample_data(self, table_id):
        table = DataSourceTable.query.get(table_id)
        if not table:
            return jsonify({'code': 404, 'message': 'Table not found'}), 404

        source = DataSource.query.get(table.source_id)
        limit = request.args.get('limit', 100, type=int)

        try:
            connector = DataSourceConnector(self.build_source_config(source))
            connector.connect()
            sample_data = connector.get_sample_data(table.schema_name, table.table_name, limit)
            connector.disconnect()

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': sample_data,
            })
        except Exception as e:
            return jsonify({
                'code': 500,
                'message': str(e),
            }), 500
