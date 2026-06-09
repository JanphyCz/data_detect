"""标准附录数据元：基于 OCR 全文的 LLM 结构化抽取。"""

import json
import os
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.doc_llm_json import parse_llm_json_object
from app.doc_template_presets import get_table_column_config
from app.llm_model_utils import should_disable_thinking_for_structured_json

def _build_llm_system_prompt(canonical: List[str], aliases: Dict[str, List[str]]) -> str:
    """根据模板 canonical/aliases 生成系统提示，避免与代码列定义脱节。"""
    field_lines = []
    for code in canonical:
        labels = aliases.get(code) or []
        hint = '、'.join(labels[:5]) if labels else code
        field_lines.append(f'  - {code}: {hint}')
    fields_block = '\n'.join(field_lines)
    canonical_csv = ', '.join(canonical)
    return f"""你是标准/规范文档中的「数据元」信息抽取专家。
任务：从 OCR 原文中抽取全部数据元条目，包括：
1) 表格式附录（表头列名不固定）；
2) 段落式描述（条目标题 +「中文名称/定义/英文名称/…」键值行）。

输出要求：
- 仅输出一个 JSON 对象，不要 markdown 代码块外的说明文字。
- 每个数据元对应 rows 中一条记录；至少包含 name 或 definition 之一。
- 必须使用下列 canonical 键（无信息则空字符串 ""），不得改用中文键名：
{canonical_csv}
- 字段语义（键名 -> 常见中文表头/段落标签）：
{fields_block}
- 段落式：条号写入 section 或 seq；「中文名称」写入 name；「英文名称」写入 english_name；「数据单位」写入 unit；「约束条件」写入 constraint（如 M/C/O）。
- 表格式：按表头语义映射；标识符/编码列写入 identifier。
- 按章节/附录表分组到 tables；table_id 简短（如 ch7、table_b2）；title 为表题或章节名。
- 不要编造 OCR 中不存在的内容；未映射到上述键的额外信息可忽略。

JSON 结构：
{{"tables":[{{"table_id":"","title":"","rows":[{{...}}]}}]}}
"""


def _kv_pattern_for_label(label: str) -> re.Pattern:
    return re.compile(
        rf'{re.escape(label)}\s*[:：]\s*([^\n。；;\r]+)',
        re.IGNORECASE,
    )


def _agent_debug_log(location: str, message: str, data: Optional[dict] = None, hypothesis_id: str = ''):
    # #region agent log
    try:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        log_path = os.path.join(root, 'debug-7bcbb0.log')
        payload = {
            'sessionId': '7bcbb0',
            'runId': 'english-name-fix',
            'hypothesisId': hypothesis_id,
            'location': location,
            'message': message,
            'data': data or {},
            'timestamp': int(time.time() * 1000),
        }
        with open(log_path, 'a', encoding='utf-8') as fp:
            fp.write(json.dumps(payload, ensure_ascii=False) + '\n')
    except Exception:
        pass
    # #endregion


def _safe_str(v) -> str:
    if v is None:
        return ''
    return str(v).strip()


def _cfg_int(cfg, key: str, default: int) -> int:
    if cfg is None:
        return default
    try:
        return int(cfg.get(key) or default)
    except (TypeError, ValueError):
        return default


def _cfg_bool(cfg, key: str, default: bool = True) -> bool:
    if cfg is None:
        return default
    val = cfg.get(key)
    if val is None:
        return default
    return str(val).strip().lower() in {'1', 'true', 'yes', 'on'}


def _llm_enabled(cfg) -> bool:
    return _cfg_bool(cfg, 'DOC_TABLE_LLM_EXTRACT_ENABLED', True)


def _resolve_model(cfg) -> str:
    if cfg is None:
        return ''
    m = str(cfg.get('DOC_TABLE_LLM_MODEL') or '').strip()
    if m:
        return m
    return str(cfg.get('DOC_AI_REVIEW_MODEL') or cfg.get('TABLE_TYPE_AI_MODEL') or '').strip()


def _split_ocr_chunks(ocr_text: str, *, chunk_chars: int, overlap: int) -> List[str]:
    text = ocr_text or ''
    if not text.strip():
        return []
    if len(text) <= chunk_chars:
        return [text]

    boundaries = []
    for m in re.finditer(r'\n\s*\n|(?=第[0-9一二三四五六七八九十百千]+章)|(?=附录\s*[A-Za-z]?\d)', text):
        boundaries.append(m.start())
    if not boundaries or boundaries[0] != 0:
        boundaries = [0] + boundaries
    boundaries.append(len(text))

    segments = []
    for i in range(len(boundaries) - 1):
        seg = text[boundaries[i]:boundaries[i + 1]].strip()
        if seg:
            segments.append(seg)

    if not segments:
        segments = [text]

    chunks: List[str] = []
    buf = ''
    for seg in segments:
        if len(buf) + len(seg) + 2 <= chunk_chars:
            buf = f'{buf}\n\n{seg}'.strip() if buf else seg
            continue
        if buf:
            chunks.append(buf)
        while len(seg) > chunk_chars:
            chunks.append(seg[:chunk_chars])
            seg = seg[chunk_chars - overlap:]
        buf = seg
    if buf:
        chunks.append(buf)

    if len(chunks) <= 1:
        return chunks

    merged: List[str] = []
    for ch in chunks:
        if merged and len(merged[-1]) < chunk_chars // 2:
            merged[-1] = f'{merged[-1]}\n\n{ch}'
        else:
            merged.append(ch)
    return merged


