import io
import json
import re

import pandas as pd
from flask import jsonify, request, send_file
from sqlalchemy import or_

from app.models import TagTaxonomyItem, db


class TagTaxonomyHandler:
    def __init__(self, ensure_tag_taxonomy_schema_fn, safe_str_fn, normalize_string_list_fn):
        self._ensure_tag_taxonomy_schema = ensure_tag_taxonomy_schema_fn
        self._safe_str = safe_str_fn
        self._normalize_string_list = normalize_string_list_fn

    def _valid_levels(self, tag_type):
        if tag_type == 'lifecycle':
            return {1, 2, 3}
        return {1, 2}

    def _is_enabled(self, value):
        return self._safe_str(value).lower() in ('1', 'true', 'yes', 'enabled')

    def _normalize_tag_type(self, value):
        token = self._safe_str(value).lower()
        if token in ('business', 'lifecycle'):
            return token
        if token in ('涓氬姟', '涓氬姟鏍囩'):
            return 'business'
        if token in ('鐢熷懡鍛ㄦ湡', '鐢熷懡鍛ㄦ湡鏍囩'):
            return 'lifecycle'
        return ''

    def _parse_int(self, value, default_value=0):
        try:
            return int(value)
        except Exception:
            return int(default_value)

    def _parse_cell_list(self, value):
        text_value = self._safe_str(value)
        if not text_value:
            return []
        for sep in ('，', ';', '|', '、', '；'):
            text_value = text_value.replace(sep, ',')
        return self._normalize_string_list([seg.strip() for seg in text_value.split(',') if seg.strip()])

    def _build_children_map(self, rows):
        children_map = {}
        for row in rows:
            if row.parent_id:
                children_map.setdefault(row.parent_id, []).append(row)
        for key in list(children_map.keys()):
            children_map[key] = sorted(
                children_map[key],
                key=lambda x: (int(x.sort_order or 100), int(x.id or 0))
            )
        return children_map

    def _ancestor_chain(self, parent_item):
        chain = []
        current = parent_item
        guard = 0
        while current and guard < 8:
            chain.append(self._safe_str(current.tag_name))
            if not current.parent_id:
                break
            current = TagTaxonomyItem.query.get(current.parent_id)
            guard += 1
        chain.reverse()
        return [x for x in chain if x]

    def _compose_full_name(self, item, parent_item=None):
        current_name = self._safe_str(item.tag_name)
        if item.level == 1 or not parent_item:
            return current_name
        chain = self._ancestor_chain(parent_item)
        chain.append(current_name)
        return '-'.join([x for x in chain if x])

    def _refresh_descendant_full_names(self, root_item):
        rows = TagTaxonomyItem.query.filter(
            TagTaxonomyItem.tag_type == root_item.tag_type,
            TagTaxonomyItem.is_deleted.is_(False)
        ).all()
        by_id = {row.id: row for row in rows}
        children_map = self._build_children_map(rows)

        queue = list(children_map.get(root_item.id, []))
        while queue:
            node = queue.pop(0)
            parent = by_id.get(node.parent_id)
            if parent:
                node.full_name = self._compose_full_name(node, parent)
            queue.extend(children_map.get(node.id, []))

    def _build_tree_payload(self, rows):
        by_id = {row.id: row for row in rows}
        children_map = self._build_children_map(rows)
        roots = [row for row in rows if not row.parent_id or row.parent_id not in by_id]
        roots = sorted(roots, key=lambda x: (int(x.sort_order or 100), int(x.id or 0)))

        def to_node(item):
            payload = item.to_dict()
            payload['children'] = [to_node(child) for child in children_map.get(item.id, [])]
            return payload

        return [to_node(root) for root in roots]

    def _validate_parent_for_level(self, tag_type, level, parent_id):
        if level == 1:
            return None, None
        if not parent_id:
            return None, f'parent_id is required for level-{level} tags'
        parent = TagTaxonomyItem.query.get(parent_id)
        if not parent or parent.is_deleted or parent.tag_type != tag_type:
            return None, 'invalid parent_id'
        expected_parent_level = level - 1
        if int(parent.level or 1) != expected_parent_level:
            return None, f'parent level must be {expected_parent_level}'
        return parent, None

    def get_tag_taxonomy_items(self):
        self._ensure_tag_taxonomy_schema()
        tag_type = self._safe_str(request.args.get('tag_type')).lower()
        level = request.args.get('level', type=int)
        parent_id = request.args.get('parent_id', type=int)
        keyword = self._safe_str(request.args.get('keyword')).lower()
        include_disabled = self._is_enabled(request.args.get('include_disabled'))

        query = TagTaxonomyItem.query.filter(TagTaxonomyItem.is_deleted.is_(False))
        if tag_type in ('business', 'lifecycle'):
            query = query.filter(TagTaxonomyItem.tag_type == tag_type)
        if level in (1, 2, 3):
            query = query.filter(TagTaxonomyItem.level == level)
        if parent_id:
            query = query.filter(TagTaxonomyItem.parent_id == parent_id)
        if not include_disabled:
            query = query.filter(TagTaxonomyItem.status == 'enabled')
        if keyword:
            like_token = f'%{keyword}%'
            query = query.filter(
                or_(
                    TagTaxonomyItem.tag_name.ilike(like_token),
                    TagTaxonomyItem.full_name.ilike(like_token),
                    TagTaxonomyItem.tag_code.ilike(like_token)
                )
            )

        rows = query.order_by(
            TagTaxonomyItem.level.asc(),
            TagTaxonomyItem.sort_order.asc(),
            TagTaxonomyItem.id.asc()
        ).all()
        return jsonify({'code': 200, 'message': 'success', 'data': [item.to_dict() for item in rows]})

    def get_tag_taxonomy_tree(self):
        self._ensure_tag_taxonomy_schema()
        tag_type = self._safe_str(request.args.get('tag_type')).lower()
        if tag_type not in ('business', 'lifecycle'):
            return jsonify({'code': 400, 'message': 'tag_type must be business or lifecycle'}), 400

        query = TagTaxonomyItem.query.filter(
            TagTaxonomyItem.tag_type == tag_type,
            TagTaxonomyItem.is_deleted.is_(False)
        )
        rows = query.order_by(
            TagTaxonomyItem.level.asc(),
            TagTaxonomyItem.sort_order.asc(),
            TagTaxonomyItem.id.asc()
        ).all()
        payload = self._build_tree_payload(rows)
        return jsonify({'code': 200, 'message': 'success', 'data': payload})

    def create_tag_taxonomy_item(self):
        self._ensure_tag_taxonomy_schema()
        data = request.get_json() or {}
        tag_type = self._safe_str(data.get('tag_type')).lower()
        level = int(data.get('level') or 1)
        if tag_type not in ('business', 'lifecycle'):
            return jsonify({'code': 400, 'message': 'tag_type must be business or lifecycle'}), 400
        if level not in self._valid_levels(tag_type):
            return jsonify({'code': 400, 'message': f'level must be one of {sorted(self._valid_levels(tag_type))}'}), 400

        tag_name = self._safe_str(data.get('tag_name'))
        if not tag_name:
            return jsonify({'code': 400, 'message': 'tag_name is required'}), 400

        parent_id = data.get('parent_id')
        parent, parent_error = self._validate_parent_for_level(tag_type, level, parent_id)
        if parent_error:
            return jsonify({'code': 400, 'message': parent_error}), 400
        parent_id = parent.id if parent else None

        tag_code = self._safe_str(data.get('tag_code')) or re.sub(r'[^a-z0-9_]+', '_', tag_name.lower())
        exists = TagTaxonomyItem.query.filter(
            TagTaxonomyItem.tag_type == tag_type,
            TagTaxonomyItem.tag_code == tag_code,
            TagTaxonomyItem.is_deleted.is_(False)
        ).first()
        if exists:
            return jsonify({'code': 400, 'message': 'tag_code already exists'}), 400

        item = TagTaxonomyItem(
            tag_type=tag_type,
            level=level,
            parent_id=parent_id,
            tag_code=tag_code,
            tag_name=tag_name,
            status='enabled' if self._safe_str(data.get('status')).lower() != 'disabled' else 'disabled',
            sort_order=int(data.get('sort_order') or 100),
            synonyms_json=json.dumps(self._normalize_string_list(data.get('synonyms')), ensure_ascii=False),
            include_keywords_json=json.dumps(self._normalize_string_list(data.get('include_keywords')), ensure_ascii=False),
            exclude_keywords_json=json.dumps(self._normalize_string_list(data.get('exclude_keywords')), ensure_ascii=False),
            notes=self._safe_str(data.get('notes')),
            is_deleted=False
        )
        item.full_name = self._safe_str(data.get('full_name')) or self._compose_full_name(item, parent)
        db.session.add(item)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': item.to_dict()})

    def update_tag_taxonomy_item(self, item_id):
        self._ensure_tag_taxonomy_schema()
        item = TagTaxonomyItem.query.get(item_id)
        if not item or item.is_deleted:
            return jsonify({'code': 404, 'message': 'item not found'}), 404

        data = request.get_json() or {}
        if 'tag_name' in data:
            item.tag_name = self._safe_str(data.get('tag_name')) or item.tag_name
        if 'tag_code' in data:
            next_code = self._safe_str(data.get('tag_code'))
            if next_code and next_code != item.tag_code:
                duplicated = TagTaxonomyItem.query.filter(
                    TagTaxonomyItem.tag_type == item.tag_type,
                    TagTaxonomyItem.tag_code == next_code,
                    TagTaxonomyItem.id != item.id,
                    TagTaxonomyItem.is_deleted.is_(False)
                ).first()
                if duplicated:
                    return jsonify({'code': 400, 'message': 'tag_code already exists'}), 400
                item.tag_code = next_code
        if 'status' in data:
            item.status = 'disabled' if self._safe_str(data.get('status')).lower() == 'disabled' else 'enabled'
        if 'sort_order' in data:
            item.sort_order = int(data.get('sort_order') or 100)
        if 'synonyms' in data:
            item.synonyms_json = json.dumps(self._normalize_string_list(data.get('synonyms')), ensure_ascii=False)
        if 'include_keywords' in data:
            item.include_keywords_json = json.dumps(self._normalize_string_list(data.get('include_keywords')), ensure_ascii=False)
        if 'exclude_keywords' in data:
            item.exclude_keywords_json = json.dumps(self._normalize_string_list(data.get('exclude_keywords')), ensure_ascii=False)
        if 'notes' in data:
            item.notes = self._safe_str(data.get('notes'))

        parent = TagTaxonomyItem.query.get(item.parent_id) if item.parent_id else None
        item.full_name = self._compose_full_name(item, parent)
        self._refresh_descendant_full_names(item)

        db.session.commit()
        return jsonify({'code': 200, 'message': 'success', 'data': item.to_dict()})

    def delete_tag_taxonomy_item(self, item_id):
        self._ensure_tag_taxonomy_schema()
        item = TagTaxonomyItem.query.get(item_id)
        if not item or item.is_deleted:
            return jsonify({'code': 404, 'message': 'item not found'}), 404

        rows = TagTaxonomyItem.query.filter(
            TagTaxonomyItem.tag_type == item.tag_type,
            TagTaxonomyItem.is_deleted.is_(False)
        ).all()
        children_map = self._build_children_map(rows)
        target_ids = set()
        queue = [item.id]
        while queue:
            current = queue.pop(0)
            if current in target_ids:
                continue
            target_ids.add(current)
            for child in children_map.get(current, []):
                queue.append(child.id)

        if target_ids:
            TagTaxonomyItem.query.filter(
                TagTaxonomyItem.id.in_(list(target_ids))
            ).update({'is_deleted': True}, synchronize_session=False)
        db.session.commit()
        return jsonify({'code': 200, 'message': 'success'})

    def get_tag_taxonomy_summary(self):
        self._ensure_tag_taxonomy_schema()
        tag_type = self._safe_str(request.args.get('tag_type')).lower()
        if tag_type not in ('business', 'lifecycle'):
            return jsonify({'code': 400, 'message': 'tag_type must be business or lifecycle'}), 400

        rows = TagTaxonomyItem.query.filter(
            TagTaxonomyItem.tag_type == tag_type,
            TagTaxonomyItem.is_deleted.is_(False)
        ).all()

        by_id = {row.id: row for row in rows}
        total = {1: 0, 2: 0, 3: 0}
        enabled = {1: 0, 2: 0, 3: 0}
        grouped = {}

        for item in rows:
            level = int(item.level or 1)
            if level not in (1, 2, 3):
                continue
            total[level] += 1
            if item.status == 'enabled':
                enabled[level] += 1
            if level == 1:
                grouped[item.id] = {
                    'level1_id': item.id,
                    'level1_code': self._safe_str(item.tag_code),
                    'level1_name': self._safe_str(item.tag_name),
                    'level1_status': self._safe_str(item.status),
                    'level2_total': 0,
                    'level2_enabled': 0,
                    'level3_total': 0,
                    'level3_enabled': 0
                }

        for item in rows:
            level = int(item.level or 1)
            if level == 2 and item.parent_id in grouped:
                grouped[item.parent_id]['level2_total'] += 1
                if item.status == 'enabled':
                    grouped[item.parent_id]['level2_enabled'] += 1
            elif level == 3:
                parent_lv2 = by_id.get(item.parent_id)
                level1_id = parent_lv2.parent_id if parent_lv2 else None
                if level1_id in grouped:
                    grouped[level1_id]['level3_total'] += 1
                    if item.status == 'enabled':
                        grouped[level1_id]['level3_enabled'] += 1

        group_rows = sorted(grouped.values(), key=lambda x: (x['level1_name'] or ''))
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'tag_type': tag_type,
                'total_level1': total[1],
                'enabled_level1': enabled[1],
                'total_level2': total[2],
                'enabled_level2': enabled[2],
                'total_level3': total[3],
                'enabled_level3': enabled[3],
                'groups': group_rows
            }
        })

    def download_tag_taxonomy_template(self):
        self._ensure_tag_taxonomy_schema()
        tag_type = self._safe_str(request.args.get('tag_type')).lower()
        if tag_type not in ('business', 'lifecycle'):
            tag_type = 'lifecycle'

        columns = [
            'tag_type', 'level', 'parent_tag_code', 'tag_code', 'tag_name',
            'include_keywords', 'synonyms', 'exclude_keywords', 'status', 'sort_order', 'notes'
        ]
        if tag_type == 'lifecycle':
            rows = [
                {
                    'tag_type': 'lifecycle',
                    'level': 1,
                    'parent_tag_code': '',
                    'tag_code': 'planning',
                    'tag_name': '规划阶段',
                    'include_keywords': '规划,方案,设计',
                    'synonyms': '',
                    'exclude_keywords': '',
                    'status': 'enabled',
                    'sort_order': 10,
                    'notes': '一级示例'
                },
                {
                    'tag_type': 'lifecycle',
                    'level': 2,
                    'parent_tag_code': 'planning',
                    'tag_code': 'planning_stage',
                    'tag_name': '规划细分阶段',
                    'include_keywords': '前期规划,方案编制',
                    'synonyms': '',
                    'exclude_keywords': '',
                    'status': 'enabled',
                    'sort_order': 20,
                    'notes': '二级示例'
                },
                {
                    'tag_type': 'lifecycle',
                    'level': 3,
                    'parent_tag_code': 'planning_stage',
                    'tag_code': 'feasibility_study',
                    'tag_name': '可行性研究',
                    'include_keywords': '可研,可行性,feasibility,keyan,ky',
                    'synonyms': '可研报告',
                    'exclude_keywords': '',
                    'status': 'enabled',
                    'sort_order': 30,
                    'notes': '三级示例（用于AI匹配）'
                }
            ]
        else:
            rows = [
                {
                    'tag_type': 'business',
                    'level': 1,
                    'parent_tag_code': '',
                    'tag_code': 'transaction_data',
                    'tag_name': '交易数据',
                    'include_keywords': '交易,订单,流水',
                    'synonyms': '明细数据',
                    'exclude_keywords': '',
                    'status': 'enabled',
                    'sort_order': 10,
                    'notes': '一级示例'
                }
            ]

        df = pd.DataFrame(rows, columns=columns)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='tag_template')
        output.seek(0)
        return send_file(
            output,
            as_attachment=True,
            download_name=f'tag_taxonomy_template_{tag_type}.xlsx',
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )

    def import_tag_taxonomy_items(self):
        self._ensure_tag_taxonomy_schema()
        upload_file = request.files.get('file')
        if not upload_file:
            return jsonify({'code': 400, 'message': 'file is required'}), 400

        try:
            df = pd.read_excel(upload_file)
        except Exception as e:
            return jsonify({'code': 400, 'message': f'failed to read excel: {e}'}), 400

        if df is None or df.empty:
            return jsonify({'code': 400, 'message': 'excel is empty'}), 400

        rename_map = {
            '标签类型': 'tag_type',
            '层级': 'level',
            '父级编码': 'parent_tag_code',
            '标签编码': 'tag_code',
            '标签名称': 'tag_name',
            '关键词': 'include_keywords',
            '同义词': 'synonyms',
            '排除词': 'exclude_keywords',
            '状态': 'status',
            '排序': 'sort_order',
            '备注': 'notes',
        }
        df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

        required_cols = {'tag_type', 'level', 'tag_code', 'tag_name'}
        missing = [col for col in required_cols if col not in df.columns]
        if missing:
            return jsonify({'code': 400, 'message': f'missing required columns: {", ".join(missing)}'}), 400

        records = df.fillna('').to_dict(orient='records')
        existing = TagTaxonomyItem.query.filter(TagTaxonomyItem.is_deleted.is_(False)).all()
        existing_map = {(item.tag_type, item.tag_code): item for item in existing}
        parent_by_level = {
            1: {(item.tag_type, item.tag_code): item for item in existing if int(item.level or 1) == 1},
            2: {(item.tag_type, item.tag_code): item for item in existing if int(item.level or 1) == 2},
        }

        created = 0
        updated = 0
        warnings = []

        def upsert_level(target_level):
            nonlocal created
            nonlocal updated
            for idx, row in enumerate(records, start=2):
                tag_type = self._normalize_tag_type(row.get('tag_type'))
                level = self._parse_int(row.get('level'), 1)
                if level != target_level:
                    continue
                if tag_type not in ('business', 'lifecycle'):
                    warnings.append(f'line {idx}: invalid tag_type, skipped')
                    continue
                if level not in self._valid_levels(tag_type):
                    warnings.append(f'line {idx}: level {level} is invalid for {tag_type}, skipped')
                    continue

                tag_code = self._safe_str(row.get('tag_code'))
                tag_name = self._safe_str(row.get('tag_name'))
                parent_tag_code = self._safe_str(row.get('parent_tag_code'))
                if not tag_code or not tag_name:
                    warnings.append(f'line {idx}: missing tag_code/tag_name, skipped')
                    continue

                parent = None
                if level > 1:
                    expected_parent_level = level - 1
                    if not parent_tag_code:
                        warnings.append(f'line {idx}: missing parent_tag_code for level-{level}, skipped')
                        continue
                    parent = parent_by_level.get(expected_parent_level, {}).get((tag_type, parent_tag_code))
                    if not parent:
                        warnings.append(
                            f'line {idx}: parent {parent_tag_code}(level {expected_parent_level}) not found, skipped'
                        )
                        continue

                key = (tag_type, tag_code)
                item = existing_map.get(key)
                if not item:
                    item = TagTaxonomyItem(
                        tag_type=tag_type,
                        level=level,
                        parent_id=parent.id if parent else None,
                        tag_code=tag_code,
                        tag_name=tag_name,
                        full_name=tag_name,
                        status='enabled',
                        sort_order=100,
                        is_deleted=False
                    )
                    db.session.add(item)
                    db.session.flush()
                    existing_map[key] = item
                    created += 1
                else:
                    updated += 1

                item.level = level
                item.parent_id = parent.id if parent else None
                item.tag_name = tag_name
                item.full_name = self._compose_full_name(item, parent)
                item.status = 'disabled' if self._safe_str(row.get('status')).lower() == 'disabled' else 'enabled'
                item.sort_order = self._parse_int(row.get('sort_order'), item.sort_order or 100)
                item.include_keywords_json = json.dumps(self._parse_cell_list(row.get('include_keywords')), ensure_ascii=False)
                item.synonyms_json = json.dumps(self._parse_cell_list(row.get('synonyms')), ensure_ascii=False)
                item.exclude_keywords_json = json.dumps(self._parse_cell_list(row.get('exclude_keywords')), ensure_ascii=False)
                item.notes = self._safe_str(row.get('notes'))

                if level in (1, 2):
                    parent_by_level[level][(tag_type, tag_code)] = item

        upsert_level(1)
        upsert_level(2)
        upsert_level(3)

        db.session.commit()
        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'created': created,
                'updated': updated,
                'warnings': warnings[:100]
            }
        })

