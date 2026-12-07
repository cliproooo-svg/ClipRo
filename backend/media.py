"""Download, probe, frame analysis and FFmpeg rendering."""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from . import config
from .styles import Style

VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".m4v"}

_PLATFORM_HOSTS = {
    "youtube": {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "www.youtu.be"},
    "instagram": {"instagram.com", "www.instagram.com", "m.instagram.com"},
    "facebook": {"facebook.com", "www.facebook.com", "m.facebook.com", "web.facebook.com", "fb.watch", "www.fb.watch"},
}


def source_platform(url: str) -> str | None:
    """Return the supported source name, rejecting lookalike or unsafe URLs."""
    try:
        parsed = urlsplit(url.strip())
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme.lower() not in {"http", "https"} or not host:
        return None
    if parsed.username is not None or parsed.password is not None or port not in {None, 80, 443}:
        return None
    for platform, hosts in _PLATFORM_HOSTS.items():
        if host in hosts:
            return platform
    return None


class MediaError(RuntimeError):
    pass


class Cancelled(MediaError):
    pass


# ------------------------------------------------------------------- ffmpeg/io ---

_FFMPEG_LOCK = threading.Lock()
_qsv: bool | None = None


def _run(args: list[str], *, cwd: Path | None = None, timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def qsv_available() -> bool:
    global _qsv
    if _qsv is not None:
        return _qsv
    with _FFMPEG_LOCK:
        if _qsv is not None:
            return _qsv
        try:
            result = _run([
                config.FFMPEG, "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.2:r=10",
                "-c:v", "h264_qsv", "-f", "null", "-",
            ], timeout=25)
            _qsv = result.returncode == 0
        except Exception:  # noqa: BLE001
            _qsv = False
    return _qsv


def probe(path: Path) -> dict[str, Any]:
    result = _run([
        config.FFPROBE, "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ])
    if result.returncode != 0:
        raise MediaError((result.stderr or "ffprobe a eșuat").strip()[:500])
    data = json.loads(result.stdout or "{}")
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    width = int(video.get("width") or 0)
    height = int(video.get("height") or 0)
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    fps = 30.0
    rate = str(video.get("avg_frame_rate") or video.get("r_frame_rate") or "30/1")
    if "/" in rate:
        num, _, den = rate.partition("/")
        try:
            if float(den):
                fps = float(num) / float(den)
        except ValueError:
            pass
    rotation = 0
    for side in video.get("side_data_list") or []:
        if "rotation" in side:
            try:
                rotation = int(float(side["rotation"]))
            except (TypeError, ValueError):
                pass
    if abs(rotation) % 180 == 90:
        width, height = height, width
    return {
        "width": width, "height": height, "duration": duration,
        "fps": 30.0 if not fps or fps > 120 else fps, "audio": audio,
        "codec": video.get("codec_name", ""),
    }


def _even(value: float) -> int:
    number = int(round(value))
    return max(2, number - number % 2)


# --------------------------------------------------------------------- download ---

class _YtLogger:
    def __init__(self, log: Callable[[str], None] | None):
        self.log = log

    def debug(self, message: str) -> None:
        pass

    def info(self, message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        if self.log and "subtitle" not in message.lower():
            self.log(message[:200])

    def error(self, message: str) -> None:
        if self.log:
            self.log(message[:200])


def _friendly_download_error(message: str) -> str:
    lowered = message.lower()
    if "private" in lowered:
        return "Videoclipul este privat."
    if "unavailable" in lowered or "removed" in lowered:
        return "Videoclipul nu mai este disponibil."
    if "age" in lowered and ("restrict" in lowered or "confirm" in lowered):
        return "Videoclipul are restricție de vârstă; YouTube cere autentificare."
    if "live" in lowered:
        return "Transmisiunile live nu pot fi descărcate."
    if "sign in to confirm" in lowered or "confirm you’re not a bot" in lowered or "confirm you're not a bot" in lowered:
        return "YouTube blochează descărcarea din acest server cloud (verificare anti-automatizare). Încarcă fișierul video din telefon ca să continui."
    if "sign in" in lowered or "bot" in lowered or "cookies" in lowered:
        return "YouTube cere autentificare pentru acest video. Încarcă un fișier video pe care ai dreptul să-l folosești."
    if "timed out" in lowered or "connection" in lowered or "resolve" in lowered:
        return "Conexiunea la YouTube a eșuat. Verifică internetul."
    if "ffmpeg" in lowered:
        return "FFmpeg nu a putut procesa descărcarea."
    return "Descărcarea a eșuat. Verifică linkul și încearcă din nou."


def _friendly_platform_error(message: str, platform: str) -> str:
    lowered = message.lower()
    if platform in {"instagram", "facebook"}:
        site = "Instagram" if platform == "instagram" else "Facebook"
        if any(marker in lowered for marker in ("login", "log in", "sign in", "checkpoint", "challenge", "cookies", "private")):
            return (
                f"{site} cere autentificare sau nu permite preluarea acestui video. "
                "Încearcă un link public ori încarcă fișierul video pe care ai dreptul să-l folosești."
            )
        if any(marker in lowered for marker in ("timed out", "connection", "resolve", "ffmpeg")):
            return _friendly_download_error(message)
        return (
            f"Nu am putut prelua clipul de pe {site}. Linkul poate fi privat, poate duce la o pagină fără video "
            "sau formatul poate să nu fie acceptat. Încearcă un link public de Reel/video ori încarcă fișierul video."
        )
    return _friendly_download_error(message)


def download(url: str, raw_dir: Path, quality: str,
             progress: Callable[[float], None] | None = None,
             log: Callable[[str], None] | None = None,
             cancelled: Callable[[], bool] | None = None) -> dict[str, Any]:
    try:
        import yt_dlp
    except ImportError as error:  # pragma: no cover
        raise MediaError("yt-dlp nu este instalat") from error

    platform = source_platform(url)
    if not platform:
        raise MediaError("Folosește un link YouTube, Instagram sau Facebook valid, ori încarcă un fișier video.")

    raw_dir.mkdir(parents=True, exist_ok=True)
    height = 720 if quality == "rapid" else 1080
    last = [0.0]

    def hook(data: dict[str, Any]) -> None:
        if cancelled and cancelled():
            raise Cancelled("anulat")
        if data.get("status") == "downloading" and progress:
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            done = data.get("downloaded_bytes") or 0
            if total:
                ratio = min(0.995, done / total)
                now = time.monotonic()
                if now - last[0] > 0.6:
                    last[0] = now
                    progress(ratio)
        elif data.get("status") == "finished" and progress:
            progress(1.0)

    options = {
        # H.264 decodes several times faster than AV1 on a 4-core laptop and
        # keeps the rest of the pipeline (face framing + render) quick.
        "format": (
            f"bv*[height<={height}][vcodec^=avc1][ext=mp4]+ba[ext=m4a]/"
            f"bv*[height<={height}][vcodec^=avc1]+ba/"
            f"bv*[height<={height}][vcodec^=vp9]+ba/"
            f"bv*[height<={height}]+ba/b[height<={height}]/b"
        ),
        "format_sort": [f"res:{height}", "ext:mp4:m4a"],
        "outtmpl": str(raw_dir / "source.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "logger": _YtLogger(log),
        "progress_hooks": [hook],
        "retries": 3,
        "fragment_retries": 3,
        "concurrent_fragment_downloads": 4,
        "socket_timeout": 30,
        "ffmpeg_location": config.FFMPEG_DIR or None,
        "overwrites": True,
    }
    if log:
        labels = {"youtube": "YouTube", "instagram": "Instagram", "facebook": "Facebook"}
        log(f"Descarc video de pe {labels[platform]} (max {height}p)…")
    if config.NODE:
        options["js_runtimes"] = {"node": {"path": config.NODE}}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
    except Cancelled:
        raise
    except Exception as error:  # noqa: BLE001
        if cancelled and cancelled():
            raise Cancelled("anulat") from error
        message = str(error)
        if log:
            log(f"yt-dlp: {message[:300]}")
        raise MediaError(_friendly_platform_error(message, platform)) from error

    if isinstance(info, dict) and info.get("entries"):
        entries = [entry for entry in info["entries"] if entry]
        info = entries[0] if entries else info

    files = [p for p in raw_dir.glob("source.*") if p.suffix.lower() in VIDEO_EXTS and p.is_file()]
    if not files:
        raise MediaError("Descărcarea s-a terminat, dar fișierul video lipsește.")
    path = max(files, key=lambda p: p.stat().st_size)
    if log:
        log(f"Descărcat: {path.name} ({path.stat().st_size / 1024 / 1024:.0f} MB)")
    return {
        "path": path,
        "title": str(info.get("title") or "Video"),
        "duration": float(info.get("duration") or 0),
        "id": str(info.get("id") or ""),
        "uploader": str(info.get("uploader") or ""),
        "info": info,
    }


# ------------------------------------------------------------------- analysis ---

def detect_center_x(path: Path, start: float, end: float, samples: int = 3) -> float:
    """Face-aware horizontal focus point (0-1) for a 9:16 crop.

    Frames are pulled with FFmpeg's keyframe-only fast seek: decoding random
    frames with OpenCV on a long GOP costs seconds per frame, while this costs
    ~0.3 s per sample and the exact frame does not matter for framing.
    """
    try:
        import cv2
    except ImportError:  # pragma: no cover
        return 0.5
    import shutil
    import tempfile

    cache = config.DATA / "tmp"
    cache.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="faces_", dir=cache))
    centers: list[float] = []
    weights: list[float] = []
    try:
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        span = max(1.0, end - start)
        for index in range(max(1, samples)):
            moment = start + span * (index + 0.5) / samples
            frame_path = folder / f"frame_{index}.jpg"
            result = _run([
                config.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin",
                "-skip_frame", "nokey", "-ss", f"{moment:.3f}", "-i", str(path),
                "-frames:v", "1", "-q:v", "3", "-y", str(frame_path),
            ], timeout=25)
            if result.returncode != 0 or not frame_path.is_file():
                continue
            frame = cv2.imread(str(frame_path))
            if frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, (0, 0), fx=0.5, fy=0.5)
            faces = cascade.detectMultiScale(gray, scaleFactor=1.12, minNeighbors=4, minSize=(36, 36))
            full_width = frame.shape[1]
            for (x, y, w, h) in faces:
                centers.append((x + w / 2) / max(1.0, full_width * 0.5))
                weights.append(float(w * h))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if not centers:
        return 0.5
    # The speaker is the biggest face. Small background faces (audience, phones)
    # used to pull the crop off-centre, so ignore anything much smaller.
    biggest = max(weights)
    keep = [(center, weight) for center, weight in zip(centers, weights) if weight >= biggest * 0.35]
    total = sum(weight for _, weight in keep) or 1.0
    mean = sum(center * weight for center, weight in keep) / total
    # A 9:16 crop of a 16:9 frame can only travel so far; extreme values are
    # almost always a false positive, not an off-centre subject.
    return max(0.37, min(0.63, mean))


# ------------------------------------------------------------------- rendering ---

def _quality_args(quality: str) -> list[str]:
    if qsv_available():
        gq = "20" if quality == "hd" else "24"
        return ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", gq, "-pix_fmt", "nv12"]
    crf = "20" if quality == "hd" else "23"
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", crf, "-pix_fmt", "yuv420p"]


def _filter_escape_path(path: Path) -> str:
    return str(path).replace("\\", "/")


@dataclass
class RenderRequest:
    source: Path
    start: float
    end: float
    out: Path
    ass: Path
    style: Style
    framing: str
    quality: str
    work_dir: Path
    meta: dict[str, Any]


def _crop_filter(meta: dict[str, Any], center_x: float) -> str:
    width, height = int(meta.get("width") or 1920), int(meta.get("height") or 1080)
    target = 9 / 16
    if width / max(1, height) > target:
        crop_h = height
        crop_w = _even(height * target)
        x = _even(max(0, min(width - crop_w, center_x * width - crop_w / 2)))
        return f"crop={crop_w}:{crop_h}:{x}:0"
    crop_w = width
    crop_h = _even(width / target)
    y = _even(max(0, min(height - crop_h, height * 0.36 - crop_h / 2)))
    return f"crop={crop_w}:{crop_h}:0:{y}"


def _subtitle_filter(ass: Path, work_dir: Path) -> str:
    fonts = os.path.relpath(config.FONTS, work_dir).replace("\\", "/")
    return f"ass={_filter_escape_path(ass.relative_to(work_dir))}:fontsdir={fonts}"


def render_clip(request: RenderRequest,
                log: Callable[[str], None] | None = None,
                cancelled: Callable[[], bool] | None = None) -> Path:
    duration = max(0.3, request.end - request.start)
    width, height = int(request.meta.get("width") or 1920), int(request.meta.get("height") or 1080)
    center_x = 0.5 if request.framing == "blur" else detect_center_x(request.source, request.start, request.end)
    ass_filter = _subtitle_filter(request.ass, request.work_dir)
    fps = "30"

    if request.framing == "blur":
        graph = (
            "[0:v]split=2[bgsrc][fgsrc];"
            "[bgsrc]scale=270:480:force_original_aspect_ratio=increase,"
            "crop=270:480,gblur=sigma=7,scale=1080:1920,setsar=1[bg];"
            "[fgsrc]scale=1080:1920:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,{request.style.grade},fps={fps},{ass_filter},setsar=1[v]"
        )
    elif width / max(1, height) > 9 / 16:
        crop = _crop_filter(request.meta, center_x)
        graph = (
            f"[0:v]{crop},scale=1080:1920:flags=lanczos,{request.style.grade},"
            f"fps={fps},{ass_filter},setsar=1[v]"
        )
    else:
        crop = _crop_filter(request.meta, center_x)
        graph = (
            f"[0:v]{crop},scale=1080:1920:flags=lanczos,{request.style.grade},"
            f"fps={fps},{ass_filter},setsar=1[v]"
        )

    request.out.parent.mkdir(parents=True, exist_ok=True)
    temporary_out = request.out.with_name(f"{request.out.stem}.rendering{request.out.suffix}")

    command = [
        config.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin",
        "-ss", f"{request.start:.3f}", "-i", str(request.source), "-t", f"{duration:.3f}",
        "-filter_complex", graph, "-map", "[v]", "-map", "0:a?",
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000",
        *_quality_args(request.quality),
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-movflags", "+faststart", "-max_muxing_queue_size", "2048",
        "-y", str(temporary_out),
    ]
    if log:
        log(f"Randez clipul {request.start:.0f}-{request.end:.0f}s ({request.style.name}, crop {center_x:.2f})…")
    try:
        returncode, tail = _execute(command, request.work_dir, cancelled)
        if returncode != 0:
            if cancelled and cancelled():
                raise Cancelled("anulat")
            raise MediaError(f"FFmpeg a eșuat: {tail[-700:]}")
        if not temporary_out.is_file() or temporary_out.stat().st_size < 20_000:
            raise MediaError("Clipul generat este gol; încearcă din nou.")
        os.replace(temporary_out, request.out)
        return request.out
    finally:
        try:
            temporary_out.unlink(missing_ok=True)
        except OSError:
            pass


def _execute(command: list[str], cwd: Path, cancelled: Callable[[], bool] | None) -> tuple[int, str]:
    log_path = cwd / "ffmpeg.last.log"
    with log_path.open("w", encoding="utf-8", errors="replace") as error_file:
        process = subprocess.Popen(
            command, cwd=str(cwd), stdout=subprocess.DEVNULL, stderr=error_file,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            while process.poll() is None:
                if cancelled and cancelled():
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                    return -1, "anulat"
                time.sleep(0.25)
        finally:
            if process.poll() is None:
                process.kill()
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    return process.returncode or 0, text


def make_thumb(clip: Path, thumb: Path, at: float) -> Path:
    result = _run([
        config.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin",
        "-ss", f"{max(0.0, at):.2f}", "-i", str(clip), "-frames:v", "1",
        "-vf", "scale=360:-2:flags=bilinear", "-q:v", "4", "-y", str(thumb),
    ])
    if result.returncode != 0 or not thumb.is_file():
        # A thumbnail is nice-to-have; never fail the clip because of it.
        return thumb
    return thumb


def speed_note() -> str:
    return "QSV" if qsv_available() else "x264"
