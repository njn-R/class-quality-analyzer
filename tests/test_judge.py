"""Judge-output and report-assembly tests.

The point of `parse_output` is that a half-anchored claim dies before it reaches a
user. The point of `template_report` is that a dead LLM does not produce a dead
app.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.judge import limitations_for, parse_output
from src.models import (
    AudioFeatures,
    Band,
    Confidence,
    Dimension,
    FeatureSet,
    JudgeOutput,
    QualityFlags,
    SpeechFeatures,
    VideoFeatures,
)
from src.report import render_markdown, template_report
from src.rubric import Grade, aggregate, dimensions_from_scores


def good_observation(**overrides) -> dict:
    payload = {
        "title": "Students spoke in long turns",
        "detail": (
            "Turn density ran at 17.5 cues per minute, far above the 10-12 typical "
            "of the rest of the corpus, and a third of student turns exceeded the "
            "7-second substantive threshold."
        ),
        "dimension": "participation",
        "direction": "strength",
        "evidence": [
            {
                "kind": "metric",
                "text": "turn density",
                "metric": "speech.cues_per_min",
                "value": 17.5,
            }
        ],
    }
    payload.update(overrides)
    return payload


def raw_judge(**overrides) -> dict:
    payload = {
        "summary": (
            "This class kept students talking throughout the analysed window, with "
            "short dead air and frequent individual questioning."
        ),
        "observations": [good_observation()],
    }
    payload.update(overrides)
    return payload


# ── parse_output ────────────────────────────────────────────────────────────


def test_anchored_output_is_kept() -> None:
    result, dropped = parse_output(raw_judge())
    assert isinstance(result, JudgeOutput)
    assert len(result.observations) == 1
    assert dropped == []


def test_observation_with_no_evidence_is_dropped_not_softened() -> None:
    raw = raw_judge(observations=[good_observation(), good_observation(title="Vibes", evidence=[])])
    result, dropped = parse_output(raw)
    assert len(result.observations) == 1
    assert dropped == ["Vibes"]


def test_one_bad_evidence_item_sinks_the_whole_observation() -> None:
    # A real quote plus an invented metric is still an invented metric.
    mixed = good_observation(
        title="Mixed evidence",
        evidence=[
            {"kind": "quote", "text": "What would you play?", "timestamp_s": 120.0},
            {"kind": "metric", "text": "engagement score", "metric": "engagement"},
        ],
    )
    result, dropped = parse_output(raw_judge(observations=[mixed, good_observation()]))
    assert dropped == ["Mixed evidence"]
    assert len(result.observations) == 1


def test_all_observations_dropped_is_a_failure_not_an_empty_report() -> None:
    with pytest.raises(ValueError, match="no anchored observations"):
        parse_output(raw_judge(observations=[good_observation(title="Vibes", evidence=[])]))


def test_non_object_payload_fails_loudly() -> None:
    with pytest.raises(ValueError, match="expected a JSON object"):
        parse_output(["not", "an", "object"])  # type: ignore[arg-type]


# ── adjustment contract ─────────────────────────────────────────────────────


def test_judge_cannot_adjust_by_more_than_ten() -> None:
    with pytest.raises(ValidationError):
        JudgeOutput.model_validate(
            raw_judge(score_adjustment=15, adjustment_reason="I disagreed with the rubric.")
        )


def test_judge_adjustment_needs_a_reason() -> None:
    with pytest.raises(ValidationError, match="adjustment_reason"):
        JudgeOutput.model_validate(raw_judge(score_adjustment=-8))


def test_justified_adjustment_is_accepted() -> None:
    out = JudgeOutput.model_validate(
        raw_judge(
            score_adjustment=6,
            adjustment_reason="The final five minutes contain a structured recap the features miss.",
        )
    )
    assert out.score_adjustment == 6


# ── template fallback ───────────────────────────────────────────────────────

SCORES = {
    Dimension.PARTICIPATION: 42.0,
    Dimension.INSTRUCTION: 55.0,
    Dimension.RAPPORT: 61.0,
    Dimension.DELIVERY: 74.0,
    Dimension.TECHNICAL: 88.0,
}


def feature_set(**overrides) -> FeatureSet:
    speech = SpeechFeatures(
        duration_min=20.0,
        cues_per_min=12.0,
        teacher_talk_ratio=0.60,
        student_talk_ratio=0.35,
        student_turns=120,
        substantive_turns=40,
        substantive_ratio=0.33,
        dead_air_ratio=0.05,
        questions_total=30,
    )
    payload = dict(
        recording_id="fixture",
        source="vtt",
        duration_min=20.0,
        window_min=20.0,
        speech=speech,
    )
    payload.update(overrides)
    return FeatureSet(**payload)


def test_template_report_is_valid_and_anchored() -> None:
    dimensions = dimensions_from_scores(SCORES)
    scored = Grade(dimensions=dimensions, raw_score=aggregate(dimensions))
    report = template_report(feature_set(), scored)

    # 42/55/61/74/88 at 28/24/16/12/20 weights = 61.2, which is Average, not Poor.
    assert report.computed_score == pytest.approx(61.2)
    assert report.computed_score == pytest.approx(aggregate(dimensions))
    assert report.band is Band.AVERAGE
    assert report.model is None
    assert report.observations
    for obs in report.observations:
        assert obs.evidence
        assert all(ev.kind == "metric" for ev in obs.evidence)


def test_template_report_scales_with_the_scores() -> None:
    strong = template_report(
        feature_set(),
        Grade(
            dimensions=dimensions_from_scores({d: 90.0 for d in Dimension}),
            raw_score=90.0,
        ),
    )
    assert strong.band is Band.EXCELLENT
    assert strong.action.value == "healthy"


def test_degraded_transcript_shows_up_as_a_limitation() -> None:
    flags = QualityFlags(transcript_confidence=Confidence.LOW, gates=["low_turn_density<8/min"])
    fs = feature_set(quality=flags)
    assert any("unreliable" in line for line in limitations_for(fs))


def test_missing_media_is_stated_rather_than_guessed() -> None:
    # No video and no audio: the report must not claim it reviewed the sound.
    assert any("No media was analysed" in line for line in limitations_for(feature_set()))


def test_missing_video_only_mentions_the_audio_it_did_read() -> None:
    audio = AudioFeatures(mean_rms_dbfs=-28.0, noise_floor_dbfs=-62.0, snr_db=30.0)
    fs = feature_set(audio=audio)
    assert any("cover audio only" in line for line in limitations_for(fs))


def test_keyframe_sampling_is_disclosed_when_video_exists() -> None:
    video = VideoFeatures(frames_sampled=540, mean_luma=99.0)
    fs = feature_set(video=video)
    assert any("keyframes only" in line for line in limitations_for(fs))


# ── markdown ────────────────────────────────────────────────────────────────


def test_markdown_contains_the_verdict_and_every_dimension() -> None:
    report = template_report(
        feature_set(),
        Grade(
            dimensions=dimensions_from_scores(SCORES),
            raw_score=aggregate(dimensions_from_scores(SCORES)),
        ),
    )
    md = render_markdown(report)
    assert "Class quality: Average" in md
    assert "Score 61.2/100" in md
    for dimension in Dimension:
        assert dimension.title in md
