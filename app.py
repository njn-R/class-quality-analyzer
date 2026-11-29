"""Streamlit entry point.

Render only — no business logic. The pipeline lives in `src.service`, the
background execution in `src.jobs`, the scoring in `src.rubric`, the wording in
`src.judge`. This file decides what to show and in what order.

The UI teaches as it reports: every number is shown next to the signal that
produced it, and every claim carries either a measurement or a timestamp. That is
the product's argument, so the interface has to make it visible rather than ask
to be trusted.
"""

from __future__ import annotations

import hmac
from pathlib import Path

import streamlit as st

from src import __version__
from src.config import Settings
from src.jobs import JobStore
from src.models import Band, Dimension, Evidence, Observation, Report
from src.rubric import DIMENSION_WEIGHTS, unassessed
from src.service import Analysis, analyse

st.set_page_config(
    page_title="Class Quality Analyser",
    page_icon="♟",
    layout="wide",
)

BAND_COLOUR = {
    Band.EXCELLENT: "#0E7C66",
    Band.GOOD: "#2E6F5E",
    Band.AVERAGE: "#B54708",
    Band.POOR: "#B42318",
}


@st.cache_resource
def settings() -> Settings:
    """Read config once per process. Key values are never rendered."""
    try:
        from dotenv import load_dotenv

        load_dotenv(override=False)
    except ImportError:
        pass
    return Settings.from_env()


@st.cache_resource
def jobs() -> JobStore:
    return JobStore()


# ─────────────────────────────────────────────────────────────────────────────
# Access
# ─────────────────────────────────────────────────────────────────────────────


def _authorise(cfg: Settings) -> bool:
    """Return True when the visitor may use the app.

    Mirrors `server.auth`: same `APP_PASSWORD`, same `?k=` link behaviour. Streamlit
    cannot set a cookie, so the pass lives in session state — it survives reruns
    but not a reload, which is fine for a local fallback.
    """
    if not cfg.gate_enabled:
        return True
    if st.session_state.get("_authorised"):
        return True

    token = st.query_params.get("k")
    password = cfg.app_password or ""
    if token and hmac.compare_digest(str(token).encode(), password.encode()):
        st.session_state["_authorised"] = True
        st.query_params.clear()
        st.rerun()

    st.title("Class Quality Analyser")
    st.caption(
        "This deployment is shared privately. Enter the password from your review brief."
    )
    with st.form("gate"):
        entered = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Enter", type="primary")
    if submitted:
        if entered and hmac.compare_digest(entered.encode(), password.encode()):
            st.session_state["_authorised"] = True
            st.rerun()
        st.error("That password is not correct.")
    return False


# ─────────────────────────────────────────────────────────────────────────────
# Sidebar
# ─────────────────────────────────────────────────────────────────────────────


def render_sidebar(cfg: Settings) -> tuple[float, bool]:
    with st.sidebar:
        st.subheader("Configuration")

        if cfg.asr_available:
            st.warning("Speech-to-text is ON — audio may leave this machine.")
        else:
            st.success("Audio never leaves this machine.")

        if cfg.llm_configured:
            st.success(f"Judge: `{cfg.llm_model}`")
        else:
            st.info("No judge key: reports use measured scores only.")

        st.divider()
        window = st.select_slider(
            "Analyse the first",
            options=[15, 20, 30, 45, 0],
            value=cfg.sample_minutes,
            format_func=lambda value: "whole file" if value == 0 else f"{value} min",
            help=(
                "The opening minutes hold the intro, rapport building and first "
                "exercises. A shorter window is faster and cheaper."
            ),
        )
        with_video = st.toggle(
            "Analyse video",
            value=True,
            help="Keyframes only — a full decode is hours on a 0.1-CPU instance.",
        )

        st.divider()
        st.caption(f"v{__version__} · free tier · {cfg.max_upload_mb} MB limit")
        st.caption("Scores are measured locally; the model only writes the explanation.")

    return float(window), with_video


# ─────────────────────────────────────────────────────────────────────────────
# Result rendering
# ─────────────────────────────────────────────────────────────────────────────


def verdict_card(report: Report) -> None:
    colour = BAND_COLOUR[report.band]
    st.markdown(
        f"""
<div style="border-left:6px solid {colour};padding:14px 18px;border-radius:6px;
            background:rgba(46,111,94,0.06);margin-bottom:6px">
  <div style="font-size:0.78rem;letter-spacing:0.09em;text-transform:uppercase;
              color:{colour};font-weight:700">{report.action.value}</div>
  <div style="font-size:2.1rem;font-weight:700;line-height:1.15;color:{colour}">
    {report.verdict} · {report.final_score:.0f}/100
  </div>
  <div style="color:#444;margin-top:2px">{report.action.description}
    · confidence: {report.confidence.value}</div>
</div>
""",
        unsafe_allow_html=True,
    )


