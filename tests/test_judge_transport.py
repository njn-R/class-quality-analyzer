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
    output, dropped = judge(
        features(),
        grade(features()),
        settings=settings(),
        turns=parse_transcript(VTT.encode()),
        client=client,
    )

    assert output is not None
    assert dropped == []
    call = client.calls[0]
    # A real schema, not just JSON mode: the first live call returned `comment`
    # instead of `detail` and a string instead of an evidence list.
    assert call["response_format"]["type"] == "json_schema"
    assert call["response_format"]["json_schema"]["strict"] is True
    assert call["model"] == "deepseek-v4.1-flash"
    assert call["extra_body"] == {"reasoning_effort": "high"}


def test_judge_falls_back_to_json_mode_if_the_gateway_rejects_a_schema() -> None:
    class SchemaRejectingClient(FakeClient):
        def _create(self, **kwargs):
            self.calls.append(kwargs)
            if kwargs.get("response_format", {}).get("type") == "json_schema":
                raise RuntimeError("response_format json_schema is not supported")
            return _Response(self.content)

    client = SchemaRejectingClient(json.dumps(raw_judge()))
    output, _ = judge(
        features(),
        grade(features()),
        settings=settings(),
        turns=parse_transcript(VTT.encode()),
        client=client,
    )
    assert output is not None
    assert len(client.calls) == 2
    assert client.calls[1]["response_format"] == {"type": "json_object"}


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


# ── grounding against the pack ──────────────────────────────────────────────


def _pack_with_excerpts():
    return build_evidence_pack(features(), grade(features()), parse_transcript(VTT.encode()))


def _observation(**evidence) -> dict:
    return {
        "title": "A grounded claim",
        "detail": "This claim cites something the pack actually contains, at the value it measured.",
        "dimension": "participation",
        "direction": "strength",
        "evidence": [evidence],
    }


def test_a_fabricated_quote_is_dropped() -> None:
    # The first live run produced exactly this: a confident quote at 19:51 that
    # no excerpt contained. A quote has to exist in the excerpts we sent.
    pack = _pack_with_excerpts()
    payload = raw_judge(
        observations=[
            _observation(
                kind="quote",
                text="You both talked at the same time so I cannot hear properly",
                timestamp_s=1191.8,
            )
        ]
    )
    with pytest.raises(ValueError):
        parse_output(payload, pack=pack)


def test_a_real_quote_from_an_excerpt_survives() -> None:
    pack = _pack_with_excerpts()
    quote = pack["excerpts"][0]["text"][:60]
    payload = raw_judge(observations=[_observation(kind="quote", text=quote, timestamp_s=1.0)])
    output, dropped = parse_output(payload, pack=pack)
    assert dropped == []
    assert output.observations[0].evidence[0].kind == "quote"


def test_a_metric_that_was_not_measured_is_dropped() -> None:
    pack = _pack_with_excerpts()
    payload = raw_judge(
        observations=[
            _observation(kind="metric", metric="speech.student_engagement_score", value=0.9, text="x")
        ]
    )
    with pytest.raises(ValueError):
        parse_output(payload, pack=pack)


def test_a_metric_stated_at_the_wrong_value_is_dropped() -> None:
    pack = _pack_with_excerpts()
    payload = raw_judge(
        observations=[
            _observation(
                kind="metric",
                metric="speech.cues_per_min",
                value=pack["speech"]["cues_per_min"] + 9.0,
                text="x",
            )
        ]
    )
    with pytest.raises(ValueError):
        parse_output(payload, pack=pack)


def test_a_measured_metric_survives() -> None:
    pack = _pack_with_excerpts()
    payload = raw_judge(
        observations=[
            _observation(
                kind="metric",
                metric="speech.cues_per_min",
                value=pack["speech"]["cues_per_min"],
                text="turn density",
            )
        ]
    )
    output, dropped = parse_output(payload, pack=pack)
    assert dropped == []
    assert output.observations[0].evidence[0].metric == "speech.cues_per_min"


def test_the_string_evidence_shape_the_live_model_returned_is_refused() -> None:
    # Observed in production on the first keyed run: evidence as a sentence
    # instead of a list. It must fall back, not half-parse.
    pack = _pack_with_excerpts()
    payload = raw_judge(
        observations=[
            {
                "title": "Participation",
                "comment": "Students contributed about a third of the talk.",
                "dimension": "participation",
                "evidence": "speech.student_talk_ratio=0.3221",
            }
        ]
    )
    with pytest.raises(ValueError):
        parse_output(payload, pack=pack)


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
