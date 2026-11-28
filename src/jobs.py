"""Background job runner.

A 45-minute recording takes 5-30 seconds to analyse, but the LLM call can take
ten more and the free tier can pause for a second at a time. Blocking a Streamlit
request for that long is how an app feels broken: the browser sits on a spinner
with no explanation, and a refresh loses the work.

So the work runs in a thread and the UI polls. The same pattern is what makes a
60-second Render cold start survivable — the request returns immediately, the
page shows a stage, and the result appears when it exists.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

#: How long a finished job stays in memory before it is dropped.
JOB_TTL_S = 30 * 60


@dataclass(slots=True)
class Job:
    id: str
    label: str
    status: str = "queued"  # queued | running | done | failed
    stage: str = "Queued"
    result: Any = None
    error: str | None = None
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    @property
    def elapsed_s(self) -> float:
        return (self.finished_at or time.time()) - self.started_at

    @property
    def finished(self) -> bool:
        return self.status in {"done", "failed"}


class JobStore:
    """Thread-safe in-process registry.

    In-process on purpose: the deployment runs one instance, uploads are
    ephemeral anyway, and a queue with a broker would be infrastructure nobody
    asked for. A job that survives a restart is not a requirement here — a job
    that never blocks the UI is.
    """

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def submit(self, label: str, work: Callable[[Callable[[str], None]], Any]) -> Job:
        job = Job(id=uuid.uuid4().hex[:12], label=label)
        with self._lock:
            self._jobs[job.id] = job
            self._evict()

        def report(stage: str) -> None:
            with self._lock:
                job.stage = stage

        def run() -> None:
            with self._lock:
                job.status = "running"
            try:
                result = work(report)
            except Exception as exc:  # noqa: BLE001 - surfaced to the user, not swallowed
                with self._lock:
                    job.status = "failed"
                    job.error = f"{type(exc).__name__}: {exc}"
                    job.finished_at = time.time()
                return
            with self._lock:
                job.result = result
                job.status = "done"
                job.finished_at = time.time()

        threading.Thread(target=run, name=f"job-{job.id}", daemon=True).start()
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def wait(self, job_id: str, *, timeout_s: float = 600.0, poll_s: float = 0.25) -> Job | None:
        """Block until the job finishes. Used by scripts and tests, never by the UI."""
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            job = self.get(job_id)
            if job is None:
                return None
            if job.finished:
                return job
            time.sleep(poll_s)
        return self.get(job_id)

    def _evict(self) -> None:
        cutoff = time.time() - JOB_TTL_S
        stale = [
            key
            for key, job in self._jobs.items()
            if job.finished_at is not None and job.finished_at < cutoff
        ]
        for key in stale:
            self._jobs.pop(key, None)
