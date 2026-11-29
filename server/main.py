"""HTTP layer for the React dashboard.

The Streamlit page (`app.py`) remains the documented fallback, but this server is
what the deployed image runs: a static build plus a small JSON API. The pipeline
is unchanged — `analyse()` from `src.service` is still the only entry point, so
the 96 Python tests describe both front ends.

Nothing here reads the class recordings. Uploads arrive in memory, are analysed
in a background thread, and are dropped with the job after `JOB_TTL_S`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src import __version__
from src.config import Settings
from src.jobs import JobStore
from src.service import analyse

from . import auth
from .payload import build_payload

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "web" / "dist"

#: Reachable without a cookie: the login form, and the health check Render polls.
#: A health check carries no cookies, so gating it would make every deploy look
#: unhealthy and the keep-alive workflow would fail.
PUBLIC_PATHS = {"/login", "/api/health"}

app = FastAPI(title="Class Quality Analyser", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json")
jobs = JobStore()


@lru_cache(maxsize=1)
def settings() -> Settings:
    """Read config once. Key values are never returned by an endpoint."""
    try:
        from dotenv import load_dotenv

        load_dotenv(override=False)
    except ImportError:
        pass
    return Settings.from_env()


def _is_https(request: Request) -> bool:
    """Render terminates TLS and forwards the original scheme."""
    forwarded = request.headers.get("x-forwarded-proto", "")
    return request.url.scheme == "https" or forwarded.split(",")[0].strip() == "https"


# ─────────────────────────────────────────────────────────────────────────────
# Access
# ─────────────────────────────────────────────────────────────────────────────


@app.middleware("http")
async def require_password(request: Request, call_next):
    """Gate every route but the login form and the health check.

    Off when `APP_PASSWORD` is unset, so local development needs no ceremony.
    """
    cfg = settings()
    if not cfg.gate_enabled or request.url.path in PUBLIC_PATHS:
        return await call_next(request)

    password = cfg.app_password or ""
    if auth.token_valid(request.cookies.get(auth.COOKIE_NAME), password):
        return await call_next(request)

    # A link carrying ?k=... authorises the visitor and then strips the secret from
    # the address bar, so it cannot end up in a screenshot or a forwarded URL. The
    # cookie keeps them in for the rest of the session.
    key = request.query_params.get("k")
    if request.method == "GET" and auth.check_password(key or "", password):
        response = RedirectResponse(
            str(request.url.remove_query_params("k")), status_code=303
        )
        auth.set_cookie(response, password, secure=_is_https(request))
        return response

    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Password required."}, status_code=401)
    return HTMLResponse(auth.login_page())


@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    cfg = settings()
    if not cfg.gate_enabled or auth.token_valid(
        request.cookies.get(auth.COOKIE_NAME), cfg.app_password or ""
    ):
        return RedirectResponse("/", status_code=303)
    return HTMLResponse(auth.login_page())


@app.post("/login")
def login(request: Request, password: str = Form(default="")):
    cfg = settings()
    if not cfg.gate_enabled:
        return RedirectResponse("/", status_code=303)

    address = request.client.host if request.client else "unknown"
    if auth.throttled(address):
        return HTMLResponse(
            auth.login_page("Too many attempts. Wait ten minutes and try again."),
            status_code=429,
        )

    if not auth.check_password(password, cfg.app_password or ""):
        auth.record_failure(address)
        return HTMLResponse(
            auth.login_page("That password is not correct."), status_code=401
        )

    auth.clear_failures(address)
    response = RedirectResponse("/", status_code=303)
    auth.set_cookie(response, cfg.app_password or "", secure=_is_https(request))
    return response


@app.post("/logout")
def logout():
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(auth.COOKIE_NAME, path="/")
    return response


# ─────────────────────────────────────────────────────────────────────────────
# API
# ─────────────────────────────────────────────────────────────────────────────


@app.get("/api/health")
def health() -> dict[str, object]:
    cfg = settings()
    return {
        "status": "ok",
        "version": __version__,
        "judge": cfg.llm_configured,
        "asr": cfg.asr_available,
        "gate": cfg.gate_enabled,
    }


@app.get("/api/config")
def config() -> dict[str, object]:
    """Small, non-secret surface the header and upload panel read."""
    cfg = settings()
    return {
        "version": __version__,
        "model": cfg.llm_model if cfg.llm_configured else None,
        "asr_available": cfg.asr_available,
        "offline_only": cfg.offline_only,
        "sample_minutes": cfg.sample_minutes,
        "max_upload_mb": cfg.max_upload_mb,
    }


@app.post("/api/analyses")
async def create_analysis(
    transcript: UploadFile | None = File(default=None),
    recording: UploadFile | None = File(default=None),
    window_min: int = Form(default=20),
    with_video: bool = Form(default=True),
) -> dict[str, object]:
    if transcript is None and recording is None:
        raise HTTPException(status_code=400, detail="Upload a transcript, a recording, or both.")

    cfg = settings()
    if recording is not None and transcript is None and not cfg.asr_available:
        raise HTTPException(
            status_code=400,
            detail=(
                "A recording without a transcript needs speech-to-text, which is off. "
                "Upload the .vtt or .srt alongside it."
            ),
        )

    transcript_bytes = await transcript.read() if transcript is not None else None
    transcript_name = (transcript.filename or "") if transcript is not None else ""
    media_bytes = await recording.read() if recording is not None else None
    media_name = (recording.filename or "") if recording is not None else ""

    filename = media_name or transcript_name or "upload"
    payload = media_bytes if media_bytes is not None else transcript_bytes
    assert payload is not None  # guarded by the check above

    job = jobs.submit(
        filename,
        lambda progress: analyse(
            filename,
            payload,
            settings=cfg,
            transcript=transcript_bytes,
            transcript_name=transcript_name,
            window_min=float(window_min) if window_min > 0 else None,
            with_video=with_video,
            progress=progress,
        ),
    )
    return _status(job)


@app.get("/api/analyses/{job_id}")
def job_status(job_id: str) -> dict[str, object]:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown analysis. It may have expired.")
    return _status(job)


@app.get("/api/analyses/{job_id}/report")
def job_report(job_id: str) -> dict[str, object]:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Unknown analysis. It may have expired.")
    if job.status == "failed":
        raise HTTPException(status_code=422, detail=job.error or "Analysis failed.")
    if job.status != "done":
        raise HTTPException(status_code=409, detail=f"Still working: {job.stage}.")
    return build_payload(job_id, job.result)


def _status(job) -> dict[str, object]:
    return {
        "id": job.id,
        "label": job.label,
        "status": job.status,
        "stage": job.stage,
        "elapsed_s": round(job.elapsed_s, 1),
        "error": job.error,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Static build
# ─────────────────────────────────────────────────────────────────────────────

if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
else:

    @app.get("/", response_class=HTMLResponse)
    def missing_build() -> str:
        return (
            "<!doctype html><meta charset='utf-8'>"
            "<title>Class Quality Analyser</title>"
            "<body style=\"font:15px/1.6 system-ui;max-width:40rem;margin:4rem auto;padding:0 1.5rem\">"
            "<h1 style='font-size:1.25rem'>Frontend not built</h1>"
            "<p>Run <code>cd web &amp;&amp; npm install &amp;&amp; npm run build</code>, then reload. "
            "For development, run <code>npm run dev</code> and open port 5173.</p>"
            "<p>The JSON API is available at <code>/api/health</code>.</p></body>"
        )
