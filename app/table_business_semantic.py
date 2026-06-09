"""Table-level business semantic annotation helpers (field_role + LLM)."""
import json
import time
import urllib.error

FIELD_ROLE_ENUM = (
    'identity', 'relation', 'code_dict', 'measure', 'dimension_attr',
    'temporal', 'audit_system', 'status_workflow', 'hierarchy', 'free_text', 'general'
)
BUSINESS_ASPECT_ENUM = (
    'master_ref', 'transaction_fact', 'rule_config', 'process_state',
    'survey_form', 'index_structure', 'general'
)
FIELD_ROLE_LABELS = {
    'identity': '主键/标识',
    'relation': '关联/外键',
    'code_dict': '代码/枚举',
    'measure': '度量/指标',
    'dimension_attr': '名称/描述',
    'temporal': '时间/期次',
    'audit_system': '审计/系统',
    'status_workflow': '状态/流程',
    'hierarchy': '层级/排序',
    'free_text': '自由文本',
    'general': '通用',
}

_AUDIT_NAME_TOKENS = (
    'createuser', 'createtime', 'createperson', 'createdate', 'adduser', 'addtime',
    'updateuser', 'updatetime', 'updateperson', 'edituser', 'edittime',
    'deleteuser', 'deletetime', 'deleteflag', 'isdelete', 'is_delete', 'deleteflag',
)
_STATUS_NAME_TOKENS = ('status', 'enable', 'ifenable', 'back_state', 'pass_state', 'know_status')
_HIERARCHY_NAME_TOKENS = ('parent_id', 'pid', 'porder', 'orders', 'ordernum', 'sortnumber', 'level', 'treeid')
_FREE_TEXT_NAME_TOKENS = ('remark', 'comments', 'reason', 'warn_info', 'verificationinfo', 'back_info')
_MEASURE_NAME_TOKENS = ('price', 'amount', 'ratio', 'count', 'quantity', 'increment', 'current', 'last', 'total', 'avg', 'sum')


def infer_field_role_hint(field_name, field_name_cn='', *, is_primary_key=False, result_sub_type='',
                          sensitive_type='', data_type=''):
    name = (field_name or '').strip().lower()
    cn = (field_name_cn or '').strip()
    sub = (result_sub_type or '').strip().upper()

    if is_primary_key or sub == 'LOGICAL_PRIMARY_KEY_FIELD':
        return 'identity'
    if sub == 'LOGICAL_FOREIGN_KEY_FIELD':
        return 'relation'
    if sub == 'TIME_INCREMENT_FIELD':
        return 'temporal'
    if sub in ('STANDARD_CODE', 'HIGH_ENUM_CODE', 'FLAG_FIELD', 'TRANSLATED_CODE'):
        return 'code_dict'
    if sub == 'DATE_TIME_FIELD':
        return 'temporal'
    if sub == 'UNIQUE_VALUE_FIELD':
        return 'identity'

    if any(tok in name for tok in _AUDIT_NAME_TOKENS):
        return 'audit_system'
    if any(tok in name for tok in _STATUS_NAME_TOKENS) or '状态' in cn or '启用' in cn or '删除' in cn:
        if 'delete' in name or '删除' in cn:
            if 'flag' in name or '标识' in cn or '是否' in cn:
                return 'status_workflow'
        return 'status_workflow'
    if any(tok in name for tok in _HIERARCHY_NAME_TOKENS) or '排序' in cn or '层级' in cn or '父' in cn:
        return 'hierarchy'
    if any(tok in name for tok in _FREE_TEXT_NAME_TOKENS) or '备注' in cn or '说明' in cn or '原因' in cn:
        return 'free_text'
    if name.endswith('_id') or name.endswith('id') and name not in ('id', 'uuid', 'guid'):
        if name.endswith('_id') or (name.endswith('id') and len(name) > 2):
            return 'relation'
    if name.endswith('_code') or name.endswith('code') and name != 'code':
        return 'code_dict' if len(name) <= 20 else 'relation'
    if any(tok in name for tok in _MEASURE_NAME_TOKENS) or '价格' in cn or '比率' in cn or '涨跌幅' in cn:
        return 'measure'
    if 'name' in name or '名称' in cn or '姓名' in cn:
        return 'dimension_attr'
    if 'time' in name or 'date' in name or '时间' in cn or '日期' in cn or '期' in cn:
        return 'temporal'
    if sensitive_type:
        return 'dimension_attr'
    dtype = (data_type or '').lower()
    if any(x in dtype for x in ('int', 'decimal', 'numeric', 'float', 'double', 'number')):
        return 'measure'
    return 'general'


