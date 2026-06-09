"""Export HTML renderer for table-level comprehensive analysis reports."""
import html
import re
from datetime import datetime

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

ROLE_ORDER = [
    'identity', 'relation', 'measure', 'code_dict', 'dimension_attr', 'temporal',
    'status_workflow', 'hierarchy', 'audit_system', 'free_text', 'general',
]

DOMAIN_NAMES = {
    'table_level': '表级判定',
    'quality': '数据质量',
    'sensitive': '敏感数据',
    'code': '代码字段',
}

EXPORT_CSS = """
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; color: #262626; margin: 24px; line-height: 1.6; }
h1 { font-size: 20px; margin: 0 0 16px; }
.tl-tag-detail-summary { margin-bottom: 12px; padding: 10px 12px; border-radius: 6px; border: 1px solid #f0f0f0; background: #fafafa; font-size: 13px; line-height: 1.8; }
.report-body { line-height: 1.7; }
.overview-block { margin-bottom: 8px; padding: 10px; border: 1px solid #e3f2fd; border-radius: 6px; background: #f5faff; }
.semantic-table-block { margin-bottom: 8px; padding: 8px 10px; border: 1px solid #e8f5e9; border-radius: 6px; background: #f9fff9; }
.conclusion-block { margin-top: 12px; padding: 10px; border-radius: 6px; background: #f3e5f5; }
.risk-item { margin: 6px 0; padding: 6px 8px; border-left: 3px solid #ffb300; background: #fff8e1; }
.extraction-block { padding: 8px 10px; border: 1px dashed #cfd8dc; border-radius: 6px; }
.section-title { margin: 10px 0 6px; font-weight: 700; }
.muted { color: #8c8c8c; }
.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.data-table th, .data-table td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #f0f0f0; vertical-align: top; }
.data-table th { background: #fafafa; font-weight: 600; }
.data-table-responsive { border: 1px solid #eef0f3; border-radius: 6px; overflow: auto; max-height: 480px; }
.domain-matrix th.row-label { white-space: nowrap; background: #fafbfc; }
.status-badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; }
.status-badge.active, .status-badge.success { background: #F6FFED; color: #52c41a; }
.status-badge.warning { background: #FFFBE6; color: #faad14; }
.status-badge.danger, .status-badge.failed { background: #FFF2F0; color: #ff4d4f; }
.badge { display: inline-block; padding: 1px 8px; border-radius: 10px; font-weight: 600; font-size: 12px; color: #fff; }
.bullet { margin: 2px 0; }
.bullet-highlight { color: #2e7d32; }
.bullet-risk { color: #c62828; }
.sub-text { font-size: 12px; color: #666; margin-top: 2px; }
.sub-text-muted { font-size: 12px; color: #888; margin-top: 2px; }
"""


def _safe_str(value, default=''):
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def _fmt_score(score):
    try:
        n = float(score)
        return f'{n:.1f}%'
    except (TypeError, ValueError):
        return '-'


def _score_color(score):
    try:
        n = float(score)
        if n >= 80:
            return '#2e7d32'
        if n >= 60:
            return '#ef6c00'
        return '#c62828'
    except (TypeError, ValueError):
        return '#8c8c8c'


def _esc(value):
    return html.escape(_safe_str(value, '-'), quote=True)


def _badge(text, bg, color='#fff'):
    return f'<span class="badge" style="background:{bg};color:{color};">{_esc(text)}</span>'


def _severity_badge(sev):
    token = _safe_str(sev).upper()
    if token == '高':
        return _badge('高风险', '#d32f2f')
    if token == '中':
        return _badge('中风险', '#f57c00')
    if token == '低':
        return _badge('低风险', '#388e3c')
    return _badge(token or '-', '#607d8b')


def _priority_badge(priority):
    token = _safe_str(priority).upper()
    if token == 'P0':
        return _badge('P0', '#b71c1c')
    if token == 'P1':
        return _badge('P1', '#ef6c00')
    if token == 'P2':
        return _badge('P2', '#1976d2')
    return _badge(token or '-', '#607d8b')


