"""Application paths and runtime settings."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv("CLIPRO_DATA", ROOT / "data")).resolve()
JOBS = DATA / "jobs"
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
FRONTEND_DIST = ROOT / "frontend" / "dist"

JOBS.mkdir(parents=True, exist_ok=True)
FONTS.mkdir(parents=True, exist_ok=True)

HOST = os.getenv("CLIPRO_HOST", "127.0.0.1")
PORT = int(os.getenv("CLIPRO_PORT", "7777"))
VERSION = "1.0.0"

# Free, local-first defaults. Pollinations is an anonymous free endpoint; when it is
# unavailable or rate-limited the app falls back to the local Ollama model.
POLLINATIONS_URL = os.getenv("CLIPRO_POLLINATIONS_URL", "https://text.pollinations.ai/openai")
POLLINATIONS_MODEL = os.getenv("CLIPRO_POLLINATIONS_MODEL", "openai")
OLLAMA_URL = os.getenv("CLIPRO_OLLAMA_URL", "http://127.0.0.1:11434/v1/chat/completions")
OLLAMA_MODEL = os.getenv("CLIPRO_OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_CHAT_URL = os.getenv("CLIPRO_OLLAMA_CHAT_URL", "http://127.0.0.1:11434/api/chat")
LLM_MIN_INTERVAL = float(os.getenv("CLIPRO_LLM_MIN_INTERVAL", "8"))
LLM_TIMEOUT = float(os.getenv("CLIPRO_LLM_TIMEOUT", "240"))

WHISPER_MODEL = os.getenv("CLIPRO_WHISPER_MODEL", "small")
WHISPER_THREADS = int(os.getenv("CLIPRO_WHISPER_THREADS", "8"))
MAX_SOURCE_SECONDS = int(os.getenv("CLIPRO_MAX_SOURCE_SECONDS", "0"))  # 0 = unlimited


def _find_ffmpeg(name: str) -> str:
    override = os.getenv(f"CLIPRO_{name.upper()}")
    if override and Path(override).is_file():
        return override
    candidates = [
        ROOT / "tools" / f"{name}.exe",
        ROOT.parent / "tools" / "ffmpeg-9.0.2-essentials_build" / "bin" / f"{name}.exe",
        ROOT / "tools" / "ffmpeg-9.0.2-essentials_build" / "bin" / f"{name}.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    return name


NODE = os.getenv("CLIPRO_NODE") or shutil.which("node") or ""
FFMPEG = _find_ffmpeg("ffmpeg")
FFPROBE = _find_ffmpeg("ffprobe")
FFMPEG_DIR = str(Path(FFMPEG).parent) if Path(FFMPEG).is_file() else ""


def font_files() -> list[Path]:
    return sorted(p for p in FONTS.glob("*") if p.suffix.lower() in {".ttf", ".otf"})
