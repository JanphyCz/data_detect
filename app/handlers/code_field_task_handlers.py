from datetime import datetime

from flask import g, jsonify, request

from app.data_connector import DataSourceConnector
from app.models import CodeFieldProbeResult, DataSource, DataSourceTable, ProbeTask, db


class CodeFieldTaskHandler:
    def __init__(
        self,
        generate_id_fn,
        to_bool_fn,
        json_dumps_fn,
        clear_task_stop_fn,
        execute_code_field_probe_task_async_fn,
        execute_code_field_ai_backfill_task_async_fn,
        execute_code_field_distinct_sync_task_async_fn,
        log_task_stage_fn,
        read_task_log_tail_fn,
        code_field_ai_backfill_task_type,
        code_field_distinct_sync_task_type,
    ):
        self._generate_id = generate_id_fn
        self._to_bool = to_bool_fn
        self._json_dumps = json_dumps_fn
        self._clear_task_stop = clear_task_stop_fn
        self._execute_code_field_probe_task_async = execute_code_field_probe_task_async_fn
        self._execute_code_field_ai_backfill_task_async = execute_code_field_ai_backfill_task_async_fn
        self._execute_code_field_distinct_sync_task_async = execute_code_field_distinct_sync_task_async_fn
        self._log_task_stage = log_task_stage_fn
        self._read_task_log_tail = read_task_log_tail_fn
        self._code_field_ai_backfill_task_type = code_field_ai_backfill_task_type
        self._code_field_distinct_sync_task_type = code_field_distinct_sync_task_type

    def get_code_field_probe_tasks(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        status = request.args.get('status', '')

        query = ProbeTask.query.filter_by(task_type='code_field')

        if status:
            query = query.filter(ProbeTask.status == status)

        pagination = query.order_by(ProbeTask.create_time.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        source_ids = list({
            str(t.source_id).strip()
            for t in pagination.items
            if str(getattr(t, 'source_id', '') or '').strip()
        })
        source_map = {}
        if source_ids:
            rows = DataSource.query.filter(DataSource.source_id.in_(source_ids)).all()
            source_map = {str(x.source_id).strip(): str(x.source_name or '').strip() for x in rows if str(x.source_id or '').strip()}

        items = []
        for t in pagination.items:
            item = t.to_dict()
            sid = str(item.get('source_id') or '').strip()
            item['source_name'] = source_map.get(sid, '')
            items.append(item)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': items,
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages
            }
        })

    def create_code_field_probe_task(self):
        try:
            data = request.get_json() or {}
            task_name = data.get('task_name', f'浠ｇ爜瀛楁鎺㈡煡_{datetime.now().strftime("%Y%m%d%H%M%S")}')
            datasource_id = data.get('datasource_id')
            table_id = data.get('table_id')
            database_name = data.get('database_name')
            table_name = data.get('table_name')
            params_config = data.get('params_config', {})
            enable_ai_judgement = data.get('enable_ai_judgement', True)
            if isinstance(enable_ai_judgement, str):
                enable_ai_judgement = enable_ai_judgement.strip().lower() not in ('0', 'false', 'no', 'off')
            else:
                enable_ai_judgement = bool(enable_ai_judgement)
            if not isinstance(params_config, dict):
                params_config = {}

            if not datasource_id:
                return jsonify({'code': 400, 'message': 'datasource_id is required'}), 400

            source = DataSource.query.filter_by(source_id=str(datasource_id)).first()
            if not source:
                return jsonify({'code': 404, 'message': 'DataSource not found'}), 404
            source_type = str(source.source_type or '').upper()
            if source_type not in DataSourceConnector.DB_SOURCE_TYPES:
                return jsonify({'code': 400, 'message': f'Code-field probe does not support source_type={source_type}'}), 400

            selected_table = None
            if table_id:
                selected_table = DataSourceTable.query.filter_by(
                    table_id=table_id,
                    source_id=str(datasource_id)
                ).first()
                if not selected_table:
                    return jsonify({'code': 404, 'message': 'Table not found for this datasource'}), 404
                database_name = selected_table.schema_name or database_name
                table_name = selected_table.table_name or table_name
            elif table_name:
                table_query = DataSourceTable.query.filter_by(
                    source_id=str(datasource_id),
                    table_name=table_name
                )
                if database_name and database_name not in ('default', 'public'):
                    table_query = table_query.filter(DataSourceTable.schema_name == database_name)
                selected_table = table_query.first()
                if selected_table:
                    table_id = selected_table.table_id
                    if not database_name:
                        database_name = selected_table.schema_name

            if not table_name:
                return jsonify({'code': 400, 'message': 'table_name is required'}), 400

            task = ProbeTask(
                task_id=self._generate_id('CFP'),
                task_type='code_field',
                source_id=str(datasource_id) if datasource_id else None,
                table_id=selected_table.table_id if selected_table else table_id,
                status='PENDING',
                creator=g.user_id
            )
            db.session.add(task)
            db.session.flush()

            task.results = self._json_dumps({
                'task_name': task_name,
                'database_name': database_name,
                'table_name': table_name,
                'table_id': selected_table.table_id if selected_table else table_id,
                'params_config': params_config,
                'enable_ai_judgement': enable_ai_judgement
            })
            db.session.commit()
            self._log_task_stage(task.task_id, task.task_type, 'TASK_CREATED', 'task created and queued')

            self._execute_code_field_probe_task_async(task.task_id)

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': task.to_dict()
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def create_code_field_ai_backfill_task(self):
        try:
            data = request.get_json() or {}
            source_id = str(data.get('source_id') or '').strip()
            table_id = str(data.get('table_id') or '').strip()
            table_name = str(data.get('table_name') or '').strip()
            only_missing = self._to_bool(data.get('only_missing'), default=True)
            force = self._to_bool(data.get('force'), default=False)
            limit = int(data.get('limit') or 200)
            limit = max(1, min(limit, 2000))

            if not source_id:
                return jsonify({'code': 400, 'message': 'source_id is required'}), 400

            source = DataSource.query.filter_by(source_id=source_id).first()
            if not source:
                return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

            source_type = str(source.source_type or '').upper()
            if source_type not in DataSourceConnector.DB_SOURCE_TYPES:
                return jsonify({'code': 400, 'message': f'Code-field probe does not support source_type={source_type}'}), 400

            if table_id:
                selected_table = DataSourceTable.query.filter_by(
                    table_id=table_id,
                    source_id=source_id
                ).first()
                if not selected_table:
                    return jsonify({'code': 404, 'message': 'Table not found for this datasource'}), 404
                table_name = table_name or str(selected_table.table_name or '')
            elif table_name:
                selected_table = DataSourceTable.query.filter_by(
                    source_id=source_id,
                    table_name=table_name
                ).first()
                if selected_table:
                    table_id = str(selected_table.table_id or '')

            task = ProbeTask(
                task_id=self._generate_id('TASK'),
                task_type=self._code_field_ai_backfill_task_type,
                source_id=source_id,
                table_id=table_id if table_id else None,
                status='PENDING',
                creator=g.user_id
            )
            db.session.add(task)
            db.session.flush()

            task.results = self._json_dumps({
                'mode': 'code_field_ai_backfill',
                'source_id': source_id,
                'table_id': table_id,
                'table_name': table_name,
                'only_missing': bool(only_missing),
                'force': bool(force),
                'limit': int(limit)
            }, ensure_ascii=False)
            db.session.commit()
            self._log_task_stage(task.task_id, task.task_type, 'TASK_CREATED', 'task created and queued')

            self._execute_code_field_ai_backfill_task_async(task.task_id)

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': task.to_dict()
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def create_code_field_distinct_sync_task(self):
        try:
            data = request.get_json() or {}
            source_id = str(data.get('source_id') or '').strip()
            table_ids = data.get('table_ids') if isinstance(data.get('table_ids'), list) else []
            sub_types = data.get('result_sub_types') if isinstance(data.get('result_sub_types'), list) else []
            values_per_field = int(data.get('distinct_values_per_field') or 0)
            if values_per_field > 0:
                values_per_field = max(1, min(values_per_field, 50000))

            if not source_id:
                return jsonify({'code': 400, 'message': 'source_id is required'}), 400

            source = DataSource.query.filter_by(source_id=source_id).first()
            if not source:
                return jsonify({'code': 404, 'message': 'DataSource not found'}), 404

            source_type = str(source.source_type or '').upper()
            if source_type not in DataSourceConnector.DB_SOURCE_TYPES:
                return jsonify({'code': 400, 'message': f'Code-field distinct sync does not support source_type={source_type}'}), 400

            normalized_table_ids = []
            seen_table_ids = set()
            for raw in table_ids:
                tid = str(raw or '').strip()
                if not tid or tid in seen_table_ids:
                    continue
                seen_table_ids.add(tid)
                normalized_table_ids.append(tid)

            normalized_sub_types = []
            seen_sub_types = set()
            for raw in sub_types:
                st = str(raw or '').strip().upper()
                if not st or st in seen_sub_types:
                    continue
                seen_sub_types.add(st)
                normalized_sub_types.append(st)

            if normalized_table_ids:
                existing_count = DataSourceTable.query.filter(
                    DataSourceTable.source_id == source_id,
                    DataSourceTable.table_id.in_(normalized_table_ids)
                ).count()
                if existing_count != len(normalized_table_ids):
                    return jsonify({'code': 400, 'message': 'Some table_ids do not belong to current datasource'}), 400

            task = ProbeTask(
                task_id=self._generate_id('TASK'),
                task_type=self._code_field_distinct_sync_task_type,
                source_id=source_id,
                table_id=normalized_table_ids[0] if len(normalized_table_ids) == 1 else None,
                status='PENDING',
                creator=g.user_id
            )
            db.session.add(task)
            db.session.flush()

            task_name = f"代码字段值同步_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            task.results = self._json_dumps({
                'mode': 'code_field_distinct_sync',
                'task_name': task_name,
                'source_id': source_id,
                'table_ids': normalized_table_ids,
                'result_sub_types': normalized_sub_types,
                'distinct_values_per_field': int(values_per_field or 0),
                'sync_scope': {
                    'table_filter_count': len(normalized_table_ids),
                    'sub_type_filter_count': len(normalized_sub_types),
                }
            }, ensure_ascii=False)
            db.session.commit()

            self._log_task_stage(task.task_id, task.task_type, 'TASK_CREATED', 'code-field distinct sync task created and queued')
            self._execute_code_field_distinct_sync_task_async(task.task_id)

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': task.to_dict()
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def get_code_field_distinct_sync_task_detail(self, task_id):
        task = ProbeTask.query.filter_by(task_id=task_id).first()
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404
        if task.task_type != self._code_field_distinct_sync_task_type:
            return jsonify({'code': 400, 'message': 'Not a code-field distinct-sync task'}), 400

        payload = {
            'task': task.to_dict(),
            'task_log': self._read_task_log_tail(
                task.task_type,
                task.task_id,
                tail_lines=500
            )
        }

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': payload
        })

    def get_code_field_probe_task_detail(self, task_id):
        task = ProbeTask.query.filter_by(task_id=task_id).first()
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404
        if task.task_type != 'code_field':
            return jsonify({'code': 400, 'message': 'Not a code-field task'}), 400

        results = CodeFieldProbeResult.query.filter_by(task_id=task_id).all()
        payload = {
            'task': task.to_dict(),
            'results': [r.to_dict() for r in results],
            'task_log': self._read_task_log_tail(
                task.task_type,
                task.task_id,
                tail_lines=500
            )
        }

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': payload
        })

    def delete_code_field_probe_task(self, task_id):
        task = ProbeTask.query.filter_by(task_id=task_id).first()
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404
        if task.task_type != 'code_field':
            return jsonify({'code': 400, 'message': 'Not a code-field task'}), 400

        CodeFieldProbeResult.query.filter_by(task_id=task_id).delete()
        db.session.delete(task)
        db.session.commit()

        return jsonify({
            'code': 200,
            'message': 'success'
        })

    def retry_code_field_probe_task(self, task_id):
        task = ProbeTask.query.filter_by(task_id=task_id).first()
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404
        if task.task_type != 'code_field':
            return jsonify({'code': 400, 'message': 'Not a code-field task'}), 400

        task.status = 'PENDING'
        task.error_message = None
        task.start_time = None
        task.end_time = None
        task.duration = 0.0
        self._clear_task_stop(task.task_id)
        db.session.commit()
        self._log_task_stage(task.task_id, task.task_type, 'TASK_RETRY_QUEUED', 'task retry queued')

        self._execute_code_field_probe_task_async(task.task_id)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': task.to_dict()
        })
