"""Postiz public API client (cloud or self-hosted) with local settings.

Only the small public API surface ClipRo needs is implemented:
status, integrations, media upload and post creation.
"""
from __future__ import annotations

import json
import os
import re
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from . import config

DEFAULT_URL = "http://127.0.0.1:4007/api/public/v1"
CLOUD_URL = "https://api.postiz.com/public/v1"
SETTINGS_PATH = config.DATA / "postiz.json"

_LOCK = threading.RLock()
_state: dict[str, str] = {
    "url": os.getenv("CLIPRO_POSTIZ_URL", "").strip() or DEFAULT_URL,
    "api_key": os.getenv("CLIPRO_POSTIZ_API_KEY", "").strip(),
}

PRIVACY_LEVELS = {
    "PUBLIC_TO_EVERYONE",
    "MUTUAL_FOLLOW_FRIENDS",
    "FOLLOWER_OF_CREATOR",
    "SELF_ONLY",
}

PLATFORM_LABELS = {
    "tiktok": "TikTok",
    "youtube": "YouTube",
    "youtube-shorts": "YouTube Shorts",
    "instagram": "Instagram",
    "instagram-standalone": "Instagram",
    "facebook": "Facebook",
    "x": "X (Twitter)",
    "linkedin": "LinkedIn",
    "linkedin-page": "LinkedIn Page",
    "threads": "Threads",
    "bluesky": "Bluesky",
    "mastodon": "Mastodon",
    "telegram": "Telegram",
    "pinterest": "Pinterest",
    "reddit": "Reddit",
    "discord": "Discord",
    "slack": "Slack",
    "twitch": "Twitch",
    "kick": "Kick",
    "nostr": "Nostr",
    "vk": "VK",
    "tumblr": "Tumblr",
    "dribbble": "Dribbble",
    "medium": "Medium",
    "devto": "Dev.to",
    "hashnode": "Hashnode",
    "wordpress": "WordPress",
}


class PostizError(RuntimeError):
    """A user-facing Postiz error."""


# --------------------------------------------------------------------- settings ---

def normalize_url(raw: str) -> str:
    value = (raw or "").strip().rstrip("/")
    if not value:
        return DEFAULT_URL
    if not re.match(r"^https?://", value, re.I):
        value = "http://" + value
    value = value.rstrip("/")
    if re.search(r"/api/public/v1$", value, re.I):
        return value
    if re.search(r"/public/v1$", value, re.I):
        return value
    if re.match(r"^https?://api\.postiz\.com($|/)", value, re.I):
        return value + "/public/v1"
    return value + "/api/public/v1"


def _load_settings() -> None:
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    with _LOCK:
        if isinstance(data.get("url"), str) and data["url"].strip():
            _state["url"] = normalize_url(data["url"])
        if isinstance(data.get("api_key"), str):
            _state["api_key"] = data["api_key"].strip()


def _save_settings() -> None:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"url": _state["url"], "api_key": _state["api_key"]}, indent=2)
    tmp = SETTINGS_PATH.with_suffix(".tmp")
    tmp.write_text(payload, encoding="utf-8")
    os.replace(tmp, SETTINGS_PATH)


_load_settings()


def ui_url() -> str:
    url = _state["url"]
    if re.match(r"^https?://api\.postiz\.com", url, re.I):
        return "https://platform.postiz.com"
    for suffix in ("/api/public/v1", "/public/v1"):
        if url.lower().endswith(suffix):
            return url[: -len(suffix)]
    return url


def _masked_key() -> str:
    key = _state["api_key"]
    if not key:
        return ""
    if len(key) <= 10:
        return "••••"
    return f"{key[:4]}…{key[-4:]}"


def public_settings() -> dict[str, Any]:
    return {
        "url": _state["url"],
        "ui_url": ui_url(),
        "api_key_set": bool(_state["api_key"]),
        "api_key_hint": _masked_key(),
        "is_cloud": bool(re.match(r"^https?://api\.postiz\.com", _state["url"], re.I)),
    }


def save_settings(url: str, api_key: str | None = None) -> dict[str, Any]:
    with _LOCK:
        _state["url"] = normalize_url(url)
        if api_key is not None and api_key.strip():
            _state["api_key"] = api_key.strip()
        _save_settings()
    return public_settings()


def disconnect() -> None:
    with _LOCK:
        _state["api_key"] = ""
        _save_settings()


# ------------------------------------------------------------------- HTTP utils ---

