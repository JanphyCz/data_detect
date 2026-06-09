"""表级噪声过滤与 Agent 主表覆盖规则。"""
from pathlib import Path

import yaml

_RULES_CACHE = None


def load_table_rules(config_dir: Path) -> dict:
    global _RULES_CACHE
    if _RULES_CACHE is not None:
        return _RULES_CACHE
    path = config_dir / "table_rules.yaml"
    if not path.is_file():
        _RULES_CACHE = {}
        return _RULES_CACHE
    _RULES_CACHE = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return _RULES_CACHE


def _norm_table_name(name: str) -> str:
    return (name or "").strip().lower()


def is_noise_table(table_name: str, rules: dict | None = None, ontology: dict | None = None) -> bool:
    tn = _norm_table_name(table_name)
    if not tn:
        return False
    subs = list((rules or {}).get("noise_table_substrings") or [])
    if ontology:
        for tok in ontology.get("noise_table_tokens") or []:
            if tok and tok not in subs:
                subs.append(tok)
    return any(s.lower() in tn for s in subs if s)


def table_penalty_adjustment(
    table_name: str,
    entity_code: str,
    rules: dict,
) -> float:
    """返回应从 primary/table score 中减去的惩罚值（≥0）。"""
    tn = _norm_table_name(table_name)
    penalty = 0.0
    for key, val in (rules.get("penalty_table_substrings") or {}).items():
        if key.lower() in tn:
            penalty = max(penalty, float(val))
    void_codes = set(rules.get("void_penalty_entity_codes") or [])
    if entity_code in void_codes and "void" in tn:
        penalty = max(penalty, float(rules.get("void_table_penalty", 0.25)))
    acc_codes = set(rules.get("acceptance_entity_codes") or [])
    if entity_code in acc_codes:
        avoid = _norm_table_name(rules.get("acceptance_avoid_table", ""))
        prefer = _norm_table_name(rules.get("acceptance_prefer_table", ""))
        if avoid and avoid in tn:
            penalty = max(penalty, float(rules.get("acceptance_avoid_penalty", 0.22)))
        if prefer and prefer in tn:
            penalty = 0.0  # bonus handled separately
    return penalty


def table_bonus_adjustment(table_name: str, entity_code: str, rules: dict) -> float:
    tn = _norm_table_name(table_name)
    bonus = 0.0
    acc_codes = set(rules.get("acceptance_entity_codes") or [])
    if entity_code in acc_codes:
        prefer = _norm_table_name(rules.get("acceptance_prefer_table", ""))
        if prefer and prefer in tn:
            bonus = max(bonus, float(rules.get("acceptance_prefer_bonus", 0.18)))
    overrides = rules.get("primary_overrides") or {}
    want = _norm_table_name(overrides.get(entity_code, ""))
    if want and want in tn:
        bonus = max(bonus, 0.12)
    return bonus


def resolve_primary_override_tid(entity_code: str, tables: dict, rules: dict) -> str | None:
    """若配置了 primary_overrides，返回匹配 table_name 的 table_id。"""
    overrides = rules.get("primary_overrides") or {}
    want = overrides.get(entity_code)
    if not want:
        return None
    want_n = _norm_table_name(want)
    for tid, t in tables.items():
        if _norm_table_name(t.table_name) == want_n or want_n in _norm_table_name(t.table_name):
            return tid
    return None
