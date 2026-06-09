import re
import json

class CodeFieldProbeEngine:
    FLAG_PATTERNS = [
        r'^0$', r'^1$',
        r'^Y$', r'^N$',
        r'^true$', r'^false$', r'^yes$', r'^no$',
        r'^(0|1|01|10|00|11){1,2}$',
        r'^(Y|N|T|F)$'
    ]

    BOOLEAN_SEMANTICS = [
        ['是', '否'], ['有', '无'], ['真', '假'],
        ['开', '关'], ['启用', '禁用'], ['有效', '无效'],
        ['yes', 'no'], ['true', 'false'], ['y', 'n'],
        ['on', 'off'], ['t', 'f']
    ]

    CODE_FIELD_KEYWORDS = ['代码', '分类', '类别', '编码', '标准', '码']
    TRANSLATED_CODE_KEYWORDS = [
        '性别', '民族', '国家', '地区', '省份', '城市',
        '行业', '职业', '职位', '职称', '学历', '学位',
        '婚姻状态', '血型', '银行', '机构', '部门', '政治面貌'
    ]

    def __init__(self, connector, db_session=None):
        self.connector = connector
        self.db_session = db_session
        self.standard_codes = self._load_standard_codes()
        self._logical_pk_ref_cache = {}
        self._physical_pk_ref_cache = {}

    def _load_standard_codes(self):
        if not self.db_session:
            return {}

        try:
            from app.models import StandardCodeInfo, StandardCodeItem

            standard_codes = {}
            code_tables = StandardCodeInfo.query.filter_by(is_enabled=True).all()

            for table in code_tables:
                items = StandardCodeItem.query.filter_by(
                    code_table_id=table.code_table_id,
                    is_enabled=True
                ).all()

                code_values = []
                for item in items:
                    code_values.append({
                        'code_value': item.code_value,
                        'code_name': item.code_name
                    })

                standard_codes[table.code_table_id] = {
                    'code_name': table.code_name,
                    'category': table.category,
                    'items': code_values
                }

            return standard_codes
        except Exception as e:
            print(f"Load standard codes error: {e}")
            return {}

    def probe_table_code_fields(self, schema_name, table_name, params=None):
        if params is None:
            params = {}

        fields = self.connector.get_table_fields(schema_name, table_name)
        results = []

        for field in fields:
            field_name = field.get('field_name')
            data_type = field.get('data_type', 'UNKNOWN')
            is_nullable = field.get('is_nullable', True)

            result = self.probe_field_code(
                schema_name, table_name, field_name, data_type, is_nullable
            )
            results.append(result)

        return results

    def probe_field_code(self, schema_name, table_name, field_name, data_type, is_nullable):
        result = {
            'field_name': field_name,
            'data_type': data_type,
            'is_nullable': is_nullable,
            'row_count': 0,
            'total_count': 0,
            'distinct_count': 0,
            'enum_count': 0,
            'enum_samples': [],
            'enum_values': [],
            'judgment_details': {},
            'standard_code_match': None
        }

        stats = self._get_field_statistics(schema_name, table_name, field_name)
        if not stats:
            result['probe_result'] = 'NOT_CODE_FIELD'
            result['result_sub_type'] = 'EMPTY_FIELD'
            result['judgment_details'] = {'error': '无法获取字段统计数据'}
            return result

        result['row_count'] = stats.get('row_count', 0)
        result['total_count'] = stats.get('total_count', 0)
        result['distinct_count'] = stats.get('distinct_count', 0)
        result['enum_samples'] = stats.get('enum_samples', [])
        result['enum_values'] = stats.get('enum_values', [])
        result['enum_count'] = len(result['enum_values'])

        judgment = self._judge_code_field(result, data_type, schema_name, table_name)
        result['probe_result'] = judgment['probe_result']
        result['result_sub_type'] = judgment['result_sub_type']
        result['judgment_details'] = judgment['details']

        if self.standard_codes and (result.get('enum_values') or result.get('enum_samples')):
            match_source = result.get('enum_values') or result.get('enum_samples')
            result['standard_code_match'] = self._match_standard_codes(match_source)
            self._apply_full_standard_match_direct_code_rule(result)
            self._apply_high_enum_standard_mismatch_rule(result)

        return result

    def _apply_full_standard_match_direct_code_rule(self, result):
        """
        Rule:
        If a == c and c >= 50, force CODE_FIELD.
        a: matched_count
        c: distinct_count
        """
        match_info = result.get('standard_code_match') or {}
        if not isinstance(match_info, dict):
            return

        matched_count = int(match_info.get('matched_count') or 0)
        distinct_count = int(result.get('distinct_count') or 0)

        if distinct_count >= 50 and matched_count == distinct_count:
            result['probe_result'] = 'CODE_FIELD'
            result['result_sub_type'] = 'STANDARD_CODE'
            result.setdefault('judgment_details', {})
            result['judgment_details']['full_standard_match_direct_code'] = {
                'enabled': True,
                'matched_count': matched_count,
                'distinct_count': distinct_count,
                'threshold_distinct_count': 50,
                'judgment': 'forced_code_field'
            }

    def _apply_high_enum_standard_mismatch_rule(self, result):
        """
        Rule:
        If enum_count >= 100 and (c - a) / b >= 20% then force NOT_CODE_FIELD.
        a: matched_count
        b: standard_code_count
        c: distinct_count
        """
        match_info = result.get('standard_code_match') or {}
        if not isinstance(match_info, dict):
            return

        enum_count = int(result.get('enum_count') or 0)
        distinct_count = int(result.get('distinct_count') or 0)
        matched_count = int(match_info.get('matched_count') or 0)
        standard_code_count = int(match_info.get('standard_code_count') or 0)

        # Only apply on high-enum fields when a valid standard code denominator exists.
        if enum_count < 100 or standard_code_count <= 0:
            return

        mismatch_ratio = (distinct_count - matched_count) / standard_code_count
        if mismatch_ratio >= 0.2:
            result['probe_result'] = 'NOT_CODE_FIELD'
            result['result_sub_type'] = 'FREE_TEXT_FIELD'
            result['judgment_details']['high_enum_standard_mismatch'] = {
                'enabled': True,
                'enum_count': enum_count,
                'distinct_count': distinct_count,
                'matched_count': matched_count,
                'standard_code_count': standard_code_count,
                'mismatch_ratio': round(mismatch_ratio * 100, 2),
                'threshold_percent': 20,
                'judgment': 'forced_not_code_field'
            }

    def _normalize_schema_name(self, schema_name):
        source_type = str((self.connector.config or {}).get('source_type') or '').strip().upper()
        if not schema_name:
            if source_type in ('POSTGRESQL', 'KINGBASE'):
                return 'public'
            return ''
        normalized = str(schema_name).strip()
        if normalized.lower() in ('default', 'public') and source_type in ('POSTGRESQL', 'KINGBASE'):
            return 'public'
        return normalized

    def _get_field_statistics(self, schema_name, table_name, field_name):
        try:
            if not table_name or not field_name:
                return None
            return self.connector.get_field_statistics(
                self._normalize_schema_name(schema_name),
                table_name,
                field_name
            )

        except Exception as e:
            print(f"Get field statistics error: {e}")
            import traceback
            print(f"Traceback: {traceback.format_exc()}")
            return None

    def _classify_value_type(self, value):
        value_str = str(value).strip()

        if re.match(r'^\d+$', value_str):
            return 'NUMERIC'
        elif re.match(r'^[A-Za-z]+$', value_str):
            return 'LETTER'
        elif re.match(r'^[A-Za-z0-9]+$', value_str):
            return 'ALPHANUMERIC'
        elif re.search(r'[\u4e00-\u9fff]', value_str):
            return 'CHINESE'
        else:
            return 'OTHER'

    def _is_datetime_data_type(self, data_type):
        dt = (str(data_type or '').strip().lower())
        return any(token in dt for token in ['timestamp', 'datetime', 'date', 'time'])

    def _is_boolean_data_type(self, data_type):
        dt = (str(data_type or '').strip().lower())
        return any(token in dt for token in ['bool', 'boolean'])

    def _is_decimal_data_type(self, data_type):
        dt = (str(data_type or '').strip().lower())
        if any(token in dt for token in ['float', 'double', 'real', 'decimal']):
            return True
        numeric_match = re.search(r'numeric\s*\(\s*\d+\s*,\s*(\d+)\s*\)', dt)
        if numeric_match:
            try:
                return int(numeric_match.group(1)) >= 1
            except Exception:
                return False
        return False

    def _has_other_table_logical_pk_same_field(self, schema_name, table_name, field_name):
        if not self.db_session or not field_name:
            return False

        cache_key = (
            self._normalize_schema_name(schema_name).lower(),
            str(table_name or '').lower(),
            str(field_name or '').lower()
        )
        if cache_key in self._logical_pk_ref_cache:
            return self._logical_pk_ref_cache[cache_key]

        try:
            from app.models import CodeFieldProbeResult

            current_schema = self._normalize_schema_name(schema_name).lower()
            current_table = str(table_name or '').lower()
            rows = CodeFieldProbeResult.query.filter(
                CodeFieldProbeResult.result_sub_type == 'LOGICAL_PRIMARY_KEY_FIELD',
                CodeFieldProbeResult.field_name.ilike(str(field_name))
            ).with_entities(
                CodeFieldProbeResult.database_name,
                CodeFieldProbeResult.table_name
            ).all()

            for db_name, tbl_name in rows:
                other_schema = self._normalize_schema_name(db_name).lower()
                other_table = str(tbl_name or '').lower()
                if other_table and (other_schema != current_schema or other_table != current_table):
                    self._logical_pk_ref_cache[cache_key] = True
                    return True
        except Exception:
            pass

        self._logical_pk_ref_cache[cache_key] = False
        return False

    def _has_other_table_physical_pk_same_field(self, schema_name, table_name, field_name):
        if not self.db_session or not field_name:
            return False

        cache_key = (
            self._normalize_schema_name(schema_name).lower(),
            str(table_name or '').lower(),
            str(field_name or '').lower()
        )
        if cache_key in self._physical_pk_ref_cache:
            return self._physical_pk_ref_cache[cache_key]

        try:
            from app.models import DataSourceField, DataSourceTable

            current_schema = self._normalize_schema_name(schema_name).lower()
            current_table = str(table_name or '').lower()
            rows = self.db_session.query(
                DataSourceTable.schema_name,
                DataSourceTable.table_name
            ).select_from(DataSourceField).join(
                DataSourceTable, DataSourceField.table_id == DataSourceTable.table_id
            ).filter(
                DataSourceField.is_primary_key.is_(True),
                DataSourceField.field_name.ilike(str(field_name))
            ).all()

            for schema_name_db, table_name_db in rows:
                other_schema = self._normalize_schema_name(schema_name_db).lower()
                other_table = str(table_name_db or '').lower()
                if other_table and (other_schema != current_schema or other_table != current_table):
                    self._physical_pk_ref_cache[cache_key] = True
                    return True
        except Exception:
            pass

        self._physical_pk_ref_cache[cache_key] = False
        return False

    def _is_logical_foreign_key_field(self, field_stats, schema_name, table_name):
        field_name = str(field_stats.get('field_name') or '').strip()
        if not field_name or not field_name.lower().endswith('id'):
            return False, {
                'id_suffix_required': True,
                'id_suffix_matched': False
            }

        total_count = int(field_stats.get('total_count') or 0)
        distinct_count = int(field_stats.get('distinct_count') or 0)
        in_range = (10 <= distinct_count < total_count) if total_count > 0 else False
        matched_other_logical_pk = self._has_other_table_logical_pk_same_field(schema_name, table_name, field_name)
        matched_other_physical_pk = self._has_other_table_physical_pk_same_field(schema_name, table_name, field_name)

        details = {
            'id_suffix_required': True,
            'id_suffix_matched': True,
            'range_rule': {
                'enabled': True,
                'lower_bound': 10,
                'distinct_count': distinct_count,
                'total_count': total_count,
                'matched': in_range
            },
            'same_name_logical_pk_in_other_table': matched_other_logical_pk,
            'same_name_physical_pk_in_other_table': matched_other_physical_pk
        }
        return (in_range or matched_other_logical_pk or matched_other_physical_pk), details

    def _judge_code_field(self, field_stats, data_type, schema_name=None, table_name=None):
        result = {
            'probe_result': 'NOT_CODE_FIELD',
            'result_sub_type': 'UNKNOWN',
            'details': {}
        }

        total_count = field_stats.get('total_count', 0)
        distinct_count = field_stats.get('distinct_count', 0)
        row_count = int(field_stats.get('row_count', total_count) or 0)
        enum_values = field_stats.get('enum_values', [])
        if total_count == 0:
            result['result_sub_type'] = 'EMPTY_FIELD'
            result['details']['reason'] = '字段无有效数据'
            return result

        data_type_str = str(data_type or '')
        is_datetime_type = self._is_datetime_data_type(data_type_str)
        is_decimal_type = self._is_decimal_data_type(data_type_str)
        is_boolean_type = self._is_boolean_data_type(data_type_str)

        # New rule: datetime/decimal(boolean with decimal places)/boolean are always non-code fields.
        if is_datetime_type or is_decimal_type or is_boolean_type:
            # Time increment field now requires BOTH:
            # 1) distinct_count == total_count (non-null values all unique)
            # 2) distinct_count == row_count (equals full table rows)
            if is_datetime_type and distinct_count == total_count and distinct_count == row_count and row_count > 1:
                result['result_sub_type'] = 'TIME_INCREMENT_FIELD'
                result['details']['reason'] = '日期时间字段且去重计数=非空计数=表行数且大于1，判定为时间增量字段'
            elif is_datetime_type:
                result['result_sub_type'] = 'DATE_TIME_FIELD'
                result['details']['reason'] = '日期时间字段，判定为非代码字段'
            else:
                result['result_sub_type'] = 'FREE_TEXT_FIELD'
                result['details']['reason'] = '浮点/小数/布尔字段，判定为非代码字段'

            result['details']['forced_non_code_by_type'] = {
                'data_type': data_type_str,
                'is_datetime_type': is_datetime_type,
                'is_decimal_type': is_decimal_type,
                'is_boolean_type': is_boolean_type,
                'row_count': row_count,
                'total_count': total_count,
                'distinct_count': distinct_count
            }
            return result

        # New rule: for non datetime/decimal/boolean fields, logical primary key field requires:
        # 1) distinct_count == total_count (non-null values all unique)
        # 2) distinct_count == row_count (equals full table rows)
        if distinct_count == total_count and distinct_count == row_count and row_count > 1:
            result['result_sub_type'] = 'LOGICAL_PRIMARY_KEY_FIELD'
            result['details']['reason'] = f'去重计数=非空计数=表行数且大于1({row_count})，判定为逻辑主键字段'
            return result

        if total_count == 0:
            result['result_sub_type'] = 'EMPTY_FIELD'
            result['details']['reason'] = '字段无有效数据'
            return result

        enum_count = len(enum_values)

        result['details']['precheck'] = {
            'row_count': row_count,
            'total_count': total_count,
            'distinct_count': distinct_count,
            'enum_count': enum_count,
            'passed': True
        }

        if enum_count == 0:
            result['result_sub_type'] = 'EMPTY_FIELD'
            result['details']['reason'] = '无有效枚举值'
            return result

        # Must run before high-enum/free-text branches.
        is_logical_fk, fk_details = self._is_logical_foreign_key_field(field_stats, schema_name, table_name)
        if is_logical_fk:
            result['probe_result'] = 'NOT_CODE_FIELD'
            result['result_sub_type'] = 'LOGICAL_FOREIGN_KEY_FIELD'
            result['details']['reason'] = '字段名以ID结尾，且满足外键候选规则（去重范围/同名主键引用）'
            result['details']['logical_foreign_key_check'] = fk_details
            return result

        if total_count <= distinct_count and distinct_count != 1:
            result['result_sub_type'] = 'UNIQUE_VALUE_FIELD'
            result['details']['reason'] = f'数据总量({total_count})等于去重计数({distinct_count})，可能是唯一值字段'
            return result

        if enum_count > 200:
            result['details']['enum_check'] = {
                'enum_count': enum_count,
                'status': '超过200，跳过基础判定'
            }
            if 1 <= enum_count <= 2 and self._is_flag_field(enum_values):
                result['result_sub_type'] = 'FLAG_FIELD'
                result['details']['enum_check']['judgment'] = '判定为标志字段'
            else:
                result['result_sub_type'] = 'HIGH_ENUM_CODE'
                result['probe_result'] = 'SUSPECT_CODE_FIELD'
                result['details']['enum_check']['judgment'] = '超多枚举，需标准代码匹配'
            return result

        if 1 <= enum_count <= 2 and self._is_flag_field(enum_values):
            result['result_sub_type'] = 'FLAG_FIELD'
            result['details']['flag_check'] = '判定为标志字段'
            return result

        length_check = self._check_length_consistency(enum_values)
        result['details']['length_check'] = length_check

        if not length_check['consistent'] and 1 <= enum_count <= 2:
            result['result_sub_type'] = 'FLAG_FIELD'
            result['details']['length_check']['judgment'] = '长度不一致且枚举值少，判定为标志字段'
            return result

        format_check = self._check_format_regularity(enum_values)
        result['details']['format_check'] = format_check

        if format_check['score'] >= 60:
            result['probe_result'] = 'CODE_FIELD'
            result['result_sub_type'] = 'STANDARD_CODE'
            result['details']['format_check']['judgment'] = '格式规范，判定为代码字段'
        elif format_check['score'] >= 30:
            if self._check_field_name_keywords(field_stats['field_name']):
                result['probe_result'] = 'CODE_FIELD'
                result['result_sub_type'] = 'STANDARD_CODE'
                result['details']['name_check'] = '字段名称含关键词，判定为代码字段'
            else:
                result['probe_result'] = 'SUSPECT_CODE_FIELD'
                result['result_sub_type'] = 'TRANSLATED_CODE'
                result['details']['judgment'] = '格式一般，疑似翻译后代码字段'
        else:
            if self._check_translated_code(field_stats, enum_values):
                result['probe_result'] = 'SUSPECT_CODE_FIELD'
                result['result_sub_type'] = 'TRANSLATED_CODE'
                result['details']['translated_check'] = '可能是翻译后代码字段'
            else:
                result['result_sub_type'] = 'FREE_TEXT_FIELD'

        return result

    def _is_flag_field(self, enum_values):
        if len(enum_values) > 10:
            return False

        all_values = [str(ev['enum_value']).strip() for ev in enum_values]

        for pattern in self.FLAG_PATTERNS:
            if all(re.match(pattern, v.upper() if v.isalpha() else v) for v in all_values if v):
                return True

        for bool_pair in self.BOOLEAN_SEMANTICS:
            if all(v in bool_pair for v in all_values if v):
                return True

        if len(enum_values) <= 4:
            numeric_count = sum(1 for v in all_values if v.isdigit())
            if numeric_count == len(enum_values):
                avg_length = sum(len(v) for v in all_values) / len(all_values)
                if avg_length <= 2:
                    return True

        return False

    def _check_length_consistency(self, enum_values):
        if not enum_values:
            return {'consistent': True, 'avg_length': 0, 'std_dev': 0}

        lengths = [ev['value_length'] for ev in enum_values]
        avg_length = sum(lengths) / len(lengths)
        variance = sum((l - avg_length) ** 2 for l in lengths) / len(lengths)
        std_dev = variance ** 0.5

        cv = std_dev / avg_length if avg_length > 0 else 0

        return {
            'consistent': cv < 0.3,
            'avg_length': round(avg_length, 2),
            'std_dev': round(std_dev, 2),
            'cv': round(cv, 4)
        }

    def _check_format_regularity(self, enum_values):
        if not enum_values:
            return {'score': 0, 'pattern': 'NO_DATA'}

        numeric_count = sum(1 for ev in enum_values if ev['value_type'] == 'NUMERIC')
        alpha_count = sum(1 for ev in enum_values if ev['value_type'] == 'LETTER')
        alphanumeric_count = sum(1 for ev in enum_values if ev['value_type'] == 'ALPHANUMERIC')

        total = len(enum_values)
        numeric_ratio = numeric_count / total
        alpha_ratio = alpha_count / total
        alphanumeric_ratio = alphanumeric_count / total

        all_numeric = all(ev['value_type'] == 'NUMERIC' for ev in enum_values)
        all_alpha = all(ev['value_type'] == 'LETTER' for ev in enum_values)
        all_alphanumeric = all(ev['value_type'] in ['NUMERIC', 'ALPHANUMERIC'] for ev in enum_values)

        if all_numeric or all_alpha:
            score = 90
            pattern = 'PURE_CODE' if all_numeric else 'PURE_LETTER'
        elif all_alphanumeric and alphanumeric_ratio >= 0.8:
            score = 80
            pattern = 'ALPHANUMERIC_CODE'
        elif alphanumeric_ratio >= 0.6:
            score = 60
            pattern = 'MIXED_FORMAT'
        else:
            score = 30
            pattern = 'IRREGULAR'

        length_consistency = self._check_length_consistency(enum_values)
        if length_consistency['consistent']:
            score += 10

        return {
            'score': min(score, 100),
            'pattern': pattern,
            'numeric_ratio': round(numeric_ratio, 2),
            'alpha_ratio': round(alpha_ratio, 2),
            'alphanumeric_ratio': round(alphanumeric_ratio, 2)
        }

    def _check_field_name_keywords(self, field_name):
        if not field_name:
            return False

        field_name_lower = field_name.lower()
        for keyword in self.CODE_FIELD_KEYWORDS:
            if keyword in field_name_lower:
                return True

        return False

    def _check_translated_code(self, field_stats, enum_values):
        if not self._check_field_name_keywords(field_stats['field_name']):
            return False

        field_name = field_stats['field_name']
        for keyword in self.TRANSLATED_CODE_KEYWORDS:
            if keyword in field_name:
                enum_value_types = [ev['value_type'] for ev in enum_values]
                if 'CHINESE' in enum_value_types or 'LETTER' in enum_value_types:
                    return True

        return False

    def _token_variants(self, value):
        token = str(value).strip() if value is not None else ''
        if not token:
            return set()
        variants = {token, token.lower()}

        if re.fullmatch(r'[+-]?\d+(\.0+)?', token):
            try:
                variants.add(str(int(float(token))))
            except Exception:
                pass

        if re.fullmatch(r'\d+', token):
            variants.add(token.lstrip('0') or '0')

        return {v for v in variants if v}

    def _match_standard_codes(self, enum_samples):
        if not enum_samples or not self.standard_codes:
            return {
                'matched': False,
                'match_rate': 0,
                'match_level': '无',
                'matched_table': None,
                'matched_count': 0,
                'standard_code_count': 0,
                'field_distinct_count': 0,
                'denominator_count': 0,
                'total_samples': 0,
                'details': []
            }

        # Use distinct field values as the matching source.
        field_distinct_values = set()
        for sample in enum_samples:
            if isinstance(sample, dict):
                sample_value = str(sample.get('enum_value', '')).strip()
            else:
                sample_value = str(sample).strip()

            if not sample_value:
                continue
            field_distinct_values.add(sample_value)

        if not field_distinct_values:
            return {
                'matched': False,
                'match_rate': 0,
                'match_level': '无',
                'matched_table': None,
                'matched_count': 0,
                'standard_code_count': 0,
                'field_distinct_count': 0,
                'denominator_count': 0,
                'total_samples': 0,
                'details': []
            }

        best_match = {
            'matched': False,
            'match_rate': 0,
            'match_level': '无',
            'matched_table': None,
            'matched_count': 0,
            'standard_code_count': 0,
            'field_distinct_count': len(field_distinct_values),
            'denominator_count': 0,
            'total_samples': 0,
            'details': []
        }

        for table_id, code_table in self.standard_codes.items():
            code_values = set()
            for code_item in code_table['items']:
                code_value = str(code_item.get('code_value') or '').strip()
                if code_value:
                    code_values.add(code_value)

            standard_code_count = len(code_values)
            if standard_code_count <= 0:
                continue

            intersection_values = field_distinct_values.intersection(code_values)
            matched_count = len(intersection_values)
            denominator_count = max(standard_code_count, len(field_distinct_values))
            match_rate = (matched_count / denominator_count) if denominator_count > 0 else 0
            is_better = match_rate > (best_match['match_rate'] / 100)
            if not is_better and match_rate == (best_match['match_rate'] / 100):
                is_better = matched_count > best_match['matched_count']

            if is_better:
                match_level = '无'
                if match_rate >= 0.8:
                    match_level = '高'
                elif match_rate >= 0.5:
                    match_level = '中'
                elif match_rate >= 0.2:
                    match_level = '低'

                best_match = {
                    'matched': match_rate > 0,
                    'match_rate': round(match_rate * 100, 2),
                    'match_level': match_level,
                    'matched_table': code_table['code_name'] if match_rate > 0 else None,
                    'matched_table_id': table_id if match_rate > 0 else None,
                    'matched_count': matched_count,
                    'standard_code_count': standard_code_count,
                    'field_distinct_count': len(field_distinct_values),
                    'denominator_count': denominator_count,
                    'total_samples': denominator_count,
                    'details': [
                        {
                            'enum_value': value,
                            'matched_code': value,
                            'match_type': 'value'
                        }
                        for value in sorted(intersection_values)[:50]
                    ]
                }

        return best_match
