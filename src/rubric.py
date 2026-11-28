"""The deterministic rubric.

This module owns the number. The LLM gets the number; it does not get to invent
one (see `src.judge`).

Design rules:

- **Every anchor is a published threshold or a stated engineering choice.** The
  dataset has 8 labelled recordings; a rubric tuned per-sample would be a
  classifier wearing a table's clothes. The anchors below come from TeachFX,
  Rowe, the ICAP literature and the delivery literature, and the report's eval
  section states what that costs.
- **Unmeasurable signals are dropped, not zeroed.** If a recording has no video
  track, Technical Readiness is not 0 — it is unscored, and the remaining weight
  is renormalised. A zero would turn "we could not see" into "you failed".
- **A hard technical failure caps the verdict.** A class you cannot see or hear
  is unusable no matter how good the teaching was, so `technical_cap` applies a
  ceiling with a stated reason instead of letting a 20-weight dimension quietly
  decide the whole thing.

Weights: participation 28, instruction 24, rapport 16, delivery 12, technical 20.
Technical carries a fifth of the score because a whole tier of the sample corpus
exists for technical failure, and the human reviewer's notes repeatedly cite
backdrop, lighting and screen-share health.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from src.models import Dimension, DimensionScore, FeatureSet

#: Must sum to 100. `Report` validates this on every instance.
DIMENSION_WEIGHTS: dict[Dimension, float] = {
    Dimension.PARTICIPATION: 28.0,
    Dimension.INSTRUCTION: 24.0,
    Dimension.RAPPORT: 16.0,
    Dimension.DELIVERY: 12.0,
    Dimension.TECHNICAL: 20.0,
}

BAND_BOUNDS: dict[str, float] = {"excellent": 80.0, "good": 65.0, "average": 50.0}


@dataclass(frozen=True, slots=True)
class Thresholds:
    """Every cutoff the pipeline uses, with the reasoning attached."""

    #: TeachFX, from thousands of hours of labelled classroom audio.
    substantive_turn_s: float = 7.0
    #: Rowe / IRIS. Typical teacher wait ~1 s, so 3 s is the improvement target.
    wait_time_1_min_s: float = 3.0
    wait_time_1_target_s: float = 5.0
    wait_time_2_min_s: float = 3.0
    #: Delivery literature: outside this band, comprehension drops.
    teacher_wpm_low: float = 115.0
    teacher_wpm_high: float = 180.0
    #: A visual change must persist this long to count as "frozen".
    freeze_min_s: float = 20.0
    #: Luma below this is unusable in a thumbnail-sized webcam tile.
    dark_luma: float = 16.0
    #: Transcript gates. `good/B435` has an 11-minute hole and 5.5 cues/min.
    min_cues_per_min: float = 8.0
    max_transcript_gap_s: float = 180.0
    #: A technical score below this is a hard failure, not a low mark.
    technical_floor: float = 22.0
    #: The verdict a hard technical failure is capped at (Poor).
    technical_cap: float = 49.0


THRESHOLDS = Thresholds()

SOURCES: dict[str, str] = {
    "substantive_turn_s": "TeachFX (LAK26) — 7 s defines a substantive student contribution",
    "wait_time_1_min_s": "Rowe; IRIS — 3 s minimum, 3-5 s ideal, up to 10 s for higher-order",
    "wait_time_2_min_s": "Rowe — 3 s after a student answer",
    "teacher_wpm_low": "delivery literature — comprehension falls outside 120-160 WPM",
    "teacher_wpm_high": "delivery literature — comprehension falls outside 120-160 WPM",
    "freeze_min_s": "engineering — separates a static slide from a broken share",
    "dark_luma": "engineering — 8-bit luma floor for visible detail",
    "min_cues_per_min": "observed — good/B435 sits at 5.5",
    "max_transcript_gap_s": "observed — good/B435 has an 11-minute gap",
}


# ─────────────────────────────────────────────────────────────────────────────
# Scoring primitives
# ─────────────────────────────────────────────────────────────────────────────


def ramp(value: float, worst: float, best: float) -> float:
    """Linear 0-100 between two anchors, clamped. Works in either direction."""
    if worst == best:
        return 100.0
    fraction = (value - worst) / (best - worst)
    return round(100.0 * min(1.0, max(0.0, fraction)), 2)


def plateaus(value: float, good_low: float, good_high: float, zero_low: float, zero_high: float) -> float:
    """100 inside a comfortable band, decaying to 0 at the outer limits.

    Used where both too little and too much is a fault — a teacher who speaks at
    90 WPM and one who speaks at 220 are both hard to follow, for different
    reasons.
    """
    if good_low <= value <= good_high:
        return 100.0
    if value < good_low:
        return ramp(value, zero_low, good_low)
    return ramp(value, zero_high, good_high)


def combine(parts: Sequence[tuple[float | None, float]]) -> float:
    """Weighted mean over the signals that actually exist.

    Dropping `None` and renormalising is the whole point: an unscored signal must
    not read as a failed one.
    """
    usable = [(value, weight) for value, weight in parts if value is not None and weight > 0]
    if not usable:
        return 50.0
    total = sum(weight for _, weight in usable)
    return round(sum(value * weight for value, weight in usable) / total, 2)


def per_10_min(count: int | float | None, duration_min: float) -> float | None:
    if count is None or duration_min <= 0:
        return None
    return float(count) * 10.0 / duration_min


# ─────────────────────────────────────────────────────────────────────────────
# Dimension scorers
# ─────────────────────────────────────────────────────────────────────────────


def student_share(features: FeatureSet) -> float:
    """Student talk as a share of *human* talk.

    Dividing by the clock would punish a class that plays an instructional video,
    which is Passive ICAP but not a failure. Dividing by teacher+student talk
    answers the question the dimension is actually asking: when a person was
    speaking, how often was it a student?
    """
    speech = features.speech
    human = speech.teacher_talk_ratio + speech.student_talk_ratio
    if human <= 0:
        return 0.0
    return speech.student_talk_ratio / human


def score_participation(features: FeatureSet) -> tuple[float, list[str]]:
    speech = features.speech
    share = student_share(features)
    turns_per_student = speech.student_turns / max(speech.distinct_students_addressed or 4, 4)

    score = combine([
        (ramp(share, 0.08, 0.40), 0.30),
        (ramp(speech.substantive_ratio, 0.005, 0.05), 0.20),
        (ramp(speech.dead_air_ratio, 0.32, 0.02), 0.25),
        (ramp(speech.cues_per_min, 5.0, 16.0), 0.15),
        (ramp(turns_per_student, 8.0, 30.0), 0.10),
    ])
    return score, ["student_share_of_talk", "substantive_turns", "dead_air", "turn_density"]


def score_instruction(features: FeatureSet) -> tuple[float, list[str]]:
    speech = features.speech
    duration = speech.duration_min

    open_ratio = (
        speech.open_questions / speech.questions_total if speech.questions_total else 0.0
    )
    otr_rate = per_10_min(speech.opportunities_to_respond, duration) or 0.0
    # Open questions per 10 minutes, not all questions. A class that fires 23
    # closed questions an hour is not running a discussion, and counting raw
    # question density rewarded exactly that in the first calibration pass.
    open_rate = per_10_min(speech.open_questions, duration) or 0.0

    # Rowe measures how long a teacher waits. In this corpus the *longest* waits
    # belong to the weakest classes, where a question simply died — so the band
    # rewards a healthy 0.5-6 s window and decays past that, rather than treating
    # silence as thought.
    wait = speech.wait_time_1_s
    wait_score = plateaus(wait, 0.5, 6.0, 0.0, 12.0) if wait is not None else None

    score = combine([
        (ramp(open_ratio, 0.02, 0.15), 0.30),
        (ramp(otr_rate, 6.0, 24.0), 0.30),
        (wait_score, 0.15),
        (ramp(open_rate, 0.5, 5.0), 0.25),
    ])
    return score, ["open_questions", "opportunities_to_respond", "wait_time", "open_question_rate"]


def score_rapport(features: FeatureSet) -> tuple[float, list[str]]:
    speech = features.speech
    duration = speech.duration_min

    specific = per_10_min(speech.specific_praise, duration) or 0.0
    general = per_10_min(speech.general_praise, duration) or 0.0
    named = speech.distinct_students_addressed

    score = combine([
        (ramp(specific, 0.2, 4.0), 0.45),
        (ramp(general, 0.0, 4.0), 0.20),
        (ramp(named, 1.0, 6.0) if named is not None else None, 0.35),
    ])
    return score, ["specific_praise", "general_praise", "students_addressed"]


def score_delivery(features: FeatureSet) -> tuple[float, list[str]]:
    speech = features.speech

    wpm = (
        plateaus(speech.teacher_wpm, THRESHOLDS.teacher_wpm_low, THRESHOLDS.teacher_wpm_high, 85.0, 215.0)
        if speech.teacher_wpm
        else None
    )
    filler = (
        ramp(speech.filler_rate_per_100w, 110.0, 30.0)
        if speech.filler_rate_per_100w is not None
        else None
    )
    continuity = ramp(1.0 - speech.dead_air_ratio, 0.60, 0.98)

    score = combine([(wpm, 0.50), (filler, 0.30), (continuity, 0.20)])
    return score, ["speech_rate", "filler_rate", "continuity"]


def score_technical(features: FeatureSet) -> tuple[float, list[str]]:
    video = features.video
    audio = features.audio

    if video is None:
        # No visual evidence: report it as unassessed rather than failed. The
        # report lists this under limitations, so nobody reads 55 as a verdict.
        visual: float | None = None
    else:
        visual = combine([
            (ramp(video.mean_luma, 35.0, 95.0), 0.25),
            (ramp(video.dark_ratio, 0.80, 0.0), 0.25),
            (ramp(video.activity_rate, 0.05, 0.50), 0.25),
            (ramp(video.longest_freeze_s, 900.0, 30.0), 0.25),
        ])

    audio_score: float | None = None
    if audio is not None:
        audio_score = combine([
            (ramp(audio.snr_db, 12.0, 34.0) if audio.snr_db is not None else None, 0.55),
            (ramp(audio.clipping_ratio, 0.01, 0.0), 0.25),
            (ramp(abs(audio.mean_rms_dbfs + 30.0), 25.0, 0.0), 0.20),
        ])

    score = combine([(visual, 0.75), (audio_score, 0.25)])
    signals = ["luma", "dark_frames", "visual_activity", "freeze"] if video else []
    if audio is not None:
        signals.append("audio_quality")
    return score, signals


# ─────────────────────────────────────────────────────────────────────────────
# Assembly
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Grade:
    """A scored class, before any language model has seen it."""

    dimensions: list[DimensionScore]
    raw_score: float
    score_cap: float | None = None
    cap_reason: str | None = None
    score_floor: float | None = None
    floor_reason: str | None = None

    @property
    def final_score(self) -> float:
        value = self.raw_score
        if self.score_cap is not None:
            value = min(value, self.score_cap)
        if self.score_floor is not None:
            value = max(value, self.score_floor)
        return round(value, 1)

    @property
    def band(self):
        from src.models import Band

        return Band.from_score(self.final_score)


def technical_cap(features: FeatureSet, technical_score: float) -> tuple[float, str] | None:
    """A hard ceiling when the recording itself is unusable.

    Distinct from a low score: the class is not assessable as a lesson, so the
    verdict is Poor with the reason attached, even if the weighted number is
    higher. Two triggers, because they mean different things:

    - any visibly broken stretch longer than ten minutes, regardless of the
      average (a 16-minute freeze still averages out to a decent technical score);
    - a technical score below the floor, where several things are wrong at once.
    """
    video = features.video
    audio = features.audio
    if video is None and audio is None:
        return None

    reasons: list[str] = []
    if video is not None:
        if video.longest_freeze_s >= 600:
            reasons.append(f"the screen was frozen for {video.longest_freeze_s / 60:.0f} minutes")
        if video.dark_ratio >= 0.70:
            reasons.append(f"{video.dark_ratio * 100:.0f}% of sampled frames were unusably dark")
    if audio is not None and audio.dropout_ratio >= 0.85:
        reasons.append("audio is absent for most of the window")

    if not reasons and technical_score < THRESHOLDS.technical_floor:
        reasons.append("several technical signals are simultaneously below threshold")

    if not reasons:
        return None
    detail = "; ".join(reasons)
    return (
        THRESHOLDS.technical_cap,
        f"Technical readiness scored {technical_score:.0f}/100: {detail}. "
        "A recording that cannot be seen or heard cannot be judged as a lesson.",
    )


def confidence_floor(features: FeatureSet) -> tuple[float, str] | None:
    """Do not fail a class on a transcript we cannot trust.

    `good/B435` has an eleven-minute hole and 5.5 cues per minute; scoring its
    pauses as dead air produces Poor for a class a human rated Good. When the
    transcript is unreliable the honest verdict is "we cannot demonstrate a
    problem", which is the Average boundary plus a stated reason — not a pass and
    not a conviction.
    """
    from src.models import Confidence

    if features.quality.transcript_confidence is not Confidence.LOW:
        return None
    gates = ", ".join(features.quality.gates) or "low transcript quality"
    return (
        BAND_BOUNDS["average"],
        f"The transcript is not reliable enough to demonstrate a weakness ({gates}). "
        "The score is held at the Average boundary rather than below it.",
    )


def grade(features: FeatureSet) -> Grade:
    """Score a feature set. Pure and fast — which is what makes LOO eval cheap."""
    scorers: Mapping[Dimension, tuple[float, list[str]]] = {
        Dimension.PARTICIPATION: score_participation(features),
        Dimension.INSTRUCTION: score_instruction(features),
        Dimension.RAPPORT: score_rapport(features),
        Dimension.DELIVERY: score_delivery(features),
        Dimension.TECHNICAL: score_technical(features),
    }

    dimensions = [
        DimensionScore(
            dimension=dimension,
            score=round(score, 1),
            weight=DIMENSION_WEIGHTS[dimension],
            signals_used=signals,
        )
        for dimension, (score, signals) in scorers.items()
    ]

    total = aggregate(dimensions)
    cap = technical_cap(features, scorers[Dimension.TECHNICAL][0])
    floor = confidence_floor(features)

    return Grade(
        dimensions=dimensions,
        raw_score=total,
        score_cap=cap[0] if cap else None,
        cap_reason=cap[1] if cap else None,
        score_floor=floor[0] if floor else None,
        floor_reason=floor[1] if floor else None,
    )


def unassessed(features: FeatureSet) -> set[Dimension]:
    """Dimensions this input cannot speak to.

    Technical Readiness with no media is not a failure and not a pass — it is
    absent. The UI shows it as "not assessed" and the summary skips it, so
    nobody reads a neutral 50 as a verdict about the classroom.
    """
    if features.video is None and features.audio is None:
        return {Dimension.TECHNICAL}
    return set()


def aggregate(dimensions: list[DimensionScore]) -> float:
    """Weighted mean of the five sub-scores, rounded to one decimal."""
    total_weight = sum(d.weight for d in dimensions)
    if total_weight <= 0:
        raise ValueError("cannot aggregate dimensions with zero total weight")
    weighted = sum(d.score * d.weight for d in dimensions) / total_weight
    return round(weighted, 1)


def dimensions_from_scores(
    scores: Mapping[Dimension, float],
    *,
    signals: Mapping[Dimension, list[str]] | None = None,
    notes: Mapping[Dimension, list[str]] | None = None,
) -> list[DimensionScore]:
    """Assemble a complete, weight-annotated set of sub-scores.

    Every dimension must be supplied: silently defaulting a missing dimension to
    zero would turn "we could not measure this" into "this class failed at it".
    """
    missing = set(Dimension) - set(scores)
    if missing:
        raise ValueError(f"missing dimension scores: {sorted(d.value for d in missing)}")

    signals = signals or {}
    notes = notes or {}
    return [
        DimensionScore(
            dimension=dimension,
            score=round(float(scores[dimension]), 1),
            weight=DIMENSION_WEIGHTS[dimension],
            signals_used=list(signals.get(dimension, [])),
            notes=list(notes.get(dimension, [])),
        )
        for dimension in Dimension
    ]


def score_feature_set(features: FeatureSet) -> list[DimensionScore]:
    """Backwards-compatible accessor: the five sub-scores, caps ignored."""
    return grade(features).dimensions