def _analysis_status_class(status):
    token = _safe_str(status).upper()
    if token == 'SUCCESS':
        return 'active'
    if token == 'DEGRADED':
        return 'warning'
    if token == 'FAILED':
        return 'danger'
    return ''


def _fmt_elapsed_ms(ms):
    try:
        n = float(ms)
        if n <= 0:
            return '-'
        return f'{n / 1000:.1f}s'
    except (TypeError, ValueError):
        return '-'


def _infer_analysis_timing_execution_mode(timing):
    timing = timing if isinstance(timing, dict) else {}
    mode = _safe_str(timing.get('execution_mode')).lower()
    if mode in ('parallel', 'sequential'):
        return mode
    try:
        main_ms = int(timing.get('main_report_elapsed_ms'))
        semantic_ms = int(timing.get('business_semantic_elapsed_ms'))
        total_ms = int(timing.get('total_elapsed_ms'))
    except (TypeError, ValueError):
        return 'sequential'
    if main_ms > 0 and semantic_ms > 0:
        if abs(total_ms - max(main_ms, semantic_ms)) <= 2000:
            return 'parallel'
        if abs(total_ms - (main_ms + semantic_ms)) <= 2000:
            return 'sequential'
    return 'sequential'


def _format_analysis_timing_detail(timing, *, total_elapsed=None):
    timing = timing if isinstance(timing, dict) else {}
    total_ms = total_elapsed if total_elapsed is not None else timing.get('total_elapsed_ms')
    if total_ms is None:
        return '-'
    main_ms = timing.get('main_report_elapsed_ms')
    semantic_ms = timing.get('business_semantic_elapsed_ms')
    parts = []
    if main_ms is not None:
        parts.append(f'主报告 {_fmt_elapsed_ms(main_ms)}')
    if semantic_ms is not None:
        parts.append(f'语义注释 {_fmt_elapsed_ms(semantic_ms)}')
    if not parts:
        return _fmt_elapsed_ms(total_ms)
    mode = _infer_analysis_timing_execution_mode({**timing, 'total_elapsed_ms': total_ms})
    if mode == 'parallel':
        return f'{_fmt_elapsed_ms(total_ms)}（并行：{"，".join(parts)}，总用时取较长分支）'
    return f'{_fmt_elapsed_ms(total_ms)}（{"，".join(parts)}）'


def _render_simple_rows(rows, empty_text='-', tone=''):
    arr = rows if isinstance(rows, list) else []
    if not arr:
        return f'<div class="muted">{_esc(empty_text)}</div>'
    cls = 'bullet'
    if tone == 'highlight':
        cls += ' bullet-highlight'
    elif tone == 'risk':
        cls += ' bullet-risk'
    return ''.join(f'<div class="{cls}">• {_esc(item)}</div>' for item in arr if _safe_str(item))


def _render_rich_bullet_rows(rows, tone=''):
    arr = rows if isinstance(rows, list) else []
    if not arr:
        return '<span class="muted">-</span>'
    parts = []
    for item in arr:
        raw = _safe_str(item, '-')
        escaped = html.escape(raw, quote=True)
        escaped = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', escaped)
        cls = 'bullet'
        if tone == 'highlight':
            cls += ' bullet-highlight'
        elif tone == 'risk':
            cls += ' bullet-risk'
        parts.append(f'<div class="{cls}">• {escaped}</div>')
    return ''.join(parts)


