"""Contract tests.

These are the tests that matter most, because they guard the two claims the whole
submission rests on: a verdict cannot disagree with its own numbers, and a claim
cannot exist without evidence.
"""

from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from src.models import (
    Action,
    Band,
    Confidence,
    Dimension,
    Evidence,
    FeatureSet,
    Observation,
    Report,
    SpeechFeatures,
)
from src.rubric import DIMENSION_WEIGHTS, aggregate, dimensions_from_scores

# ── fixtures ────────────────────────────────────────────────────────────────


def dims(score: float = 70.0) -> list:
    return dimensions_from_scores({d: score for d in Dimension})


def report(dimensions: list | None = None, **overrides) -> Report:
    dimensions = dimensions or dims()
    payload = dict(
        recording_id="fixture",
        computed_score=aggregate(dimensions),
        confidence=Confidence.HIGH,
        summary="A short summary used only to satisfy the contract in tests.",
        dimensions=dimensions,
    )
    payload.update(overrides)
    return Report(**payload)


def features() -> FeatureSet:
    return FeatureSet(
        recording_id="fixture",
        source="vtt",
        duration_min=20.0,
        window_min=20.0,
        speech=SpeechFeatures(
            duration_min=20.0,
            cues_per_min=12.0,
            teacher_talk_ratio=0.60,
            student_talk_ratio=0.35,
            shared_audio_ratio=0.02,
            student_turns=120,
            substantive_turns=40,
            substantive_ratio=0.33,
            dead_air_ratio=0.05,
            questions_total=30,
        ),
    )


# ── bands ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (100.0, Band.EXCELLENT),
        (80.0, Band.EXCELLENT),
        (79.9, Band.GOOD),
        (65.0, Band.GOOD),
        (64.9, Band.AVERAGE),
        (50.0, Band.AVERAGE),
        (49.9, Band.POOR),
        (0.0, Band.POOR),
    ],
)
def test_band_boundaries_are_inclusive_at_the_bottom(score: float, expected: Band) -> None:
    assert Band.from_score(score) is expected


def test_every_band_carries_an_action() -> None:
    assert Band.EXCELLENT.action is Action.HEALTHY
    assert Band.GOOD.action is Action.MONITOR
    assert Band.AVERAGE.action is Action.REVIEW
    assert Band.POOR.action is Action.CRITICAL


def test_band_labels_are_the_challenge_words() -> None:
    assert [b.label for b in Band] == ["Poor", "Average", "Good", "Excellent"]


# ── weights ─────────────────────────────────────────────────────────────────


def test_weights_sum_to_one_hundred() -> None:
    assert sum(DIMENSION_WEIGHTS.values()) == pytest.approx(100.0)


def test_technical_readiness_carries_weight_because_a_whole_tier_is_technical() -> None:
    # Guard rail: if someone quietly drops this to 5, the quality-issue tier
    # can no longer drag a class down to Poor.
    assert DIMENSION_WEIGHTS[Dimension.TECHNICAL] >= 15.0


def test_aggregate_is_the_weighted_mean() -> None:
    dimensions = dimensions_from_scores(
        {
            Dimension.PARTICIPATION: 40.0,
            Dimension.INSTRUCTION: 60.0,
            Dimension.RAPPORT: 80.0,
            Dimension.DELIVERY: 100.0,
            Dimension.TECHNICAL: 0.0,
        }
    )
    expected = (
        40 * 28 + 60 * 24 + 80 * 16 + 100 * 12 + 0 * 20
    ) / 100
    assert aggregate(dimensions) == pytest.approx(expected, abs=0.01)


def test_dimensions_from_scores_requires_all_five() -> None:
    with pytest.raises(ValueError, match="missing dimension scores"):
        dimensions_from_scores({Dimension.PARTICIPATION: 50.0})


# ── evidence ────────────────────────────────────────────────────────────────


