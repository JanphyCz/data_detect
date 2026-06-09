"""标准附录数据元表：单次 LLM 基于 OCR 对全部抽取单元格复核与纠正。"""

import json
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.doc_llm_json import parse_llm_json_object
from app.doc_template_presets import get_table_column_config
from app.llm_model_utils import should_disable_thinking_for_structured_json

_TABLE_REVIEW_SYSTEM = """你是标准文档「数据元」抽取结果的质量审核专家。
你将收到：① OCR 原文（唯一事实来源）；② 系统已从 OCR 抽取的数据元表格（按表、按行、按列）。

任务（单次完成，不要分步说明）：
1) 逐行、逐列核对每个单元格抽取值是否在 OCR 中有依据；
2) 若值在 OCR 中不存在、明显捏造、张冠李戴或与 OCR 矛盾：is_corrected=true，corrected 改为 OCR 中可找到的准确值；找不到则 corrected 置空字符串；
3) 若值正确：is_corrected=false，corrected 与 extracted 相同；
4) 禁止编造 OCR 中不存在的新内容填入 corrected；
5) 标识符类字段：与 OCR 一致；可统一为大写。

输出仅一个 JSON 对象：
{
  "overall_status": "PASS|WARN|FAIL",
  "overall_confidence": 0.0-1.0,
  "summary": "一句话总结",
  "tables": [
    {
      "table_id": "与输入一致",
      "row_reviews": [
        {
          "row_index": 0,
          "review_status": "PASS|WARN|FAIL",
          "reason": "本行总体说明",
          "cells": {
            "<canonical列名>": {
              "extracted": "输入中的原值",
              "corrected": "纠正后值",
              "is_corrected": true或false,
              "is_reasonable": true或false,
              "field_status": "PASS|WARN|FAIL",
              "issue_type": "ok|fabricated|value_wrong|missing_extract|value_suspicious",
              "reason": "本列说明"
            }
          }
        }
      ]
    }
  ]
}
必须为每个输入行返回 row_reviews 条目，row_index 与输入一致。cells 须覆盖输入行中出现的所有非空列及你认为有误的空列。
"""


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


def _resolve_review_model(cfg) -> str:
    if cfg is None:
        return ''
    for key in ('DOC_AI_REVIEW_TABLE_LLM_MODEL', 'DOC_TABLE_LLM_MODEL', 'DOC_AI_REVIEW_MODEL', 'TABLE_TYPE_AI_MODEL'):
        m = str(cfg.get(key) or '').strip()
        if m:
            return m
    return ''


def build_tables_review_payload(
    tables_orm_list,
    *,
    canonical: List[str],
) -> List[Dict[str, Any]]:
    """从 DocParseTable + rows 构建发给 LLM 的紧凑 JSON。"""
    from app.models import DocParseTableRow

    out = []
    for tbl in tables_orm_list:
        rows_orm = (
            DocParseTableRow.query.filter_by(table_record_id=tbl.table_record_id)
            .order_by(DocParseTableRow.row_index.asc())
            .all()
        )
        row_items = []
        for row_orm in rows_orm:
            cells = {}
            try:
                cells = json.loads(row_orm.extracted_cells_json or '{}')
            except Exception:
                cells = {}
            if not isinstance(cells, dict):
                cells = {}
            slim = {c: _safe_str(cells.get(c)) for c in canonical if _safe_str(cells.get(c))}
            if not slim and not any(_safe_str(cells.get(c)) for c in canonical):
                slim = {k: _safe_str(v) for k, v in cells.items() if _safe_str(v)}
            row_items.append({
                'row_index': int(row_orm.row_index or 0),
                'row_record_id': row_orm.row_record_id,
                'cells': slim,
            })
        out.append({
            'table_id': tbl.table_id,
            'title': tbl.title or '',
            'rows': row_items,
        })
    return out