def _render_business_semantic_section(report):
    bs = report.get('business_semantic') if isinstance(report.get('business_semantic'), dict) else {}
    table_semantic = bs.get('table_semantic') if isinstance(bs.get('table_semantic'), dict) else {}
    field_semantics = bs.get('field_semantics') if isinstance(bs.get('field_semantics'), list) else []
    comment = _safe_str(table_semantic.get('comment'))
    if not comment and not field_semantics:
        return '<div class="muted">业务语义注释暂无（可能未启用或生成失败）</div>'

    entities = '、'.join(_safe_str(x) for x in (table_semantic.get('key_entities') or []) if _safe_str(x)) or '-'
    table_block = f'''
    <div class="semantic-table-block">
        <div><strong>业务域：</strong>{_esc(table_semantic.get('business_domain'))}</div>
        <div><strong>表用途：</strong>{_esc(table_semantic.get('table_purpose'))}</div>
        <div><strong>数据粒度：</strong>{_esc(table_semantic.get('grain'))}</div>
        <div><strong>关键实体：</strong>{_esc(entities)}</div>
        <div style="margin-top:4px;"><strong>说明：</strong>{_esc(comment or '-')}</div>
    </div>
    '''

    role_rank = {role: idx for idx, role in enumerate(ROLE_ORDER)}

    def sort_key(item):
        if not isinstance(item, dict):
            return (999, '')
        role = _safe_str(item.get('field_role'), 'general')
        return (role_rank.get(role, 999), _safe_str(item.get('field_name')).lower())

    sorted_fields = sorted(
        [f for f in field_semantics if isinstance(f, dict)],
        key=sort_key,
    )
    rows_html = []
    for idx, row in enumerate(sorted_fields, start=1):
        role = _safe_str(row.get('field_role'), 'general')
        sections = row.get('comment_sections') if isinstance(row.get('comment_sections'), dict) else {}
        section_text = '；'.join(
            f'{_safe_str(k)}: {_safe_str(v)}' for k, v in sections.items() if _safe_str(k) and _safe_str(v)
        )
        samples = '、'.join(_safe_str(x) for x in (row.get('evidence_samples') or [])[:3] if _safe_str(x))
        extra = ''
        if samples:
            extra += f'<div class="sub-text">样例：{_esc(samples)}</div>'
        if section_text:
            extra += f'<div class="sub-text-muted">{_esc(section_text)}</div>'
        conf_color = _score_color(row.get('confidence'))
        rows_html.append(
            f'<tr><td>{idx}</td><td>{_esc(FIELD_ROLE_LABELS.get(role, role))}</td>'
            f'<td>{_esc(row.get("field_name"))}</td><td>{_esc(row.get("field_name_cn"))}</td>'
            f'<td style="font-weight:700;color:{conf_color};">{_esc(_fmt_score(row.get("confidence")))}</td>'
            f'<td>{_esc(row.get("semantic_comment"))}{extra}</td></tr>'
        )

    fields_table = ''
    if rows_html:
        fields_table = f'''
        <div class="data-table-responsive">
            <table class="data-table">
                <thead><tr><th>#</th><th>字段分类</th><th>字段名</th><th>中文名</th><th>置信度</th><th>语义注释</th></tr></thead>
                <tbody>{"".join(rows_html)}</tbody>
            </table>
        </div>
        '''
    return table_block + (fields_table or '<div class="muted">-</div>')


def _render_domain_matrix_table(domain):
    domain = domain if isinstance(domain, dict) else {}
    keys = ['table_level', 'quality', 'sensitive', 'code']
    header = ''.join(f'<th>{_esc(DOMAIN_NAMES[k])}</th>' for k in keys)
    row_defs = [
        ('评分', lambda row: f'<span style="font-weight:700;color:{_score_color(row.get("score"))};">{_esc(_fmt_score(row.get("score")))}</span>'),
        ('诊断结论', lambda row: f'<strong>「{_esc(row.get("diagnosis"))}」</strong>'),
        ('亮点', lambda row: _render_rich_bullet_rows(row.get('highlights') or [], 'highlight')),
        ('风险', lambda row: _render_rich_bullet_rows(row.get('risks') or [], 'risk')),
    ]
    body_rows = []
    for label, render_fn in row_defs:
        cells = []
        for key in keys:
            row = domain.get(key) if isinstance(domain.get(key), dict) else {}
            cells.append(f'<td>{render_fn(row)}</td>')
        body_rows.append(f'<tr><th class="row-label">{_esc(label)}</th>{"".join(cells)}</tr>')
    return f'''
    <div class="data-table-responsive">
        <table class="data-table domain-matrix">
            <thead><tr><th>维度项</th>{header}</tr></thead>
            <tbody>{"".join(body_rows)}</tbody>
        </table>
    </div>
    '''


