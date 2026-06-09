import json
import re

import httpx


def extract_json_object(text):
    if not text:
        return None
    text = text.strip()
    if text.startswith("{"):
        try:
            return json.loads(text)
        except Exception:
            pass
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            return None
    return None


def call_chat(config, messages, project_config, json_mode=True):
    api_key = (
        getattr(project_config.Config, "TABLE_TYPE_AI_API_KEY", "")
        or ""
    )
    if not api_key:
        raise RuntimeError("TABLE_TYPE_AI_API_KEY not configured")
    url = getattr(project_config.Config, "TABLE_TYPE_AI_OPENAI_URL", "") or ""
    if not url:
        raise RuntimeError("TABLE_TYPE_AI_OPENAI_URL not configured")
    if not url.endswith("/chat/completions"):
        url = url.rstrip("/") + "/chat/completions"
    model = getattr(project_config.Config, "TABLE_TYPE_AI_MODEL", "deepseek-v4-pro")
    temp = float(config.get("temperature", 0.1))
    timeout = int(config.get("timeout_sec", 120))
    payload = {
        "model": model,
        "temperature": temp,
        "messages": messages,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    content = data["choices"][0]["message"]["content"]
    return content, extract_json_object(content)
