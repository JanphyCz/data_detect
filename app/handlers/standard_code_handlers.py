import io

import pandas as pd
from flask import g, jsonify, request, send_file

from app.models import StandardCodeInfo, StandardCodeItem, db


class StandardCodeHandler:
    def __init__(self, ensure_standard_code_items_schema_fn, generate_id_fn, safe_str_fn, import_excel_fn):
        self._ensure_standard_code_items_schema = ensure_standard_code_items_schema_fn
        self._generate_id = generate_id_fn
        self._safe_str = safe_str_fn
        self._import_excel = import_excel_fn

    def get_standard_code_meta(self):
        self._ensure_standard_code_items_schema()
        rows = db.session.query(StandardCodeInfo.standard_status).filter(
            StandardCodeInfo.standard_status.isnot(None),
            StandardCodeInfo.standard_status != ''
        ).distinct().all()

        status_options = [r[0] for r in rows if r[0]]
        if not status_options:
            status_options = ['草案', '生效', '停用', '历史归档']

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'status_options': status_options
            }
        })

    def download_standard_code_template(self):
        template_df = pd.DataFrame([
            {
                '标准代码名称*': '性别',
                '标准代码英文标识*': 'gender',
                '代码值*': '01',
                '代码名称*': '男',
                '同义词': '',
                '代码说明': '生理性别编码',
                '编码规则': '两位数字编码',
                '标准状态': '生效',
                '是否启用': '是',
                '排序': 0
            },
            {
                '标准代码名称*': '性别',
                '标准代码英文标识*': 'gender',
                '代码值*': '02',
                '代码名称*': '女',
                '同义词': '',
                '代码说明': '生理性别编码',
                '编码规则': '两位数字编码',
                '标准状态': '生效',
                '是否启用': '是',
                '排序': 1
            }
        ])

        instruction_df = pd.DataFrame([
            {'字段': '标准代码名称*', '说明': '必填。示例：性别'},
            {'字段': '标准代码英文标识*', '说明': '必填。示例：gender；建议使用英文小写+下划线'},
            {'字段': '代码值*', '说明': '必填。示例：01'},
            {'字段': '代码名称*', '说明': '必填。示例：男'},
            {'字段': '同义词', '说明': '可选。多个值可用逗号分隔'},
            {'字段': '代码说明', '说明': '可选。代码含义说明'},
            {'字段': '编码规则', '说明': '可选。示例：两位数字编码'},
            {'字段': '标准状态', '说明': '可选。建议值：草案、生效、停用、历史归档'},
            {'字段': '是否启用', '说明': '可选。支持：是/否、true/false、1/0'},
            {'字段': '排序', '说明': '可选。整数，值越小越靠前'}
        ])

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            template_df.to_excel(writer, index=False, sheet_name='code_items')
            instruction_df.to_excel(writer, index=False, sheet_name='说明')
        output.seek(0)

        return send_file(
            output,
            as_attachment=True,
            download_name='standard_code_items_template.xlsx',
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

    def import_standard_codes_from_excel(self):
        return self._import_excel()

    def get_standard_codes(self):
        self._ensure_standard_code_items_schema()
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        category = request.args.get('category', '')
        keyword = request.args.get('keyword', '')

        query = StandardCodeInfo.query

        if category:
            query = query.filter(StandardCodeInfo.category == category)
        if keyword:
            query = query.filter(
                (StandardCodeInfo.code_name.ilike(f'%{keyword}%')) |
                (StandardCodeInfo.english_name.ilike(f'%{keyword}%'))
            )

        pagination = query.order_by(StandardCodeInfo.created_at.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': [c.to_dict() for c in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages
            }
        })

    def create_standard_code(self):
        self._ensure_standard_code_items_schema()
        try:
            data = request.get_json() or {}
            code_type_name = (data.get('code_name') or '').strip()
            if not code_type_name:
                return jsonify({'code': 400, 'message': 'code_name (浠ｇ爜绫诲瀷) is required'}), 400

            code_table_id = self._generate_id('SCT')

            code_info = StandardCodeInfo(
                code_table_id=code_table_id,
                category=data.get('category'),
                code_name=code_type_name,
                english_name=data.get('english_name'),
                encoding_rule=data.get('encoding_rule'),
                description=data.get('description'),
                standard_status=data.get('standard_status'),
                creator=g.user_id
            )
            db.session.add(code_info)

            items = data.get('items', [])
            for idx, item in enumerate(items):
                item_code_number = (item.get('code_number') or item.get('code_value') or '').strip()
                item_code_name = (item.get('code_name') or '').strip()
                item_code_type = (item.get('code_type') or code_type_name).strip()
                if not item_code_number or not item_code_name:
                    continue
                code_item = StandardCodeItem(
                    code_table_id=code_table_id,
                    code_type=item_code_type,
                    code_value=item_code_number,
                    code_name=item_code_name,
                    parent_code=item.get('parent_code'),
                    code_description=item.get('code_description'),
                    sort_order=item.get('sort_order', idx)
                )
                db.session.add(code_item)

            code_info.item_count = StandardCodeItem.query.filter_by(code_table_id=code_table_id).count()
            db.session.commit()

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': code_info.to_dict()
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def get_standard_code_detail(self, code_table_id):
        self._ensure_standard_code_items_schema()
        code_info = StandardCodeInfo.query.filter_by(code_table_id=code_table_id).first()
        if not code_info:
            return jsonify({'code': 404, 'message': 'Code table not found'}), 404

        items = StandardCodeItem.query.filter_by(code_table_id=code_table_id).order_by(StandardCodeItem.sort_order).all()

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'code_info': code_info.to_dict(),
                'items': [i.to_dict() for i in items]
            }
        })

    def update_standard_code(self, code_table_id):
        self._ensure_standard_code_items_schema()
        code_info = StandardCodeInfo.query.filter_by(code_table_id=code_table_id).first()
        if not code_info:
            return jsonify({'code': 404, 'message': 'Code table not found'}), 404

        data = request.get_json() or {}
        old_code_type_name = code_info.code_name

        def parse_bool(value, default=True):
            if isinstance(value, bool):
                return value
            text_value = self._safe_str(value).lower()
            if not text_value:
                return default
            if text_value in ('1', 'true', 'yes', 'y', 'on', 'active'):
                return True
            if text_value in ('0', 'false', 'no', 'n', 'off', 'inactive'):
                return False
            return default
        if 'category' in data:
            code_info.category = data['category']
        if 'code_name' in data:
            code_info.code_name = data['code_name']
        if 'english_name' in data:
            code_info.english_name = data['english_name']
        if 'encoding_rule' in data:
            code_info.encoding_rule = data['encoding_rule']
        if 'description' in data:
            code_info.description = data['description']
        if 'standard_status' in data:
            code_info.standard_status = data['standard_status']
        if 'is_enabled' in data:
            code_info.is_enabled = parse_bool(data.get('is_enabled'), default=code_info.is_enabled)

        items = data.get('items')
        if isinstance(items, list):
            StandardCodeItem.query.filter_by(code_table_id=code_table_id).delete()
            for idx, item in enumerate(items):
                item_code_number = self._safe_str(item.get('code_number') or item.get('code_value'))
                item_code_name = self._safe_str(item.get('code_name'))
                item_code_type = self._safe_str(item.get('code_type')) or code_info.code_name
                if not item_code_number or not item_code_name:
                    continue

                sort_order = item.get('sort_order', idx)
                try:
                    sort_order = int(sort_order)
                except Exception:
                    sort_order = idx

                db.session.add(StandardCodeItem(
                    code_table_id=code_table_id,
                    code_type=item_code_type,
                    code_value=item_code_number,
                    code_name=item_code_name,
                    parent_code=self._safe_str(item.get('parent_code')) or None,
                    code_description=self._safe_str(item.get('code_description')) or None,
                    sort_order=sort_order,
                    is_enabled=parse_bool(item.get('is_enabled'), default=True)
                ))
        elif old_code_type_name != code_info.code_name:
            StandardCodeItem.query.filter_by(
                code_table_id=code_table_id,
                code_type=old_code_type_name
            ).update({'code_type': code_info.code_name}, synchronize_session=False)
            StandardCodeItem.query.filter_by(
                code_table_id=code_table_id,
                code_type=None
            ).update({'code_type': code_info.code_name}, synchronize_session=False)
            StandardCodeItem.query.filter_by(
                code_table_id=code_table_id,
                code_type=''
            ).update({'code_type': code_info.code_name}, synchronize_session=False)

        code_info.item_count = StandardCodeItem.query.filter_by(code_table_id=code_table_id).count()
        db.session.commit()

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': code_info.to_dict()
        })

    def delete_standard_code(self, code_table_id):
        self._ensure_standard_code_items_schema()
        code_info = StandardCodeInfo.query.filter_by(code_table_id=code_table_id).first()
        if not code_info:
            return jsonify({'code': 404, 'message': 'Code table not found'}), 404

        StandardCodeItem.query.filter_by(code_table_id=code_table_id).delete()
        db.session.delete(code_info)
        db.session.commit()

        return jsonify({
            'code': 200,
            'message': 'success'
        })

    def get_standard_code_items(self, code_table_id):
        self._ensure_standard_code_items_schema()
        items = StandardCodeItem.query.filter_by(code_table_id=code_table_id).order_by(StandardCodeItem.sort_order).all()

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': [i.to_dict() for i in items]
        })

    def batch_add_code_items(self):
        self._ensure_standard_code_items_schema()
        try:
            data = request.get_json()
            code_table_id = data.get('code_table_id')
            items = data.get('items', [])
            code_info = StandardCodeInfo.query.filter_by(code_table_id=code_table_id).first()
            if not code_info:
                return jsonify({'code': 404, 'message': 'Code table not found'}), 404

            for item in items:
                item_code_number = (item.get('code_number') or item.get('code_value') or '').strip()
                item_code_name = (item.get('code_name') or '').strip()
                if not item_code_number or not item_code_name:
                    continue
                code_item = StandardCodeItem(
                    code_table_id=code_table_id,
                    code_type=(item.get('code_type') or code_info.code_name),
                    code_value=item_code_number,
                    code_name=item_code_name,
                    parent_code=item.get('parent_code'),
                    code_description=item.get('code_description'),
                    sort_order=item.get('sort_order', 0)
                )
                db.session.add(code_item)

            code_info.item_count = StandardCodeItem.query.filter_by(code_table_id=code_table_id).count()

            db.session.commit()

            return jsonify({
                'code': 200,
                'message': 'success'
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500
