"""Free LLM access: Pollinations first, local Ollama as fallback.

Both speak the OpenAI chat-completions dialect, so the rest of the app only sees
`chat_json()`. Pollinations' anonymous tier allows roughly one reply every 46 s;
requests are serialized and 402/429 answers are waited out instead of failing.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from . import config


class LLMError(RuntimeError):
    pass


class PromptTooLong(LLMError):
    pass


_LOCK = threading.Lock()
_LAST_CALL = 0.0
_LAST_ERROR = ""


def status() -> dict[str, Any]:
    return {"last_error": _LAST_ERROR, "last_call": _LAST_CALL}


def _extract_retry(message: str, headers: Any) -> float:
    match = re.search(r"retry\s*after\s*(\d+)\s*s", message or "", re.IGNORECASE)
    if match:
        return max(1.0, float(match.group(1)) + 1.0)
    try:
        value = headers.get("Retry-After") if headers else None
        if value is not None:
            return max(1.0, float(value) + 1.0)
    except (TypeError, ValueError):
        pass
    return config.LLM_MIN_INTERVAL


def _post(url: str, payload: dict[str, Any], timeout: float) -> str:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read().decode("utf-8", "replace")
    data = json.loads(raw)
    if isinstance(data.get("error"), dict):
        raise LLMError(str(data["error"].get("message") or data["error"])[:500])
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise LLMError(f"răspuns LLM neașteptat: {raw[:400]}") from error
    if isinstance(content, list):
        content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return str(content or "")


def _clean_content(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    # Some reasoning models wrap the answer in  thinking...</think>.
    text = re.sub(r"<think(?:ing)?>.*?</think(?:ing)?>", "", text, flags=re.S | re.I).strip()
    return text


def parse_json(text: str) -> Any:
    text = _clean_content(text)
    try:
        return json.loads(text)
    except ValueError:
        pass
    start = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
    if start < 0:
        raise LLMError("modelul nu a returnat JSON")
    for end in range(len(text), start, -1):
        if text[end - 1] not in "}]":
            continue
        try:
            return json.loads(text[start:end])
        except ValueError:
            continue
    raise LLMError("JSON invalid în răspunsul modelului")


def _wait_turn() -> None:
    global _LAST_CALL
    elapsed = time.monotonic() - _LAST_CALL
    if _LAST_CALL and elapsed < config.LLM_MIN_INTERVAL:
        time.sleep(config.LLM_MIN_INTERVAL - elapsed)
    _LAST_CALL = time.monotonic()


def _pollinations(messages: list[dict[str, str]], max_tokens: int, temperature: float) -> str:
    payload = {
        "model": config.POLLINATIONS_MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    attempts = 3
    for attempt in range(1, attempts + 1):
        _wait_turn()
        try:
            return _post(config.POLLINATIONS_URL, payload, config.LLM_TIMEOUT)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")
            if error.code == 413 or "too long" in detail.lower() or "context" in detail.lower():
                raise PromptTooLong(detail[:300]) from None
            if error.code in (402, 429, 503) and attempt < attempts:
                wait = _extract_retry(detail, error.headers)
                time.sleep(wait)
                continue
            raise LLMError(f"Pollinations HTTP {error.code}: {detail[:300]}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            if attempt < attempts:
                time.sleep(4)
                continue
            raise LLMError(f"Pollinations indisponibil: {error}") from None
    raise LLMError("Pollinations indisponibil")


def _ollama(messages: list[dict[str, str]], max_tokens: int, temperature: float) -> str:
    payload = {
        "model": config.OLLAMA_MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    try:
        return _post(config.OLLAMA_URL, payload, 600)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as error:
        raise LLMError(f"Ollama indisponibil: {error}") from None


def chat(messages: list[dict[str, str]], *, max_tokens: int = 3000, temperature: float = 0.35,
         prefer_local: bool = False) -> str:
    """One JSON-oriented chat call. Returns raw text; callers parse it."""
    global _LAST_ERROR
    order = ["ollama", "pollinations"] if prefer_local else ["pollinations", "ollama"]
    errors: list[str] = []
    with _LOCK:
        for backend in order:
            try:
                text = _ollama(messages, max_tokens, temperature) if backend == "ollama" else _pollinations(messages, max_tokens, temperature)
                _LAST_ERROR = ""
                return text
            except PromptTooLong:
                raise
            except LLMError as error:
                errors.append(str(error))
                continue
    _LAST_ERROR = " | ".join(errors)[-800:]
    raise LLMError(_LAST_ERROR)


def chat_json(messages: list[dict[str, str]], *, max_tokens: int = 3000, temperature: float = 0.35,
              prefer_local: bool = False) -> Any:
    return parse_json(chat(messages, max_tokens=max_tokens, temperature=temperature, prefer_local=prefer_local))