def constraint_banners(report: Report) -> None:
    if report.score_adjustment:
        # The clamp is visible or it is not honest. The model may move the score by
        # up to ten points, and the page has to say when it did.
        st.caption(
            f"Measured {report.computed_score:.1f}; the model moved this by "
            f"{report.score_adjustment:+d} point(s): {report.adjustment_reason}"
        )
    if report.score_cap is not None:
        st.error(f"**Capped at {report.score_cap:.0f}.** {report.cap_reason}")
    if report.score_floor is not None:
        st.warning(f"**Held at {report.score_floor:.0f}.** {report.floor_reason}")


def dimension_bars(report: Report, skipped: set[Dimension] | None = None) -> None:
    st.subheader("Dimensions")
    skipped = skipped or set()
    for item in sorted(report.dimensions, key=lambda d: d.score):
        left, middle, right = st.columns([3, 5, 2])
        left.markdown(f"**{item.dimension.title}**")
        if item.dimension in skipped:
            middle.caption("not assessed — no media analysed")
            right.markdown("<div style='text-align:right'>—</div>", unsafe_allow_html=True)
            continue
        middle.progress(min(1.0, item.score / 100.0), text=None)
        right.markdown(
            f"<div style='text-align:right'>{item.score:.0f} / 100</div>",
            unsafe_allow_html=True,
        )

    with st.expander("Weights and signals"):
        st.dataframe(
            [
                {
                    "Dimension": item.dimension.title,
                    "Score": round(item.score),
                    "Weight": f"{item.weight:.0f}",
                    "Signals": ", ".join(item.signals_used) or "—",
                }
                for item in sorted(report.dimensions, key=lambda d: -d.weight)
            ],
            hide_index=True,
            width="stretch",
        )


def evidence_line(evidence: Evidence) -> str:
    if evidence.kind == "metric":
        return f"`{evidence.metric}` = **{evidence.value:g}** — {evidence.text}"
    stamp = "?:??"
    if evidence.timestamp_s is not None:
        total = int(evidence.timestamp_s)
        stamp = f"{total // 60}:{total % 60:02d}"
    return f"**{stamp}** — “{evidence.text}”"


def observation_block(observation: Observation) -> None:
    icon = {"strength": "▲", "weakness": "▼", "neutral": "•"}[observation.direction]
    with st.container(border=True):
        st.markdown(f"**{icon} {observation.title}**")
        st.caption(observation.dimension.title)
        st.write(observation.detail)
        for evidence in observation.evidence:
            st.markdown(evidence_line(evidence))


def render_report(analysis: Analysis) -> None:
    report = analysis.report
    verdict_card(report)
    constraint_banners(report)

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("What the evidence says")
        if analysis.judge_error:
            st.info(
                "The language model was unavailable for this run, so the findings "
                "below come from measured signals only."
            )
        if analysis.dropped:
            st.caption(
                f"{len(analysis.dropped)} claim(s) withheld for lacking a measurement "
                "or a timestamp: " + ", ".join(analysis.dropped[:3])
            )
        for observation in report.observations:
            observation_block(observation)

    with right:
        dimension_bars(report, unassessed(analysis.features))
        if report.limitations:
            st.subheader("What this could not see")
            for line in report.limitations:
                st.caption(f"• {line}")

    with st.expander("Measured features"):
        st.json(
            {
                "recording": analysis.features.recording_id,
                "window_min": analysis.features.window_min,
                "speech": analysis.features.speech.model_dump(mode="json"),
                "video": analysis.features.video.model_dump(mode="json")
                if analysis.features.video
                else None,
                "audio": analysis.features.audio.model_dump(mode="json")
                if analysis.features.audio
                else None,
                "gates": analysis.features.quality.gates,
            }
        )

    from src.report import render_markdown

    st.download_button(
        "Download report (Markdown)",
        data=render_markdown(report, unassessed_dimensions=unassessed(analysis.features)).encode("utf-8"),
        file_name=f"{Path(report.recording_id).stem or 'class'}-quality.md",
        mime="text/markdown",
    )


# ─────────────────────────────────────────────────────────────────────────────
# Input + job polling
# ─────────────────────────────────────────────────────────────────────────────


