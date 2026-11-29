"""Service and job-runner tests.

The pipeline is exercised end to end on a transcript, which is the path the demo
leads with: no ffmpeg, no network, no API key, ~20 ms.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from src.config import Settings
from src.ingest import find_sibling_transcript, guard_upload
from src.jobs import JobStore
from src.models import Band
from src.report import render_markdown
from src.rubric import unassessed
from src.service import Analysis, analyse

VTT = """WEBVTT

00:00:01.000 --> 00:00:05.000
Teacher: Good evening everyone, can you hear me?

00:00:07.000 --> 00:00:11.000
Teacher: What would you play here, and why?

00:00:15.000 --> 00:00:22.000
Rohan: I would play the knight to e5 because it attacks the bishop and opens the diagonal.

00:00:26.000 --> 00:00:30.000
Teacher: Well done Rohan, you found the fork.

00:00:33.000 --> 00:00:37.000
Meera: Can I try the other side?

00:00:40.000 --> 00:00:46.000
Teacher: Yes, go ahead Meera, show us your idea on the board.
"""


def test_transcript_analysis_end_to_end() -> None:
    result = analyse("class.vtt", VTT.encode("utf-8"), settings=Settings(), window_min=None)
    assert isinstance(result, Analysis)
    assert result.report.band in set(Band)
    assert result.report.observations
    assert result.report.model is None  # no key configured
    assert result.judge_error is None  # not an error: the judge was never attempted
    assert 0 <= result.report.final_score <= 100


def test_report_renders_to_markdown() -> None:
    result = analyse("class.vtt", VTT.encode("utf-8"), settings=Settings(), window_min=None)
    text = render_markdown(result.report)
    assert "Class quality:" in text
    assert "## Dimensions" in text
    assert "What this analysis could not see" in text


def test_media_without_transcript_is_refused_when_asr_is_off() -> None:
    with pytest.raises(ValueError, match="no transcript"):
        analyse("class.mp4", b"not really an mp4", settings=Settings(), window_min=20)


def test_upload_guard_rejects_unknown_types() -> None:
    with pytest.raises(ValueError, match="not supported"):
        guard_upload("notes.docx", 1000)


def test_upload_guard_rejects_oversized_files() -> None:
    with pytest.raises(ValueError, match="exceeds"):
        guard_upload("class.mp4", 700 * 1024 * 1024, max_upload_mb=600)


# ── job runner ──────────────────────────────────────────────────────────────


def test_job_runner_completes_and_reports_progress() -> None:
    store = JobStore()
    stages: list[str] = []

    def work(report):
        report("stage one")
        stages.append("one")
        return 42

    job = store.submit("fixture", work)
    done = store.wait(job.id, timeout_s=5)
    assert done is not None
    assert done.status == "done"
    assert done.result == 42
    assert stages == ["one"]


def test_job_runner_surfaces_failures_instead_of_hanging() -> None:
    store = JobStore()

    def boom(report):
        raise ValueError("bad file")

    job = store.submit("fixture", boom)
    done = store.wait(job.id, timeout_s=5)
    assert done is not None
    assert done.status == "failed"
    assert "bad file" in (done.error or "")


def test_job_runner_does_not_block_the_caller() -> None:
    store = JobStore()

    def slow(report):
        time.sleep(0.4)
        return "done"

    started = time.perf_counter()
    job = store.submit("fixture", slow)
    submit_elapsed = time.perf_counter() - started
    assert submit_elapsed < 0.2
    assert job.status in {"queued", "running"}
    assert store.wait(job.id, timeout_s=5).status == "done"


def test_unknown_job_is_none_not_an_exception() -> None:
    assert JobStore().get("nope") is None


# ── transcript pairing ──────────────────────────────────────────────────────


def test_sibling_transcript_matcher_ignores_dates_and_part_numbers(tmp_path: Path) -> None:
    media = tmp_path / "B472 intermediate Part  - 2026-08-24.mp4"
    media.write_bytes(b"x")
    transcript = tmp_path / "B472 intermediate -transcript-1.1.vtt"
    transcript.write_text("WEBVTT", encoding="utf-8")

    assert find_sibling_transcript(media) == transcript


def test_sibling_matcher_prefers_the_closest_name(tmp_path: Path) -> None:
    media = tmp_path / "B435 Intermediate Part  - 2026-07-25.mp4"
    media.write_bytes(b"x")
    right = tmp_path / "B435 intermediate Part  -transcript-1.1.vtt"
    wrong = tmp_path / "B552 Beginner -transcript-1.1.vtt"
    right.write_text("WEBVTT", encoding="utf-8")
    wrong.write_text("WEBVTT", encoding="utf-8")

    assert find_sibling_transcript(media) == right


def test_no_transcript_returns_none(tmp_path: Path) -> None:
    media = tmp_path / "lonely.mp4"
    media.write_bytes(b"x")
    assert find_sibling_transcript(media) is None



# ── window alignment ────────────────────────────────────────────────────────


def _long_vtt(minutes: int = 40) -> bytes:
    lines = ["WEBVTT", ""]
    for minute in range(minutes):
        start = minute * 60
        end = start + 20
        lines.append(str(minute + 1))
        lines.append(
            f"00:{start // 60:02d}:{start % 60:02d}.000 --> "
            f"00:{end // 60:02d}:{end % 60:02d}.000"
        )
        lines.append("Teacher: let us look at the next position on the board together")
        lines.append("")
    return "\n".join(lines).encode("utf-8")



def test_excerpts_never_come_from_outside_the_analysed_window() -> None:
    # The first live judge run quoted 55 minutes into a 20-minute window, because
    # the excerpt selector was handed the full transcript while the features
    # described only the opening. A timestamp outside the window points at
    # footage the report never analysed.
    result = analyse(
        "long.vtt", _long_vtt(), settings=Settings(), window_min=5, progress=None
    )
    window_s = 5 * 60
    assert result.turns
    assert max(turn.start_s for turn in result.turns) < window_s
    assert result.pack is not None
    assert all(item["t"] < window_s for item in result.pack["excerpts"])



def test_markdown_says_not_assessed_instead_of_printing_a_fifty() -> None:
    result = analyse("class.vtt", VTT.encode("utf-8"), settings=Settings(), window_min=None)
    text = render_markdown(result.report, unassessed_dimensions=unassessed(result.features))
    assert "not assessed" in text
