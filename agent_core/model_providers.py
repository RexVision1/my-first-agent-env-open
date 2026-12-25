"""Phase 3 read-only model adapters. No filesystem writes or shell execution."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class ModelReply:
    provider: str
    model: str
    text: str


def _post_json(
    url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int
) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = Request(
        url,
        data=data,
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout) as response:
            result = json.load(response)
    except HTTPError as exc:
        raise ProviderError(f"HTTP {exc.code} from model provider") from exc
    except (URLError, TimeoutError) as exc:
        raise ProviderError("Model provider unavailable or timed out") from exc
    except (ValueError, UnicodeError) as exc:
        raise ProviderError("Invalid JSON from model provider") from exc
    if not isinstance(result, dict):
        raise ProviderError("Unexpected model response shape")
    return result


def ollama_chat(
    prompt: str, *, model: str | None = None, timeout: int = 180
) -> ModelReply:
    """Use local Ollama only; endpoint is intentionally fixed to loopback."""
    selected = model or os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:7b")
    result = _post_json(
        "http://127.0.0.1:11434/api/chat",
        {
            "model": selected,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Return advice or a proposed patch as text. "
                        "Never assume permission to execute."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "stream": False,
        },
        {},
        timeout,
    )
    try:
        answer = result["message"]["content"]
        if not isinstance(answer, str):
            raise TypeError("not a string")
    except (KeyError, TypeError) as exc:
        raise ProviderError("Unexpected Ollama response shape") from exc
    return ModelReply("ollama", selected, answer)


def gemini_advice(
    prompt: str, *, model: str | None = None, timeout: int = 60
) -> ModelReply:
    """Opt-in advisory call; disabled by default and never used as an executor."""
    if os.environ.get("GEMINI_ADVISORY_ENABLED") != "1":
        raise ProviderError("Gemini advisory is disabled")
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise ProviderError("GEMINI_API_KEY is missing")
    selected = model or os.environ.get("GEMINI_MODEL", "gemini-2.5-pro")
    if not selected or any(
        ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._"
        for ch in selected
    ):
        raise ProviderError("Invalid model name")
    result = _post_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{selected}:generateContent",
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 1024},
        },
        {"x-goog-api-key": key},
        timeout,
    )
    try:
        parts = result["candidates"][0]["content"]["parts"]
        answer = "\n".join(p["text"] for p in parts if isinstance(p.get("text"), str))
        if not answer:
            raise ValueError("empty response")
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ProviderError("Unexpected Gemini response shape or empty answer") from exc
    return ModelReply("gemini", selected, answer)


def mlx_chat(
    prompt: str,
    *,
    model: str,
    base_url: str = "http://127.0.0.1:8080/v1",
    system_prompt: str = "",
    timeout: int = 180,
) -> ModelReply:
    """Call an MLX-LM OpenAI-compatible server; no filesystem or tool access.

    Only explicitly configured loopback HTTP endpoints are accepted. This
    adapter does not permit arbitrary remote endpoints or model-selected URLs.
    """
    from urllib.parse import urlsplit

    parsed = urlsplit(base_url)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "localhost"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path.rstrip("/") != "/v1"
        or parsed.port not in {8080, 8081, 8082}
    ):
        raise ProviderError("MLX endpoint must be an approved loopback /v1 URL")
    if not model or not model.strip() or not 1 <= timeout <= 600:
        raise ProviderError("Invalid model or timeout")
    result = _post_json(
        f"http://127.0.0.1:{parsed.port}/v1/chat/completions",
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
        },
        {},
        timeout,
    )
    try:
        answer = result["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("empty answer")
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ProviderError("Unexpected MLX response shape or empty answer") from exc
    return ModelReply("mlx", model, answer)