def guess_field_pairings(field_names):
    names = [n for n in field_names if n]
    lower_map = {n.lower(): n for n in names}
    pairings = {}
    for name in names:
        low = name.lower()
        candidates = []
        if low.endswith('_code') or (low.endswith('code') and low != 'code'):
            base = low[:-5] if low.endswith('_code') else low[:-4]
            for suffix in ('_name', 'name'):
                key = f'{base}{suffix}'
                if key in lower_map:
                    candidates.append(lower_map[key])
        if low.endswith('_id') and low != 'id':
            base = low[:-3]
            for suffix in ('_name', 'name'):
                key = f'{base}{suffix}'
                if key in lower_map:
                    candidates.append(lower_map[key])
        if candidates:
            pairings[name] = list(dict.fromkeys(candidates))
    return pairings


def build_business_semantic_ai_input(analysis_input, table_fields=None):
    """Build LLM input for table_business_semantic agent."""
    payload = analysis_input if isinstance(analysis_input, dict) else {}
    profile = payload.get('table_profile') if isinstance(payload.get('table_profile'), dict) else {}
    domains = payload.get('four_probe_domains') if isinstance(payload.get('four_probe_domains'), dict) else {}
    labels = payload.get('ai_labels') if isinstance(payload.get('ai_labels'), dict) else {}
    matrix = payload.get('field_profile_matrix') if isinstance(payload.get('field_profile_matrix'), list) else []
    samples = payload.get('field_distinct_samples') if isinstance(payload.get('field_distinct_samples'), list) else []

    table_level = domains.get('table_level') if isinstance(domains.get('table_level'), dict) else {}
    matrix_by_name = {}
    for row in matrix:
        if isinstance(row, dict) and row.get('field_name'):
            matrix_by_name[str(row['field_name']).lower()] = row
    sample_by_name = {}
    for row in samples:
        if isinstance(row, dict) and row.get('field_name'):
            sample_by_name[str(row['field_name']).lower()] = row

    field_rows = []
    if table_fields:
        for f in table_fields:
            fname = getattr(f, 'field_name', None) or (f.get('field_name') if isinstance(f, dict) else '')
            if not fname:
                continue
            field_rows.append(f)
    if not field_rows:
        for row in matrix:
            if isinstance(row, dict) and row.get('field_name'):
                field_rows.append({
                    'field_name': row.get('field_name'),
                    'field_name_cn': '',
                    'data_type': '',
                    'is_primary_key': False,
                    'position': 0,
                })

    all_names = []
    for f in field_rows:
        n = getattr(f, 'field_name', None) or (f.get('field_name') if isinstance(f, dict) else '')
        if n:
            all_names.append(n)
    pairings = guess_field_pairings(all_names)

    field_items = []
    for f in sorted(field_rows, key=lambda x: int(getattr(x, 'position', None) or (x.get('position') if isinstance(x, dict) else 0) or 0)):
        fname = getattr(f, 'field_name', None) or (f.get('field_name') if isinstance(f, dict) else '')
        if not fname:
            continue
        fcn = getattr(f, 'field_name_cn', None) or (f.get('field_name_cn') if isinstance(f, dict) else '') or ''
        dtype = getattr(f, 'data_type', None) or (f.get('data_type') if isinstance(f, dict) else '') or ''
        is_pk = bool(getattr(f, 'is_primary_key', False) or (f.get('is_primary_key') if isinstance(f, dict) else False))
        key = fname.lower()
        mrow = matrix_by_name.get(key, {})
        quality = mrow.get('quality') if isinstance(mrow.get('quality'), dict) else {}
        sensitive = mrow.get('sensitive') if isinstance(mrow.get('sensitive'), dict) else {}
        code = mrow.get('code') if isinstance(mrow.get('code'), dict) else {}
        sub_type = str(code.get('result_sub_type') or '')
        sens_type = str(sensitive.get('sensitive_type') or '')
        role_hint = infer_field_role_hint(
            fname, fcn, is_primary_key=is_pk, result_sub_type=sub_type,
            sensitive_type=sens_type, data_type=dtype,
        )
        distinct = mrow.get('distinct_samples') or []
        srow = sample_by_name.get(key, {})
        if not distinct and isinstance(srow, dict):
            distinct = srow.get('distinct_samples') or []
        distinct = [str(v)[:80] for v in distinct if v is not None][:3]
        increment_candidate = sub_type == 'TIME_INCREMENT_FIELD' or fname == profile.get('time_increment_field')
        field_items.append({
            'field_name': fname,
            'field_name_cn': fcn,
            'data_type': dtype,
            'field_role_hint': role_hint,
            'is_primary_key': is_pk,
            'increment_candidate': increment_candidate,
            'related_field_hints': pairings.get(fname, []),
            'quality': {
                'completeness_rate': quality.get('completeness_rate'),
                'uniqueness_rate': quality.get('uniqueness_rate'),
            },
            'sensitive': {
                'sensitive_type': sens_type,
                'sensitive_level': str(sensitive.get('sensitive_level') or ''),
                'total_score': sensitive.get('total_score'),
            },
            'code': {
                'result_sub_type': sub_type,
                'standard_match_rate': code.get('standard_match_rate'),
                'standard_semantic_verdict': str(code.get('standard_semantic_verdict') or ''),
            },
            'distinct_samples': distinct,
        })

    lifecycle = labels.get('lifecycle_label') if isinstance(labels.get('lifecycle_label'), dict) else {}
    business_tags = labels.get('business_tags') if isinstance(labels.get('business_tags'), list) else []
    return {
        'table_context': {
            'table_name': profile.get('table_name'),
            'table_name_cn': profile.get('table_name_cn'),
            'schema_name': profile.get('schema_name'),
            'row_count': profile.get('row_count'),
            'final_table_type': table_level.get('final_table_type'),
            'business_tags': [t.get('tag') for t in business_tags if isinstance(t, dict) and t.get('tag')][:8],
            'lifecycle_label': lifecycle.get('label_full') or lifecycle.get('label_display'),
            'physical_primary_keys': profile.get('physical_primary_keys') or [],
            'logical_primary_keys': profile.get('logical_primary_keys') or [],
            'logical_foreign_keys': profile.get('logical_foreign_keys') or [],
            'time_increment_field': profile.get('time_increment_field'),
        },
        'fields': field_items,
        'field_count': len(field_items),
    }