def _error_message(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return "Postiz a răspuns fără detalii."
    try:
        data = json.loads(text)
    except ValueError:
        return text[:400]
    if isinstance(data, dict):
        for key in ("message", "error", "msg", "detail"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()[:400]
        return json.dumps(data, ensure_ascii=False)[:400]
    if isinstance(data, list):
        parts = []
        for item in data:
            if isinstance(item, dict):
                parts.append(str(item.get("message") or item.get("msg") or item))
            else:
                parts.append(str(item))
        return "; ".join(parts)[:400] or "Cerere invalidă."
    return str(data)[:400]


def _raise_http(exc: urllib.error.HTTPError) -> None:
    body = ""
    try:
        body = exc.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        pass
    detail = _error_message(body)
    if exc.code == 401:
        raise PostizError("Cheia API Postiz este invalidă sau expirată (401).")
    if exc.code == 403:
        raise PostizError(f"Postiz refuză accesul (403): {detail}")
    if exc.code == 404:
        raise PostizError(
            "Endpoint Postiz inexistent (404). Verifică adresa: pentru self-hosted se termină cu /api/public/v1."
        )
    if exc.code == 429:
        raise PostizError("Limita de cereri Postiz a fost atinsă (429). Încearcă mai târziu.")
    raise PostizError(f"Postiz a răspuns cu eroarea {exc.code}: {detail}")


def _request(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 20.0,
) -> Any:
    key = _state["api_key"]
    if not key:
        raise PostizError("Cheia API Postiz nu este configurată.")
    url = _state["url"].rstrip("/") + path
    headers = {"Authorization": key, "Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        _raise_http(exc)
        return None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise PostizError(
            f"Nu pot ajunge la Postiz ({ui_url()}). Pornește Postiz sau verifică adresa. Detaliu: {reason}"
        ) from exc
    if not raw.strip():
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw


# ------------------------------------------------------------------------ status ---

def _integration(item: dict[str, Any]) -> dict[str, Any]:
    identifier = str(item.get("identifier") or "")
    return {
        "id": item.get("id"),
        "name": item.get("name") or identifier,
        "identifier": identifier,
        "platform": PLATFORM_LABELS.get(identifier, identifier.title()),
        "picture": item.get("picture") or "",
        "profile": item.get("profile") or "",
        "disabled": bool(item.get("disabled")),
        "customer": item.get("customer") or None,
        "video": identifier in {"tiktok", "youtube", "instagram", "instagram-standalone", "facebook"},
    }


def status() -> dict[str, Any]:
    out: dict[str, Any] = {
        **public_settings(),
        "configured": bool(_state["api_key"]),
        "reachable": False,
        "connected": False,
        "error": "",
        "organization": None,
        "integrations": [],
    }
    if not out["configured"]:
        out["error"] = "Adaugă cheia API Postiz ca să poți trimite clipurile."
        return out
    try:
        connected = _request("GET", "/is-connected", timeout=8)
        out["reachable"] = True
        out["connected"] = bool(connected.get("connected")) if isinstance(connected, dict) else bool(connected)
        if not out["connected"]:
            out["error"] = "Cheia API nu este validă sau nu este conectată la un workspace Postiz."
    except PostizError as exc:
        out["error"] = str(exc)
        return out

    try:
        me = _request("GET", "/me", timeout=8)
        if isinstance(me, dict) and isinstance(me.get("organization"), dict):
            out["organization"] = me["organization"]
    except PostizError:
        pass

    try:
        items = _request("GET", "/integrations", timeout=15)
        if isinstance(items, list):
            out["integrations"] = [_integration(item) for item in items if isinstance(item, dict)]
    except PostizError as exc:
        out["error"] = str(exc)
    return out


def integrations() -> list[dict[str, Any]]:
    items = _request("GET", "/integrations", timeout=15)
    if not isinstance(items, list):
        return []
    return [_integration(item) for item in items if isinstance(item, dict)]


# ----------------------------------------------------------------------- posting ---

def upload(path: Path, filename: str = "") -> dict[str, Any]:
    key = _state["api_key"]
    if not key:
        raise PostizError("Cheia API Postiz nu este configurată.")
    if not path.is_file():
        raise PostizError("Fișierul clipului lipsește de pe disc.")
    name = filename or path.name
    if not name.lower().endswith(".mp4"):
        name += ".mp4"
    url = _state["url"].rstrip("/") + "/upload"
    try:
        with httpx.Client(timeout=httpx.Timeout(600.0, connect=15.0)) as client:
            with path.open("rb") as handle:
                response = client.post(
                    url,
                    headers={"Authorization": key, "Accept": "application/json"},
                    files={"file": (name, handle, "video/mp4")},
                    data={"adjust": "false"},
                )
    except httpx.HTTPError as exc:
        raise PostizError(f"Upload-ul către Postiz a eșuat: {exc}") from exc
    if response.status_code >= 400:
        detail = _error_message(response.text)
        if response.status_code == 401:
            raise PostizError("Cheia API Postiz este invalidă sau expirată (401).")
        raise PostizError(f"Postiz a refuzat upload-ul ({response.status_code}): {detail}")
    try:
        data = response.json()
    except ValueError as exc:
        raise PostizError("Postiz a răspuns cu un răspuns invalid la upload.") from exc
    if not isinstance(data, dict) or not data.get("id") or not data.get("path"):
        raise PostizError("Upload-ul Postiz nu a returnat id/path pentru fișier.")
    return data


def _youtube_visibility(privacy: str) -> str:
    if privacy == "PUBLIC_TO_EVERYONE":
        return "public"
    if privacy == "SELF_ONLY":
        return "private"
    return "unlisted"


def build_settings(
    identifier: str,
    title: str,
    privacy: str = "PUBLIC_TO_EVERYONE",
    allow_comments: bool = True,
    allow_duet: bool = False,
    allow_stitch: bool = False,
    made_with_ai: bool = False,
    upload_only: bool = False,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    identifier = (identifier or "").lower()
    if privacy not in PRIVACY_LEVELS:
        privacy = "PUBLIC_TO_EVERYONE"
    safe_title = (title or "Clip").strip()[:150]
    if identifier == "tiktok":
        return {
            "__type": "tiktok",
            "title": safe_title[:90],
            "privacy_level": privacy,
            "duet": bool(allow_duet),
            "stitch": bool(allow_stitch),
            "comment": bool(allow_comments),
            "autoAddMusic": "no",
            "brand_content_toggle": False,
            "brand_organic_toggle": False,
            "video_made_with_ai": bool(made_with_ai),
            "content_posting_method": "UPLOAD" if upload_only else "DIRECT_POST",
        }
    if identifier in {"youtube", "youtube-shorts"}:
        tag_values = [str(tag).lstrip("#").strip() for tag in (tags or []) if str(tag).strip()][:8]
        return {
            "__type": "youtube",
            "title": safe_title[:100] if len(safe_title) >= 2 else "Clip",
            "type": _youtube_visibility(privacy),
            "selfDeclaredMadeForKids": "no",
            "tags": [{"value": tag, "label": tag} for tag in tag_values],
        }
    if identifier in {"instagram", "instagram-standalone"}:
        return {"__type": identifier, "post_type": "post"}
    if identifier == "facebook":
        return {"__type": "facebook"}
    if identifier == "x":
        return {"__type": "x", "who_can_reply_post": "everyone"}
    return {"__type": identifier or "tiktok"}


def create_post(
    media: dict[str, Any],
    integration_id: str,
    mode: str,
    content: str,
    settings: dict[str, Any],
    date: str | None = None,
) -> list[dict[str, Any]]:
    if mode not in {"draft", "schedule", "now"}:
        mode = "draft"
    if not date:
        date = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    payload = {
        "type": mode,
        "date": date,
        "shortLink": False,
        "tags": [],
        "posts": [
            {
                "integration": {"id": integration_id},
                "value": [
                    {
                        "content": content,
                        "image": [{"id": media["id"], "path": media["path"]}],
                    }
                ],
                "settings": settings,
            }
        ],
    }
    result = _request("POST", "/posts", payload=payload, timeout=60)
    if isinstance(result, list):
        return [item for item in result if isinstance(item, dict)]
    if isinstance(result, dict):
        return [result]
    return []


def publish(
    path: Path,
    upload_name: str,
    integration: dict[str, Any],
    mode: str,
    content: str,
    title: str,
    privacy: str,
    date: str | None = None,
    allow_comments: bool = True,
    allow_duet: bool = False,
    allow_stitch: bool = False,
    made_with_ai: bool = False,
    upload_only: bool = False,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    media = upload(path, upload_name)
    settings = build_settings(
        str(integration.get("identifier") or ""),
        title,
        privacy=privacy,
        allow_comments=allow_comments,
        allow_duet=allow_duet,
        allow_stitch=allow_stitch,
        made_with_ai=made_with_ai,
        upload_only=upload_only,
        tags=tags,
    )
    posts = create_post(media, str(integration.get("id")), mode, content, settings, date)
    first = posts[0] if posts else {}
    return {
        "media": {"id": media.get("id"), "path": media.get("path")},
        "posts": posts,
        "post_id": first.get("postId") or first.get("id") or "",
        "integration_id": first.get("integration") or str(integration.get("id")),
        "settings": settings,
        "postiz_url": ui_url(),
    }
