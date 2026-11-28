"""Streamlit entry point.

Phase 1: this renders the rubric, the pipeline status and the privacy posture, and
validates an uploaded file. No extraction runs yet, and the page says so rather
than showing a spinner over a stub.

UI rule for later phases: this file holds no business logic. It calls into `src/`
and renders what comes back.
"""

from __future__ import annotations

import streamlit as st

from src import __version__
from src.config import Settings
from src.ingest import guard_upload
from src.models import Band, Dimension
from src.rubric import DIMENSION_WEIGHTS

st.set_page_config(
    page_title="Class Quality Analyser",
    page_icon="♟",
    layout="wide",
)


@st.cache_resource
def settings() -> Settings:
    """Read config once per process.

    On Render the environment is injected at boot, so re-reading per request
    would only add failure modes. Key values are never rendered.
    """
    try:
        from dotenv import load_dotenv

        load_dotenv(override=False)
    except ImportError:  # dotenv is a convenience, not a dependency at runtime
        pass
    return Settings.from_env()


def render_sidebar(cfg: Settings) -> None:
    with st.sidebar:
        st.subheader("Configuration")
        st.write(f"Version `{__version__}`")

        if cfg.asr_available:
            st.warning("ASR enabled — audio may be sent to ElevenLabs.")
        else:
            st.success("ASR off — audio never leaves this machine.")

        if cfg.llm_configured:
            st.success(f"Judge model: `{cfg.llm_model}`")
        else:
            st.info("No judge key set — reports fall back to measured scores only.")

        st.caption(f"Analysis window: first {cfg.sample_minutes} min")


def render_rubric() -> None:
    st.subheader("How a class is scored")
    st.caption(
        "Five weighted dimensions. The score is computed locally from measured "
        "signals; the language model only writes the explanation."
    )

    rows = [
        {
            "Dimension": d.title,
            "Weight": f"{DIMENSION_WEIGHTS[d]:.0f}",
        }
        for d in Dimension
    ]
    rows.sort(key=lambda r: -float(r["Weight"]))
    st.dataframe(rows, hide_index=True, width="stretch")

    st.caption(
        "Bands: "
        + " · ".join(
            f"**{band.label}** {_lower_bound(band):.0f}+ — {band.action.description}"
            for band in (Band.EXCELLENT, Band.GOOD, Band.AVERAGE, Band.POOR)
        )
    )


def _lower_bound(band: Band) -> float:
    return {Band.EXCELLENT: 80.0, Band.GOOD: 65.0, Band.AVERAGE: 50.0, Band.POOR: 0.0}[band]


def render_upload(cfg: Settings) -> None:
    st.subheader("Analyse a recording")

    uploaded = st.file_uploader(
        "Transcript (.vtt / .srt) or recording",
        type=["vtt", "srt", "mp4", "mkv", "mov", "webm", "avi", "m4a", "mp3", "wav"],
        help=(
            f"Up to {cfg.max_upload_mb} MB. A transcript is the fast path: it needs no "
            "audio decoding and sends nothing anywhere."
        ),
    )

    if uploaded is None:
        st.info(
            "Start with a `.vtt`. Every recording in the sample corpus ships one, so "
            "diarisation is already solved — no ASR credits, no audio leaving the machine."
        )
        return

    try:
        guard_upload(uploaded.name, uploaded.size, max_upload_mb=cfg.max_upload_mb)
    except ValueError as exc:
        st.error(str(exc))
        return

    st.success(f"Accepted `{uploaded.name}` ({uploaded.size / 1024:.0f} KB).")
    st.info(
        "Parsing and feature extraction land in Phase 2 (see PLAN.md §1a). "
        "The upload guard above is real: it is the same check the pipeline will use."
    )


def render_roadmap() -> None:
    st.subheader("Build status")
    phases = [
        ("1", "Plan, architecture, repo scaffold", "done"),
        ("2", "Transcript parsing, quality gates, speech features", "next"),
        ("3", "Deterministic rubric and band mapping", "planned"),
        ("4", "Keyframe video analysis", "planned"),
        ("5", "Constrained LLM judge with schema validation", "planned"),
        ("6", "Full UI with evidence panel", "planned"),
        ("7", "Eval, Render deploy, submission note", "planned"),
    ]
    st.dataframe(
        [{"Phase": p, "Deliverable": d, "Status": s} for p, d, s in phases],
        hide_index=True,
        width="stretch",
    )


def render_privacy(cfg: Settings) -> None:
    with st.expander("What leaves this machine"):
        st.markdown(
            f"""
| Input | Where it goes | When |
|---|---|---|
| Video | Nowhere. Frames are decoded locally and discarded. | never |
| Transcript | Parsed in memory, not persisted. | never |
| Audio | ElevenLabs, audio only | only if `ASR_ENABLED=true` |

Transcript text and measured numbers are sent to the judge model
(`{cfg.llm_model}`) to write the explanation. Uploads are stored on ephemeral
disk, so they disappear when the service restarts.
"""
        )


def main() -> None:
    cfg = settings()
    render_sidebar(cfg)

    st.title("Class Quality Analyser")
    st.caption(
        "Assesses an 8x8 online class recording as Poor, Average, Good or Excellent — "
        "with every finding tied to a measurement or a timestamp."
    )

    left, right = st.columns([3, 2], gap="large")
    with left:
        render_upload(cfg)
        render_rubric()
    with right:
        render_roadmap()
        render_privacy(cfg)


main()