def _call_llm_review(
    llm_call_fn: Callable,
    messages: List[Dict[str, str]],
    *,
    cfg=None,
) -> str:
    timeout_sec = _cfg_int(cfg, 'DOC_AI_REVIEW_TIMEOUT_SEC', 600)
    max_tokens = _cfg_int(cfg, 'DOC_AI_REVIEW_TABLE_LLM_MAX_TOKENS', 16384)
    model = _resolve_review_model(cfg)
    temperature = float(cfg.get('TABLE_TYPE_AI_TEMPERATURE', 0) if cfg else 0)
    extra = {'max_tokens': max_tokens}
    if model:
        extra['model'] = model
    if should_disable_thinking_for_structured_json(model):
        extra['thinking'] = {'type': 'disabled'}
    llm_text, raw = llm_call_fn(
        messages,
        timeout_sec=timeout_sec,
        temperature=temperature,
        extra_payload=extra,
    )
    if not str(llm_text or '').strip() and isinstance(raw, dict):
        choices = raw.get('choices') or []
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get('message') or {}
            llm_text = str(msg.get('reasoning_content') or msg.get('content') or '')
    return str(llm_text or '')


def _merge_row_review(
    extracted_cells: Dict[str, str],
    llm_cells: Dict[str, Any],
    canonical: List[str],
) -> Tuple[Dict[str, str], str, str, bool, Dict[str, Dict[str, Any]]]:
    """合并 LLM 列级结果到 corrected_cells，返回行级状态与 cell_reviews 明细。"""
    corrected = dict(extracted_cells or {})
    cell_details: Dict[str, Dict[str, Any]] = {}
    statuses = []
    reasons = []
    any_corrected = False

    keys = set(canonical) | set(extracted_cells.keys()) | set((llm_cells or {}).keys())
    for col in keys:
        ext = _safe_str((extracted_cells or {}).get(col))
        cr = llm_cells.get(col) if isinstance(llm_cells, dict) else None
        if not isinstance(cr, dict):
            if ext:
                corrected[col] = ext
            continue
        corr_val = _safe_str(cr.get('corrected'))
        if corr_val == '' and cr.get('is_corrected'):
            corr_val = ''
        elif not corr_val and not cr.get('is_corrected'):
            corr_val = ext
        is_corr = bool(cr.get('is_corrected')) and corr_val != ext
        if is_corr:
            corrected[col] = corr_val
            any_corrected = True
        else:
            corrected[col] = ext if ext else corr_val

        fst = _safe_str(cr.get('field_status')).upper() or 'PASS'
        if fst in ('PASS', 'WARN', 'FAIL'):
            statuses.append(fst)
        r = _safe_str(cr.get('reason'))
        if r:
            reasons.append(f'{col}:{r}')
        cell_details[col] = {
            'extracted': ext,
            'corrected': corrected.get(col, ''),
            'is_corrected': is_corr,
            'field_status': fst,
            'issue_type': _safe_str(cr.get('issue_type')) or 'ok',
            'reason': r,
        }

    rank = {'PASS': 0, 'WARN': 1, 'FAIL': 2}
    row_status = 'PASS'
    for st in statuses:
        if rank.get(st, 0) > rank.get(row_status, 0):
            row_status = st
    row_reason = '；'.join(reasons[:8])
    return corrected, row_status, row_reason, any_corrected, cell_details


def apply_llm_review_to_row_items(
    row_items: List[Dict[str, Any]],
    llm_tables: List[Dict[str, Any]],
    *,
    canonical: List[str],
) -> List[Dict[str, Any]]:
    """将 LLM 返回的 tables 合并到 row_items（含 row_record_id 的列表）。"""
    index: Dict[Tuple[str, int], Dict[str, Any]] = {}
    for tbl in llm_tables or []:
        tid = _safe_str(tbl.get('table_id'))
        for rr in tbl.get('row_reviews') or []:
            if not isinstance(rr, dict):
                continue
            idx = int(rr.get('row_index') or 0)
            index[(tid, idx)] = rr

    reviewed = []
    for item in row_items:
        cells = item.get('extracted_cells') or item.get('cells') or {}
        if isinstance(cells, str):
            try:
                cells = json.loads(cells)
            except Exception:
                cells = {}
        tid = _safe_str(item.get('table_id'))
        idx = int(item.get('row_index') or 0)
        llm_rr = index.get((tid, idx)) or index.get(('', idx)) or {}
        llm_cells = llm_rr.get('cells') if isinstance(llm_rr, dict) else {}
        corrected, row_st, row_reason, is_corr, cell_details = _merge_row_review(
            cells, llm_cells, canonical,
        )
        if llm_rr:
            rr_st = _safe_str(llm_rr.get('review_status')).upper()
            if rr_st in ('PASS', 'WARN', 'FAIL'):
                row_st = rr_st
            if _safe_str(llm_rr.get('reason')):
                row_reason = _safe_str(llm_rr.get('reason'))
        reviewed.append({
            'row_index': idx,
            'row_record_id': item.get('row_record_id'),
            'table_id': tid,
            'extracted_cells': dict(cells),
            'corrected_cells': corrected,
            'review_status': row_st,
            'review_reason': row_reason,
            'is_corrected': is_corr,
            'cell_reviews': cell_details,
        })
    return reviewed