def _truncate_semantic_comment(text, max_len=120):
    t = (text or '').strip()
    if len(t) <= max_len:
        return t
    return t[: max_len - 1] + '…'


def normalize_business_semantic_output(parsed, *, field_role_hints=None, safe_str=None):
    safe_str = safe_str or (lambda x: str(x or '').strip())
    field_role_hints = field_role_hints or {}
    if not isinstance(parsed, dict):
        parsed = {}

    table_raw = parsed.get('table_semantic') if isinstance(parsed.get('table_semantic'), dict) else {}
    table_semantic = {
        'business_domain': safe_str(table_raw.get('business_domain')),
        'table_purpose': safe_str(table_raw.get('table_purpose')),
        'grain': safe_str(table_raw.get('grain')),
        'comment': safe_str(table_raw.get('comment')),
        'key_entities': [safe_str(x) for x in (table_raw.get('key_entities') or []) if safe_str(x)][:12],
        'confidence': _to_conf(table_raw.get('confidence')),
        'evidence': [safe_str(x) for x in (table_raw.get('evidence') or []) if safe_str(x)][:8],
    }
    if not table_semantic['comment']:
        parts = [table_semantic['business_domain'], table_semantic['table_purpose']]
        table_semantic['comment'] = '；'.join([p for p in parts if p]) or ''

    rows = parsed.get('field_semantics') if isinstance(parsed.get('field_semantics'), list) else []
    field_semantics = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        fname = safe_str(item.get('field_name'))
        if not fname:
            continue
        role = safe_str(item.get('field_role')).lower() or field_role_hints.get(fname.lower()) or 'general'
        if role not in FIELD_ROLE_ENUM:
            role = field_role_hints.get(fname.lower()) or 'general'
        aspect = safe_str(item.get('business_aspect')).lower() or 'general'
        if aspect not in BUSINESS_ASPECT_ENUM:
            aspect = 'general'
        sections = item.get('comment_sections') if isinstance(item.get('comment_sections'), dict) else {}
        comment = _truncate_semantic_comment(safe_str(item.get('semantic_comment')))
        if not comment and sections:
            comment = _truncate_semantic_comment('；'.join([safe_str(v) for v in sections.values() if safe_str(v)]))
        samples = [safe_str(x) for x in (item.get('evidence_samples') or []) if safe_str(x)][:3]
        related = [safe_str(x) for x in (item.get('related_fields') or []) if safe_str(x)][:6]
        field_semantics.append({
            'field_name': fname,
            'field_name_cn': safe_str(item.get('field_name_cn')),
            'field_role': role,
            'business_aspect': aspect,
            'semantic_comment': comment or f'{fname}字段业务语义待补充。',
            'comment_sections': {safe_str(k): safe_str(v) for k, v in sections.items() if safe_str(k)},
            'evidence_samples': samples,
            'related_fields': related,
            'related_table_hint': safe_str(item.get('related_table_hint')),
            'sensitive_flag': bool(item.get('sensitive_flag')),
            'confidence': _to_conf(item.get('confidence')),
        })
    return {'table_semantic': table_semantic, 'field_semantics': field_semantics}


