"""模板类型匹配：规则 v2 + 可选 LLM 兜底（resolve_template）。"""

import json
import re
from typing import Any, Callable, Dict, List, Optional

from app.doc_template_presets import get_extraction_mode
from app.llm_model_utils import should_disable_thinking_for_structured_json


def _safe_str(value) -> str:
    if value is None:
        return ''
    return str(value).strip()


def _has_positive_rule_hits(hits: List[str]) -> bool:
    prefixes = ('+pos', 'kw:', 'title:', 'fname:', 'category_in_header', 'name_in_filename', 'code_in_filename')
    return any(any(str(h).startswith(p) for p in prefixes) for h in (hits or []))


def _parse_keywords(raw) -> List[str]:
    if isinstance(raw, list):
        return [_safe_str(x) for x in raw if _safe_str(x)]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [_safe_str(x) for x in parsed if _safe_str(x)]
        except Exception:
            pass
        return [k.strip() for k in raw.split(',') if k.strip()]
    return []


def get_match_config(template: dict) -> dict:
    """从模板 dict 或 extraction_rules._match_config 读取匹配配置。"""
    if not isinstance(template, dict):
        return {}
    mc = template.get('match_config')
    if isinstance(mc, dict):
        return mc
    rules = template.get('extraction_rules') or {}
    if isinstance(rules, dict):
        inner = rules.get('_match_config')
        if isinstance(inner, dict):
            return inner
    return {}


def _text_regions(filename: str, ocr_text: str, header_chars: int = 2500) -> Dict[str, str]:
    ocr = ocr_text or ''
    header_len = max(500, min(len(ocr), int(header_chars or 2500)))
    return {
        'filename': filename or '',
        'header': ocr[:header_len],
        'full': ocr,
        'combined': f'{filename}\n{ocr}',
    }


def _score_template_rule(
    template: dict,
    regions: Dict[str, str],
    *,
    header_chars: int = 2500,
) -> Dict[str, Any]:
    mc = get_match_config(template)
    score = 0.0
    hits: List[str] = []
    text_combined = regions['combined']
    text_header = regions['header']

    for kw in mc.get('positive') or mc.get('positive_keywords') or []:
        kw_text = _safe_str(kw)
        if not kw_text:
            continue
        w = float(mc.get('positive_weight') or 3.0)
        if kw_text in text_header:
            score += w * 1.2
            hits.append(f'+pos_header:{kw_text}')
        elif kw_text in text_combined:
            score += w
            hits.append(f'+pos:{kw_text}')

    for kw in _parse_keywords(template.get('keywords')):
        if kw in (mc.get('positive') or []):
            continue
        if kw in text_header:
            score += 1.2
            hits.append(f'kw_header:{kw}')
        elif kw in text_combined:
            score += 1.0
            hits.append(f'kw:{kw}')

    for kw in mc.get('negative') or mc.get('negative_keywords') or []:
        kw_text = _safe_str(kw)
        if kw_text and kw_text in text_combined:
            score -= float(mc.get('negative_weight') or 4.0)
            hits.append(f'-neg:{kw_text}')

    for pattern in mc.get('title_patterns') or []:
        pat = _safe_str(pattern)
        if not pat:
            continue
        try:
            if re.search(pat, text_header, re.IGNORECASE | re.DOTALL):
                score += float(mc.get('title_pattern_weight') or 5.0)
                hits.append(f'title:{pat[:40]}')
        except re.error:
            pass

    for pattern in mc.get('filename_patterns') or []:
        pat = _safe_str(pattern)
        if pat and regions['filename']:
            try:
                if re.search(pat, regions['filename'], re.IGNORECASE):
                    score += 3.0
                    hits.append(f'fname:{pat[:40]}')
            except re.error:
                pass

    code = _safe_str(template.get('template_code'))
    name = _safe_str(template.get('template_name'))
    category = _safe_str(template.get('category'))
    fname = regions['filename']
    if code and code in fname:
        score += 2.0
        hits.append('code_in_filename')
    if name and name in fname:
        score += 1.5
        hits.append('name_in_filename')
    if category and category in text_header:
        score += 2.5
        hits.append('category_in_header')

    priority = int(mc.get('priority') or 0)
    score += priority * 0.05

    if get_extraction_mode(template) == 'table_registry':
        positives = [_safe_str(k) for k in (mc.get('positive') or mc.get('positive_keywords') or []) if _safe_str(k)]
        if positives and not any(p in text_combined for p in positives):
            score *= 0.12
            hits.append('table_registry:no_keyword')

    raw_score = max(score, 0.0)
    return {
        'template': template,
        'template_id': template.get('template_id'),
        'template_code': template.get('template_code'),
        'raw_score': raw_score,
        'hits': hits,
        'priority': priority,
    }


