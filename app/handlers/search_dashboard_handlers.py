from flask import g, jsonify, request

from app.models import (
    DataSource,
    DataSourceField,
    DataSourceTable,
    ExceptionRecord,
    GovernanceRule,
    RuleExecutionLog,
    SearchHistory,
    SensitiveFieldDetection,
    db,
)


class SearchDashboardHandler:
    def __init__(self, dedup_latest_rows_fn, sensitive_latest_key_fn):
        self._dedup_latest_rows = dedup_latest_rows_fn
        self._sensitive_latest_key = sensitive_latest_key_fn

    def search_fields(self):
        keyword = request.args.get('keyword', '')
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)

        if not keyword:
            return jsonify({'code': 400, 'message': 'Keyword is required'}), 400

        history = SearchHistory(
            user_id=g.user_id,
            keyword=keyword,
            search_type='FIELD'
        )
        db.session.add(history)
        db.session.commit()

        query = DataSourceField.query.filter(
            (DataSourceField.field_name.ilike(f'%{keyword}%')) |
            (DataSourceField.field_name_cn.ilike(f'%{keyword}%'))
        )

        pagination = query.order_by(DataSourceField.create_time.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )

        results = []
        for field in pagination.items:
            field_dict = field.to_dict()
            table = DataSourceTable.query.get(field.table_id)
            if table:
                field_dict['table_name'] = table.table_name
                source = DataSource.query.get(table.source_id)
                if source:
                    field_dict['source_name'] = source.source_name
            results.append(field_dict)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': results,
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages
            }
        })

    def get_search_history(self):
        histories = SearchHistory.query.filter_by(user_id=g.user_id).order_by(SearchHistory.search_time.desc()).limit(10).all()

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': [h.to_dict() for h in histories]
        })

    def get_dashboard_overview(self):
        try:
            total_sources = DataSource.query.count()
            total_tables = DataSourceTable.query.count()
            total_fields = DataSourceField.query.count()
            sensitive_rows = SensitiveFieldDetection.query.order_by(
                SensitiveFieldDetection.detection_time.desc(),
                SensitiveFieldDetection.detection_id.desc()
            ).all()
            total_sensitive = len(self._dedup_latest_rows(sensitive_rows, self._sensitive_latest_key))

            try:
                total_rules = GovernanceRule.query.count()
            except:
                total_rules = 0

            try:
                pending_exceptions = ExceptionRecord.query.filter_by(status='PENDING').count()
            except:
                pending_exceptions = 0

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': {
                    'total_sources': total_sources,
                    'total_tables': total_tables,
                    'total_fields': total_fields,
                    'total_sensitive': total_sensitive,
                    'total_rules': total_rules,
                    'pending_exceptions': pending_exceptions
                }
            })
        except Exception as e:
            print(f"Dashboard overview error: {str(e)}")
            return jsonify({
                'code': 200,
                'message': 'success',
                'data': {
                    'total_sources': 0,
                    'total_tables': 0,
                    'total_fields': 0,
                    'total_sensitive': 0,
                    'total_rules': 0,
                    'pending_exceptions': 0
                }
            })

    def get_recent_activities(self):
        limit = request.args.get('limit', 10, type=int)

        activities = []

        logs = RuleExecutionLog.query.order_by(RuleExecutionLog.execute_time.desc()).limit(limit).all()
        for log in logs:
            rule = GovernanceRule.query.get(log.rule_id)
            activities.append({
                'type': 'rule_execution',
                'time': log.execute_time.strftime('%Y-%m-%d %H:%M:%S'),
                'content': f'规则 "{rule.rule_name if rule else log.rule_id}" 执行{"成功" if log.execute_result == "SUCCESS" else "失败"}',
                'status': log.execute_result
            })

        detections_raw = SensitiveFieldDetection.query.order_by(
            SensitiveFieldDetection.detection_time.desc(),
            SensitiveFieldDetection.detection_id.desc()
        ).limit(max(limit * 5, limit)).all()
        detections = self._dedup_latest_rows(detections_raw, self._sensitive_latest_key)[:limit]
        for det in detections:
            activities.append({
                'type': 'sensitive_detection',
                'time': det.detection_time.strftime('%Y-%m-%d %H:%M:%S'),
                'content': f'发现敏感字段：{det.field_name}（{det.sensitive_type}）',
                'status': det.status
            })

        activities.sort(key=lambda x: x['time'], reverse=True)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': activities[:limit]
        })
