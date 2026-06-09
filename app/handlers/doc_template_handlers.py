import json
import os

from flask import jsonify, request

from app.doc_extract_engine import extract_fields
from app.doc_template_matcher import resolve_template
from app.doc_parse_engine import parse_single_file
from app.doc_lifecycle_template_presets import (
    LIFECYCLE_TEMPLATE_BUILDERS,
    build_lifecycle_template,
)
from app.doc_template_presets import (
    COMPLETION_ACCEPTANCE_EXTRACTION_RULES,
    COMPLETION_ACCEPTANCE_MATCH_CONFIG,
    PROJECT_APPROVAL_EXTRACTION_RULES,
    PROJECT_APPROVAL_MATCH_CONFIG,
    build_project_proposal_reply_template,
    build_standard_data_element_registry_template,
    normalize_template_schema,
)
from app.models import DocTemplate, db


class DocTemplateHandler:
    DEFAULT_TEMPLATES = [
        {
            'template_code': 'project_approval',
            'template_name': '立项批复',
            'category': '立项批复',
            'version': 3,
            'keywords': ['立项', '立项批复', '发改'],
            'match_config': PROJECT_APPROVAL_MATCH_CONFIG,
            'field_schema': [
                {'code': 'doc_title', 'name': '文件标题', 'required': True},
                {'code': 'project_name', 'name': '项目名称', 'required': True},
                {'code': 'approval_no', 'name': '批复文号', 'required': True},
                {'code': 'approval_date', 'name': '批复日期', 'required': True},
                {'code': 'approval_org', 'name': '批复机关', 'required': False},
                {'code': 'total_investment', 'name': '总投资', 'required': False},
            ],
            'extraction_rules': PROJECT_APPROVAL_EXTRACTION_RULES,
        },
        {
            'template_code': 'completion_acceptance',
            'template_name': '竣工验收批复',
            'category': '竣工验收批复',
            'version': 3,
            'keywords': ['竣工验收', '竣工', '验收批复'],
            'match_config': COMPLETION_ACCEPTANCE_MATCH_CONFIG,
            'field_schema': [
                {'code': 'doc_title', 'name': '文件标题', 'required': True},
                {'code': 'project_name', 'name': '项目名称', 'required': True},
                {'code': 'acceptance_no', 'name': '验收批复文号', 'required': True},
                {'code': 'acceptance_date', 'name': '验收日期', 'required': True},
                {'code': 'construction_unit', 'name': '建设单位', 'required': False},
            ],
            'extraction_rules': COMPLETION_ACCEPTANCE_EXTRACTION_RULES,
        },
        build_project_proposal_reply_template(),
        build_standard_data_element_registry_template(),
    ]

    PRESET_BUILDERS = {
        'project_proposal_reply': build_project_proposal_reply_template,
        'standard_data_element_registry': build_standard_data_element_registry_template,
        **{code: (lambda c=code: build_lifecycle_template(c)) for code in LIFECYCLE_TEMPLATE_BUILDERS},
    }

    def __init__(self, generate_id_fn, ensure_schema_fn, app_config):
        self._generate_id = generate_id_fn
        self._ensure_schema = ensure_schema_fn
        self._cfg = app_config

    def _creator(self):
        from flask import g
        user = getattr(g, 'current_user', None)
        if user:
            return user.display_name or user.username
        return 'system'

    def _apply_template_payload(self, row, item):
        row.template_name = item['template_name']
        row.category = item.get('category') or item['template_name']
        row.status = 'ACTIVE'
        row.version = int(item.get('version') or 1)
        row.keywords = json.dumps(item.get('keywords') or [], ensure_ascii=False)
        row.field_schema_json = json.dumps(item.get('field_schema') or {}, ensure_ascii=False)
        row.extraction_rules_json = json.dumps(item.get('extraction_rules') or {}, ensure_ascii=False)
        row.review_prompt = item.get('review_prompt') or row.review_prompt
        row.description = item.get('description') or f"系统预置模板：{item['template_name']}"
        if item.get('sample_file_path'):
            row.sample_file_path = item.get('sample_file_path')

    def _upsert_builtin_template(self, item):
        code = item['template_code']
        row = DocTemplate.query.filter_by(template_code=code).first()
        target_version = int(item.get('version') or 1)
        if row:
            if int(row.version or 0) >= target_version:
                # 同版本预置 schema 仍可能落后代码，对标准数据元表强制刷新 field_schema
                if code == 'standard_data_element_registry' and target_version == int(row.version or 0):
                    self._apply_template_payload(row, item)
                return row
            self._apply_template_payload(row, item)
            return row
        row = DocTemplate(
            template_id=self._generate_id('DTPL'),
            template_code=code,
            creator='system',
        )
        self._apply_template_payload(row, item)
        db.session.add(row)
        return row

    def ensure_default_templates(self):
        self._ensure_schema()
        for item in self.DEFAULT_TEMPLATES:
            self._upsert_builtin_template(item)
        db.session.commit()

    def import_preset(self, preset_code):
        builder = self.PRESET_BUILDERS.get(str(preset_code or '').strip())
        if not builder:
            return jsonify({'code': 400, 'message': f'未知预置模板: {preset_code}'}), 400
        item = builder()
        row = DocTemplate.query.filter_by(template_code=item['template_code']).first()
        if row:
            self._apply_template_payload(row, item)
        else:
            row = self._upsert_builtin_template(item)
        db.session.commit()
        return jsonify({
            'code': 200,
            'message': 'imported',
            'data': row.to_dict(),
        })

    def import_lifecycle_presets(self):
        """批量导入 11 类项目全生命周期预置模板。"""
        imported = []
        for code in LIFECYCLE_TEMPLATE_BUILDERS:
            item = build_lifecycle_template(code)
            row = DocTemplate.query.filter_by(template_code=item['template_code']).first()
            if row:
                self._apply_template_payload(row, item)
            else:
                row = self._upsert_builtin_template(item)
            imported.append(row.template_code)
        db.session.commit()
        return jsonify({
            'code': 200,
            'message': 'imported',
            'data': {'template_codes': imported, 'count': len(imported)},
        })

    def list_templates(self):
        self.ensure_default_templates()
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status = (request.args.get('status') or '').strip()
        keyword = (request.args.get('keyword') or '').strip()

        query = DocTemplate.query
        if status:
            query = query.filter(DocTemplate.status == status.upper())
        if keyword:
            query = query.filter(
                db.or_(
                    DocTemplate.template_name.ilike(f'%{keyword}%'),
                    DocTemplate.template_code.ilike(f'%{keyword}%'),
                    DocTemplate.category.ilike(f'%{keyword}%'),
                )
            )
        pagination = query.order_by(DocTemplate.update_time.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': [row.to_dict() for row in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
            },
        })

    def get_template(self, template_id):
        row = DocTemplate.query.get(template_id)
        if not row:
            return jsonify({'code': 404, 'message': 'Template not found'}), 404
        return jsonify({'code': 200, 'message': 'success', 'data': row.to_dict()})

    def _normalize_keywords(self, raw):
        if isinstance(raw, list):
            return raw
        if isinstance(raw, str):
            return [k.strip() for k in raw.split(',') if k.strip()]
        return []

    def _normalize_field_schema_payload(self, payload):
        if payload.get('field_schema') is not None:
            return normalize_template_schema(payload.get('field_schema'))
        if payload.get('schema_definition') is not None:
            return normalize_template_schema(payload.get('schema_definition'))
        return {'schema_version': 1, 'fields': []}

    def create_template(self):
        payload = request.get_json(silent=True) or {}
        code = str(payload.get('template_code') or '').strip()
        name = str(payload.get('template_name') or '').strip()
        if not code or not name:
            return jsonify({'code': 400, 'message': 'template_code and template_name are required'}), 400
        if DocTemplate.query.filter_by(template_code=code).first():
            return jsonify({'code': 400, 'message': 'template_code already exists'}), 400
        field_schema = self._normalize_field_schema_payload(payload)
        row = DocTemplate(
            template_id=self._generate_id('DTPL'),
            template_code=code,
            template_name=name,
            category=payload.get('category') or name,
            status=str(payload.get('status') or 'ACTIVE').upper(),
            version=int(payload.get('version') or field_schema.get('schema_version') or 1),
            keywords=json.dumps(self._normalize_keywords(payload.get('keywords')), ensure_ascii=False),
            field_schema_json=json.dumps(field_schema, ensure_ascii=False),
            extraction_rules_json=json.dumps(payload.get('extraction_rules') or {'fields': {}}, ensure_ascii=False),
            review_prompt=str(payload.get('review_prompt') or '').strip() or None,
            sample_file_path=payload.get('sample_file_path'),
            description=payload.get('description'),
            creator=self._creator(),
        )
        db.session.add(row)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'created', 'data': row.to_dict()})

    def update_template(self, template_id):
        row = DocTemplate.query.get(template_id)
        if not row:
            return jsonify({'code': 404, 'message': 'Template not found'}), 404
        payload = request.get_json(silent=True) or {}
        for key, attr, is_json in (
            ('template_name', 'template_name', False),
            ('category', 'category', False),
            ('status', 'status', False),
            ('version', 'version', False),
            ('description', 'description', False),
            ('sample_file_path', 'sample_file_path', False),
            ('keywords', 'keywords', True),
            ('field_schema', 'field_schema_json', True),
            ('schema_definition', 'field_schema_json', True),
            ('extraction_rules', 'extraction_rules_json', True),
            ('review_prompt', 'review_prompt', False),
        ):
            if key not in payload:
                continue
            value = payload.get(key)
            if key in ('field_schema', 'schema_definition'):
                value = json.dumps(self._normalize_field_schema_payload(payload), ensure_ascii=False)
                setattr(row, attr, value)
                continue
            if is_json:
                value = json.dumps(value or ([] if key == 'keywords' else {}), ensure_ascii=False)
            setattr(row, attr, value)
        if 'keywords' in payload:
            row.keywords = json.dumps(self._normalize_keywords(payload.get('keywords')), ensure_ascii=False)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'updated', 'data': row.to_dict()})

    def delete_template(self, template_id):
        row = DocTemplate.query.get(template_id)
        if not row:
            return jsonify({'code': 404, 'message': 'Template not found'}), 404
        db.session.delete(row)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'deleted'})

    def test_template(self, template_id):
        row = DocTemplate.query.get(template_id)
        if not row:
            return jsonify({'code': 404, 'message': 'Template not found'}), 404
        payload = request.get_json(silent=True) or {}
        ocr_text = str(payload.get('ocr_text') or '').strip()
        file_path = str(payload.get('file_path') or row.sample_file_path or '').strip()

        if file_path and os.path.exists(file_path):
            parsed = parse_single_file(
                file_path,
                mineru_url=self._cfg.get('MINERU_SERVICE_URL', ''),
                mineru_timeout=int(self._cfg.get('MINERU_TIMEOUT_SEC', 300)),
                pdf_engine=self._cfg.get('DOC_PARSE_PDF_ENGINE', 'auto'),
            )
            ocr_text = parsed.get('ocr_text') or ocr_text

        tpl = row.to_dict()
        resolved = resolve_template(
            [tpl],
            filename=str(payload.get('filename') or ''),
            ocr_text=ocr_text,
            auto_match=True,
            cfg=self._cfg,
            llm_call_fn=None,
        )
        final_tpl = resolved.get('template') or tpl
        extracted = extract_fields(ocr_text, final_tpl) if not resolved.get('need_template') else {
            'fields': {},
            'field_details': [],
            'need_template': True,
        }
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'ocr_text_preview': (ocr_text or '')[:4000],
                'template_match': resolved.get('match_meta') or {},
                'extracted': extracted,
            },
        })