def _render_extraction_strategy(strategy):
    s = strategy if isinstance(strategy, dict) else {}
    if not s:
        return '<div class="muted">-</div>'
    join_keys = lambda arr: '、'.join(_safe_str(x) for x in (arr or []) if _safe_str(x)) or '-'
    trend_arr = s.get('increment_trend_7d') if isinstance(s.get('increment_trend_7d'), list) else []
    trend = '；'.join(
        f'{_safe_str(t.get("date") if isinstance(t, dict) else "-")}:{_safe_str(t.get("count") if isinstance(t, dict) else "-")}'
        for t in trend_arr[:7]
    ) or '-'
    inc = s.get('incremental_extract') if isinstance(s.get('incremental_extract'), dict) else {}
    full = s.get('full_extract') if isinstance(s.get('full_extract'), dict) else {}
    dedup = s.get('dedup_strategy') if isinstance(s.get('dedup_strategy'), dict) else {}
    return f'''
    <div class="extraction-block">
        <div><strong>策略摘要：</strong>{_esc(s.get('summary'))}</div>
        <div><strong>推荐模式：</strong>{_esc(s.get('recommended_extract_mode'))}</div>
        <div><strong>物理主键：</strong>{_esc(join_keys(s.get('physical_primary_keys')))}</div>
        <div><strong>逻辑主键：</strong>{_esc(join_keys(s.get('logical_primary_keys')))}</div>
        <div><strong>逻辑外键：</strong>{_esc(join_keys(s.get('logical_foreign_keys')))}</div>
        <div><strong>时间增量字段：</strong>{_esc(s.get('time_increment_field'))}</div>
        <div><strong>近7日日均增量：</strong>{_esc(s.get('avg_daily_increment_7d'))}</div>
        <div><strong>近7日趋势：</strong>{_esc(trend)}</div>
        <div style="margin-top:4px;"><strong>增量抽取：</strong>{_esc(inc.get('notes'))}</div>
        <div><strong>全量抽取：</strong>{_esc(full.get('notes'))}</div>
        <div><strong>去重策略：</strong>{_esc(dedup.get('rule'))}</div>
        {_render_simple_rows((s.get('risks') or [])[:6], '无')}
    </div>
    '''