def _to_conf(value):
    try:
        v = float(value)
        return round(max(0.0, min(100.0, v)), 1)
    except (TypeError, ValueError):
        return None


def build_business_semantic_protocol():
    return {
        'table_semantic': {
            'business_domain': 'string',
            'table_purpose': 'string',
            'grain': 'string',
            'comment': 'string',
            'key_entities': ['string'],
            'confidence': '0-100 number',
            'evidence': ['string'],
        },
        'field_semantics': [{
            'field_name': 'string',
            'field_name_cn': 'string',
            'field_role': '|'.join(FIELD_ROLE_ENUM),
            'business_aspect': '|'.join(BUSINESS_ASPECT_ENUM),
            'semantic_comment': 'string max 120 chars',
            'comment_sections': {'role_key': 'string'},
            'evidence_samples': ['string max 3'],
            'related_fields': ['string'],
            'related_table_hint': 'string',
            'sensitive_flag': 'boolean',
            'confidence': '0-100 number',
        }],
    }


def build_business_semantic_system_prompt():
    return (
        '你是一名资深数据治理与业务分析专家。请为数据表及全部字段生成业务语义注释。'
        '输出必须是严格JSON，全部使用中文，不得输出Markdown或JSON以外的字符。'
        '原则：系统角色(field_role)决定句式，业务语境决定内容；质量/敏感/代码探查结论仅在comment_sections.caveat一句带过，'
        '禁止输出质量/敏感/代码三列并列视角。'
        '流程：先确认每字段field_role（可参考field_role_hint），再按角色生成comment_sections，'
        '最后合并为semantic_comment（不超过120字）。evidence_samples最多3条。'
        'field_role枚举：' + '、'.join(FIELD_ROLE_ENUM) + '。'
        'business_aspect枚举：' + '、'.join(BUSINESS_ASPECT_ENUM) + '。'
    )


