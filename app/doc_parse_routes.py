"""文件智能解析 API 路由注册。"""


def register_doc_parse_routes(
    app,
    *,
    require_login,
    require_permission,
    ensure_doc_parse_schema,
    generate_id,
    handlers,
    execute_doc_parse_batch_async,
    execute_doc_review_batch_async,
):
    parse_api = handlers['parse']
    template_api = handlers['template']
    review_api = handlers['review']

    @app.route('/api/v1/doc-parse/limits', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_upload_limits():
        ensure_doc_parse_schema()
        return parse_api.get_upload_limits()

    @app.route('/api/v1/doc-parse/batches', methods=['POST'])
    @require_login
    @require_permission('doc.parse.write')
    def doc_parse_create_batch():
        ensure_doc_parse_schema()
        return parse_api.create_batch()

    @app.route('/api/v1/doc-parse/batches', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_list_batches():
        ensure_doc_parse_schema()
        return parse_api.list_batches()

    @app.route('/api/v1/doc-parse/batches/<batch_id>', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_get_batch(batch_id):
        ensure_doc_parse_schema()
        return parse_api.get_batch(batch_id)

    @app.route('/api/v1/doc-parse/batches/<batch_id>/start', methods=['POST'])
    @require_login
    @require_permission('doc.parse.write')
    def doc_parse_start_batch(batch_id):
        ensure_doc_parse_schema()
        return parse_api.start_batch(batch_id, execute_doc_parse_batch_async)

    @app.route('/api/v1/doc-parse/batches/<batch_id>/stop', methods=['POST'])
    @require_login
    @require_permission('doc.parse.write')
    def doc_parse_stop_batch(batch_id):
        ensure_doc_parse_schema()
        return parse_api.stop_batch(batch_id)

    @app.route('/api/v1/doc-parse/batches/<batch_id>/retry', methods=['POST'])
    @require_login
    @require_permission('doc.parse.write')
    def doc_parse_retry_batch(batch_id):
        ensure_doc_parse_schema()
        return parse_api.retry_batch(batch_id, execute_doc_parse_batch_async)

    @app.route('/api/v1/doc-parse/batches/<batch_id>', methods=['DELETE'])
    @require_login
    @require_permission('doc.parse.write')
    def doc_parse_delete_batch(batch_id):
        ensure_doc_parse_schema()
        return parse_api.delete_batch(batch_id)

    @app.route('/api/v1/doc-parse/batches/<batch_id>/logs', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_batch_logs(batch_id):
        ensure_doc_parse_schema()
        return parse_api.get_batch_logs(batch_id)

    @app.route('/api/v1/doc-parse/files', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_list_files():
        ensure_doc_parse_schema()
        return parse_api.list_files()

    @app.route('/api/v1/doc-parse/files/stats', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_files_stats():
        ensure_doc_parse_schema()
        return parse_api.structured_fields_stats()

    @app.route('/api/v1/doc-parse/structured-fields', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_list_structured_fields():
        ensure_doc_parse_schema()
        return parse_api.list_structured_fields()

    @app.route('/api/v1/doc-parse/structured-fields/stats', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_structured_fields_stats():
        ensure_doc_parse_schema()
        return parse_api.structured_fields_stats()

    @app.route('/api/v1/doc-parse/structured-fields/export', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_export_structured_fields():
        ensure_doc_parse_schema()
        return parse_api.export_structured_fields()

    @app.route('/api/v1/doc-parse/structured-fields/files/<file_id>', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_get_structured_file_detail(file_id):
        ensure_doc_parse_schema()
        return parse_api.get_structured_file_detail(file_id)

    @app.route('/api/v1/doc-parse/files/<file_id>', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_get_file(file_id):
        ensure_doc_parse_schema()
        return parse_api.get_file(file_id)

    @app.route('/api/v1/doc-parse/files/<file_id>/tables', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_list_file_tables(file_id):
        ensure_doc_parse_schema()
        return parse_api.list_file_tables(file_id)

    @app.route('/api/v1/doc-parse/files/<file_id>/tables/<table_id>/rows', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_get_file_table_rows(file_id, table_id):
        ensure_doc_parse_schema()
        return parse_api.get_file_table_rows(file_id, table_id)

    @app.route('/api/v1/doc-parse/files/<file_id>/tables/export', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_export_file_tables(file_id):
        ensure_doc_parse_schema()
        return parse_api.export_file_tables(file_id)

    @app.route('/api/v1/doc-parse/files/<file_id>/re-extract', methods=['POST'])
    @require_login
    @require_permission('doc.parse.write')
    def doc_parse_re_extract_file(file_id):
        ensure_doc_parse_schema()
        return parse_api.re_extract_file(file_id)

    @app.route('/api/v1/doc-parse/files/<file_id>/download', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_download_file(file_id):
        ensure_doc_parse_schema()
        return parse_api.download_file(file_id)

    @app.route('/api/v1/doc-parse/files/export', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_export_files():
        ensure_doc_parse_schema()
        return parse_api.export_files()

    @app.route('/api/v1/doc-parse/templates', methods=['GET'])
    @require_login
    @require_permission('doc.template.read')
    def doc_parse_list_templates():
        ensure_doc_parse_schema()
        return template_api.list_templates()

    @app.route('/api/v1/doc-parse/templates', methods=['POST'])
    @require_login
    @require_permission('doc.template.write')
    def doc_parse_create_template():
        ensure_doc_parse_schema()
        return template_api.create_template()

    @app.route('/api/v1/doc-parse/templates/<template_id>', methods=['GET'])
    @require_login
    @require_permission('doc.template.read')
    def doc_parse_get_template(template_id):
        ensure_doc_parse_schema()
        return template_api.get_template(template_id)

    @app.route('/api/v1/doc-parse/templates/<template_id>', methods=['PUT'])
    @require_login
    @require_permission('doc.template.write')
    def doc_parse_update_template(template_id):
        ensure_doc_parse_schema()
        return template_api.update_template(template_id)

    @app.route('/api/v1/doc-parse/templates/<template_id>', methods=['DELETE'])
    @require_login
    @require_permission('doc.template.write')
    def doc_parse_delete_template(template_id):
        ensure_doc_parse_schema()
        return template_api.delete_template(template_id)

    @app.route('/api/v1/doc-parse/templates/<template_id>/test', methods=['POST'])
    @require_login
    @require_permission('doc.template.write')
    def doc_parse_test_template(template_id):
        ensure_doc_parse_schema()
        return template_api.test_template(template_id)

    @app.route('/api/v1/doc-parse/templates/import-preset/<preset_code>', methods=['POST'])
    @require_login
    @require_permission('doc.template.write')
    def doc_parse_import_preset(preset_code):
        ensure_doc_parse_schema()
        return template_api.import_preset(preset_code)

    @app.route('/api/v1/doc-parse/templates/import-lifecycle-presets', methods=['POST'])
    @require_login
    @require_permission('doc.template.write')
    def doc_parse_import_lifecycle_presets():
        ensure_doc_parse_schema()
        return template_api.import_lifecycle_presets()

    @app.route('/api/v1/doc-parse/review-batches', methods=['POST'])
    @require_login
    @require_permission('doc.review.run')
    def doc_parse_create_review_batch():
        ensure_doc_parse_schema()
        return review_api.create_review_batch(execute_doc_review_batch_async)

    @app.route('/api/v1/doc-parse/review-batches', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_list_review_batches():
        ensure_doc_parse_schema()
        return review_api.list_review_batches()

    @app.route('/api/v1/doc-parse/review-batches/<review_batch_id>', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_get_review_batch(review_batch_id):
        ensure_doc_parse_schema()
        return review_api.get_review_batch(review_batch_id)

    @app.route('/api/v1/doc-parse/review-batches/<review_batch_id>/retry', methods=['POST'])
    @require_login
    @require_permission('doc.review.run')
    def doc_parse_retry_review_batch(review_batch_id):
        ensure_doc_parse_schema()
        return review_api.retry_review_batch(review_batch_id, execute_doc_review_batch_async)

    @app.route('/api/v1/doc-parse/review-batches/<review_batch_id>/stop', methods=['POST'])
    @require_login
    @require_permission('doc.review.run')
    def doc_parse_stop_review_batch(review_batch_id):
        ensure_doc_parse_schema()
        return review_api.stop_review_batch(review_batch_id)

    @app.route('/api/v1/doc-parse/review-batches/<review_batch_id>', methods=['DELETE'])
    @require_login
    @require_permission('doc.review.run')
    def doc_parse_delete_review_batch(review_batch_id):
        ensure_doc_parse_schema()
        return review_api.delete_review_batch(review_batch_id)

    @app.route('/api/v1/doc-parse/review-batches/<review_batch_id>/logs', methods=['GET'])
    @require_login
    @require_permission('doc.parse.read')
    def doc_parse_review_logs(review_batch_id):
        ensure_doc_parse_schema()
        return review_api.get_review_logs(review_batch_id)

    @app.route('/api/v1/doc-parse/review-batches/backfill-template-reextract', methods=['POST'])
    @require_login
    @require_permission('doc.review.run')
    def doc_parse_backfill_template_reextract():
        """历史补救：对已纠正模板但未重抽的文件批量重抽（可选重跑字段复核）。"""
        ensure_doc_parse_schema()
        return review_api.backfill_template_correction_reextract()
