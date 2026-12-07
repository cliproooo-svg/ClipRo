"""AutoClip's one-pass highlight finder, adapted for a free LLM and TikTok lengths.

The selection engine is derived from AutoClip (MIT, https://github.com/zhouxiaoka/autoclip):
its windowing, row parsing, cross-window dedupe, timeline refinement and selection are kept;
the prompt is Romanian and targets 25-90 s vertical clips. The vendored `quality.py` is the
original MIT module.
"""
from __future__ import annotations

import dataclasses
import json
import re
import time
from pathlib import Path
from typing import Any, Callable

from .quality import (
    DurationProfile,
    profile_from_srt,
    refine_timeline,
    select_clips,
    to_srt_time,
    to_seconds,
)

WINDOW_SEC = 20 * 60
OVERLAP_SEC = 90
WINDOW_CHARS = 8_800  # Pollinations' free tier caps a request at 16k characters total
DUPLICATE_OVERLAP = 0.5

PROMPT = """Ești editor de clipuri virale pentru TikTok. Primești transcriptul brut al unui video,
ca linii `index|mm:ss|text`. Alege cele mai bune momente care pot deveni clipuri verticale de 25-90 secunde.

Ce funcționează:
- conflicte, replici tăioase, umor, reacții, dezvăluiri, povești personale, cifre/bani, întrebări retorice;
- momentul începe direct cu o propoziție care are hook și se termină după ce ideea e completă;
- evită introducerile lungi, pauzele, încheierile slabe și segmentele fără substanță.

Reguli stricte:
- durata fiecărui clip: {min_sec}-{max_sec} secunde, ideal {target_lo}-{target_hi};
- start/end sunt INDEXURI DE RÂNDURI din lista primită, nu secunde;
- clipurile nu se suprapun;
- scrie totul în română, fără diacritice lipsă;
- title: max 55 caractere, concret, fără clickbait mincinos;
- hook: max 28 de caractere, 2-5 cuvinte concrete pentru ecranul de start; folosește o replică reală,
  o miză clară sau o promisiune fidelă transcriptului; creează curiozitate fără să inventezi și evită
  clișeele generice de tipul „nu o să crezi”; păstrează legătura cu primele secunde ale momentului;
- description: max 180 caractere, o propoziție;
- tags: 3-5 etichete scurte, fără #;
- score: 0.0-1.0, cât de bun e momentul pentru TikTok.

Alege între {count_lo} și {count_hi} clipuri.
Răspunde DOAR cu JSON valid, fără Markdown:
{{"clips":[{{"start_row":0,"end_row":0,"title":"...","hook":"...","description":"...","tags":["..."],"score":0.8}}]}}"""

COMPACT_PROMPT = """Alege {count_lo}-{count_hi} momente de {min_sec}-{max_sec}s din transcriptul de mai jos.
Indicii dinainte de | sunt numerele globale ale rândurilor: folosește exact acele valori pentru start_row și end_row,
nu le renumerota de la zero. start_row trebuie să fie mai mic decât end_row.
Scrie un hook de maximum 28 de caractere, curios dar fidel transcriptului; fără clișee și fără fapte inventate.
Răspunde doar JSON: {{"clips":[{{"start_row":0,"end_row":0,"title":"...","hook":"...","score":0.8}}]}}
Transcript:"""


class ClipFinderError(RuntimeError):
    pass


@dataclasses.dataclass(frozen=True)
class WindowSize:
    seconds: int = WINDOW_SEC
    overlap: int = OVERLAP_SEC
    chars: int = WINDOW_CHARS
    kind: str = "free"


def tiktok_profile(base: DurationProfile, clip_count: int) -> DurationProfile:
    return dataclasses.replace(
        base,
        min_clip_sec=22,
        target_clip_sec=(32, 75),
        max_clip_sec=100,
        topics_hint=(max(3, clip_count), max(5, clip_count + 3)),
        min_keep=min(3, clip_count),
        max_clips=clip_count,
        snap_window_sec=2.5,
        merge_gap_sec=4.0,
    )