def infer_business_semantic_with_ai(ai_input, ctx):
    """
    ctx: dict with keys enabled, api_key, model, openai_url, ai_enabled,
         load_runtime, call_openai, read_http_error, extract_json, repair_json,
         truncate_log, safe_str, timeout_sec, max_tokens, retry, temperature
    """
    fallback = normalize_business_semantic_output({}, safe_str=ctx['safe_str'])
    default = {
        'status': 'SKIPPED', 'business_semantic': fallback, 'model': ctx.get('model'),
        'error': '', 'raw_output': '', 'elapsed_ms': 0,
    }
    if not ctx.get('enabled'):
        default['status'] = 'DISABLED'
        default['error'] = 'Business semantic disabled by config'
        return default
    if not ctx.get('ai_enabled'):
        default['status'] = 'DISABLED'
        default['error'] = 'AI disabled'
        return default
    if not ctx.get('api_key') or not ctx.get('model') or not ctx.get('openai_url'):
        default['status'] = 'SKIPPED'
        default['error'] = 'Missing AI config'
        return default

    protocol = build_business_semantic_protocol()
    system_prompt = build_business_semantic_system_prompt()
    user_prompt = (
        '【输出协议】\n' + json.dumps(protocol, ensure_ascii=False) + '\n'
        '【输入数据】\n' + json.dumps(ai_input, ensure_ascii=False) + '\n'
        '请严格按协议输出JSON，覆盖输入中的全部字段。'
    )
    runtime = ctx['load_runtime'](
        'table_business_semantic',
        default_system_prompt=system_prompt,
        default_user_prompt=user_prompt,
        template_vars={},
        default_timeout_sec=ctx.get('timeout_sec', 500),
        default_retry=ctx.get('retry', 2),
        default_max_tokens=ctx.get('max_tokens', 8000),
        default_temperature=ctx.get('temperature', 0.0),
        default_response_format='json',
    )
    hints = {}
    for f in ai_input.get('fields') or []:
        if isinstance(f, dict) and f.get('field_name'):
            hints[str(f['field_name']).lower()] = f.get('field_role_hint') or 'general'

    started = time.perf_counter()
    last_content = ''
    last_error = ''
    force_json = True
    max_attempts = max(1, int(runtime.get('retry') or ctx.get('retry') or 1))
    for _ in range(max_attempts):
        try:
            extra = {'max_tokens': int(runtime.get('max_tokens') or ctx.get('max_tokens'))}
            if force_json:
                extra['response_format'] = {'type': 'json_object'}
            try:
                content, _ = ctx['call_openai']([
                    {'role': 'system', 'content': ctx['safe_str'](runtime.get('system_prompt')) or system_prompt},
                    {'role': 'user', 'content': ctx['safe_str'](runtime.get('user_prompt')) or user_prompt},
                ], timeout_sec=int(runtime.get('timeout_sec') or ctx.get('timeout_sec')), extra_payload=extra)
            except urllib.error.HTTPError as http_err:
                body = ctx['read_http_error'](http_err)
                if force_json and ('response_format' in body.lower() or 'not support' in body.lower()):
                    force_json = False
                    content, _ = ctx['call_openai']([
                        {'role': 'system', 'content': ctx['safe_str'](runtime.get('system_prompt')) or system_prompt},
                        {'role': 'user', 'content': ctx['safe_str'](runtime.get('user_prompt')) or user_prompt},
                    ], timeout_sec=int(runtime.get('timeout_sec') or ctx.get('timeout_sec')), extra_payload={
                        'max_tokens': int(runtime.get('max_tokens') or ctx.get('max_tokens')),
                    })
                else:
                    raise
            last_content = ctx['safe_str'](content)
            parsed = ctx['extract_json'](last_content)
            if not isinstance(parsed, dict):
                repaired = ctx.get('repair_json')(last_content, protocol) if ctx.get('repair_json') else None
                if isinstance(repaired, dict):
                    parsed = repaired
            if not isinstance(parsed, dict):
                raise RuntimeError('Business semantic AI response is not valid JSON')
            normalized = normalize_business_semantic_output(parsed, field_role_hints=hints, safe_str=ctx['safe_str'])
            if not normalized.get('field_semantics'):
                raise RuntimeError('Business semantic AI response has empty field_semantics')
            elapsed = int((time.perf_counter() - started) * 1000)
            return {
                'status': 'SUCCESS',
                'business_semantic': normalized,
                'model': ctx.get('model'),
                'error': '',
                'raw_output': ctx['truncate_log'](last_content, max_len=12000),
                'elapsed_ms': elapsed,
            }
        except urllib.error.HTTPError as http_err:
            last_error = f'HTTP {http_err.code}: {ctx["read_http_error"](http_err)[:300]}'
        except urllib.error.URLError as url_err:
            last_error = f'URL error: {url_err}'
        except TimeoutError as timeout_err:
            last_error = f'Timeout: {timeout_err}'
        except Exception as err:
            last_error = str(err)

    elapsed = int((time.perf_counter() - started) * 1000)
    return {
        'status': 'DEGRADED',
        'business_semantic': fallback,
        'model': ctx.get('model'),
        'error': ctx['safe_str'](last_error)[:1000],
        'raw_output': ctx['truncate_log'](last_content, max_len=12000),
        'elapsed_ms': elapsed,
    }


