import json

from flask import g, jsonify, request

from app.models import GovernanceRule, RuleExecutionLog, SensitiveRuleDefault, db


class GovernanceApiHandler:
    def __init__(self, generate_id_fn):
        self._generate_id = generate_id_fn

    def get_default_rules(self):
        try:
            rules = SensitiveRuleDefault.query.filter_by(is_active=True).all()
            return jsonify({
                'code': 200,
                'message': 'success',
                'data': [r.to_dict() for r in rules]
            })
        except Exception as e:
            return jsonify({'code': 500, 'message': str(e)}), 500

    def create_default_rule(self):
        try:
            data = request.get_json()

            rule = SensitiveRuleDefault(
                rule_code=data.get('rule_code'),
                rule_name=data.get('rule_name'),
                rule_level=data.get('rule_level', 'LOW'),
                level_name=data.get('level_name', '一般敏感'),
                detection_pattern=data.get('detection_pattern'),
                data_types=json.dumps(data.get('data_types', [])),
                length_range=json.dumps(data.get('length_range', [0, 999])),
                cn_keywords=json.dumps(data.get('cn_keywords', {})),
                en_keywords=json.dumps(data.get('en_keywords', {})),
                description=data.get('description'),
                is_active=data.get('is_active', True)
            )

            db.session.add(rule)
            db.session.commit()

            return jsonify({
                'code': 200,
                'message': '规则创建成功',
                'data': rule.to_dict()
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def update_default_rule(self, rule_code):
        try:
            rule = SensitiveRuleDefault.query.get(rule_code)
            if not rule:
                return jsonify({'code': 404, 'message': '规则不存在'}), 404

            data = request.get_json()

            if 'rule_name' in data:
                rule.rule_name = data['rule_name']
            if 'rule_level' in data:
                rule.rule_level = data['rule_level']
            if 'level_name' in data:
                rule.level_name = data['level_name']
            if 'detection_pattern' in data:
                rule.detection_pattern = data['detection_pattern']
            if 'data_types' in data:
                rule.data_types = json.dumps(data['data_types'])
            if 'length_range' in data:
                rule.length_range = json.dumps(data['length_range'])
            if 'cn_keywords' in data:
                rule.cn_keywords = json.dumps(data['cn_keywords'])
            if 'en_keywords' in data:
                rule.en_keywords = json.dumps(data['en_keywords'])
            if 'description' in data:
                rule.description = data['description']
            if 'is_active' in data:
                rule.is_active = data['is_active']

            db.session.commit()

            return jsonify({
                'code': 200,
                'message': '规则更新成功',
                'data': rule.to_dict()
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def delete_default_rule(self, rule_code):
        try:
            rule = SensitiveRuleDefault.query.get(rule_code)
            if not rule:
                return jsonify({'code': 404, 'message': '规则不存在'}), 404

            db.session.delete(rule)
            db.session.commit()

            return jsonify({
                'code': 200,
                'message': '规则删除成功'
            })
        except Exception as e:
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def get_governance_rules(self):
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        rule_type = request.args.get('rule_type', '')
        status = request.args.get('status', '')
        keyword = request.args.get('keyword', '')

        query = GovernanceRule.query

        if rule_type:
            query = query.filter(GovernanceRule.rule_type == rule_type)
        if status:
            query = query.filter(GovernanceRule.status == status)
        if keyword:
            query = query.filter(GovernanceRule.rule_name.ilike(f'%{keyword}%'))

        pagination = query.order_by(GovernanceRule.create_time.desc()).paginate(
            page=page, per_page=per_page, error_out=False
        )

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': {
                'items': [r.to_dict() for r in pagination.items],
                'total': pagination.total,
                'page': page,
                'per_page': per_page,
                'pages': pagination.pages
            }
        })

    def create_governance_rule(self):
        try:
            data = request.get_json()
            print(f"Received rule data: {data}")

            if not data:
                return jsonify({'code': 400, 'message': 'No data provided'}), 400

            rule = GovernanceRule(
                rule_id=self._generate_id('GR'),
                rule_name=data.get('rule_name'),
                rule_type=data.get('rule_type'),
                rule_config=json.dumps(data.get('rule_config', {})),
                apply_scope=json.dumps(data.get('apply_scope', {})),
                detection_pattern=data.get('detection_pattern'),
                status='ACTIVE',
                creator=g.user_id,
                description=data.get('description')
            )

            db.session.add(rule)
            db.session.commit()

            print(f"Created rule: {rule.rule_id}")

            return jsonify({
                'code': 200,
                'message': 'success',
                'data': rule.to_dict()
            })
        except Exception as e:
            print(f"Error creating rule: {str(e)}")
            db.session.rollback()
            return jsonify({'code': 500, 'message': str(e)}), 500

    def get_governance_rule_detail(self, rule_id):
        rule = GovernanceRule.query.get(rule_id)
        if not rule:
            return jsonify({'code': 404, 'message': 'Rule not found'}), 404

        logs = RuleExecutionLog.query.filter_by(rule_id=rule_id).order_by(RuleExecutionLog.execute_time.desc()).limit(10).all()

        result = rule.to_dict()
        result['execution_logs'] = [log.to_dict() for log in logs]

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': result
        })

    def update_governance_rule(self, rule_id):
        rule = GovernanceRule.query.get(rule_id)
        if not rule:
            return jsonify({'code': 404, 'message': 'Rule not found'}), 404

        data = request.get_json()

        if 'rule_name' in data:
            rule.rule_name = data['rule_name']
        if 'rule_type' in data:
            rule.rule_type = data['rule_type']
        if 'rule_config' in data:
            rule.rule_config = json.dumps(data['rule_config'])
        if 'apply_scope' in data:
            rule.apply_scope = json.dumps(data['apply_scope'])
        if 'detection_pattern' in data:
            rule.detection_pattern = data['detection_pattern']
        if 'description' in data:
            rule.description = data['description']

        db.session.commit()

        return jsonify({
            'code': 200,
            'message': 'success',
            'data': rule.to_dict()
        })

    def delete_governance_rule(self, rule_id):
        rule = GovernanceRule.query.get(rule_id)
        if not rule:
            return jsonify({'code': 404, 'message': 'Rule not found'}), 404

        RuleExecutionLog.query.filter_by(rule_id=rule_id).delete()
        db.session.delete(rule)
        db.session.commit()

        return jsonify({
            'code': 200,
            'message': 'success'
        })
