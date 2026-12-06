"""Tiny JSON job store: one folder per job, atomic writes."""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .config import JOBS

_LOCK = threading.RLock()
_jobs: dict[str, dict[str, Any]] = {}
_loaded = False


def _atomic_write(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _load() -> None:
    global _loaded
    if _loaded:
        return
    with _LOCK:
        if _loaded:
            return
        for folder in JOBS.iterdir() if JOBS.exists() else []:
            meta = folder / "job.json"
            if not meta.is_file():
                continue
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("id"):
                _jobs[data["id"]] = data
        _loaded = True


def new_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def folder(job_id: str) -> Path:
    return JOBS / job_id


def create(payload: dict[str, Any]) -> dict[str, Any]:
    _load()
    job_id = new_id()
    now = time.time()
    job = {
        "id": job_id,
        "status": "queued",
        "stage": "queued",
        "message": "În coadă…",
        "progress": 0,
        "created_at": now,
        "updated_at": now,
        "clips": [],
        "warnings": [],
        **payload,
    }
    with _LOCK:
        folder(job_id).mkdir(parents=True, exist_ok=True)
        _jobs[job_id] = job
        _atomic_write(folder(job_id) / "job.json", job)
    return dict(job)


def get(job_id: str) -> dict[str, Any] | None:
    _load()
    with _LOCK:
        job = _jobs.get(job_id)
        return dict(job) if job else None


def update(job_id: str, **fields: Any) -> dict[str, Any] | None:
    _load()
    with _LOCK:
        job = _jobs.get(job_id)
        if not job:
            return None
        job.update(fields)
        job["updated_at"] = time.time()
        _atomic_write(folder(job_id) / "job.json", job)
        return dict(job)


def list_jobs(limit: int = 40) -> list[dict[str, Any]]:
    _load()
    with _LOCK:
        items = sorted(_jobs.values(), key=lambda j: j.get("created_at", 0), reverse=True)
        return [dict(j) for j in items[:limit]]


def delete(job_id: str) -> bool:
    _load()
    with _LOCK:
        job = _jobs.pop(job_id, None)
    if not job:
        return False
    shutil.rmtree(folder(job_id), ignore_errors=True)
    return True


def append_log(job_id: str, line: str) -> None:
    path = folder(job_id) / "job.log"
    stamp = time.strftime("%H:%M:%S")
    try:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{stamp}] {line.rstrip()}\n")
    except OSError:
        pass