def render_inputs(cfg: Settings) -> None:
    st.subheader("Upload")

    left, right = st.columns(2, gap="large")
    with left:
        transcript = st.file_uploader(
            "Transcript (recommended)",
            type=["vtt", "srt"],
            help="Fast, free, and nothing leaves the machine. Every recording in the "
            "sample corpus ships one.",
        )
    with right:
        media = st.file_uploader(
            "Recording (optional)",
            type=["mp4", "mkv", "mov", "webm", "m4a", "mp3", "wav"],
            help=f"Up to {cfg.max_upload_mb} MB. Adds screen-share and audio findings.",
        )

    start = st.button(
        "Analyse",
        type="primary",
        disabled=transcript is None and media is None,
        width="stretch",
    )

    if start:
        if media is not None and transcript is None and not cfg.asr_available:
            st.error(
                "A recording without a transcript needs speech-to-text, which is "
                "switched off by default. Upload the `.vtt` too."
            )
            return

        payload = (media or transcript).getvalue()
        filename = (media or transcript).name
        transcript_bytes = transcript.getvalue() if transcript else None
        transcript_name = transcript.name if transcript else ""

        window, with_video = st.session_state["_controls"]

        st.session_state["job_id"] = jobs().submit(
            filename,
            lambda report: analyse(
                filename,
                payload,
                settings=cfg,
                transcript=transcript_bytes,
                transcript_name=transcript_name,
                window_min=window or None,
                with_video=with_video,
                progress=report,
            ),
        ).id
        st.session_state.pop("analysis", None)


@st.fragment(run_every=2.0)
def poll_job() -> None:
    """Poll the job without re-running the whole page.

    The first deployed version called `st.rerun()` every 0.6 s from the main
    script. On a 0.1-CPU free instance that competes with the analysis itself, and
    the observed effect was a status box frozen at 23 s for forty seconds while the
    job had already finished. A fragment wakes only itself, on a slower timer, so
    the report appears within a couple of seconds of being ready.
    """
    job_id = st.session_state.get("job_id")
    if not job_id:
        return

    job = jobs().get(job_id)
    if job is None:
        st.session_state.pop("job_id", None)
        return

    if job.finished:
        if job.status == "failed":
            st.error(f"Analysis failed: {job.error}")
            st.session_state.pop("job_id", None)
        else:
            st.session_state["analysis"] = job.result
            st.session_state.pop("job_id", None)
        st.rerun(scope="app")
        return

    with st.status(f"{job.stage}…", expanded=True) as status:
        st.write(f"Working on `{job.label}` — {job.elapsed_s:.0f}s elapsed.")
        st.caption(
            "Analysis runs in the background so the page stays responsive. "
            "Parsing and scoring take a second or two; the language model usually "
            "adds 15-60 seconds, and a recording with video takes longer."
        )
        status.update(label=f"{job.stage}…")


# ─────────────────────────────────────────────────────────────────────────────
# Empty state
# ─────────────────────────────────────────────────────────────────────────────


def render_rubric_overview() -> None:
    st.subheader("How a class is scored")
    st.caption(
        "Five weighted dimensions, measured locally. The score comes from these "
        "numbers; the language model only explains them."
    )
    st.dataframe(
        [
            {"Dimension": dimension.title, "Weight": f"{DIMENSION_WEIGHTS[dimension]:.0f}"}
            for dimension in sorted(Dimension, key=lambda d: -DIMENSION_WEIGHTS[d])
        ],
        hide_index=True,
        width="stretch",
    )
    st.caption(
        " · ".join(
            f"**{band.label}** {lower:.0f}+" for band, lower in (
                (Band.EXCELLENT, 80), (Band.GOOD, 65), (Band.AVERAGE, 50), (Band.POOR, 0)
            )
        )
    )


def main() -> None:
    cfg = settings()
    if not _authorise(cfg):
        return
    window, with_video = render_sidebar(cfg)
    st.session_state["_controls"] = (window, with_video)

    st.title("Class Quality Analyser")
    st.caption(
        "Upload a class recording and its transcript. You get a band, five dimension "
        "scores, and findings that each cite a measurement or a timestamp."
    )

    analysis: Analysis | None = st.session_state.get("analysis")
    if analysis is not None:
        if st.button("Analyse another recording"):
            st.session_state.pop("analysis", None)
            st.rerun()
        render_report(analysis)
        return

    render_inputs(cfg)
    poll_job()

    st.divider()
    render_rubric_overview()

    with st.expander("What leaves this machine"):
        st.markdown(
            f"""
| Input | Where it goes | When |
|---|---|---|
| Video | Nowhere — keyframes are decoded locally and discarded | never |
| Transcript | Parsed in memory, not persisted | never |
| Audio | ElevenLabs, audio only | only if `ASR_ENABLED=true` |
| Numbers + excerpts | OpenCode Go → `{cfg.llm_model}` | to write the explanation |

Uploads land on ephemeral disk, so a restart is the retention policy.
"""
        )


main()