def test_metric_evidence_needs_a_name_and_a_value() -> None:
    # A discriminated union, not optional fields: the shape the first live model
    # call produced — a metric citation with no value — cannot be parsed at all.
    with pytest.raises(ValidationError):
        TypeAdapter(Evidence).validate_python({"kind": "metric", "text": "turn density"})


def test_metric_evidence_may_not_carry_a_timestamp() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(Evidence).validate_python(
            {
                "kind": "metric",
                "text": "turn density",
                "metric": "speech.cues_per_min",
                "value": 17.5,
                "timestamp_s": 12.0,
            }
        )


def test_quote_evidence_must_be_anchored_to_a_timestamp() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(Evidence).validate_python(
            {"kind": "quote", "text": "What would you play here?"}
        )


def test_anchored_quote_is_accepted() -> None:
    ev = TypeAdapter(Evidence).validate_python(
        {"kind": "quote", "text": "What would you play here?", "timestamp_s": 754.0}
    )
    assert ev.timestamp_s == 754.0


def test_observation_without_evidence_is_unrepresentable() -> None:
    with pytest.raises(ValidationError):
        Observation(
            title="The class felt flat",
            detail="There was not much going on, and the students seemed uninterested.",
            dimension=Dimension.PARTICIPATION,
            direction="weakness",
            evidence=[],
        )


# ── report consistency ──────────────────────────────────────────────────────


def test_final_score_is_derived_not_supplied() -> None:
    r = report(score_adjustment=4, adjustment_reason="The transcript omits the last five minutes.")
    assert r.computed_score == pytest.approx(70.0)
    assert r.final_score == pytest.approx(74.0)
    assert r.band is Band.GOOD


def test_derived_band_follows_the_adjusted_score() -> None:
    r = report(dims(79.0), score_adjustment=9, adjustment_reason="Human-calibrated on the corpus.")
    assert r.computed_score == pytest.approx(79.0)
    assert r.final_score == pytest.approx(88.0)
    assert r.band is Band.EXCELLENT
    assert r.action is Action.HEALTHY


def test_final_score_cannot_exceed_one_hundred() -> None:
    r = report(dims(96.0), score_adjustment=10, adjustment_reason="Everything visible was strong.")
    assert r.final_score == pytest.approx(100.0)


def test_undocumented_adjustment_is_rejected() -> None:
    with pytest.raises(ValidationError, match="adjustment_reason"):
        report(score_adjustment=6)


def test_adjustment_beyond_ten_is_rejected_by_the_type() -> None:
    with pytest.raises(ValidationError):
        report(score_adjustment=11, adjustment_reason="Wanted to say 81 instead of 70.")


def test_computed_score_must_match_the_published_dimensions() -> None:
    with pytest.raises(ValidationError, match="does not match the weighted"):
        report(computed_score=92.0)


def test_duplicate_dimensions_are_rejected() -> None:
    duplicated = dims()[:-1] + [dims()[0]]
    with pytest.raises(ValidationError):
        report(dimensions=duplicated)


def test_weights_must_sum_to_one_hundred() -> None:
    broken = dims()
    broken[0].weight = 30.0
    with pytest.raises(ValidationError, match="weights must sum to 100"):
        report(dimensions=broken)


# ── feature contract ────────────────────────────────────────────────────────


def test_talk_ratios_cannot_exceed_the_clock() -> None:
    with pytest.raises(ValidationError, match="exceeds 1.0"):
        SpeechFeatures(
            duration_min=20.0,
            cues_per_min=10.0,
            teacher_talk_ratio=0.8,
            student_talk_ratio=0.5,
            student_turns=10,
        )


def test_substantive_turns_cannot_exceed_student_turns() -> None:
    with pytest.raises(ValidationError, match="cannot exceed student_turns"):
        SpeechFeatures(
            duration_min=20.0,
            cues_per_min=10.0,
            teacher_talk_ratio=0.6,
            student_talk_ratio=0.3,
            student_turns=10,
            substantive_turns=11,
        )


def test_feature_set_fixture_is_valid() -> None:
    assert features().speech.cues_per_min == 12.0