def _build_field_lookup(canonical: List[str], aliases: Dict[str, List[str]]) -> Dict[str, str]:
    """中文表头/别名 -> canonical code。"""
    lookup: Dict[str, str] = {}
    for code in canonical:
        lookup[_safe_str(code).lower()] = code
    for code, names in (aliases or {}).items():
        if code not in canonical:
            continue
        for alias in names or []:
            a = _safe_str(alias).lower()
            if a:
                lookup[a] = code
    return lookup


def _normalize_row(
    row: Dict[str, Any],
    canonical: List[str],
    *,
    field_lookup: Optional[Dict[str, str]] = None,
) -> Optional[Dict[str, str]]:
    if not isinstance(row, dict):
        return None
    lookup = field_lookup or {c.lower(): c for c in canonical}
    out = {c: '' for c in canonical}
    for k, v in row.items():
        code = lookup.get(_safe_str(k).lower())
        if code:
            val = _safe_str(v)
            if val:
                out[code] = val
    if not _safe_str(out.get('seq')) and _safe_str(out.get('section')):
        out['seq'] = out['section']
    if not _safe_str(out.get('name')) and _safe_str(out.get('definition')):
        pass
    elif not _safe_str(out.get('name')) and not _safe_str(out.get('definition')):
        return None
    return out


def _looks_like_english_name_token(value: str) -> bool:
    s = _safe_str(value)
    if not s or len(s) > 120:
        return False
    if re.match(r'^[A-Z][A-Z0-9_]{2,}$', s):
        return False
    return bool(re.match(r'^[A-Za-z][A-Za-z0-9_\s.\-()]+$', s))


def _row_anchors(row: Dict[str, str]) -> List[str]:
    anchors = []
    for key in ('name', 'seq', 'section', 'identifier'):
        val = _safe_str(row.get(key))
        if val and val not in anchors:
            anchors.append(val)
    return anchors


def _fill_field_from_ocr_kv(
    row: Dict[str, str],
    field_code: str,
    labels: List[str],
    ocr_text: str,
) -> bool:
    if _safe_str(row.get(field_code)):
        return False
    anchors = _row_anchors(row)
    if not anchors:
        return False
    for anchor in anchors:
        pos = 0
        while pos < len(ocr_text):
            idx = ocr_text.find(anchor, pos)
            if idx < 0:
                break
            snippet = ocr_text[idx:idx + 1200]
            for label in labels:
                if not label:
                    continue
                m = _kv_pattern_for_label(label).search(snippet)
                if m:
                    row[field_code] = _safe_str(m.group(1)).rstrip('。；;，,')
                    return True
            pos = idx + len(anchor)
    return False