def match_template_v2(
    templates: List[dict],
    *,
    filename: str = '',
    ocr_text: str = '',
    header_chars: int = 2500,
) -> Dict[str, Any]:
    """规则匹配，返回排序候选与 Top1；无静默 templates[0] 兜底。"""
    active = [t for t in (templates or []) if str(t.get('status') or 'ACTIVE').upper() == 'ACTIVE']
    if not active:
        return {
            'template': None,
            'confidence': 0.0,
            'candidates': [],
            'ambiguous': True,
            'reason': '无可用模板',
        }

    regions = _text_regions(filename, ocr_text, header_chars)
    scored = [_score_template_rule(t, regions, header_chars=header_chars) for t in active]
    scored.sort(key=lambda x: (-x['raw_score'], -x['priority']))

    max_raw = max((s['raw_score'] for s in scored), default=0.0)
    candidates = []
    for item in scored:
        conf = (item['raw_score'] / max_raw) if max_raw > 0 else 0.0
        candidates.append({
            'template_id': item.get('template_id'),
            'template_code': item.get('template_code'),
            'template_name': item.get('template', {}).get('template_name'),
            'category': item.get('template', {}).get('category'),
            'score': round(item['raw_score'], 3),
            'confidence': round(conf, 4),
            'hits': item.get('hits') or [],
        })

    top = scored[0] if scored else None
    if top and get_extraction_mode(top['template']) == 'table_registry':
        if not _has_positive_rule_hits(top.get('hits')):
            for item in scored[1:]:
                if get_extraction_mode(item['template']) == 'form':
                    top = item
                    break
    second = scored[1] if len(scored) > 1 else None
    top_raw = top['raw_score'] if top else 0.0
    second_raw = second['raw_score'] if second else 0.0
    margin = 1.0 if top_raw <= 0 else (top_raw - second_raw) / top_raw

    if top_raw <= 0:
        return {
            'template': None,
            'confidence': 0.0,
            'candidates': candidates,
            'ambiguous': True,
            'margin': 0.0,
            'reason': '无规则命中',
            'rule_top1': None,
        }

    top_conf = 0.0
    for c in candidates:
        if c.get('template_id') == top.get('template_id'):
            top_conf = float(c.get('confidence') or 0)
            break
    if not top_conf and candidates:
        top_conf = float(candidates[0].get('confidence') or 0)
    return {
        'template': top['template'],
        'confidence': top_conf,
        'candidates': candidates,
        'ambiguous': margin < 0.15,
        'margin': round(margin, 4),
        'reason': '; '.join((top.get('hits') or [])[:6]),
        'rule_top1': candidates[0] if candidates else None,
    }


def _extract_json_object(text: str) -> dict:
    raw = (text or '').strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        pass
    match = re.search(r'\{[\s\S]*\}', raw)
    if match:
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            pass
    return {}


def classify_template_with_llm(
    *,
    filename: str,
    ocr_text: str,
    templates: List[dict],
    rule_result: Dict[str, Any],
    cfg: dict,
    llm_call_fn: Callable,
) -> Dict[str, Any]:
    """LLM 模板分类；llm_call_fn(messages, timeout_sec, temperature, extra_payload) -> (text, resp)。"""
    head_chars = int(cfg.get('DOC_TEMPLATE_MATCH_OCR_HEAD_CHARS') or 4000)
    ocr_head = (ocr_text or '')[:max(500, head_chars)]
    catalog = []
    for t in templates:
        if str(t.get('status') or 'ACTIVE').upper() != 'ACTIVE':
            continue
        catalog.append({
            'template_id': t.get('template_id'),
            'template_code': t.get('template_code'),
            'category': t.get('category') or t.get('template_name'),
            'template_name': t.get('template_name'),
        })

    candidates = (rule_result.get('candidates') or [])[:3]
    system_prompt = (
        '你是政务公文模板分类专家。根据 filename 与 ocr_head（公文标题区）从 available_templates 中选择最匹配的 template_id。'
        '优先级：filename 明确类型词 > ocr_head 中「关于…批复」标题句式。'
        '「项目建议书批复」与「立项批复」不得混淆：含「项目建议书」时不得选立项类模板。'
        '仅输出 JSON：{"template_id":"...","confidence":0.0-1.0,"reason":"..."}。'
        '若无法判断，template_id 为空字符串，confidence 低于 0.5。'
    )
    user_payload = {
        'filename': filename,
        'ocr_head': ocr_head,
        'ocr_head_chars': len(ocr_head),
        'rule_candidates': candidates,
        'available_templates': catalog,
    }
    model = str(cfg.get('DOC_TEMPLATE_MATCH_MODEL') or cfg.get('TABLE_TYPE_AI_MODEL') or '').strip()
    temperature = float(cfg.get('DOC_TEMPLATE_MATCH_TEMPERATURE', cfg.get('TABLE_TYPE_AI_TEMPERATURE', 0.1)))
    extra = {'max_tokens': int(cfg.get('DOC_TEMPLATE_MATCH_MAX_TOKENS') or 1024), 'response_format': 'json'}
    if model:
        extra['model'] = model
    if model and should_disable_thinking_for_structured_json(model):
        extra['thinking'] = {'type': 'disabled'}

    messages = [
        {'role': 'system', 'content': system_prompt},
        {'role': 'user', 'content': json.dumps(user_payload, ensure_ascii=False)},
    ]
    timeout = int(cfg.get('DOC_TEMPLATE_MATCH_TIMEOUT_SEC') or 120)
    text, _resp = llm_call_fn(messages, timeout_sec=timeout, temperature=temperature, extra_payload=extra)
    parsed = _extract_json_object(text)
    tid = _safe_str(parsed.get('template_id'))
    tpl = None
    for t in templates:
        if t.get('template_id') == tid:
            tpl = t
            break
    try:
        conf = float(parsed.get('confidence'))
    except (TypeError, ValueError):
        conf = 0.0
    return {
        'template': tpl,
        'confidence': conf,
        'reason': _safe_str(parsed.get('reason')) or 'llm',
        'llm_raw': parsed,
        'template_id': tid,
    }


