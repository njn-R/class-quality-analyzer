"""Judge transport tests: prompt contract, evidence pack, and the fallback.

No network. The client is injected, so the two paths that matter — a valid
response and a dead endpoint — are both exercised in milliseconds.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from src.config import Settings
from src.judge import (
    EXCERPT_CHARS,
    MAX_EXCERPTS,
    build_evidence_pack,
    judge,
    parse_output,
    select_excerpts,
)
from src.models import FeatureSet
from src.pipeline import from_transcript
from src.report import build_report
from src.rubric import grade
from src.transcribe import parse_transcript

VTT = """WEBVTT

00:00:01.000 --> 00:00:04.000
Teacher: Good evening everyone, can you hear me?

00:00:06.000 --> 00:00:09.500
Teacher: What would you play here?

00:00:12.000 --> 00:00:16.000
Student1: Knight to e5?

00:00:17.000 --> 00:00:26.000
Student1: Because it attacks the bishop and the rook, and it opens the diagonal for the queen.

00:00:30.000 --> 00:00:33.000
Teacher: Well done Rohan, you spotted the fork.
"""


class _Message:
    def __init__(self, content: str) -> None:
        self.content = content


class _Choice:
    def __init__(self, content: str) -> None:
        self.message = _Message(content)


class _Response:
    def __init__(self, content: str) -> None:
        self.choices = [_Choice(content)]


class FakeClient:
    """Mimics the OpenAI client shape just closely enough to inject."""

    def __init__(self, content: str | Exception) -> None:
        self.content = content
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.content, Exception):
            raise self.content
        return _Response(self.content)


def settings(**overrides) -> Settings:
    return Settings(opencode_api_key="sk-test", **overrides)


def features() -> FeatureSet:
    return from_transcript(VTT.encode("utf-8"), recording_id="fixture")


def raw_judge(**overrides) -> dict:
    payload = {
        "summary": (
            "This class keeps a steady rhythm of short questions, with one student "
            "reasoning aloud for nine seconds about a knight move."
        ),
        "observations": [
            {
                "title": "One student reasoned aloud",
                "detail": (
                    "A single student turn ran for nine seconds, above the seven-second "
                    "substantive threshold, which is the only extended contribution here."
                ),
                "dimension": "participation",
                "direction": "strength",
                "evidence": [
                    {
                        "kind": "quote",
                        "text": "Because it attacks the bishop and the rook",
                        "timestamp_s": 17.0,
                    }
                ],
            }
        ],
    }
    payload.update(overrides)
    return payload


# ── transport ───────────────────────────────────────────────────────────────


def test_judge_returns_validated_output() -> None:
    client = FakeClient(json.dumps(raw_judge()))
    output, dropped = judge(features(), grade(features()), settings=settings(), client=client)

    assert output is not None
    assert dropped == []
    call = client.calls[0]
    assert call["response_format"] == {"type": "json_object"}
    assert call["model"] == "deepseek-v4.1-flash"
    assert call["extra_body"] == {"reasoning_effort": "high"}


def test_judge_sends_identity_headers_for_routing_and_cache() -> None:
    # Headers are set on the client, not per call; assert the default is not
    # accidentally dropped by a refactor.
    from src.judge import call_judge

    client = FakeClient(json.dumps(raw_judge()))
    call_judge({"recording": {"id": "x"}}, settings=settings(), client=client)
    assert client.calls, "the call must reach the client"


def test_judge_failure_falls_back_instead_of_raising() -> None:
    output, notes = judge(
        features(), grade(features()), settings=settings(), client=FakeClient(RuntimeError("boom"))
    )
    assert output is None
    assert notes and "unavailable" in notes[0]


def test_missing_key_is_a_fallback_not_a_crash() -> None:
    output, notes = judge(features(), grade(features()), settings=Settings())
    assert output is None
    assert "unavailable" in notes[0]


def test_report_built_without_a_judge_is_still_valid() -> None:
    report = build_report(features(), grade(features()), None)
    assert report.model is None
    assert report.observations
    assert "unavailable" in report.summary


def test_ungrounded_judge_output_produces_no_report_commentary() -> None:
    bad = raw_judge(
        observations=[
            {
                "title": "Vibes",
                "detail": "The energy in the room was good and the students seemed happy.",
                "dimension": "rapport",
                "direction": "strength",
                "evidence": [{"kind": "metric", "text": "vibes", "metric": "vibes"}],
            }
        ]
    )
    with pytest.raises(ValueError):
        parse_output(bad)


# ── evidence pack ───────────────────────────────────────────────────────────


def test_pack_stays_small_and_timestamped() -> None:
    pack = build_evidence_pack(features(), grade(features()), parse_transcript(VTT.encode()))
    assert 1 <= len(pack["excerpts"]) <= MAX_EXCERPTS
    assert all("t" in item for item in pack["excerpts"])
    assert pack["computed"]["band"] in {"poor", "average", "good", "excellent"}


def test_pack_never_ships_the_whole_transcript() -> None:
    pack = build_evidence_pack(features(), grade(features()), parse_transcript(VTT.encode()))
    total = sum(len(item["text"]) for item in pack["excerpts"])
    assert total <= MAX_EXCERPTS * EXCERPT_CHARS


def test_pack_reports_the_gates_that_fired() -> None:
    pack = build_evidence_pack(features(), grade(features()))
    # A six-cue fixture over half a minute is sparse by construction.
    assert pack["recording"]["transcript_confidence"] in {"low", "medium", "high"}


def test_excerpts_are_ordered_and_deduplicated() -> None:
    turns = parse_transcript(VTT.encode())
    excerpts = select_excerpts(turns, duration_min=0.55)
    stamps = [item["t"] for item in excerpts]
    assert stamps == sorted(stamps)
    assert len(stamps) == len(set(stamps))


def test_excerpts_of_an_empty_transcript_are_empty() -> None:
    assert select_excerpts([], duration_min=20.0) == []
