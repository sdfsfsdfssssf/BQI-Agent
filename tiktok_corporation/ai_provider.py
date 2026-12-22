from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


def status():
    return {
        "configured": bool(os.environ.get("AI_API_KEY") and os.environ.get("AI_MODEL")),
        "provider": os.environ.get("AI_PROVIDER", "openai_compatible"),
        "model": os.environ.get("AI_MODEL", "") if os.environ.get("AI_API_KEY") else "",
        "base_url_configured": bool(os.environ.get("AI_BASE_URL", DEFAULT_BASE_URL)),
        "secret_present": bool(os.environ.get("AI_API_KEY")),
    }


def complete(prompt: str, system_prompt: str = "You are an assistant for BQI.P11 media operations.") -> str:
    api_key = os.environ.get("AI_API_KEY", "").strip()
    model = os.environ.get("AI_MODEL", "").strip()
    base_url = os.environ.get("AI_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    if not api_key or not model:
        raise RuntimeError("ai_provider_not_configured")
    if not prompt or len(prompt) > 12000:
        raise ValueError("prompt_required_or_too_long")
    if len(system_prompt) > 4000:
        raise ValueError("system_prompt_too_long")

    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.4,
        "max_tokens": 1800,
    }).encode("utf-8")
    request = urllib.request.Request(
        base_url + "/chat/completions",
        data=body,
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Do not include provider response bodies: they can contain sensitive data.
        raise RuntimeError("ai_provider_http_error_" + str(exc.code)) from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError("ai_provider_connection_error") from None
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("ai_provider_invalid_response") from None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("ai_provider_empty_response")
    return content.strip()
