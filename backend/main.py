"""FastAPI app: JSON API + static React frontend on 127.0.0.1:7777."""
from __future__ import annotations

import io
import json
import re
import subprocess
import time
import urllib.request
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import config, covers, jobs, media, postiz, pipeline, store, styles
from .models import CreateJob, PostizPublish, PostizSettings, ReRenderClip, UploadJobOptions

MEDIA_TYPES = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".png": "image/png", ".webm": "video/webm"}
VIDEO_UPLOAD_SUFFIXES = {".mp4", ".m4v", ".mov", ".mkv", ".webm"}
MAX_VIDEO_UPLOAD_BYTES = 1024 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    jobs.start()
    yield


app = FastAPI(title="ClipRo", version=config.VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_FFMPEG_VERSION: str | None = None


# --------------------------------------------------------------------- helpers ---

def _slug(text: str, fallback: str = "clip") -> str:
    text = re.sub(r"[^\wĂÂÎȘȚăâîșț\- ]+", "", text or "", flags=re.UNICODE)
    text = re.sub(r"\s+", "-", text).strip("-")
    return (text[:70] or fallback)


def _public_job(job: dict[str, Any] | None) -> dict[str, Any] | None:
    if not job:
        return None
    keys = (
        "id", "status", "stage", "message", "progress", "created_at", "updated_at",
        "url", "style", "clip_count", "framing", "quality", "captions", "sync_subtitles", "title", "duration",
        "clip_total", "clips", "warnings", "logs", "error", "elapsed",
    )
    return {key: job.get(key) for key in keys if key in job}


def _job_or_404(job_id: str) -> dict[str, Any]:
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Jobul nu există.")
    return job


def _ollama_models() -> list[str]:
    try:
        request = urllib.request.Request("http://127.0.0.1:11434/api/tags")
        with urllib.request.urlopen(request, timeout=0.9) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
        return [str(item.get("name")) for item in data.get("models", [])]
    except Exception:  # noqa: BLE001
        return []


def _ffmpeg_version() -> str:
    global _FFMPEG_VERSION
    if _FFMPEG_VERSION is None:
        try:
            result = subprocess.run(
                [config.FFMPEG, "-version"], capture_output=True, text=True, timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            _FFMPEG_VERSION = (result.stdout or "").splitlines()[0] if result.stdout else "FFmpeg"
        except Exception:  # noqa: BLE001
            _FFMPEG_VERSION = "FFmpeg indisponibil"
    return _FFMPEG_VERSION


def _video_stream(path: Path, request: Request, media_type: str) -> Response:
    size = path.stat().st_size
    range_header = request.headers.get("range")
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "no-cache",
        "Content-Type": media_type,
    }
    if not range_header:
        return StreamingResponse(_file_chunks(path, 0, size - 1, size), headers=headers)
    match = re.match(r"bytes=(\d*)-(\d*)", range_header)
    if not match:
        raise HTTPException(416, "Range invalid.")
    start_raw, end_raw = match.groups()
    if start_raw:
        start = int(start_raw)
        end = int(end_raw) if end_raw else size - 1
    else:
        length = int(end_raw or 0)
        start = max(0, size - length)
        end = size - 1
    end = min(end, size - 1)
    if start > end or start >= size:
        raise HTTPException(416, "Range invalid.")
    headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers["Content-Length"] = str(end - start + 1)
    return StreamingResponse(_file_chunks(path, start, end, size), status_code=206, headers=headers)


def _file_chunks(path: Path, start: int, end: int, size: int) -> Iterator[bytes]:
    with path.open("rb") as handle:
        handle.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = handle.read(min(256 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


# ------------------------------------------------------------------------ API ---

@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "version": config.VERSION}


@app.get("/api/system")
def system() -> dict[str, Any]:
    return {
        "ffmpeg": _ffmpeg_version(),
        "encoder": media.speed_note(),
        "qsv": media.qsv_available(),
        "whisper": config.WHISPER_MODEL,
        "ollama": _ollama_models(),
        "port": config.PORT,
        "version": config.VERSION,
    }


@app.get("/api/styles")
def get_styles() -> list[dict[str, Any]]:
    return styles.public()


# ---------------------------------------------------------------------- postiz ---

def _postiz_date(value: str | None, mode: str) -> str | None:
    if mode != "schedule":
        return None
    if not value:
        raise HTTPException(400, "Alege data și ora la care vrei să programezi clipul.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(400, "Data programării nu este validă.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@app.get("/api/postiz/status")
def postiz_status() -> dict[str, Any]:
    return postiz.status()


@app.get("/api/postiz/integrations")
def postiz_integrations() -> list[dict[str, Any]]:
    try:
        return postiz.integrations()
    except postiz.PostizError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/postiz/settings")
def postiz_save_settings(body: PostizSettings) -> dict[str, Any]:
    if not body.url.strip():
        raise HTTPException(400, "Pune adresa Postiz (ex. http://127.0.0.1:4007).")
    postiz.save_settings(body.url, body.api_key)
    return postiz.status()


@app.post("/api/postiz/disconnect")
def postiz_disconnect() -> dict[str, Any]:
    postiz.disconnect()
    return postiz.status()


@app.post("/api/jobs/{job_id}/clips/{clip_id}/cover")
def generate_clip_cover(job_id: str, clip_id: str) -> dict[str, Any]:
    job = _job_or_404(job_id)
    if job.get("status") != "done":
        raise HTTPException(409, "Așteaptă să se termine clipurile înainte să creezi coperțile.")
    clip = _clip_or_404(job, clip_id)
    try:
        generated = covers.generate(store.folder(job_id), clip, str(clip.get("style") or job.get("style") or "viral"))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    updated = dict(clip)
    updated.update({"cover": generated["file"], "cover_title": generated["title"], "cover_ai_model": generated["ai_model"]})
    clips = [dict(item) for item in (job.get("clips") or [])]
    for index, item in enumerate(clips):
        if str(item.get("id")) == str(clip_id):
            clips[index] = updated
            break
    store.update(job_id, clips=clips)
    store.append_log(job_id, f"Coperta AI locală a fost creată pentru clipul {clip_id}.")
    return {"ok": True, "clip": updated, "cover_url": f"/api/jobs/{job_id}/media/{generated['file']}"}


@app.post("/api/jobs/{job_id}/clips/{clip_id}/postiz")
def postiz_publish_clip(job_id: str, clip_id: str, body: PostizPublish) -> dict[str, Any]:
    job = _job_or_404(job_id)
    clip = _clip_or_404(job, clip_id)
    path = store.folder(job_id) / "output" / str(clip.get("file") or "")
    if not path.is_file():
        raise HTTPException(404, "Fișierul clipului lipsește de pe disc.")

    try:
        channels = postiz.integrations()
    except postiz.PostizError as exc:
        raise HTTPException(502, str(exc)) from exc
    integration = next((item for item in channels if str(item.get("id")) == body.integration_id), None)
    if not integration:
        raise HTTPException(400, "Canalul Postiz ales nu mai există. Reîmprospătează lista.")
    if integration.get("disabled"):
        raise HTTPException(400, "Canalul Postiz ales este dezactivat.")

    content = body.caption.strip() or str(clip.get("caption") or "").strip()
    if not content:
        content = " ".join(
            part for part in (clip.get("hook"), clip.get("description")) if part
        ).strip()
    if not content:
        content = str(clip.get("title") or "Clip")
    title = body.title.strip() or str(clip.get("title") or "").strip() or f"Clip {clip.get('index') or clip_id}"

    try:
        result = postiz.publish(
            path=path,
            upload_name=_slug(title, f"clip-{clip_id}") + ".mp4",
            integration=integration,
            mode=body.mode,
            content=content,
            title=title,
            privacy=body.privacy,
            date=_postiz_date(body.date, body.mode),
            allow_comments=body.allow_comments,
            allow_duet=body.allow_duet,
            allow_stitch=body.allow_stitch,
            made_with_ai=body.made_with_ai,
            upload_only=body.upload_only,
            tags=[str(tag) for tag in (clip.get("tags") or [])],
        )
    except postiz.PostizError as exc:
        raise HTTPException(502, str(exc)) from exc

    meta = {
        "post_id": result.get("post_id") or "",
        "integration_id": integration.get("id"),
        "integration_name": integration.get("name"),
        "platform": integration.get("platform"),
        "mode": body.mode,
        "at": time.time(),
        "url": result.get("postiz_url") or postiz.ui_url(),
    }
    clips = [dict(item) for item in (job.get("clips") or [])]
    updated_clip = dict(clip)
    for item in clips:
        if str(item.get("id")) == str(clip_id):
            item["postiz"] = meta
            updated_clip = dict(item)
    store.update(job_id, clips=clips)

    return {
        "ok": True,
        "clip": updated_clip,
        "postiz": meta,
        "media": result.get("media"),
        "settings": result.get("settings"),
        "postiz_url": meta["url"],
    }


@app.post("/api/jobs/{job_id}/clips/{clip_id}/rerender")
def rerender_clip(job_id: str, clip_id: str, body: ReRenderClip) -> dict[str, Any]:
    job = _job_or_404(job_id)
    if job.get("status") != "done":
        raise HTTPException(409, "Așteaptă să se termine procesarea înainte să schimbi stilul.")
    clip = next((c for c in job.get("clips", []) if str(c["id"]) == clip_id), None)
    if not clip:
        raise HTTPException(404, "Clipul nu există.")

    if body.style not in styles.STYLES:
        raise HTTPException(400, f"Stilul {body.style} nu există.")

    # Validate framing and quality
    if body.framing not in ["smart", "blur"]:
        raise HTTPException(400, "Framing-ul invalid. Alege 'smart' sau 'blur'.")
    if body.quality not in ["rapid", "hd"]:
        raise HTTPException(400, "Calitatea invalidă. Alege 'rapid' sau 'hd'.")

    # Rerender clip
    try:
        updated_clip = pipeline.rerender_clip(
            job_id,
            clip_id,
            body.style,
            body.framing,
            body.quality,
            subtitle_offset=body.subtitle_offset,
            hook_text=body.hook,
            hook_mode=body.hook_mode,
            log=lambda msg: store.append_log(job_id, f"[rerender] {msg}"),
            cancelled=lambda: job.get("cancelled", False)
        )
    except (pipeline.PipelineError, media.MediaError) as exc:
        raise HTTPException(500, str(exc)) from exc
    except pipeline.JobCancelled:
        raise HTTPException(400, "Jobul a fost anulat de utilizator.")

    return {
        "ok": True,
        "clip": updated_clip,
        "message": f"Clipul {clip_id} a fost re-randat cu stilul {body.style} și hook-ul actualizat."
    }


@app.post("/api/jobs")
def create_job(body: CreateJob) -> dict[str, Any]:
    url = body.url.strip()
    if not media.source_platform(url):
        raise HTTPException(
            400,
            "Pune un link video YouTube, Instagram sau Facebook public, ori alege un fișier video.",
        )
    if body.style not in styles.STYLES:
        raise HTTPException(400, "Stilul ales nu există.")
    job = store.create({
        "url": url,
        "style": body.style,
        "clip_count": body.clip_count,
        "framing": body.framing,
        "quality": body.quality,
        "captions": body.captions,
        "sync_subtitles": body.sync_subtitles,
        "title": "",
        "duration": 0,
        "clip_total": 0,
    })
    jobs.enqueue(job["id"])
    return _public_job(job) or job


@app.post("/api/jobs/upload")
async def create_upload_job(
    file: UploadFile = File(...),
    style: str = Form("viral"),
    clip_count: int = Form(5),
    framing: str = Form("smart"),
    quality: str = Form("hd"),
) -> dict[str, Any]:
    original_name = (file.filename or "video.mp4").replace("\\", "/").split("/")[-1]
    suffix = Path(original_name).suffix.lower()
    if suffix not in VIDEO_UPLOAD_SUFFIXES:
        await file.close()
        raise HTTPException(400, "Alege un video MP4, M4V, MOV, MKV sau WebM.")
    if style not in styles.STYLES:
        await file.close()
        raise HTTPException(400, "Stilul ales nu există.")
    try:
        options = UploadJobOptions.model_validate({
            "style": style,
            "clip_count": clip_count,
            "framing": framing,
            "quality": quality,
        })
    except Exception as error:
        await file.close()
        raise HTTPException(400, "Setările clipului nu sunt valide.") from error

    title = re.sub(r"\s+", " ", Path(original_name).stem).strip()[:120] or "Video încărcat"
    source_rel = f"raw/source{suffix}"
    job = store.create({
        "url": f"upload://{title}",
        "source_file": source_rel,
        "style": options.style,
        "clip_count": options.clip_count,
        "framing": options.framing,
        "quality": options.quality,
        "captions": "whisper",
        "sync_subtitles": False,
        "title": title,
        "duration": 0,
        "clip_total": 0,
    })
    target = store.folder(job["id"]) / source_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with target.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_VIDEO_UPLOAD_BYTES:
                    raise HTTPException(413, "Video-ul depășește limita de 1 GB.")
                output.write(chunk)
        if size == 0:
            raise HTTPException(400, "Fișierul video este gol.")
    except HTTPException:
        store.delete(job["id"])
        raise
    except OSError as error:
        store.delete(job["id"])
        raise HTTPException(507, "Nu mai este suficient spațiu pentru încărcarea video-ului.") from error
    except Exception as error:  # noqa: BLE001
        store.delete(job["id"])
        raise HTTPException(400, "Încărcarea video-ului a fost întreruptă. Încearcă din nou.") from error
    finally:
        await file.close()

    jobs.enqueue(job["id"])
    return _public_job(job) or job


@app.get("/api/jobs")
def list_jobs(limit: int = 30) -> list[dict[str, Any]]:
    limit = max(1, min(100, limit))
    out = []
    for job in store.list_jobs(limit=limit):
        item = _public_job(job) or {}
        item["logs"] = (job.get("logs") or [])[-4:]
        out.append(item)
    return out


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    job = _job_or_404(job_id)
    return _public_job(job) or job


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, Any]:
    _job_or_404(job_id)
    ok = jobs.cancel(job_id)
    return {"ok": ok}


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str) -> dict[str, Any]:
    _job_or_404(job_id)
    jobs.cancel(job_id)
    removed = store.delete(job_id)
    return {"ok": removed}


def _clip_or_404(job: dict[str, Any], clip_id: str) -> dict[str, Any]:
    for clip in job.get("clips") or []:
        if str(clip.get("id")) == str(clip_id):
            return clip
    raise HTTPException(404, "Clipul nu există.")


@app.get("/api/jobs/{job_id}/media/{name}")
def media_file(job_id: str, name: str, request: Request) -> Response:
    job = _job_or_404(job_id)
    if not re.fullmatch(r"(?:clip_\d{2}|cover_\d{2})\.(mp4|jpg|png|webm)", name):
        raise HTTPException(404, "Fișier inexistent.")
    path = store.folder(job["id"]) / "output" / name
    if not path.is_file():
        raise HTTPException(404, "Fișier inexistent.")
    media_type = MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
    return _video_stream(path, request, media_type)


@app.get("/api/jobs/{job_id}/clips/{clip_id}")
def download_clip(job_id: str, clip_id: str) -> FileResponse:
    job = _job_or_404(job_id)
    clip = _clip_or_404(job, clip_id)
    path = store.folder(job_id) / "output" / str(clip.get("file") or "")
    if not path.is_file():
        raise HTTPException(404, "Fișierul clipului lipsește.")
    filename = _slug(clip.get("title") or f"clip-{clip_id}") + ".mp4"
    return FileResponse(path, media_type="video/mp4", filename=filename)


@app.get("/api/jobs/{job_id}/captions")
def download_captions(job_id: str) -> Response:
    job = _job_or_404(job_id)
    lines = []
    for clip in job.get("clips") or []:
        lines.append(f"=== {clip.get('title') or 'Clip'} ===")
        lines.append(clip.get("caption") or "")
        lines.append("")
    return Response(
        "\n".join(lines).strip() + "\n",
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="clipro-captions-{job_id}.txt"'},
    )


@app.get("/api/jobs/{job_id}/zip")
def download_zip(job_id: str) -> FileResponse:
    job = _job_or_404(job_id)
    folder = store.folder(job_id) / "output"
    if not folder.is_dir():
        raise HTTPException(404, "Jobul nu are fișiere.")
    archive = folder / "clipro.zip"
    if not archive.is_file() or archive.stat().st_mtime < max(
        (p.stat().st_mtime for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {".mp4", ".jpg", ".png"}), default=0
    ):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED, allowZip64=True) as bundle:
            captions = []
            for clip in job.get("clips") or []:
                video = folder / str(clip.get("file") or "")
                if video.is_file():
                    bundle.write(video, arcname=_slug(clip.get("title") or video.stem) + ".mp4")
                thumb = folder / str(clip.get("thumb") or "")
                if thumb.is_file():
                    bundle.write(thumb, arcname="poze/" + thumb.name)
                cover = folder / str(clip.get("cover") or "")
                if cover.is_file():
                    bundle.write(cover, arcname="coperte/" + cover.name)
                if clip.get("caption"):
                    captions.append(f"{clip.get('title')}\n\n{clip.get('caption')}\n")
            bundle.writestr("descrieri.txt", "\n\n".join(captions))
        archive.write_bytes(buffer.getvalue())
    return FileResponse(archive, media_type="application/zip", filename=f"clipro-{job_id}.zip")


@app.get("/api/browse")
def browse_default() -> dict[str, Any]:
    return {"jobs": len(store.list_jobs(limit=100))}


# --------------------------------------------------------------- static assets ---

DIST = config.FRONTEND_DIST
if DIST.is_dir():
    assets_dir = DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")


@app.get("/{path:path}")
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Endpoint inexistent.")
    if DIST.is_dir():
        candidate = (DIST / path).resolve()
        if path and candidate.is_file() and DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        index = DIST / "index.html"
        if index.is_file():
            return FileResponse(index, media_type="text/html")
    return JSONResponse(
        {"detail": "Frontend-ul nu este construit. Rulează `npm run build` în folderul frontend."},
        status_code=503,
    )