def resolve_template(
    templates: List[dict],
    *,
    filename: str = '',
    ocr_text: str = '',
    forced_template_id: Optional[str] = None,
    auto_match: bool = True,
    cfg: Optional[dict] = None,
    llm_call_fn: Optional[Callable] = None,
) -> Dict[str, Any]:
    """
    敲定最终模板（先规则，低置信/模糊时 LLM）。
    返回 template, confidence, method, candidates, reason, need_template, match_meta。
    """
    cfg = cfg or {}
    header_chars = int(cfg.get('DOC_TEMPLATE_MATCH_HEADER_CHARS') or 2500)
    min_conf = float(cfg.get('DOC_TEMPLATE_MATCH_MIN_CONF') or 0.75)
    min_margin = float(cfg.get('DOC_TEMPLATE_MATCH_MIN_MARGIN') or 0.15)
    use_llm = bool(cfg.get('DOC_TEMPLATE_MATCH_USE_LLM', True))
    llm_enabled = use_llm and cfg.get('DOC_TEMPLATE_MATCH_ENABLED', True) and callable(llm_call_fn)

    if forced_template_id:
        for tpl in templates or []:
            if tpl.get('template_id') == forced_template_id:
                return {
                    'template': tpl,
                    'confidence': 1.0,
                    'method': 'forced',
                    'candidates': [],
                    'reason': '批次指定模板',
                    'need_template': False,
                    'match_meta': {'method': 'forced', 'template_id': forced_template_id},
                }

    if not auto_match:
        return {
            'template': None,
            'confidence': 0.0,
            'method': 'none',
            'candidates': [],
            'reason': '未启用自动匹配',
            'need_template': True,
            'match_meta': {'method': 'none', 'need_template': True},
        }

    rule_result = match_template_v2(
        templates, filename=filename, ocr_text=ocr_text, header_chars=header_chars,
    )
    rule_tpl = rule_result.get('template')
    rule_conf = float(rule_result.get('confidence') or 0)
    margin = float(rule_result.get('margin') or 0)
    ambiguous = bool(rule_result.get('ambiguous'))

    need_llm = llm_enabled and (
        not rule_tpl
        or rule_conf < min_conf
        or margin < min_margin
        or ambiguous
    )

    final_tpl = rule_tpl
    final_conf = rule_conf
    method = 'rule'
    reason = rule_result.get('reason') or ''
    llm_meta = None

    if need_llm:
        try:
            llm_out = classify_template_with_llm(
                filename=filename,
                ocr_text=ocr_text,
                templates=templates,
                rule_result=rule_result,
                cfg=cfg,
                llm_call_fn=llm_call_fn,
            )
            llm_meta = llm_out.get('llm_raw')
            if llm_out.get('template'):
                final_tpl = llm_out['template']
                final_conf = float(llm_out.get('confidence') or 0)
                method = 'llm'
                reason = llm_out.get('reason') or reason
            elif rule_tpl:
                method = 'rule_fallback'
                reason = f'LLM 未返回有效模板，回退规则: {reason}'
            else:
                method = 'none'
        except Exception as exc:
            if rule_tpl:
                method = 'rule_fallback'
                reason = f'LLM 失败({exc})，回退规则: {reason}'
            else:
                method = 'none'
                reason = str(exc)

    accept_min = float(cfg.get('DOC_TEMPLATE_MATCH_ACCEPT_CONF') or 0.5)
    need_template = not final_tpl or final_conf < accept_min

    return {
        'template': final_tpl,
        'confidence': final_conf,
        'method': method,
        'candidates': rule_result.get('candidates') or [],
        'reason': reason,
        'need_template': need_template,
        'margin': margin,
        'rule_top1': rule_result.get('rule_top1'),
        'llm_raw': llm_meta,
        'match_meta': {
            'method': method,
            'confidence': final_conf,
            'margin': margin,
            'reason': reason,
            'candidates': (rule_result.get('candidates') or [])[:5],
            'rule_top1': rule_result.get('rule_top1'),
            'need_template': need_template,
        },
    }


# 向后兼容
def match_template(templates, *, filename='', ocr_text='', forced_template_id=None):
    resolved = resolve_template(
        templates,
        filename=filename,
        ocr_text=ocr_text,
        forced_template_id=forced_template_id,
        auto_match=True,
        cfg={},
        llm_call_fn=None,
    )
    return resolved.get('template'), float(resolved.get('confidence') or 0)
