"""Job pipeline: download -> transcript -> AutoClip selection -> render."""
from __future__ import annotations

import json
import re
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from . import config, llm, media, store, styles, subtitles
from .autoclip import fallback, finder
from .subtitles import Segment


class JobCancelled(RuntimeError):
    pass


class PipelineError(RuntimeError):
    pass


STAGE_LABELS = {
    "queued": "În coadă",
    "download": "Descărcare",
    "transcribe": "Transcriere",
    "translate": "Traducere",
    "select": "Alegerea momentelor",
    "render": "Randare",
    "done": "Gata",
    "error": "Eroare",
    "cancelled": "Anulat",
}


def run_job(job_id: str, cancelled: threading.Event) -> None:
    job = store.get(job_id)
    if not job:
        return
    folder = store.folder(job_id)
    raw = folder / "raw"
    work = folder / "work"
    output = folder / "output"
    for path in (raw, work, output):
        path.mkdir(parents=True, exist_ok=True)

    state = {"stage": "download", "progress": 0.0}
    started = time.time()

    def is_cancelled() -> bool:
        return cancelled.is_set()

    def check() -> None:
        if cancelled.is_set():
            raise JobCancelled("anulat")

    def log(message: str, *, progress: float | None = None, stage: str | None = None) -> None:
        current = store.get(job_id) or {}
        logs = list(current.get("logs") or [])
        logs.append(f"[{time.strftime('%H:%M:%S')}] {message}")
        fields: dict[str, Any] = {"logs": logs[-220:], "message": message}
        if stage:
            state["stage"] = stage
            fields["stage"] = stage
        if progress is not None:
            state["progress"] = max(0.0, min(100.0, progress))
            fields["progress"] = round(state["progress"], 1)
        store.update(job_id, **fields)
        store.append_log(job_id, message)

    def stage(name: str, message: str, progress: float | None = None) -> None:
        log(message, stage=name, progress=progress)

    try:
        style = styles.get(job.get("style"))
        clip_count = int(job.get("clip_count") or 5)
        quality = str(job.get("quality") or "hd")
        framing = str(job.get("framing") or "smart")
        url = str(job.get("url") or "")

        store.update(job_id, status="running", stage="download", message="Pornesc descărcarea…", progress=1)
        stage("download", "Pregătesc descărcarea video…", 1)
        check()

        def download_progress(ratio: float) -> None:
            log(f"Descărcare… {int(ratio * 100)}%", progress=1 + ratio * 17)

        source_rel = str(job.get("source_file") or "")
        if source_rel:
            source = folder / source_rel
            if not source.is_file():
                raise PipelineError("Fișierul încărcat nu mai există. Încarcă video-ul din nou.")
            downloaded = {"path": source, "info": {}, "title": job.get("title") or "Video încărcat"}
            log("Procesez video-ul încărcat din telefon.", progress=18)
        else:
            downloaded = media.download(
                url, raw, quality,
                progress=download_progress,
                log=lambda message: log(message),
                cancelled=is_cancelled,
            )
            source = downloaded["path"]
        check()
        meta = media.probe(source)
        duration = float(meta.get("duration") or downloaded.get("duration") or 0)
        if duration <= 1:
            raise PipelineError("Nu am putut citi durata videoclipului.")
        title = downloaded.get("title") or "Video"
        store.update(job_id, title=title, duration=round(duration, 1), source=source.name, meta=meta)
        log(f"Video: „{title}” — {int(duration // 60)}:{int(duration % 60):02d}, "
            f"{meta.get('width')}x{meta.get('height')}.")

        # ------------------------------------------------------------ transcript
        captions_mode = str(job.get("captions") or "auto")
        if captions_mode not in {"auto", "source", "whisper"}:
            captions_mode = "auto"
        intro = {
            "auto": "Caut subtitrări existente…",
            "source": "Iau subtitrarea disponibilă de pe platformă…",
            "whisper": "Pregătesc transcrierea audio locală…",
        }[captions_mode]
        stage("transcribe", intro, 20)
        transcript = (
            None
            if captions_mode == "whisper"
            else subtitles.fetch_source_captions(
                downloaded.get("info") or {}, raw, log=log, mode=captions_mode,
            )
        )
        if transcript is None:
            if captions_mode == "source":
                raise PipelineError(
                    "Acest video nu are subtitrări disponibile pe platformă. Alege „Automat” sau „Whisper local” "
                    "și încearcă din nou."
                )
            check()

            def whisper_progress(ratio: float) -> None:
                log(f"Whisper… {int(ratio * 100)}%", progress=20 + ratio * 20)

            transcript = subtitles.transcribe(
                source, log=log, progress=whisper_progress, cancelled=is_cancelled,
            )
        check()
        segments: list[Segment] = transcript.segments
        source_segments: list[Segment] = list(segments)
        if not segments:
            raise PipelineError("Nu am găsit text în video.")
        if not subtitles._is_romanian(transcript.language):
            stage("translate", f"Traduc subtitrarea ({transcript.language or 'necunoscută'}) în română…", 42)
            translated = subtitles.translate_ro(segments, transcript.language, log=log, cancelled=is_cancelled)
            if all(a.text == b.text for a, b in zip(segments, translated)):
                store.update(job_id, warnings=[*(store.get(job_id) or {}).get("warnings", []),
                                               "Traducerea automată nu a răspuns; o parte din text poate rămâne în limba originală."])
            segments = translated
            transcript.translated = True
        check()
        srt_path = subtitles.write_transcript(segments, work / "transcript.srt")
        entries = subtitles.to_entries(segments)
        if len(entries) < 3:
            raise PipelineError("Transcrierea e prea scurtă pentru a alege momente.")

        # ---------------------------------------------------------- clip finding
        stage("select", "AutoClip alege cele mai bune momente…", 48)

        def call(prompt: str, payload: dict[str, Any]) -> Any:
            user = str(payload.get("rows") or "")
            messages = [
                {"role": "system", "content": prompt},
                {"role": "user", "content": user} if user else {"role": "user", "content": "Analizează transcriptul."},
            ]
            return llm.chat_json(messages, max_tokens=2000, temperature=0.4)

        raw_clips: list[dict[str, Any]] = []
        try:
            raw_clips = finder.find_clips(
                entries, call,
                clip_count=clip_count,
                threshold=0.45,
                metadata_dir=work / "metadata",
                log=log,
            )
        except Exception as error:  # noqa: BLE001
            log(f"Selectorul AutoClip a eșuat ({type(error).__name__}: {str(error)[:180]}). Trec pe fallback local.")
            raw_clips = fallback.pick_local(entries, clip_count=clip_count, log=log)

        if not raw_clips:
            raise PipelineError("Nu am găsit niciun moment potrivit în acest video.")

        clips = _normalize(raw_clips, duration, clip_count)
        if not clips:
            raise PipelineError("Momentele găsite sunt prea scurte. Încearcă alt video.")
        store.update(job_id, clip_total=len(clips))
        log(f"Am ales {len(clips)} momente pentru editare.")

        if job.get("sync_subtitles", True) and transcript.source.startswith(("youtube", "platform")):
            check()
            stage("transcribe", "Sincronizez subtitrările sursei cu audio…", 54)
            windows = [(float(c["start"]), float(c["end"])) for c in clips]
            try:
                audio_transcript = subtitles.transcribe_windows(source, windows, log=log, cancelled=is_cancelled)
                check()
                if transcript.language and audio_transcript.language and transcript.language[:2].lower() != audio_transcript.language[:2].lower():
                    log(f"Audio detectat ca {audio_transcript.language}, subtitrarea este {transcript.language}; verific potrivirea textului.")
                segments = subtitles.sync_segments_to_audio(
                    source_segments, segments, audio_transcript.segments, windows, log=log,
                )
                subtitles.write_transcript(segments, work / "transcript.srt")
                log("Timpii subtitrărilor au fost sincronizați cu audio.")
            except Exception as error:  # noqa: BLE001
                check()
                log(f"Sincronizarea automată nu a reușit ({type(error).__name__}: {str(error)[:150]}). Păstrez timpii subtitrării sursă.")

        # A finder can return a placeholder title ("Clip 1") with otherwise
        # complete metadata. Enrich those clips too, then guarantee a useful
        # transcript-derived title if the free LLM is unavailable or generic.
        if any(
            _is_placeholder_title(clip.get("title"))
            or not clip.get("description")
            or len(clip.get("tags") or []) < 2
            for clip in clips
        ):
            clips = _enrich(clips, segments, log=log)
        clips = _ensure_clip_titles(clips, segments)
        check()

        # -------------------------------------------------------------- render
        stage("render", "Randez clipurile verticale…", 58)
        style_info = style
        public_clips: list[dict[str, Any]] = []
        total = len(clips)
        for index, clip in enumerate(clips, 1):
            check()
            clip_id = f"{index:02d}"
            video_name = f"clip_{clip_id}.mp4"
            thumb_name = f"clip_{clip_id}.jpg"
            ass_path = work / f"clip_{clip_id}.ass"
            hook = clip.get("hook") or clip.get("title") or ""
            subtitles.build_ass(
                segments, clip["start"], clip["end"], style_info,
                ass_path, hook=hook, title=clip.get("title") or "", hook_mode="bold",
            )
            base = 58 + (index - 1) / total * 41
            log(f"Clipul {index}/{total}: „{clip.get('title', '')[:60]}”", progress=base)
            try:
                media.render_clip(
                    media.RenderRequest(
                        source=source,
                        start=clip["start"],
                        end=clip["end"],
                        out=output / video_name,
                        ass=ass_path,
                        style=style_info,
                        framing=framing,
                        quality=quality,
                        work_dir=work,
                        meta=meta,
                    ),
                    log=log,
                    cancelled=is_cancelled,
                )
            except media.Cancelled:
                raise JobCancelled("anulat") from None
            thumb_at = min(1.2, max(0.2, (clip["end"] - clip["start"]) / 3))
            media.make_thumb(output / video_name, output / thumb_name, thumb_at)
            check()

            caption_lines = [clip.get("title") or ""]
            if clip.get("hook") and clip["hook"] != clip.get("title"):
                caption_lines.append(clip["hook"])
            if clip.get("description"):
                caption_lines.append(clip["description"])
            clean_tags = [
                re.sub(r"[^\wĂÂÎȘȚăâîșț]", "", str(tag)).strip()
                for tag in (clip.get("tags") or [])
            ]
            tags = " ".join(f"#{tag}" for tag in clean_tags if tag)
            if tags:
                caption_lines.append(tags)
            item = {
                "id": clip_id,
                "index": index,
                "title": clip.get("title") or f"Clip {index}",
                "hook": clip.get("hook") or "",
                "hook_mode": "bold",
                "description": clip.get("description") or "",
                "tags": list(clip.get("tags") or []),
                "start": round(clip["start"], 2),
                "end": round(clip["end"], 2),
                "duration": round(clip["end"] - clip["start"], 2),
                "score": float(clip.get("final_score") or 0),
                "style": style_info.id,
                "framing": framing,
                "quality": quality,
                "file": video_name,
                "thumb": thumb_name,
                "caption": "\n\n".join(line for line in caption_lines if line).strip(),
            }
            public_clips.append(item)
            store.update(job_id, clips=list(public_clips), progress=round(base + 41 / total, 1))
            log(f"Clipul {index}/{total} e gata ({item['duration']}s).",
                progress=58 + index / total * 41)

        elapsed = time.time() - started
        noun = "clip" if len(public_clips) == 1 else "clipuri"
        store.update(
            job_id,
            status="done",
            stage="done",
            message=f"Gata — {len(public_clips)} {noun} în {int(elapsed // 60)}:{int(elapsed % 60):02d}.",
            progress=100,
            clips=public_clips,
            elapsed=round(elapsed, 1),
        )
        store.append_log(job_id, f"Finalizat în {elapsed:.1f}s")

    except (JobCancelled, media.Cancelled):
        store.update(job_id, status="cancelled", stage="cancelled", message="Anulat.", progress=0)
        store.append_log(job_id, "Job anulat de utilizator.")
    except Exception as error:  # noqa: BLE001
        if cancelled.is_set():
            store.update(job_id, status="cancelled", stage="cancelled", message="Anulat.", progress=0)
            store.append_log(job_id, "Job anulat de utilizator.")
            return
        message = str(error) or type(error).__name__
        store.update(job_id, status="error", stage="error", message=message[:400], error=message[:1200])
        store.append_log(job_id, f"EROARE: {message}")
        store.append_log(job_id, traceback.format_exc()[-2000:])