def _clock(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def windows(rows: list[dict[str, Any]], size: WindowSize = WindowSize()) -> list[tuple[int, int]]:
    if not rows:
        return []
    out, first = [], 0
    while first < len(rows):
        start, chars, last = rows[first]["start"], 0, first
        while (
            last + 1 < len(rows)
            and rows[last + 1]["end"] - start <= size.seconds
            and chars + len(rows[last + 1]["text"]) <= size.chars
        ):
            last += 1
            chars += len(rows[last]["text"])
        out.append((first, last))
        if last + 1 >= len(rows):
            break
        back = last
        while back > first and rows[last]["end"] - rows[back]["start"] < size.overlap:
            back -= 1
        first = max(back, first + 1)
    return out


def _row_index(value: Any, rows: list[dict[str, Any]], first: int, last: int) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"-?\d+", text):
            value = int(text)
        elif re.fullmatch(r"-?\d+\.\d+", text):
            value = float(text)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        # A model that ignored the instruction and returned seconds: snap to a row.
        nearest = min(range(first, last + 1), key=lambda i: abs(rows[i]["start"] - value))
        return nearest
    return None


def _clean(text: Any, limit: int) -> str:
    text = re.sub(r"[*_`#]+", "", str(text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _parse(raw: Any, first: int, last: int, rows: list[dict[str, Any]], profile: DurationProfile) -> list[dict[str, Any]]:
    items = (raw or {}).get("clips") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise ValueError("răspunsul nu are lista clips")
    clips: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        start = _row_index(item.get("start_row", item.get("start")), rows, first, last)
        end = _row_index(item.get("end_row", item.get("end")), rows, first, last)
        if start is None or end is None:
            continue
        if first - 2 <= start < first:
            start = first
        if last < end <= last + 2:
            end = last
        if not (first <= start < end <= last):
            continue
        length = rows[end]["end"] - rows[start]["start"]
        if length < profile.min_clip_sec * 0.7 or length > profile.max_clip_sec * 1.35:
            continue
        try:
            score = max(0.0, min(1.0, float(item.get("score", 0.6))))
        except (TypeError, ValueError):
            score = 0.6
        title = _clean(item.get("title"), 70)
        if not title:
            title = _clean(rows[start]["text"], 55) or "Moment bun"
        tags = item.get("tags") or []
        if isinstance(tags, str):
            tags = re.split(r"[,;#]+", tags)
        tags = [re.sub(r"\s+", " ", str(tag)).strip() for tag in tags if str(tag).strip()][:5]
        clips.append({
            "start_row": start,
            "end_row": end,
            "title": title,
            "hook": _clean(item.get("hook"), 45) or title[:32],
            "description": _clean(item.get("description"), 240),
            "tags": tags,
            "reason": _clean(item.get("reason"), 140),
            "score": score,
        })
    if items and not clips:
        raise ValueError("niciun clip valid în răspuns")
    return clips


def _dedupe(clips: list[dict[str, Any]], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for clip in sorted(clips, key=lambda c: c["score"], reverse=True):
        start, end = rows[clip["start_row"]]["start"], rows[clip["end_row"]]["end"]
        duplicate = False
        for other in kept:
            other_start, other_end = rows[other["start_row"]]["start"], rows[other["end_row"]]["end"]
            shared = min(end, other_end) - max(start, other_start)
            if shared > DUPLICATE_OVERLAP * min(end - start, other_end - other_start):
                duplicate = True
                break
        if not duplicate:
            kept.append(clip)
    return sorted(kept, key=lambda c: c["start_row"])


def find_clips(
    srt_entries: list[dict[str, Any]],
    call: Callable[[str, dict[str, Any]], Any],
    *,
    clip_count: int = 5,
    threshold: float = 0.5,
    metadata_dir: Path | None = None,
    log: Callable[[str], None] | None = None,
) -> list[dict[str, Any]]:
    """Return titled clips in AutoClip's legacy `step4_titles.json` shape."""
    rows = [
        {"start": to_seconds(e["start_time"]), "end": to_seconds(e["end_time"]), "text": str(e.get("text") or "").strip()}
        for e in srt_entries
        if str(e.get("text") or "").strip()
    ]
    if not rows:
        raise ClipFinderError("transcript gol")

    base = profile_from_srt(srt_entries)
    profile = tiktok_profile(base, clip_count)
    total = max(rows[-1]["end"] - rows[0]["start"], 1.0)
    spans = windows(rows, WindowSize())
    picked: list[dict[str, Any]] = []

    def run_span(first: int, last: int, depth: int = 0) -> list[dict[str, Any]]:
        share = min(1.0, (rows[last]["end"] - rows[first]["start"]) / total)
        lo = max(1, round(max(3, clip_count) * share))
        hi = max(lo + 1, round(max(5, clip_count + 3) * share))
        prompt = PROMPT.format(
            min_sec=int(profile.min_clip_sec),
            max_sec=int(profile.max_clip_sec),
            target_lo=int(profile.target_clip_sec[0]),
            target_hi=int(profile.target_clip_sec[1]),
            count_lo=lo,
            count_hi=hi,
        )
        rows_text = "\n".join(f"{i}|{_clock(rows[i]['start'])}|{rows[i]['text']}" for i in range(first, last + 1))
        try:
            raw = call(prompt, {"rows": rows_text})
            return _parse(raw, first, last, rows, profile)
        except Exception as error:  # noqa: BLE001
            name = type(error).__name__
            if name == "PromptTooLong" and depth < 2 and last - first >= 6:
                mid = (first + last) // 2
                if log:
                    log("Fereastra e prea lungă; o împart în două.")
                return run_span(first, mid, depth + 1) + run_span(mid + 1, last, depth + 1)
            if log:
                log(f"Analiza unei ferestre a eșuat ({name}: {str(error)[:120]}); încerc varianta compactă.")
            try:
                compact = COMPACT_PROMPT.format(
                    count_lo=lo,
                    count_hi=hi,
                    min_sec=int(profile.min_clip_sec),
                    max_sec=int(profile.max_clip_sec),
                ) + "\n" + rows_text
                raw = call(compact, {})
                return _parse(raw, first, last, rows, profile)
            except Exception as second:  # noqa: BLE001
                if log:
                    log(f"Fereastra a fost sărită: {type(second).__name__}: {str(second)[:160]}")
                return []

    for first, last in spans:
        picked.extend(run_span(first, last))
    if not picked:
        raise ClipFinderError("modelul nu a găsit momente valide")

    picked = _dedupe(picked, rows)
    items = []
    for n, clip in enumerate(picked, 1):
        start, end = rows[clip["start_row"]]["start"], rows[clip["end_row"]]["end"]
        items.append({
            "id": str(n),
            "start_time": to_srt_time(start),
            "end_time": to_srt_time(end),
            "outline": clip["title"],
            "generated_title": clip["title"],
            "hook": clip["hook"],
            "description": clip["description"],
            "tags": clip["tags"],
            "content": [clip["reason"]] if clip["reason"] else [],
            "recommend_reason": clip["reason"],
            "chunk_index": 0,
            "final_score": clip["score"],
            "score_source": "autoclip_finder",
        })

    refined, report = refine_timeline(items, srt_entries, profile)
    if not refined and items:
        relaxed = dataclasses.replace(profile, min_clip_sec=18, target_clip_sec=(25, 70), max_clip_sec=95)
        refined, report = refine_timeline(items, srt_entries, relaxed)
        profile = relaxed
    chosen, selection = select_clips(refined, threshold, profile)

    if metadata_dir is not None:
        metadata_dir = Path(metadata_dir)
        metadata_dir.mkdir(parents=True, exist_ok=True)
        (metadata_dir / "clip_finder_report.json").write_text(
            json.dumps({"windows": len(spans), "picked": len(picked), "refine": report, "selection": selection},
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (metadata_dir / "step4_titles.json").write_text(
            json.dumps(chosen, ensure_ascii=False, indent=2), encoding="utf-8")
    if not chosen:
        raise ClipFinderError("niciun clip nu a trecut de filtre")
    if log:
        log(f"AutoClip finder: {len(spans)} ferestre, {len(picked)} momente, {len(chosen)} clipuri finale.")
    return chosen
