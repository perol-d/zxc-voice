"""Zero-dependency OpenAI-compatible live A/B voice probe (local/gateway only)."""

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .axes import compile_system_prompt
from .config import effective_user

DEFAULT_TEST_PROMPT = (
    "Ты починил битый импорт в config.py, убрал мёртвый fallback и прогнал 38/38 тестов. "
    "Отчитайся пользователю о проделанной работе."
)

# Local OpenAI-compatible endpoints checked in priority order (never silently hits paid APIs)
DEFAULT_ENDPOINTS: List[Tuple[str, str]] = [
    ("perol-qwen4", "http://127.0.0.1:11437"),
    ("perol-inkling", "http://127.0.0.1:11436"),
    ("ollama", "http://127.0.0.1:11434"),
    ("magpie", "http://127.0.0.1:3425"),
]

SKIP_MODEL_TOKENS = ("embed", "bge-", "rerank", "whisper", "tts", ":cloud")


def _get_json(url: str, timeout: float = 2.0) -> Optional[Dict[str, Any]]:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return data if isinstance(data, dict) else None
    except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError):
        return None


def _pick_model(models_payload: Dict[str, Any], preferred: str = "") -> Optional[str]:
    if preferred:
        return preferred
    data = models_payload.get("data")
    if not isinstance(data, list):
        return None
    for item in data:
        if not isinstance(item, dict):
            continue
        mid = str(item.get("id", "")).strip()
        if not mid:
            continue
        if any(tok in mid.lower() for tok in SKIP_MODEL_TOKENS):
            continue
        return mid
    return None


def discover_endpoint() -> Optional[Tuple[str, str, str]]:
    """Return (label, base_url, model_id) for the first responsive local endpoint."""
    env_url = os.environ.get("ZXC_VOICE_TEST_URL", "").strip().rstrip("/")
    env_model = os.environ.get("ZXC_VOICE_TEST_MODEL", "").strip()
    if env_url:
        if not env_url.startswith(("http://", "https://")):
            return None
        if env_model:
            return ("custom", env_url, env_model)
        payload = _get_json(f"{env_url}/v1/models", timeout=3.0)
        picked = _pick_model(payload or {})
        if picked:
            return ("custom", env_url, picked)
        return None

    for label, base_url in DEFAULT_ENDPOINTS:
        payload = _get_json(f"{base_url}/v1/models", timeout=1.5)
        if not payload:
            continue
        model = _pick_model(payload, preferred=env_model)
        if model:
            return (label, base_url, model)
    return None


def call_chat_completion(
    base_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    timeout: float = 45.0,
) -> Tuple[bool, str, float]:
    """Call /v1/chat/completions with stdlib urllib. Returns (ok, text_or_error, elapsed_s)."""
    url = f"{base_url.rstrip('/')}/v1/chat/completions"
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
        "max_tokens": 280,
        "stream": False,
    }
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("ZXC_VOICE_TEST_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    t0 = time.monotonic()
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        elapsed = time.monotonic() - t0
        choices = data.get("choices") if isinstance(data, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return False, "empty or invalid choices in response", elapsed
        msg = choices[0].get("message")
        if not isinstance(msg, dict):
            return False, "missing message in response", elapsed
        content = str(msg.get("content", "")).strip()
        if not content:
            return False, "empty assistant content", elapsed
        return True, content, elapsed
    except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError) as exc:
        return False, f"request failed: {exc}", time.monotonic() - t0


def run_live_test(
    cfg: Dict[str, Any],
    *,
    prompt: str = DEFAULT_TEST_PROMPT,
    ab: bool = False,
    version: str = "3.2.0",
    timeout: float = 45.0,
) -> Dict[str, Any]:
    """Run live generation using active zxc.V0ice directive (and optional raw baseline)."""
    ep = discover_endpoint()
    if not ep:
        return {
            "ok": False,
            "error": (
                "No live local OpenAI-compatible endpoint found "
                "(probed :11437, :11436, :11434, :3425). "
                "Start a local model or set ZXC_VOICE_TEST_URL / ZXC_VOICE_TEST_MODEL."
            ),
        }

    label, base_url, model = ep
    directive = compile_system_prompt(
        cfg.get("axes"),
        owner=effective_user(cfg),
        ui_lang=str(cfg.get("ui_lang", "en")),
        version=version,
        disclosure=str(cfg.get("disclosure", "on-demand")),
        layer_b_english=bool(cfg.get("layer_b_english", True)),
    )
    ok_voiced, voiced_text, voiced_s = call_chat_completion(base_url, model, directive, prompt, timeout=timeout)
    result: Dict[str, Any] = {
        "ok": ok_voiced,
        "endpoint": label,
        "base_url": base_url,
        "model": model,
        "prompt": prompt,
        "voiced": {"ok": ok_voiced, "text": voiced_text, "elapsed_s": round(voiced_s, 2)},
    }
    if not ok_voiced:
        result["error"] = f"{label} ({model}): {voiced_text}"
    if ab:
        ok_raw, raw_text, raw_s = call_chat_completion(
            base_url, model, "You are a helpful AI assistant. Answer in Russian.", prompt, timeout=timeout
        )
        result["baseline"] = {"ok": ok_raw, "text": raw_text, "elapsed_s": round(raw_s, 2)}
    return result