def build_extraction_strategy_prefill(profile, metrics_context=None):
    """Rule-based prefill for extraction_strategy section."""
    metrics_context = metrics_context if isinstance(metrics_context, dict) else {}
    profile = profile if isinstance(profile, dict) else {}
    trend = profile.get('daily_increment_trend_7d') or profile.get('increment_trend_7d') or metrics_context.get('daily_increment_trend_7d') or []
    if not isinstance(trend, list):
        trend = []
    time_field = profile.get('time_increment_field') or metrics_context.get('time_increment_field') or ''
    row_count = int(profile.get('row_count') or metrics_context.get('row_count') or 0)
    has_increment = bool(time_field)
    return {
        'physical_primary_keys': list(profile.get('physical_primary_keys') or []),
        'logical_primary_keys': list(profile.get('logical_primary_keys') or []),
        'logical_foreign_keys': list(profile.get('logical_foreign_keys') or []),
        'time_increment_field': time_field or None,
        'avg_daily_increment_7d': profile.get('avg_daily_increment_7d') or metrics_context.get('avg_daily_increment_7d'),
        'increment_trend_7d': trend[:7],
        'recommended_extract_mode': 'incremental' if has_increment else ('full' if row_count < 500000 else 'hybrid'),
        'incremental_extract': {
            'enabled': bool(has_increment),
            'watermark_field': time_field or None,
            'predicate': f"{time_field} > :last_watermark" if time_field else None,
            'notes': '基于时间增量字段抽取' if has_increment else '未识别时间增量字段',
        },
        'full_extract': {
            'enabled': not has_increment,
            'trigger_conditions': ['无可靠增量水位', '表规模较小可全量'] if not has_increment else ['增量水位失效时兜底'],
            'notes': '',
        },
        'dedup_strategy': {
            'keys': list(profile.get('logical_primary_keys') or profile.get('physical_primary_keys') or []),
            'rule': '按逻辑/物理主键去重，保留最新记录',
            'notes': '',
        },
        'join_and_relation_hints': [],
        'risks': [],
        'summary': '',
    }