def review_tables_with_llm(
    ocr_text: str,
    tables_orm_list,
    template: Optional[dict],
    *,
    cfg=None,
    llm_call_fn: Optional[Callable] = None,
) -> Dict[str, Any]:
    """
    单文件单次 LLM 调用：基于 OCR + 全部抽取表行做复核纠正。
    返回结构与 review_table_rows 兼容的 row_reviews 列表（扁平，含 table_id）。
    """
    if not _cfg_bool(cfg, 'DOC_AI_REVIEW_TABLE_LLM_ENABLED', True):
        raise ValueError('附录表 LLM 复核未启用')
    if not llm_call_fn:
        raise ValueError('未配置 LLM 调用函数')
    ocr_text = (ocr_text or '').strip()
    if not ocr_text:
        raise ValueError('OCR 文本为空，无法进行 LLM 复核')

    col_cfg = get_table_column_config(template or {})
    canonical = list(col_cfg.get('canonical') or [])
    tables_payload = build_tables_review_payload(tables_orm_list, canonical=canonical)
    total_rows = sum(len(t.get('rows') or []) for t in tables_payload)
    if total_rows == 0:
        raise ValueError('无附录表行数据可复核')

    max_rows = _cfg_int(cfg, 'DOC_AI_REVIEW_TABLE_LLM_MAX_ROWS', 0)
    if max_rows > 0 and total_rows > max_rows:
        raise ValueError(f'附录行数 {total_rows} 超过单次 LLM 复核上限 {max_rows}，请拆分文件或调高配置')

    user_content = (
        f'请审核以下 {len(tables_payload)} 个表、共 {total_rows} 行数据元抽取结果。\n'
        f'canonical 列：{", ".join(canonical)}\n\n'
        f'--- 抽取结果 JSON 开始 ---\n'
        f'{json.dumps({"tables": tables_payload}, ensure_ascii=False, indent=2)}\n'
        f'--- 抽取结果 JSON 结束 ---\n\n'
        f'--- OCR 原文 开始 ---\n{ocr_text}\n--- OCR 原文 结束 ---'
    )
    messages = [
        {'role': 'system', 'content': _TABLE_REVIEW_SYSTEM},
        {'role': 'user', 'content': user_content},
    ]

    max_retries = max(1, _cfg_int(cfg, 'DOC_AI_REVIEW_TABLE_LLM_MAX_RETRIES', 2))
    parsed: Dict[str, Any] = {}
    last_err = ''
    started = time.time()
    for attempt in range(1, max_retries + 1):
        try:
            llm_text = _call_llm_review(llm_call_fn, messages, cfg=cfg)
            parsed = parse_llm_json_object(llm_text)
            if parsed.get('tables') is not None:
                break
            last_err = 'LLM 返回 JSON 缺少 tables 字段'
        except Exception as exc:
            last_err = str(exc)[:300]
    if not parsed.get('tables'):
        raise ValueError(last_err or 'LLM 复核返回无效')

    flat_items = []
    for tbl in tables_payload:
        tid = tbl.get('table_id')
        for row in tbl.get('rows') or []:
            flat_items.append({
                'table_id': tid,
                'row_index': row.get('row_index'),
                'row_record_id': row.get('row_record_id'),
                'extracted_cells': row.get('cells') or {},
            })

    row_reviews = apply_llm_review_to_row_items(
        flat_items, parsed.get('tables') or [], canonical=canonical,
    )

    statuses = [r.get('review_status') for r in row_reviews]
    overall = 'PASS'
    if 'FAIL' in statuses:
        overall = 'FAIL'
    elif any(s == 'WARN' for s in statuses):
        overall = 'WARN'

    return {
        'overall_status': _safe_str(parsed.get('overall_status')).upper() or overall,
        'overall_confidence': float(parsed.get('overall_confidence') or 0.85),
        'summary': _safe_str(parsed.get('summary')),
        'row_reviews': row_reviews,
        'reviewed_count': len(row_reviews),
        'review_engine': 'llm_v1',
        'duration_sec': round(time.time() - started, 2),
    }
