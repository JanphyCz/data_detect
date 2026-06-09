from flask import jsonify, request

from app.data_connector import DataProbeEngine, DataSourceConnector
from app.models import (
    DataQualityResult,
    DataSource,
    DataSourceField,
    DataSourceTable,
    SensitiveFieldDetection,
    db,
)


class ProbeExecutionHandler:
    def __init__(self, generate_id_fn, json_safe_fn, json_dumps_fn):
        self._generate_id = generate_id_fn
        self._json_safe = json_safe_fn
        self._json_dumps = json_dumps_fn

    @staticmethod
    def _build_source_config(source):
        return {
            'source_type': source.source_type,
            'host': source.host,
            'port': source.port,
            'username': source.username,
            'password': source.password,
            'database': source.database,
            'file_path': source.file_path
        }

    def probe_data_quality(self):
        data = request.get_json()
        source_id = data.get('source_id')
        table_id = data.get('table_id')

        if not source_id:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        source = DataSource.query.get(source_id)
        if not source:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        config = self._build_source_config(source)

        try:
            connector = DataSourceConnector(config)
            connector.connect()
            engine = DataProbeEngine(connector, db.session)

            if table_id:
                table = DataSourceTable.query.get(table_id)
                if not table:
                    return jsonify({'code': 404, 'message': 'Table not found'}), 404

                quality_results = engine.probe_table_quality(table.schema_name, table.table_name)

                for result in quality_results:
                    safe_result = self._json_safe(result)
                    field = DataSourceField.query.filter_by(
                        table_id=table_id,
                        field_name=safe_result['field_name']
                    ).first()

                    quality_record = DataQualityResult(
                        result_id=self._generate_id('QR'),
                        source_id=source_id,
                        table_id=table_id,
                        field_id=field.field_id if field else None,
                        table_name=safe_result.get('table_name'),
                        field_name=safe_result.get('field_name'),
                        field_name_cn=field.field_name_cn if field else None,
                        check_type='COMPLETENESS',
                        check_result=self._json_dumps(safe_result),
                        total_count=safe_result.get('total_count'),
                        null_count=safe_result.get('null_count'),
                        unique_count=safe_result.get('unique_count'),
                        duplicate_count=safe_result.get('duplicate_count'),
                        completeness_rate=safe_result.get('completeness_rate'),
                        uniqueness_rate=safe_result.get('uniqueness_rate'),
                        sample_data=self._json_dumps(safe_result.get('sample_values', []))
                    )
                    db.session.add(quality_record)
            else:
                tables = DataSourceTable.query.filter_by(source_id=source_id).all()
                quality_results = []
                for table in tables:
                    table_results = engine.probe_table_quality(table.schema_name, table.table_name)
                    for result in table_results:
                        safe_result = self._json_safe(result)
                        field = DataSourceField.query.filter_by(
                            table_id=table.table_id,
                            field_name=safe_result['field_name']
                        ).first()

                        quality_record = DataQualityResult(
                            result_id=self._generate_id('QR'),
                            source_id=source_id,
                            table_id=table.table_id,
                            field_id=field.field_id if field else None,
                            table_name=safe_result.get('table_name'),
                            field_name=safe_result.get('field_name'),
                            field_name_cn=field.field_name_cn if field else None,
                            check_type='COMPLETENESS',
                            check_result=self._json_dumps(safe_result),
                            total_count=safe_result.get('total_count'),
                            null_count=safe_result.get('null_count'),
                            unique_count=safe_result.get('unique_count'),
                            duplicate_count=safe_result.get('duplicate_count'),
                            completeness_rate=safe_result.get('completeness_rate'),
                            uniqueness_rate=safe_result.get('uniqueness_rate'),
                            sample_data=self._json_dumps(safe_result.get('sample_values', []))
                        )
                        db.session.add(quality_record)
                        quality_results.append(safe_result)

            db.session.commit()
            connector.disconnect()

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': quality_results
            })
        except Exception as e:
            return jsonify({
                'code': 500,
                'message': str(e)
            }), 500

    def probe_sensitive_data(self):
        data = request.get_json()
        source_id = data.get('source_id')
        table_id = data.get('table_id')

        if not source_id:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        source = DataSource.query.get(source_id)
        if not source:
            return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

        config = self._build_source_config(source)

        try:
            connector = DataSourceConnector(config)
            connector.connect()
            engine = DataProbeEngine(connector)

            if table_id:
                table = DataSourceTable.query.get(table_id)
                if not table:
                    return jsonify({'code': 404, 'message': 'Table not found'}), 404

                sensitive_results = engine.probe_all_sensitive_fields(table.schema_name, table.table_name)
            else:
                tables = DataSourceTable.query.filter_by(source_id=source_id).all()
                sensitive_results = []
                for table in tables:
                    table_results = engine.probe_all_sensitive_fields(table.schema_name, table.table_name)
                    sensitive_results.extend(table_results)

            for result in sensitive_results:
                safe_result = self._json_safe(result)
                field = DataSourceField.query.filter_by(
                    table_id=table_id if table_id else None,
                    field_name=safe_result['field_name']
                ).first()

                detection = SensitiveFieldDetection(
                    detection_id=self._generate_id('SD'),
                    source_id=source_id,
                    table_id=table_id if table_id else (field.table_id if field else None),
                    field_id=field.field_id if field else None,
                    field_name=safe_result['field_name'],
                    table_name=safe_result['table_name'],
                    sensitive_type=safe_result.get('type_name') or safe_result['sensitive_type'],
                    sensitive_level=safe_result['sensitive_level'],
                    level_name=safe_result.get('level_name'),
                    total_score=safe_result.get('total_score', 0),
                    result_type=safe_result.get('result_type'),
                    match_degree=safe_result.get('match_degree'),
                    dimension_scores=self._json_dumps(safe_result.get('dimension_scores', {})),
                    detection_rule=self._json_dumps(safe_result.get('dimension_details', {})),
                    match_count=safe_result.get('dimension_details', {}).get('D3', {}).get('valid_count', 0),
                    total_count=safe_result.get('dimension_details', {}).get('D3', {}).get('total_count', 0),
                    match_rate=safe_result.get('dimension_details', {}).get('D3', {}).get('match_rate', 0),
                    sample_values=self._json_dumps(safe_result.get('dimension_details', {}).get('D3', {}).get('sample_values', []))
                )
                db.session.add(detection)

            db.session.commit()
            connector.disconnect()

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': self._json_safe(sensitive_results)
            })
        except Exception as e:
            return jsonify({
                'code': 500,
                'message': str(e)
            }), 500