def _render_report_body(payload):
    report = payload.get('analysis_report_json') if isinstance(payload.get('analysis_report_json'), dict) else {}
    if not report:
        text = _safe_str(payload.get('analysis_report_text'))
        if text:
            return f'<pre style="white-space:pre-wrap;word-break:break-word;">{html.escape(text)}</pre>'
        return '<div class="muted">暂无综合分析报告内容</div>'

    overview = report.get('overview') if isinstance(report.get('overview'), dict) else {}
    domain = report.get('domain_analysis') if isinstance(report.get('domain_analysis'), dict) else {}
    labels = report.get('label_interpretation') if isinstance(report.get('label_interpretation'), dict) else {}
    lifecycle = labels.get('lifecycle') if isinstance(labels.get('lifecycle'), dict) else {}
    business_tags = labels.get('business_tags') if isinstance(labels.get('business_tags'), list) else []
    risks = report.get('risk_matrix') if isinstance(report.get('risk_matrix'), list) else []
    extraction = report.get('extraction_strategy') if isinstance(report.get('extraction_strategy'), dict) else {}
    legacy_actions = report.get('governance_actions') if isinstance(report.get('governance_actions'), list) else []

    if extraction:
        extraction_html = _render_extraction_strategy(extraction)
    elif legacy_actions:
        extraction_html = ''.join(
            f'<div style="margin:6px 0;padding:6px 8px;border:1px dashed #cfd8dc;border-radius:6px;">'
            f'{_priority_badge(a.get("priority") if isinstance(a, dict) else "")} '
            f'<strong style="margin-left:8px;">{_esc(a.get("action") if isinstance(a, dict) else "-")}</strong></div>'
            for a in legacy_actions[:8] if isinstance(a, dict)
        ) or '<div class="muted">-</div>'
    else:
        extraction_html = '<div class="muted">-</div>'

    if business_tags:
        tags_html = ''.join(
            f'<div style="margin:4px 0;">{_badge(f"标签:{_safe_str(t.get('tag'), '-')}", "#455a64")} '
            f'<span style="font-weight:600;color:{_score_color(t.get("confidence") if isinstance(t, dict) else None)};">'
            f'[{_esc(_fmt_score(t.get("confidence") if isinstance(t, dict) else None))}]</span> '
            f'「{_esc(t.get("reason") if isinstance(t, dict) else "-")}」</div>'
            for t in business_tags if isinstance(t, dict)
        )
    else:
        tags_html = '<div class="muted">-</div>'

    lifecycle_html = f'''
    <div style="margin-top:6px;">
        {_badge(f"生命周期:{_safe_str(lifecycle.get('label'), '-')}", "#6a1b9a")}
        <span style="font-weight:700;color:{_score_color(lifecycle.get('confidence'))};margin-left:8px;">
            [{_esc(_fmt_score(lifecycle.get('confidence')))}]
        </span>
        <div style="margin-top:4px;">理由：<strong>「{_esc(lifecycle.get('reason'))}」</strong></div>
        <div style="margin-top:4px;">证据：{_render_simple_rows(lifecycle.get('evidence') or [], '-')}</div>
    </div>
    '''

    if risks:
        risks_html = ''.join(
            f'<div class="risk-item">{_severity_badge(r.get("severity") if isinstance(r, dict) else "")} '
            f'<span style="margin-left:6px;">概率：{_esc(r.get("probability") if isinstance(r, dict) else "-")}</span>'
            f'<div><strong>「{_esc(r.get("risk") if isinstance(r, dict) else "-")}」</strong></div>'
            f'<div>影响：{_esc(r.get("impact") if isinstance(r, dict) else "-")}</div>'
            f'<div>处置：{_esc(r.get("mitigation") if isinstance(r, dict) else "-")}</div></div>'
            for r in risks[:10] if isinstance(r, dict)
        )
    else:
        risks_html = '<div class="muted">-</div>'

    conclusion = _safe_str(report.get('comprehensive_conclusion'), '-')
    conf_color = _score_color(overview.get('confidence'))

    return f'''
    <div class="report-body">
        <div class="overview-block">
            <div><strong>【总体定位】</strong> {_esc(overview.get('table_positioning'))}</div>
            <div><strong>【核心结论】</strong> <span style="font-weight:700;color:#0d47a1;">「{_esc(overview.get('core_conclusion'))}」</span></div>
            <div><strong>【综合置信度】</strong> <span style="font-weight:700;color:{conf_color};">[{_esc(_fmt_score(overview.get('confidence')))}]</span></div>
        </div>
        <div class="section-title">【业务语义注释】</div>
        {_render_business_semantic_section(report)}
        <div class="section-title">【四类探查维度】</div>
        {_render_domain_matrix_table(domain)}
        <div class="section-title">【标签解释】</div>
        <div style="margin-bottom:6px;"><span style="font-weight:600;">业务标签：</span>{tags_html}</div>
        {lifecycle_html}
        <div class="section-title">【风险矩阵】</div>
        {risks_html}
        <div class="section-title">【数据抽取策略】</div>
        {extraction_html}
        <div class="conclusion-block">
            <strong>【综合结论】</strong> <span style="font-weight:700;color:#4a148c;">「{_esc(conclusion)}」</span>
        </div>
    </div>
    '''


