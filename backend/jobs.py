"""Single-worker job queue (CPU-bound rendering: one job at a time)."""
from __future__ import annotations

import queue
import threading
import traceback
from typing import Any

from . import pipeline, store

_QUEUE: "queue.Queue[str | None]" = queue.Queue()
_EVENTS: dict[str, threading.Event] = {}
_LOCK = threading.Lock()
_THREAD: threading.Thread | None = None


def _worker() -> None:
    while True:
        job_id = _QUEUE.get()
        try:
            if job_id is None:
                return
            event = _EVENTS.get(job_id) or threading.Event()
            _EVENTS[job_id] = event
            try:
                pipeline.run_job(job_id, event)
            except Exception:  # noqa: BLE001 - the pipeline handles its own errors
                store.update(job_id, status="error", stage="error", message="Eroare neașteptată.")
                store.append_log(job_id, traceback.format_exc()[-2000:])
        finally:
            if job_id:
                _EVENTS.pop(job_id, None)
            _QUEUE.task_done()


def start() -> None:
    global _THREAD
    if _THREAD and _THREAD.is_alive():
        return
    _recover()
    _THREAD = threading.Thread(target=_worker, name="clipro-worker", daemon=True)
    _THREAD.start()


def _recover() -> None:
    for job in store.list_jobs(limit=200):
        if job.get("status") in {"queued", "running"}:
            store.update(
                job["id"], status="error", stage="error",
                message="Aplicația a fost închisă în timpul procesării. Pornește din nou jobul.",
            )


def enqueue(job_id: str) -> None:
    with _LOCK:
        _EVENTS[job_id] = threading.Event()
    start()
    _QUEUE.put(job_id)


def cancel(job_id: str) -> bool:
    with _LOCK:
        event = _EVENTS.get(job_id)
    if event is None:
        job = store.get(job_id)
        if job and job.get("status") in {"queued", "running"}:
            store.update(job_id, message="Se anulează…")
            return True
        return False
    event.set()
    store.update(job_id, message="Se anulează…")
    return True


def pending() -> int:
    return _QUEUE.qsize()