def enrich_table_rows_from_ocr_kv(
    tables: List[Dict[str, Any]],
    ocr_text: str,
    *,
    canonical: Optional[List[str]] = None,
    aliases: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    """从 OCR 段落「标签:值」补全各 canonical 空字段。"""
    aliases = aliases or {}
    stats: Dict[str, Any] = {'ocr_kv_filled': 0, 'identifier_as_english': 0, 'by_field': {}}
    skip_ocr_kv = {'seq', 'section', 'identifier'}
    for tbl in tables:
        for row in tbl.get('rows') or []:
            if not isinstance(row, dict):
                continue
            for code in canonical or []:
                if code in skip_ocr_kv:
                    continue
                if _fill_field_from_ocr_kv(row, code, aliases.get(code) or [], ocr_text):
                    stats['ocr_kv_filled'] += 1
                    stats['by_field'][code] = int(stats['by_field'].get(code) or 0) + 1
            if not _safe_str(row.get('english_name')):
                ident = _safe_str(row.get('identifier'))
                if ident and _looks_like_english_name_token(ident):
                    row['english_name'] = ident
                    stats['identifier_as_english'] += 1
    if canonical:
        for tbl in tables:
            tbl['columns'] = list(canonical)
    return stats


def enrich_table_rows_english_name(
    tables: List[Dict[str, Any]],
    ocr_text: str,
    *,
    canonical: Optional[List[str]] = None,
    aliases: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    """兼容旧调用：委托通用 OCR 键值补全。"""
    return enrich_table_rows_from_ocr_kv(
        tables, ocr_text, canonical=canonical, aliases=aliases,
    )


def _row_dedupe_key(row: Dict[str, str]) -> str:
    seq = _safe_str(row.get('seq')) or _safe_str(row.get('section'))
    name = _safe_str(row.get('name'))
    ident = _safe_str(row.get('identifier'))
    return f'{seq}|{name}|{ident}'.lower()


def _merge_table_payloads(
    partials: List[Dict[str, Any]],
    canonical: List[str],
    *,
    aliases: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    field_lookup = _build_field_lookup(canonical, aliases or {})
    by_table: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    seen_rows: set = set()
    total_elements = 0

    for part in partials:
        for tbl in part.get('tables') or []:
            if not isinstance(tbl, dict):
                continue
            tid = _safe_str(tbl.get('table_id')) or 'llm_main'
            if tid not in by_table:
                order.append(tid)
                by_table[tid] = {
                    'table_id': tid,
                    'title': _safe_str(tbl.get('title')) or f'数据元表 {tid}',
                    'columns': list(canonical),
                    'column_labels': {},
                    'rows': [],
                    'extract_method': 'llm_v1',
                    'quality': {'header_matched': False, 'warn': []},
                }
            target = by_table[tid]
            if _safe_str(tbl.get('title')):
                target['title'] = _safe_str(tbl.get('title'))
            for raw_row in tbl.get('rows') or []:
                norm = _normalize_row(raw_row, canonical, field_lookup=field_lookup)
                if not norm:
                    continue
                key = _row_dedupe_key(norm)
                if key in seen_rows:
                    continue
                seen_rows.add(key)
                target['rows'].append(norm)
                total_elements += 1

    tables_out = []
    for tid in order:
        tbl = by_table[tid]
        tbl['row_count'] = len(tbl['rows'])
        if tbl['row_count'] > 0:
            tables_out.append(tbl)

    if not tables_out and total_elements == 0:
        return {'tables': [], 'meta': {'element_count': 0}}

    if not tables_out:
        all_rows = []
        for tbl in by_table.values():
            all_rows.extend(tbl.get('rows') or [])
        tables_out = [{
            'table_id': 'llm_main',
            'title': '数据元（LLM 抽取）',
            'columns': list(canonical),
            'column_labels': {},
            'rows': all_rows,
            'row_count': len(all_rows),
            'extract_method': 'llm_v1',
            'quality': {'header_matched': False, 'warn': []},
        }]

    return {'tables': tables_out, 'meta': {'element_count': total_elements}}


def _build_user_prompt(ocr_chunk: str, *, canonical: List[str], patterns_hint: str, max_elements: int) -> str:
    cols = ', '.join(canonical)
    hint = patterns_hint or '表格式与段落式数据元均需识别'
    return (
        f'从以下 OCR 文本抽取数据元，最多 {max_elements} 条。\n'
        f'canonical 字段：{cols}\n'
        f'说明：{hint}\n\n'
        f'--- OCR 开始 ---\n{ocr_chunk}\n--- OCR 结束 ---'
    )


def _call_llm_once(
    llm_call_fn: Callable,
    messages: List[Dict[str, str]],
    *,
    cfg=None,
) -> str:
    timeout_sec = _cfg_int(cfg, 'DOC_TABLE_LLM_TIMEOUT_SEC', 600)
    max_tokens = _cfg_int(cfg, 'DOC_TABLE_LLM_MAX_TOKENS', 8192)
    model = _resolve_model(cfg)
    temperature = float(cfg.get('TABLE_TYPE_AI_TEMPERATURE', 0) if cfg else 0)
    extra = {'max_tokens': max_tokens}
    if model:
        extra['model'] = model
    if should_disable_thinking_for_structured_json(model):
        extra['thinking'] = {'type': 'disabled'}
    llm_text, _raw = llm_call_fn(
        messages,
        timeout_sec=timeout_sec,
        temperature=temperature,
        extra_payload=extra,
    )
    if not str(llm_text or '').strip() and isinstance(_raw, dict):
        choices = _raw.get('choices') or []
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get('message') or {}
            llm_text = str(msg.get('reasoning_content') or msg.get('content') or '')
    return str(llm_text or '')


def extract_tables_llm(
    ocr_text: str,
    template: Optional[dict] = None,
    *,
    cfg=None,
    llm_call_fn: Optional[Callable] = None,
) -> Dict[str, Any]:
    """
    使用 LLM 从 OCR 全文抽取数据元表。
    返回与 extract_tables 兼容的 tables_payload。
    """
    if not _llm_enabled(cfg):
        raise ValueError('附录数据元 LLM 抽取未启用（DOC_TABLE_LLM_EXTRACT_ENABLED=false）')
    if not llm_call_fn:
        raise ValueError('未配置 LLM 调用函数，无法执行数据元 LLM 抽取')
    if not _resolve_model(cfg) and cfg is not None:
        api_key = str(cfg.get('TABLE_TYPE_AI_API_KEY') or cfg.get('OPENAI_API_KEY') or '').strip()
        if not api_key:
            raise ValueError('未配置 LLM API（DOC_TABLE_LLM_MODEL / TABLE_TYPE_AI_API_KEY）')

    ocr_text = (ocr_text or '').strip()
    if not ocr_text:
        raise ValueError('OCR 文本为空，无法进行 LLM 数据元抽取')

    col_cfg = get_table_column_config(template or {})
    canonical = col_cfg['canonical']
    aliases = col_cfg.get('aliases') or {}
    profile = col_cfg.get('document_profile') or {}
    _agent_debug_log(
        'doc_table_llm_extract.py:extract_tables_llm',
        'column config',
        {
            'canonical_len': len(canonical),
            'has_english_name': 'english_name' in canonical,
            'alias_english': (aliases.get('english_name') or [])[:5],
        },
        hypothesis_id='H1',
    )
    patterns_hint = str(profile.get('llm_element_patterns') or '')

    chunk_chars = _cfg_int(cfg, 'DOC_TABLE_LLM_CHUNK_CHARS', 12000)
    overlap = _cfg_int(cfg, 'DOC_TABLE_LLM_CHUNK_OVERLAP', 800)
    max_elements = _cfg_int(cfg, 'DOC_TABLE_LLM_MAX_ELEMENTS', 80)
    max_retries = max(1, _cfg_int(cfg, 'DOC_TABLE_LLM_MAX_RETRIES', 2))

    chunks = _split_ocr_chunks(ocr_text, chunk_chars=chunk_chars, overlap=overlap)
    partials: List[Dict[str, Any]] = []
    errors: List[str] = []
    started = time.time()

    for idx, chunk in enumerate(chunks):
        user_content = _build_user_prompt(
            chunk,
            canonical=canonical,
            patterns_hint=patterns_hint,
            max_elements=max_elements,
        )
        system_prompt = _build_llm_system_prompt(canonical, aliases)
        messages = [
            {'role': 'system', 'content': system_prompt},
            {'role': 'user', 'content': user_content},
        ]
        parsed_chunk: Dict[str, Any] = {}
        last_err = ''
        for attempt in range(1, max_retries + 1):
            try:
                llm_text = _call_llm_once(llm_call_fn, messages, cfg=cfg)
                parsed_chunk = parse_llm_json_object(llm_text)
                if parsed_chunk.get('tables') is not None:
                    break
                last_err = 'LLM 返回 JSON 缺少 tables 字段'
            except Exception as exc:
                last_err = str(exc)[:300]
        if not parsed_chunk.get('tables'):
            errors.append(f'chunk_{idx + 1}:{last_err or "empty"}')
            continue
        partials.append(parsed_chunk)

    merged = _merge_table_payloads(partials, canonical, aliases=aliases)
    tables = merged.get('tables') or []
    enrich_stats = enrich_table_rows_from_ocr_kv(
        tables, ocr_text, canonical=canonical, aliases=aliases,
    )
    element_count = sum(int(t.get('row_count') or 0) for t in tables)
    with_english = sum(
        1 for t in tables for r in (t.get('rows') or []) if _safe_str(r.get('english_name'))
    )
    _agent_debug_log(
        'doc_table_llm_extract.py:extract_tables_llm',
        'english_name enrich done',
        {
            'element_count': element_count,
            'rows_with_english_name': with_english,
            **enrich_stats,
        },
        hypothesis_id='H3',
    )

    meta = {
        'extract_engine': 'llm_v1',
        'extract_strategy': 'llm',
        'chunk_count': len(chunks),
        'chunk_success': len(partials),
        'element_count': element_count,
        'parsed_table_count': len([t for t in tables if int(t.get('row_count') or 0) > 0]),
        'appendix_table_count': len(tables),
        'duration_sec': round(time.time() - started, 2),
        'english_name_enrich': enrich_stats,
        'rows_with_english_name': with_english,
    }
    if errors:
        meta['chunk_errors'] = errors

    if element_count == 0:
        hint = 'LLM 未能从 OCR 中识别到数据元条目'
        if errors:
            hint += f'（{len(errors)} 个分块失败）'
        meta['failure_reason'] = 'llm_no_elements'
        meta['user_hint'] = hint
        raise ValueError(hint)

    return {
        'extract_engine': 'llm_v1',
        'tables': tables,
        'meta': meta,
    }
