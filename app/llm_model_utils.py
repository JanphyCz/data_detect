"""Shared helpers for OpenAI-compatible LLM model names (DeepSeek V4, Kimi K2, etc.)."""


def _model_key(model_name):
    return str(model_name or '').strip().lower()


def is_kimi_k2_thinking_model(model_name=''):
    model = _model_key(model_name)
    if not model:
        return False
    if model in ('kimi-k2.5', 'kimi-k2.6'):
        return True
    return model.startswith('kimi-k2.5') or model.startswith('kimi-k2.6')


def is_deepseek_v4_model(model_name=''):
    model = _model_key(model_name)
    if not model:
        return False
    return 'deepseek-v4' in model or model.startswith('deepseek-v4')


def is_thinking_capable_model(model_name=''):
    return is_kimi_k2_thinking_model(model_name) or is_deepseek_v4_model(model_name)


def should_disable_thinking_for_structured_json(model_name=''):
    """Structured JSON tasks: disable reasoning chain for stability and latency."""
    return is_thinking_capable_model(model_name)


def build_thinking_extra(model_name='', thinking_enabled=True):
    """Return (extra_payload_dict, temperature_override_or_none)."""
    if not is_thinking_capable_model(model_name):
        return {}, None
    typ = 'enabled' if thinking_enabled else 'disabled'
    extra = {'thinking': {'type': typ}}
    if is_kimi_k2_thinking_model(model_name):
        return extra, (1.0 if thinking_enabled else 0.6)
    return extra, None


def normalize_temperature_for_model(model_name, temperature):
    """Kimi K2.5/K2.6 use fixed temps in thinking modes; other models keep env value."""
    model = _model_key(model_name)
    try:
        temp_val = float(temperature)
    except (TypeError, ValueError):
        temp_val = 0.0
    if is_kimi_k2_thinking_model(model):
        if abs(temp_val - 1.0) < 0.001:
            return 1.0
        return 0.6
    if model.startswith('kimi-k2') or 'kimi-k2' in model:
        return 0.6
    return temp_val
