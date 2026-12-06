"""Local last-resort clip picker (AutoClip's "never come home empty-handed" idea).

Used only when the LLM highlight finder fails. It splits the transcript at
sentence/pause boundaries into 25-90 s blocks, then ranks them with cheap
lexical signals. No model, no network.
"""
from __future__ import annotations

import re
import statistics
from typing import Any, Callable

from .quality import to_seconds, to_srt_time

_SENTENCE_END = re.compile(r"[.!?…]\s*$")
_HOOK = re.compile(
    r"[?!]|\b(?:de ce|cum|niciodată|întotdeauna|secretul|adevărul|problema|greșeala|"
    r"important|imposibil|incredibil|milione|milioane|ani|bani|viața|mor|iubire|frică)\b"
    r"|\d",
    re.IGNORECASE,
)
_STOPWORDS = {
    "care", "pentru", "asta", "acest", "această", "sunt", "este", "eram", "foarte",
    "foarte", "foarte", "mai", "sau", "dar", "încă", "aici", "acolo", "după", "când",
    "atunci", "avea", "aveam", "poate", "toate", "toți", "toată", "unui", "unei",
    "foarte", "foarte", "foarte", "într", "dintr", "noi", "voi", "lui", "lor",
    "the", "and", "that", "this", "with", "have", "from", "your", "about",
}


def _clean_title(text: str, fallback: str) -> str:
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", text)
    text = re.sub(r"\s+", " ", text).strip(" ,.;:-–—\"'")
    if not text:
        return fallback
    words = text.split()
    title = " ".join(words[:9])
    if len(words) > 9:
        title = title.rstrip(" ,.;:-") + "…"
    return title[:70].strip()


def _keywords(texts: list[str], limit: int = 4) -> list[str]:
    counts: dict[str, int] = {}
    for text in texts:
        for word in re.findall(r"[A-Za-zĂÂÎȘȚăâîșț]{5,}", text):
            lowered = word.lower()
            if lowered in _STOPWORDS:
                continue
            counts[lowered] = counts.get(lowered, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)
    return [word for word, _ in ranked[:limit]]


def _segments(rows: list[dict[str, Any]], clip_count: int) -> list[tuple[int, int]]:
    total = rows[-1]["end"] - rows[0]["start"]
    if total <= 115:
        return [(0, len(rows) - 1)]
    min_sec, max_sec, ideal = 24.0, 100.0, 52.0
    # Short videos should not be cut into more pieces than requested.
    max_parts = max(2, clip_count)
    out: list[tuple[int, int]] = []
    start = 0
    n = len(rows)
    while start < n and len(out) < max_parts:
        best: tuple[float, int] | None = None
        end = start
        while end < n:
            duration = rows[end]["end"] - rows[start]["start"]
            if duration > max_sec:
                break
            if duration >= min_sec:
                gap = (rows[end + 1]["start"] - rows[end]["end"]) if end + 1 < n else 2.0
                bonus = 0.0
                if _SENTENCE_END.search(rows[end]["text"]):
                    bonus += 0.35
                if gap >= 0.9:
                    bonus += 0.25
                if gap >= 1.8:
                    bonus += 0.15
                score = bonus - abs(duration - ideal) / 70.0
                if best is None or score > best[0]:
                    best = (score, end)
            end += 1
        if best is None:
            end = start
            while end + 1 < n and rows[end]["end"] - rows[start]["start"] < min_sec:
                end += 1
        else:
            end = best[1]
        out.append((start, end))
        start = end + 1
    return out


def _score(segment_rows: list[dict[str, Any]]) -> float:
    text = " ".join(row["text"] for row in segment_rows)
    words = max(1, len(text.split()))
    duration = max(1.0, segment_rows[-1]["end"] - segment_rows[0]["start"])
    density = words / duration
    hooks = len(_HOOK.findall(text))
    density_norm = max(0.0, min(1.0, density / 3.2))
    hook_norm = max(0.0, min(1.0, hooks / 5.0))
    return round(0.55 + 0.28 * density_norm + 0.17 * hook_norm, 3)


def pick_local(segments: list[dict[str, Any]], clip_count: int = 5,
               log: Callable[[str], None] | None = None) -> list[dict[str, Any]]:
    rows = [
        {
            "start": to_seconds(seg["start_time"]),
            "end": to_seconds(seg["end_time"]),
            "text": str(seg.get("text") or "").strip(),
        }
        for seg in segments
        if str(seg.get("text") or "").strip()
    ]
    if not rows:
        return []
    spans = _segments(rows, clip_count)
    scored = []
    for start, end in spans:
        chunk = rows[start:end + 1]
        scored.append((_score(chunk), start, end))
    if log:
        log(f"Fallback local: {len(scored)} segmente analizate fără LLM.")
    top = sorted(scored, key=lambda item: item[0], reverse=True)[:max(1, min(clip_count, 8))]
    top.sort(key=lambda item: item[1])

    clips: list[dict[str, Any]] = []
    for number, (score, start, end) in enumerate(top, 1):
        chunk = rows[start:end + 1]
        opening = chunk[0]["text"]
        text = " ".join(row["text"] for row in chunk)
        title = _clean_title(opening, f"Momentul {number}")
        hook_words = re.sub(r"\s+", " ", opening).split()[:6]
        hook = " ".join(hook_words).strip(" ,.;:-") or title
        description = re.sub(r"\s+", " ", text)[:190].strip()
        tags = _keywords([row["text"] for row in chunk]) or ["clip", "viral", "romania"]
        clips.append({
            "id": str(number),
            "start_time": to_srt_time(chunk[0]["start"]),
            "end_time": to_srt_time(chunk[-1]["end"]),
            "outline": title,
            "generated_title": title,
            "hook": hook[:60],
            "description": description,
            "tags": tags[:5],
            "content": ["Moment ales local, fără model lingvistic."],
            "recommend_reason": "Selecție locală pe baza ritmului vorbirii și a semnalelor de hook.",
            "chunk_index": 0,
            "final_score": score,
            "score_source": "local_fallback",
            "fallback_origin": "local_quick_cut",
        })
    return clips