def _render_summary_header(payload):
    table_name = _safe_str(payload.get('table_name'), '-')
    table_name_cn = _safe_str(payload.get('table_name_cn'))
    if table_name_cn and table_name_cn != '-':
        table_caption = f'{table_name}（{table_name_cn}）'
    else:
        table_caption = table_name

    status = _safe_str(payload.get('analysis_report_status'), 'SKIPPED').upper()
    status_cls = _analysis_status_class(status)
    report_json = payload.get('analysis_report_json') if isinstance(payload.get('analysis_report_json'), dict) else {}
    timing = report_json.get('analysis_timing') if isinstance(report_json.get('analysis_timing'), dict) else {}
    total_elapsed = timing.get('total_elapsed_ms')
    if total_elapsed is None:
        total_elapsed = payload.get('analysis_elapsed_ms')
    semantic_status = _safe_str(payload.get('business_semantic_status'), '-').upper()
    err_text = _safe_str(payload.get('analysis_report_error'))
    semantic_err = _safe_str(payload.get('business_semantic_error'))

    timing_text = _format_analysis_timing_detail(timing, total_elapsed=total_elapsed)

    err_block = f'<div><strong>错误信息：</strong>{_esc(err_text)}</div>' if err_text else ''
    semantic_err_block = f'<div><strong>语义注释错误：</strong>{_esc(semantic_err)}</div>' if semantic_err else ''

    return f'''
    <div class="tl-tag-detail-summary">
        <div><strong>表：</strong>{_esc(table_caption)}</div>
        <div><strong>状态：</strong><span class="status-badge {status_cls}">{_esc(status)}</span></div>
        <div><strong>生成时间：</strong>{_esc(payload.get('analysis_report_generated_at'))}，<strong>模型：</strong>{_esc(payload.get('analysis_report_model'))}</div>
        <div><strong>AI分析总用时：</strong>{_esc(timing_text)}</div>
        <div><strong>语义注释状态：</strong>{_esc(semantic_status)}</div>
        {err_block}
        {semantic_err_block}
    </div>
    '''


def has_exportable_report_content(payload):
    """Whether payload has meaningful report content for HTML export."""
    if not isinstance(payload, dict):
        return False
    text = _safe_str(payload.get('analysis_report_text'))
    if text:
        return True
    report_json = payload.get('analysis_report_json') if isinstance(payload.get('analysis_report_json'), dict) else {}
    if not report_json:
        return False
    for key in ('overview', 'business_semantic', 'domain_analysis'):
        block = report_json.get(key)
        if isinstance(block, dict) and block:
            return True
    if _safe_str(report_json.get('comprehensive_conclusion')):
        return True
    if isinstance(report_json.get('risk_matrix'), list) and report_json.get('risk_matrix'):
        return True
    if isinstance(report_json.get('extraction_strategy'), dict) and report_json.get('extraction_strategy'):
        return True
    return False


def build_safe_export_filename(payload):
    schema = _safe_str(payload.get('schema_name'))
    table_name = _safe_str(payload.get('table_name'), 'table')
    base = '.'.join(part for part in (schema, table_name) if part) or table_name
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', base)
    safe = safe.strip(' .') or 'table'
    return f'{safe}_综合分析报告.html'


def build_table_analysis_report_html(payload):
    """Build a standalone HTML document for export."""
    payload = payload if isinstance(payload, dict) else {}
    if payload.get('business_semantic') and isinstance(payload.get('analysis_report_json'), dict):
        report_json = dict(payload['analysis_report_json'])
        if not report_json.get('business_semantic'):
            report_json['business_semantic'] = payload['business_semantic']
            payload = dict(payload)
            payload['analysis_report_json'] = report_json
    table_name = _safe_str(payload.get('table_name'), '-')
    table_name_cn = _safe_str(payload.get('table_name_cn'))
    title = f'表级综合分析报告 - {table_name}'
    if table_name_cn:
        title += f'（{table_name_cn}）'
    exported_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    body = _render_summary_header(payload) + _render_report_body(payload)
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{EXPORT_CSS}</style>
</head>
<body>
<h1>{html.escape(title)}</h1>
<p class="muted" style="font-size:12px;margin-bottom:16px;">导出时间：{exported_at}</p>
{body}
</body>
</html>'''
