import io
import json
import zipfile
from datetime import datetime

import pandas as pd
from flask import g, jsonify, request, send_file
from sqlalchemy import and_, func, or_

from app.table_analysis_report_html import (
    build_safe_export_filename,
    build_table_analysis_report_html,
    has_exportable_report_content,
)
from app.models import (
    CodeFieldProbeResult,
    DataQualityResult,
    DataSource,
    DataSourceField,
    DataSourceTable,
    ProbeTask,
    SensitiveFieldDetection,
    TableLevelProbeResult,
    db,
)


class TableLevelHandler:
    def __init__(
        self,
        ensure_table_level_probe_schema_fn,
        safe_str_fn,
        to_bool_fn,
        json_dumps_fn,
        execute_table_level_ai_backfill_task_async_fn,
        execute_table_level_probe_task_async_fn,
        normalize_analysis_status_for_display_fn,
        parse_json_or_default_fn,
        format_percent_fn,
        sanitize_analysis_report_text_fn,
        render_table_comprehensive_report_text_fn,
        build_table_comprehensive_fallback_report_fn,
        format_datetime_fn,
        generate_id_fn,
        lifecycle_review_min_conf,
        table_level_ai_backfill_task_type,
        app_logger,
    ):
        self._ensure_table_level_probe_schema = ensure_table_level_probe_schema_fn
        self._safe_str = safe_str_fn
        self._to_bool = to_bool_fn
        self._json_dumps = json_dumps_fn
        self._execute_table_level_ai_backfill_task_async = execute_table_level_ai_backfill_task_async_fn
        self._execute_table_level_probe_task_async = execute_table_level_probe_task_async_fn
        self._normalize_analysis_status_for_display = normalize_analysis_status_for_display_fn
        self._parse_json_or_default = parse_json_or_default_fn
        self._format_percent = format_percent_fn
        self._sanitize_analysis_report_text = sanitize_analysis_report_text_fn
        self._render_table_comprehensive_report_text = render_table_comprehensive_report_text_fn
        self._build_table_comprehensive_fallback_report = build_table_comprehensive_fallback_report_fn
        self._format_datetime = format_datetime_fn
        self._generate_id = generate_id_fn
        self._lifecycle_review_min_conf = lifecycle_review_min_conf
        self._table_level_ai_backfill_task_type = table_level_ai_backfill_task_type
        self._app_logger = app_logger

    TABLE_ANALYSIS_EXPORT_BATCH_MAX = 100

    def _load_table_level_analysis_payload(self, source_id, table_id='', table_name=''):
        source_id = self._safe_str(source_id)
        table_id = self._safe_str(table_id)
        table_name = self._safe_str(table_name)
        if not source_id or (not table_id and not table_name):
            return None, 'source_id and table_id/table_name are required'

        query = TableLevelProbeResult.query.filter(TableLevelProbeResult.source_id == source_id)
        if table_id:
            query = query.filter(TableLevelProbeResult.table_id == table_id)
        else:
            query = query.filter(TableLevelProbeResult.table_name == table_name)

        row = query.order_by(
            TableLevelProbeResult.aggregated_at.desc(),
            TableLevelProbeResult.id.desc()
        ).first()
        if not row:
            return None, 'Table-level report not found'

        data = self._normalize_analysis_status_for_display(row.to_dict())
        report_json = data.get('analysis_report_json') if isinstance(data.get('analysis_report_json'), dict) else {}
        report_text = self._sanitize_analysis_report_text(data.get('analysis_report_text'))
        if not report_text and report_json:
            report_text = self._render_table_comprehensive_report_text(report_json)
        if not report_text:
            fallback_input = self._parse_json_or_default(data.get('analysis_input_snapshot'), {})
            fallback_report = self._build_table_comprehensive_fallback_report(
                fallback_input if isinstance(fallback_input, dict) else {},
                fallback_reason='NO_ANALYSIS_DATA'
            )
            report_json = report_json if report_json else fallback_report
            report_text = self._render_table_comprehensive_report_text(report_json)

        payload = {
            'source_id': data.get('source_id'),
            'table_id': data.get('table_id'),
            'table_name': data.get('table_name'),
            'table_name_cn': data.get('table_name_cn'),
            'schema_name': data.get('schema_name'),
            'analysis_report_status': data.get('analysis_report_status') or 'SKIPPED',
            'analysis_report_model': data.get('analysis_report_model'),
            'analysis_report_error': data.get('analysis_report_error'),
            'analysis_report_generated_at': data.get('analysis_report_generated_at'),
            'analysis_report_text': report_text,
            'analysis_report_json': report_json,
            'analysis_input_snapshot': data.get('analysis_input_snapshot') or {},
            'analysis_elapsed_ms': data.get('analysis_elapsed_ms'),
            'business_semantic': data.get('business_semantic') or report_json.get('business_semantic') or {},
            'business_semantic_status': data.get('business_semantic_status'),
            'business_semantic_model': data.get('business_semantic_model'),
            'business_semantic_error': data.get('business_semantic_error'),
            'business_semantic_generated_at': data.get('business_semantic_generated_at'),
        }
        return payload, None

    def create_table_level_ai_backfill_task(self):
        self._ensure_table_level_probe_schema()
        data = request.get_json() or {}
        source_id = self._safe_str(data.get('source_id'))
        table_id = self._safe_str(data.get('table_id'))
        only_missing = self._to_bool(data.get('only_missing'), default=True)
        force = self._to_bool(data.get('force'), default=False)
        limit = int(data.get('limit') or 100)
        limit = max(1, min(limit, 2000))

        if not source_id:
            return jsonify({'code': 400, 'message': 'source_id is required'}), 400

        source = DataSource.query.filter_by(source_id=source_id).first()
        if not source:
            return jsonify({'code': 404, 'message': 'Data source not found'}), 404

        if table_id:
            table = DataSourceTable.query.filter_by(table_id=table_id, source_id=source_id).first()
            if not table:
                return jsonify({'code': 404, 'message': 'Table not found for this source'}), 404

        task = ProbeTask(
            task_id=self._generate_id('TASK'),
            task_type=self._table_level_ai_backfill_task_type,
            source_id=source_id,
            table_id=table_id if table_id else None,
            status='PENDING',
            creator=g.user_id
        )
        db.session.add(task)
        db.session.flush()
        task.results = self._json_dumps({
            'mode': 'table_level_ai_backfill',
            'source_id': source_id,
            'table_id': table_id,
            'only_missing': only_missing,
            'force': force,
            'limit': limit
        }, ensure_ascii=False)
        db.session.commit()

        self._execute_table_level_ai_backfill_task_async(task.task_id)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': task.to_dict()
        })

    def create_table_level_probe_task(self):
        self._ensure_table_level_probe_schema()
        data = request.get_json() or {}
        source_id = self._safe_str(data.get('source_id'))
        table_id = self._safe_str(data.get('table_id'))
        enable_ai_judgement = self._to_bool(data.get('enable_ai_judgement'), default=True)
        if not source_id:
            return jsonify({'code': 400, 'message': 'source_id is required'}), 400
        source = DataSource.query.filter_by(source_id=source_id).first()
        if not source:
            return jsonify({'code': 404, 'message': 'Data source not found'}), 404
        if table_id:
            table = DataSourceTable.query.filter_by(table_id=table_id, source_id=source_id).first()
            if not table:
                return jsonify({'code': 404, 'message': 'Table not found for this source'}), 404

        task = ProbeTask(
            task_id=self._generate_id('TASK'),
            task_type='table_level',
            source_id=source_id,
            table_id=table_id if table_id else None,
            status='PENDING',
            creator=g.user_id
        )
        db.session.add(task)
        db.session.flush()
        task.results = self._json_dumps({
            'mode': 'table_level_probe',
            'source_id': source_id,
            'table_id': table_id,
            'enable_ai_judgement': bool(enable_ai_judgement)
        }, ensure_ascii=False)
        db.session.commit()
        self._execute_table_level_probe_task_async(task.task_id)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': task.to_dict()
        })

    def get_table_level_probe_tasks(self):
        self._ensure_table_level_probe_schema()
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        source_id = self._safe_str(request.args.get('source_id', ''))
        query = ProbeTask.query.filter_by(task_type='table_level')
        if source_id:
            query = query.filter(ProbeTask.source_id == source_id)
        pagination = query.order_by(ProbeTask.create_time.desc()).paginate(page=page, per_page=per_page, error_out=False)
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

    def get_table_level_report(self):
        self._ensure_table_level_probe_schema()
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 50, type=int)
        page = max(1, page)
        per_page = max(1, min(per_page, 500))

        source_id = self._safe_str(request.args.get('source_id', ''))
        table_keyword = self._safe_str(request.args.get('table_keyword', ''))
        table_type = self._safe_str(request.args.get('table_type', '')).upper()

        query = TableLevelProbeResult.query
        if source_id:
            query = query.filter(TableLevelProbeResult.source_id == source_id)
        if table_keyword:
            token = f'%{table_keyword}%'
            query = query.filter(
                or_(
                    TableLevelProbeResult.table_name.ilike(token),
                    TableLevelProbeResult.table_name_cn.ilike(token)
                )
            )
        if table_type:
            query = query.filter(
                or_(
                    TableLevelProbeResult.final_table_type == table_type,
                    and_(
                        TableLevelProbeResult.final_table_type.is_(None),
                        TableLevelProbeResult.table_type == table_type
                    )
                )
            )

        pagination = query.order_by(
            TableLevelProbeResult.table_name.asc(),
            TableLevelProbeResult.aggregated_at.desc()
        ).paginate(page=page, per_page=per_page, error_out=False)
        page_items = []
        for item in pagination.items:
            row = self._normalize_analysis_status_for_display(item.to_dict())
            lifecycle_decision = self._parse_json_or_default((row.get('rule_detail') or {}).get('lifecycle_decision'), {})
            if isinstance(lifecycle_decision, dict):
                row['lifecycle_review_status'] = self._safe_str(lifecycle_decision.get('review_status')) or (
                    'PASS' if (self._safe_str(row.get('lifecycle_source')) == 'AI' and (row.get('lifecycle_confidence') or 0) >= float(self._lifecycle_review_min_conf))
                    else 'NEED_REVIEW'
                )
                row['lifecycle_fallback_reason'] = self._safe_str(lifecycle_decision.get('fallback_reason'))
            else:
                row['lifecycle_review_status'] = 'NEED_REVIEW'
                row['lifecycle_fallback_reason'] = ''
            page_items.append(row)

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': page_items,
                'total': pagination.total,
                'page': pagination.page,
                'per_page': per_page,
                'pages': pagination.pages
            }
        })

    def export_table_level_report(self):
        source_id = self._safe_str(request.args.get('source_id', ''))
        table_keyword = self._safe_str(request.args.get('table_keyword', ''))
        table_type = self._safe_str(request.args.get('table_type', '')).upper()

        query = TableLevelProbeResult.query
        if source_id:
            query = query.filter(TableLevelProbeResult.source_id == source_id)
        if table_keyword:
            token = f'%{table_keyword}%'
            query = query.filter(
                or_(
                    TableLevelProbeResult.table_name.ilike(token),
                    TableLevelProbeResult.table_name_cn.ilike(token)
                )
            )
        if table_type:
            query = query.filter(
                or_(
                    TableLevelProbeResult.final_table_type == table_type,
                    and_(
                        TableLevelProbeResult.final_table_type.is_(None),
                        TableLevelProbeResult.table_type == table_type
                    )
                )
            )

        rows = [
            self._normalize_analysis_status_for_display(item.to_dict())
            for item in query.order_by(TableLevelProbeResult.table_name.asc()).all()
        ]

        records = []
        for row in rows:
            lifecycle_decision = self._parse_json_or_default((row.get('rule_detail') or {}).get('lifecycle_decision'), {})
            if not isinstance(lifecycle_decision, dict):
                lifecycle_decision = {}
            lifecycle_review_status = self._safe_str(lifecycle_decision.get('review_status'))
            lifecycle_fallback_reason = self._safe_str(lifecycle_decision.get('fallback_reason'))
            lifecycle_ai_reason = self._safe_str(lifecycle_decision.get('ai_reason'))
            lifecycle_ai_evidence = self._safe_str(lifecycle_decision.get('ai_evidence'))
            lifecycle_detail_text = '；'.join([
                f"标签={self._safe_str(row.get('lifecycle_stage_full')) or '-'}",
                f"置信度={self._format_percent(row.get('lifecycle_confidence'))}",
                f"来源={self._safe_str(row.get('lifecycle_source')) or '-'}",
                f"复核状态={lifecycle_review_status or '-'}",
                f"回退原因={lifecycle_fallback_reason or '-'}",
                f"AI理由={lifecycle_ai_reason or '-'}",
                f"AI证据={lifecycle_ai_evidence or '-'}",
            ])
            analysis_json = row.get('analysis_report_json') if isinstance(row.get('analysis_report_json'), dict) else {}
            analysis_text = self._sanitize_analysis_report_text(row.get('analysis_report_text'))
            if not analysis_text and analysis_json:
                analysis_text = self._render_table_comprehensive_report_text(analysis_json)

            records.append({
                '数据源ID': row.get('source_id'),
                '表ID': row.get('table_id'),
                '表名': row.get('table_name'),
                '表中文名': row.get('table_name_cn'),
                'Schema': row.get('schema_name'),
                '最终表类型': row.get('final_table_type'),
                '判定来源': row.get('decision_source'),
                '业务标签': ', '.join(row.get('final_business_tags') or []),
                '生命周期标签': row.get('lifecycle_stage_full'),
                '生命周期标签详情': lifecycle_detail_text,
                '生命周期置信度': self._format_percent(row.get('lifecycle_confidence')),
                '生命周期来源': row.get('lifecycle_source'),
                'AI状态': row.get('ai_status'),
                'AI置信度': self._format_percent(row.get('ai_confidence')),
                'AI模型': row.get('ai_model'),
                '表类型(中文)': row.get('table_type_label'),
                '表类型置信度': self._format_percent(row.get('table_type_confidence')),
                '总行数': row.get('row_count'),
                '物理主键': ', '.join(row.get('physical_primary_keys') or []),
                '逻辑主键': ', '.join(row.get('logical_primary_keys') or []),
                '时间增量字段': row.get('time_increment_field'),
                '时间增量最小值': row.get('time_increment_min'),
                '时间增量最大值': row.get('time_increment_max'),
                '近7日日均增量': row.get('avg_daily_increment_7d'),
                '敏感字段数': row.get('sensitive_field_count'),
                '高完整度字段数': row.get('high_completeness_fields'),
                '中完整度字段数': row.get('mid_completeness_fields'),
                '低完整度字段数': row.get('low_completeness_fields'),
                '代码字段数': row.get('code_field_count'),
                '疑似代码字段数': row.get('suspect_field_count'),
                '非代码字段数': row.get('non_code_field_count'),
                '逻辑外键字段数': row.get('logical_foreign_key_count'),
                '平均标准匹配率': self._format_percent(row.get('avg_standard_match_rate')),
                '最近质量探查时间': row.get('quality_last_probe_time'),
                '最近敏感探查时间': row.get('sensitive_last_probe_time'),
                '最近代码探查时间': row.get('code_last_probe_time'),
                '综合分析状态': row.get('analysis_report_status'),
                '综合分析模型': row.get('analysis_report_model'),
                '综合分析生成时间': row.get('analysis_report_generated_at'),
                '综合分析报告': analysis_text,
                '综合分析错误': row.get('analysis_report_error'),
                '聚合时间': row.get('aggregated_at'),
            })

        df = pd.DataFrame(records)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='表级数据探查')
        output.seek(0)

        return send_file(
            output,
            as_attachment=True,
            download_name=f'table_level_probe_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx',
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

    def get_table_level_report_analysis(self):
        try:
            self._ensure_table_level_probe_schema()
            source_id = self._safe_str(request.args.get('source_id', ''))
            table_id = self._safe_str(request.args.get('table_id', ''))
            table_name = self._safe_str(request.args.get('table_name', ''))
            payload, err = self._load_table_level_analysis_payload(source_id, table_id=table_id, table_name=table_name)
            if err:
                status = 404 if err == 'Table-level report not found' else 400
                return jsonify({'code': status, 'message': err}), status
            return jsonify({'code': 200, 'message': 'success', 'data': payload})
        except Exception as e:
            self._app_logger.exception('Failed to load table-level analysis report')
            return jsonify({'code': 500, 'message': f'load table-level analysis failed: {self._safe_str(e)}'}), 500

    def export_table_level_report_analysis(self):
        try:
            self._ensure_table_level_probe_schema()
            source_id = self._safe_str(request.args.get('source_id', ''))
            table_id = self._safe_str(request.args.get('table_id', ''))
            table_name = self._safe_str(request.args.get('table_name', ''))
            payload, err = self._load_table_level_analysis_payload(source_id, table_id=table_id, table_name=table_name)
            if err:
                status = 404 if err == 'Table-level report not found' else 400
                return jsonify({'code': status, 'message': err}), status
            if not has_exportable_report_content(payload):
                return jsonify({'code': 400, 'message': '该表暂无可导出的综合分析报告内容'}), 400

            html_content = build_table_analysis_report_html(payload)
            output = io.BytesIO(html_content.encode('utf-8'))
            output.seek(0)
            return send_file(
                output,
                as_attachment=True,
                download_name=build_safe_export_filename(payload),
                mimetype='text/html; charset=utf-8',
            )
        except Exception as e:
            self._app_logger.exception('Failed to export table-level analysis report')
            return jsonify({'code': 500, 'message': f'export table-level analysis failed: {self._safe_str(e)}'}), 500

    def export_table_level_report_analysis_batch(self):
        try:
            self._ensure_table_level_probe_schema()
            data = request.get_json() or {}
            items = data.get('items') if isinstance(data.get('items'), list) else []
            if not items:
                return jsonify({'code': 400, 'message': 'items is required'}), 400
            if len(items) > self.TABLE_ANALYSIS_EXPORT_BATCH_MAX:
                return jsonify({
                    'code': 400,
                    'message': f'批量导出最多支持 {self.TABLE_ANALYSIS_EXPORT_BATCH_MAX} 张表',
                }), 400

            seen = set()
            normalized_items = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                source_id = self._safe_str(item.get('source_id'))
                table_id = self._safe_str(item.get('table_id'))
                table_name = self._safe_str(item.get('table_name'))
                if not source_id or (not table_id and not table_name):
                    continue
                dedup_key = (source_id, table_id or table_name)
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                normalized_items.append({
                    'source_id': source_id,
                    'table_id': table_id,
                    'table_name': table_name,
                })

            if not normalized_items:
                return jsonify({'code': 400, 'message': '没有有效的导出项（需 source_id + table_id/table_name）'}), 400

            included = []
            skipped = 0
            used_names = set()
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
                for item in normalized_items:
                    payload, err = self._load_table_level_analysis_payload(
                        item['source_id'],
                        table_id=item.get('table_id'),
                        table_name=item.get('table_name'),
                    )
                    if err or not payload or not has_exportable_report_content(payload):
                        skipped += 1
                        continue
                    filename = build_safe_export_filename(payload)
                    if filename in used_names:
                        stem = filename.rsplit('.', 1)[0]
                        suffix = 2
                        while f'{stem}_{suffix}.html' in used_names:
                            suffix += 1
                        filename = f'{stem}_{suffix}.html'
                    used_names.add(filename)
                    html_content = build_table_analysis_report_html(payload)
                    zf.writestr(filename, html_content.encode('utf-8'))
                    included.append(filename)

            if not included:
                return jsonify({'code': 400, 'message': '所选表均无可导出的综合分析报告内容'}), 400

            zip_buffer.seek(0)
            response = send_file(
                zip_buffer,
                as_attachment=True,
                download_name=f'table_level_analysis_reports_{datetime.now().strftime("%Y%m%d_%H%M%S")}.zip',
                mimetype='application/zip',
            )
            response.headers['X-Export-Included-Count'] = str(len(included))
            response.headers['X-Export-Skipped-Count'] = str(skipped)
            return response
        except Exception as e:
            self._app_logger.exception('Failed to batch export table-level analysis reports')
            return jsonify({'code': 500, 'message': f'batch export failed: {self._safe_str(e)}'}), 500

    def get_table_level_report_drilldown(self):
        source_id = self._safe_str(request.args.get('source_id', ''))
        table_id = self._safe_str(request.args.get('table_id', ''))
        table_name = self._safe_str(request.args.get('table_name', ''))
        metric = self._safe_str(request.args.get('metric', '')).lower()
        if not source_id or not (table_id or table_name) or not metric:
            return jsonify({'code': 400, 'message': 'source_id, table_id/table_name, metric are required'}), 400

        if metric == 'sensitive_field_count':
            query = SensitiveFieldDetection.query.filter(SensitiveFieldDetection.source_id == source_id)
            if table_id:
                query = query.filter(SensitiveFieldDetection.table_id == table_id)
            elif table_name:
                query = query.filter(SensitiveFieldDetection.table_name == table_name)
            rows = query.order_by(SensitiveFieldDetection.detection_time.desc()).all()
            dedup = {}
            for item in rows:
                key = (self._safe_str(item.field_name).lower(), self._safe_str(item.sensitive_type).lower())
                if key not in dedup:
                    dedup[key] = item
            payload = [{
                'field_name': item.field_name,
                'sensitive_type': item.sensitive_type,
                'sensitive_level': item.level_name or item.sensitive_level,
                'score': round(float(item.total_score or 0), 2),
                'match_rate': round(float(item.match_rate or 0), 2),
                'detection_time': self._format_datetime(item.detection_time)
            } for item in dedup.values()]
            return jsonify({'code': 200, 'message': 'success', 'data': payload})

        if metric in ('high_completeness_fields', 'mid_completeness_fields', 'low_completeness_fields'):
            query = DataQualityResult.query.filter(DataQualityResult.source_id == source_id)

            normalized_names = set()
            if table_name:
                normalized_names.add(self._safe_str(table_name))
                if '.' in table_name:
                    normalized_names.add(self._safe_str(table_name.split('.')[-1]))

            candidate_table_ids = set()
            if table_id:
                candidate_table_ids.add(self._safe_str(table_id))
            if normalized_names:
                table_meta_rows = DataSourceTable.query.filter(
                    DataSourceTable.source_id == source_id,
                    or_(*[func.lower(DataSourceTable.table_name) == self._safe_str(name).lower() for name in normalized_names if self._safe_str(name)])
                ).all()
                for meta in table_meta_rows:
                    if meta and meta.table_id:
                        candidate_table_ids.add(self._safe_str(meta.table_id))

            candidate_field_ids = set()
            if candidate_table_ids:
                field_rows = DataSourceField.query.filter(
                    DataSourceField.source_id == source_id,
                    DataSourceField.table_id.in_(list(candidate_table_ids))
                ).all()
                for field_row in field_rows:
                    if field_row and field_row.field_id:
                        candidate_field_ids.add(self._safe_str(field_row.field_id))

            filter_clauses = []
            if candidate_table_ids:
                filter_clauses.append(DataQualityResult.table_id.in_(list(candidate_table_ids)))
            if normalized_names:
                filter_clauses.append(func.lower(DataQualityResult.table_name).in_([self._safe_str(n).lower() for n in normalized_names if self._safe_str(n)]))
            if candidate_field_ids:
                filter_clauses.append(DataQualityResult.field_id.in_(list(candidate_field_ids)))
            if filter_clauses:
                query = query.filter(or_(*filter_clauses))

            quality_rows = query.order_by(DataQualityResult.check_time.desc()).all()
            latest_by_field = {}
            for item in quality_rows:
                field_key = self._safe_str(item.field_name).lower()
                if (not field_key) and item.field_id:
                    field_meta = DataSourceField.query.get(item.field_id)
                    if field_meta:
                        field_key = self._safe_str(field_meta.field_name).lower()
                if not field_key:
                    continue
                if field_key not in latest_by_field:
                    latest_by_field[field_key] = item
            payload = []
            for field_key, item in latest_by_field.items():
                rate = float(item.completeness_rate or 0)
                level = 'low'
                if rate >= 95:
                    level = 'high'
                elif rate >= 80:
                    level = 'mid'
                if (
                    (metric == 'high_completeness_fields' and level != 'high') or
                    (metric == 'mid_completeness_fields' and level != 'mid') or
                    (metric == 'low_completeness_fields' and level != 'low')
                ):
                    continue
                field_name_val = self._safe_str(item.field_name)
                if (not field_name_val) and item.field_id:
                    field_meta = DataSourceField.query.get(item.field_id)
                    if field_meta:
                        field_name_val = self._safe_str(field_meta.field_name)
                if not field_name_val:
                    field_name_val = field_key
                payload.append({
                    'field_name': field_name_val,
                    'completeness_rate': round(rate, 2),
                    'uniqueness_rate': round(float(item.uniqueness_rate or 0), 2),
                    'total_count': int(item.total_count or 0),
                    'null_count': int(item.null_count or 0),
                    'check_time': self._format_datetime(item.check_time)
                })
            return jsonify({'code': 200, 'message': 'success', 'data': payload})

        if metric in ('code_field_count', 'suspect_field_count', 'non_code_field_count', 'logical_foreign_key_count'):
            code_query = db.session.query(CodeFieldProbeResult, ProbeTask).outerjoin(
                ProbeTask, ProbeTask.task_id == CodeFieldProbeResult.task_id
            ).filter(ProbeTask.source_id == source_id)
            if table_id:
                code_query = code_query.filter(ProbeTask.table_id == table_id)
            code_rows = code_query.order_by(CodeFieldProbeResult.probed_at.desc()).all()
            latest_by_field = {}
            for code_item, task in code_rows:
                if table_name and self._safe_str(code_item.table_name) != table_name and not table_id:
                    continue
                field_key = self._safe_str(code_item.field_name).lower()
                if field_key and field_key not in latest_by_field:
                    latest_by_field[field_key] = (code_item, getattr(task, 'table_id', None))
            target = {
                'code_field_count': 'CODE_FIELD',
                'suspect_field_count': 'SUSPECT_CODE_FIELD',
                'non_code_field_count': 'NOT_CODE_FIELD',
                'logical_foreign_key_count': 'LOGICAL_FOREIGN_KEY_FIELD'
            }.get(metric)
            field_cn_cache = {}
            payload = []
            for field_key, (item, task_table_id) in latest_by_field.items():
                if metric == 'logical_foreign_key_count':
                    if self._safe_str(item.result_sub_type) != target:
                        continue
                elif self._safe_str(item.probe_result) != target:
                    continue
                standard_match = item.standard_code_match
                if isinstance(standard_match, str):
                    try:
                        standard_match = json.loads(standard_match)
                    except Exception:
                        standard_match = None

                field_name_cn = None
                cn_cache_key = (source_id, self._safe_str(task_table_id), field_key)
                if cn_cache_key in field_cn_cache:
                    field_name_cn = field_cn_cache[cn_cache_key]
                else:
                    query = DataSourceField.query.filter(
                        DataSourceField.source_id == source_id,
                        func.lower(DataSourceField.field_name) == field_key
                    )
                    if task_table_id:
                        query = query.filter(DataSourceField.table_id == task_table_id)
                    field_meta = query.first()
                    field_name_cn = field_meta.field_name_cn if field_meta else None
                    field_cn_cache[cn_cache_key] = field_name_cn

                payload.append({
                    'field_name': item.field_name,
                    'field_name_cn': field_name_cn,
                    'probe_result': item.probe_result,
                    'result_sub_type': item.result_sub_type,
                    'enum_count': int(item.enum_count or 0),
                    'standard_code_match': standard_match,
                    'probed_at': self._format_datetime(item.probed_at)
                })
            return jsonify({'code': 200, 'message': 'success', 'data': payload})

        return jsonify({'code': 400, 'message': 'unsupported metric'}), 400
