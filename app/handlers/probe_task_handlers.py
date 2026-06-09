from flask import g, jsonify, request

from app.models import (
    CodeFieldProbeResult,
    DataQualityResult,
    DataSourceTable,
    ProbeTask,
    SensitiveFieldDetection,
    TableLevelProbeResult,
    db,
)


class ProbeTaskHandler:
    def __init__(
        self,
        generate_id_fn,
        safe_str_fn,
        ensure_table_level_probe_schema_fn,
        clear_task_stop_fn,
        execute_probe_task_async_fn,
        execute_code_field_probe_task_async_fn,
        execute_code_field_ai_backfill_task_async_fn,
        execute_table_level_probe_task_async_fn,
        execute_table_level_ai_backfill_task_async_fn,
        request_task_stop_fn,
        log_task_stage_fn,
        read_task_log_tail_fn,
        table_level_ai_backfill_task_type,
        table_level_ai_backfill_task_type_legacy,
        code_field_ai_backfill_task_type,
    ):
        self._generate_id = generate_id_fn
        self._safe_str = safe_str_fn
        self._ensure_table_level_probe_schema = ensure_table_level_probe_schema_fn
        self._clear_task_stop = clear_task_stop_fn
        self._execute_probe_task_async = execute_probe_task_async_fn
        self._execute_code_field_probe_task_async = execute_code_field_probe_task_async_fn
        self._execute_code_field_ai_backfill_task_async = execute_code_field_ai_backfill_task_async_fn
        self._execute_table_level_probe_task_async = execute_table_level_probe_task_async_fn
        self._execute_table_level_ai_backfill_task_async = execute_table_level_ai_backfill_task_async_fn
        self._request_task_stop = request_task_stop_fn
        self._log_task_stage = log_task_stage_fn
        self._read_task_log_tail = read_task_log_tail_fn
        self._table_level_ai_backfill_task_type = table_level_ai_backfill_task_type
        self._table_level_ai_backfill_task_type_legacy = table_level_ai_backfill_task_type_legacy
        self._code_field_ai_backfill_task_type = code_field_ai_backfill_task_type

    def get_probe_tasks(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        task_id = request.args.get('task_id', '').strip()
        source_id = request.args.get('source_id', '').strip()
        table_id = request.args.get('table_id', '').strip()
        table_name = request.args.get('table_name', '').strip()
        task_type = request.args.get('task_type', '')
        task_status = request.args.get('task_status', '')

        query = ProbeTask.query

        if task_id:
            query = query.filter(ProbeTask.task_id.ilike(f'%{task_id}%'))
        if source_id:
            query = query.filter(ProbeTask.source_id == source_id)
        if table_id:
            query = query.filter(ProbeTask.table_id == table_id)
        if table_name:
            query = query.outerjoin(DataSourceTable, ProbeTask.table_id == DataSourceTable.table_id).filter(
                db.or_(
                    DataSourceTable.table_name.ilike(f'%{table_name}%'),
                    ProbeTask.table_id.ilike(f'%{table_name}%')
                )
            )
        if task_type:
            if task_type in ('table_level', 'task_level'):
                query = query.filter(ProbeTask.task_type.in_(['table_level', 'task_level']))
            elif task_type in (self._table_level_ai_backfill_task_type, self._table_level_ai_backfill_task_type_legacy):
                query = query.filter(
                    ProbeTask.task_type.in_(
                        [self._table_level_ai_backfill_task_type, self._table_level_ai_backfill_task_type_legacy]
                    )
                )
            elif task_type == self._code_field_ai_backfill_task_type:
                query = query.filter(ProbeTask.task_type == self._code_field_ai_backfill_task_type)
            else:
                query = query.filter(ProbeTask.task_type == task_type)
        if task_status:
            query = query.filter(ProbeTask.status == task_status)

        pagination = query.order_by(ProbeTask.create_time.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': [t.to_dict() for t in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages
            }
        })

    def create_probe_task(self):
        try:
            data = request.get_json()
            task_type = data.get('task_type')
            source_id = data.get('source_id')
            table_id = data.get('table_id')

            if not task_type or not source_id:
                return jsonify({'code': 400, 'message': 'task_type and source_id are required'}), 400

            task = ProbeTask(
                task_id=self._generate_id('TASK'),
                task_type=task_type,
                source_id=source_id,
                table_id=table_id,
                status='PENDING',
                creator=g.user_id
            )
            db.session.add(task)
            db.session.commit()
            self._log_task_stage(task.task_id, task.task_type, 'TASK_CREATED', 'task created and queued')

            self._execute_probe_task_async(task.task_id)

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': task.to_dict()
            })
        except Exception as e:
            print(f"Error creating probe task: {str(e)}")
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def get_probe_task_detail(self, task_id):
        task = ProbeTask.query.get(task_id)
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404
        task_data = task.to_dict()
        task_data['task_log'] = self._read_task_log_tail(
            task.task_type,
            task.task_id,
            tail_lines=500
        )

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': task_data
        })

    def delete_probe_task(self, task_id):
        task = ProbeTask.query.get(task_id)
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404

        try:
            deleted_count = 0

            if task.task_type == 'quality':
                deleted_count = DataQualityResult.query.filter_by(
                    source_id=task.source_id,
                    table_id=task.table_id
                ).count()
                DataQualityResult.query.filter_by(
                    source_id=task.source_id,
                    table_id=task.table_id
                ).delete()

            elif task.task_type == 'sensitive':
                deleted_count = SensitiveFieldDetection.query.filter_by(
                    source_id=task.source_id,
                    table_id=task.table_id
                ).count()
                SensitiveFieldDetection.query.filter_by(
                    source_id=task.source_id,
                    table_id=task.table_id
                ).delete()
            elif task.task_type == 'code_field':
                deleted_count = CodeFieldProbeResult.query.filter_by(
                    task_id=task.task_id
                ).count()
                CodeFieldProbeResult.query.filter_by(
                    task_id=task.task_id
                ).delete()
            elif task.task_type == 'table_level':
                self._ensure_table_level_probe_schema()
                deleted_count = TableLevelProbeResult.query.filter_by(
                    task_id=task.task_id
                ).count()
                TableLevelProbeResult.query.filter_by(
                    task_id=task.task_id
                ).delete()
            elif task.task_type == self._code_field_ai_backfill_task_type:
                deleted_count = 0
            else:
                deleted_count = 0

            db.session.delete(task)
            db.session.commit()

            return jsonify({
                'code': 200,
                'message': f'删除成功，共删除 {deleted_count} 条探查结果记录'
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'code': 500, 'message': f'删除失败: {str(e)}'}), 500

    def retry_probe_task(self, task_id):
        task = ProbeTask.query.get(task_id)
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404

        task.status = 'PENDING'
        task.error_message = None
        task.start_time = None
        task.end_time = None
        task.duration = 0.0
        self._clear_task_stop(task.task_id)
        db.session.commit()
        self._log_task_stage(task.task_id, task.task_type, 'TASK_RETRY_QUEUED', 'task retry queued')

        if task.task_type == 'code_field':
            self._execute_code_field_probe_task_async(task.task_id)
        elif task.task_type == self._code_field_ai_backfill_task_type:
            self._execute_code_field_ai_backfill_task_async(task.task_id)
        elif task.task_type == 'table_level':
            self._execute_table_level_probe_task_async(task.task_id)
        elif task.task_type in (self._table_level_ai_backfill_task_type, self._table_level_ai_backfill_task_type_legacy):
            self._execute_table_level_ai_backfill_task_async(task.task_id)
        else:
            self._execute_probe_task_async(task.task_id)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': task.to_dict()
        })

    def stop_probe_task(self, task_id):
        task = ProbeTask.query.get(task_id)
        if not task:
            return jsonify({'code': 404, 'message': 'Task not found'}), 404

        if self._safe_str(task.status).upper() not in ('RUNNING', 'PENDING', 'STOPPING'):
            return jsonify({'code': 400, 'message': f'Task status {task.status} does not support stop'}), 400

        self._request_task_stop(task.task_id)
        if self._safe_str(task.status).upper() == 'RUNNING':
            task.status = 'STOPPING'
        task.error_message = 'Task stop requested by user'
        db.session.commit()
        self._log_task_stage(task.task_id, task.task_type, 'STOP_REQUEST', 'user requested task stop', 'WARN')

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': task.to_dict()
        })