def _normalize(raw_clips: list[dict[str, Any]], duration: float, clip_count: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: list[tuple[float, float]] = []
    for clip in raw_clips:
        try:
            start = float(subtitles._clock_seconds(str(clip.get("start_time", ""))))
            end = float(subtitles._clock_seconds(str(clip.get("end_time", ""))))
        except (TypeError, ValueError):
            continue
        start = max(0.0, min(start, duration - 3))
        end = max(start + 3, min(end, duration))
        if end - start < 6:
            continue
        if any(min(end, other_end) - max(start, other_start) > 0.6 * min(end - start, other_end - other_start)
               for other_start, other_end in seen):
            continue
        seen.append((start, end))
        item = dict(clip)
        item["start"], item["end"] = start, end
        out.append(item)
        if len(out) >= clip_count:
            break
    return out


def _is_placeholder_title(value: Any) -> bool:
    normalized = re.sub(r"[^\w]+", " ", str(value or "").casefold(), flags=re.UNICODE).strip()
    return not normalized or bool(re.fullmatch(r"(?:clip|video|moment|short|titlu|untitled)(?:\s+\d+)?", normalized))


def _ensure_clip_titles(clips: list[dict[str, Any]], segments: list[Segment]) -> list[dict[str, Any]]:
    for index, clip in enumerate(clips, 1):
        if _is_placeholder_title(clip.get("title")):
            # Prefer a meaningful hook from the finder, then derive a short
            # title from the actual words spoken during this clip.
            source = str(clip.get("hook") or "").strip()
            if _is_placeholder_title(source):
                source = subtitles.clip_text(segments, float(clip["start"]), float(clip["end"]), 320)
            source = re.sub(r"\s+", " ", source).strip(" \t\r\n\"'„“”«»-–—")
            first_sentence = re.split(r"(?<=[.!?])\s+", source, maxsplit=1)[0].strip()
            words = first_sentence.split()
            title = " ".join(words[:9]).strip(" ,;:-")
            if len(title) > 55:
                shortened = title[:52].rsplit(" ", 1)[0].rstrip(" ,;:-")
                title = (shortened or title[:52].rstrip()) + "…"
            if _is_placeholder_title(title) or not title:
                title = "Moment relevant"
            clip["title"] = title[0].upper() + title[1:] if title else f"Moment {index}"
        if _is_placeholder_title(clip.get("hook")):
            clip["hook"] = clip["title"]
    return clips


def rerender_clip(
    job_id: str,
    clip_id: str,
    style: str,
    framing: str,
    quality: str,
    log: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    subtitle_offset: float = 0.0,
    hook_text: str | None = None,
    hook_mode: str = "bold",
) -> dict[str, Any]:
    job = store.get(job_id)
    if not job:
        raise PipelineError(f"Jobul {job_id} nu există.")

    job_folder = store.folder(job_id)
    clip = next((c for c in job.get("clips", []) if str(c["id"]) == clip_id), None)
    if not clip:
        raise PipelineError(f"Clipul {clip_id} nu există în jobul {job_id}.")

    if cancelled and cancelled():
        raise PipelineError("anulat")

    source_files = [
        path for path in (job_folder / "raw").glob("source.*")
        if path.is_file() and path.suffix.lower() in media.VIDEO_EXTS
    ]
    if not source_files:
        raise PipelineError("Fișierul video sursă nu există; clipul nu poate fi re-randat.")
    source_path = max(source_files, key=lambda path: path.stat().st_size)

    transcript_path = job_folder / "work" / "transcript.srt"
    if not transcript_path.is_file():
        raise PipelineError(f"Fișierul transcript {transcript_path} nu există.")

    style_obj = styles.get(style)
    if not style_obj:
        raise PipelineError(f"Stilul {style} nu există.")

    if log:
        log(f"Re-randez clipul {clip_id} cu stilul {style}…")

    # Parse transcript segments
    segments = subtitles.read_transcript(transcript_path)

    clip_start = clip["start"]
    clip_end = clip["end"]

    def l(message: str) -> None:
        if log:
            log(message)

    l("Transcriere parsată.")

    # Build ASS with new style
    ass_path = job_folder / "work" / f"clip_{clip_id}.ass"
    title = clip.get("title") or ""
    hook = str(hook_text if hook_text is not None else (clip.get("hook") or title)).strip()[:60]
    if not hook:
        hook = title
    hook_mode = hook_mode if hook_mode in {"bold", "classic", "off"} else "bold"

    subtitles.build_ass(
        segments,
        clip_start,
        clip_end,
        style_obj,
        ass_path,
        hook=hook,
        title=title,
        subtitle_offset=subtitle_offset,
        hook_mode=hook_mode,
    )

    l("Fisierul de titluri generat.")

    if cancelled and cancelled():
        raise PipelineError("anulat")

    video_name = f"clip_{clip_id}.mp4"
    thumb_name = f"clip_{clip_id}.jpg"

    media.render_clip(
        media.RenderRequest(
            source=source_path,
            start=clip_start,
            end=clip_end,
            out=job_folder / "output" / video_name,
            ass=ass_path,
            style=style_obj,
            framing=framing,
            quality=quality,
            work_dir=job_folder / "work",
            meta=job.get("meta") or media.probe(source_path),
        ),
        log=l,
        cancelled=cancelled or (lambda: False),
    )

    thumb_at = min(1.2, max(0.2, (clip_end - clip_start) / 3))
    media.make_thumb(
        job_folder / "output" / video_name,
        job_folder / "output" / thumb_name,
        thumb_at,
    )

    l("Thumbnail generat.")

    # Build caption lines for metadata
    caption_lines = [title]
    if hook and hook != title:
        caption_lines.append(hook)
    clip_desc = clip.get("description") or ""
    if clip_desc:
        caption_lines.append(clip_desc)
    clean_tags = [
        re.sub(r"[^\wĂÂÎȘȚăâîșț]", "", str(tag)).strip()
        for tag in (clip.get("tags") or [])
    ]
    tags_str = " ".join(f"#{tag}" for tag in clean_tags if tag)
    if tags_str:
        caption_lines.append(tags_str)

    updated_clip = dict(clip)
    updated_clip.update({
        "style": style,
        "framing": framing,
        "quality": quality,
        "subtitle_offset": max(-10.0, min(10.0, float(subtitle_offset))),
        "title": title,
        "hook": hook,
        "hook_mode": hook_mode,
        "description": clip_desc,
        "tags": list(clip.get("tags") or []),
        "caption": "\n\n".join(line for line in caption_lines if line).strip(),
        "file": video_name,
        "thumb": thumb_name,
    })

    # Replace clip in job
    clips = list(job.get("clips") or [])
    for i, c in enumerate(clips):
        if str(c.get("id")) == clip_id:
            clips[i] = updated_clip
            break
    else:
        clips.append(updated_clip)

    store.update(job_id, clips=clips)
    if log:
        log(f"Clipul {clip_id} re-randat cu stilul {style}.")

    return updated_clip


def _enrich(clips: list[dict[str, Any]], segments: list[Segment], log: Callable[..., None]) -> list[dict[str, Any]]:
    """Fill title/hook/description/tags in Romanian with one LLM call."""
    excerpts = []
    for index, clip in enumerate(clips, 1):
        excerpt = subtitles.clip_text(segments, clip["start"], clip["end"], 320)
        excerpts.append({"id": index, "title": clip.get("title", ""), "text": excerpt})
    prompt = (
        "Ești editor de social media român. Pentru fiecare clip de mai jos scrie, în română, "
        "un titlu de max 55 caractere, un hook de max 28 caractere (2-5 cuvinte), curios dar fidel "
        "replicii și fără clișee sau promisiuni inventate, o descriere de max 170 caractere "
        "și 3-5 tag-uri fără #. Răspunde DOAR cu JSON: "
        '{"clips":[{"id":1,"title":"...","hook":"...","description":"...","tags":["..."]}]}. '
        "Nu inventa fapte care nu apar în text."
    )
    try:
        data = llm.chat_json(
            [
                {"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(excerpts, ensure_ascii=False)},
            ],
            max_tokens=1600,
            temperature=0.5,
        )
        items = data.get("clips") if isinstance(data, dict) else data
        by_id = {int(item.get("id")): item for item in items or [] if isinstance(item, dict) and item.get("id")}
        for index, clip in enumerate(clips, 1):
            item = by_id.get(index)
            if not item:
                continue
            clip["title"] = str(item.get("title") or clip.get("title"))[:70]
            clip["hook"] = str(item.get("hook") or clip.get("hook"))[:60]
            clip["description"] = str(item.get("description") or clip.get("description"))[:240]
            tags = item.get("tags")
            if isinstance(tags, list) and tags:
                clip["tags"] = [str(tag).lstrip("#") for tag in tags][:5]
        log("Titluri și descrieri generate în română.")
    except Exception as error:  # noqa: BLE001
        log(f"Îmbogățirea titlurilor a eșuat ({type(error).__name__}); păstrez varianta locală.")
    return clips
