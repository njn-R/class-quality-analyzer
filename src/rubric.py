"""The deterministic rubric.

This module owns the number. The LLM gets the number; it does not get to invent
one (see `src.judge`).

Phase 1 contains the parts that are pure data and arithmetic: dimension weights,
the sourced thresholds every extractor must be measured against, and the
weighted aggregation that produces a score. The per-signal mapping from
`FeatureSet` to five sub-scores lands in Phase 3 — until then
`score_feature_set` raises rather than returning a plausible-looking guess.

Why weights look like this: Technical Readiness carries 20 of 100 because a
fifth of the sample corpus is a whole tier for technical failure, and the human
reviewer's notes repeatedly mention backdrop, lighting and screen-share health
(PLAN.md §3, §4).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from src.models import Dimension, DimensionScore, FeatureSet

#: Must sum to 100. `Report` validates this on every instance.
DIMENSION_WEIGHTS: dict[Dimension, float] = {
    Dimension.PARTICIPATION: 28.0,
    Dimension.INSTRUCTION: 24.0,
    Dimension.RAPPORT: 16.0,
    Dimension.DELIVERY: 12.0,
    Dimension.TECHNICAL: 20.0,
}

#: Band boundaries, inclusive at the bottom. Kept here as well as in
#: `Band.from_score` so the UI can render the scale without importing enums.
BAND_BOUNDS: dict[str, float] = {"excellent": 80.0, "good": 65.0, "average": 50.0}


@dataclass(frozen=True, slots=True)
class Thresholds:
    """Every cutoff the pipeline uses, with the reasoning attached.

    These are not tuned constants — they are the published ones, chosen before
    looking at the sample labels so the rubric cannot be a fit to 8 recordings.
    """

    #: TeachFX, from thousands of hours of labelled classroom audio.
    substantive_turn_s: float = 7.0

    #: Rowe's wait-time research. Typical teacher waits ~1 s, so 3 s is the
    #: improvement target and 1 s is the baseline, not a neutral value.
    wait_time_1_min_s: float = 3.0
    wait_time_1_target_s: float = 5.0
    wait_time_2_min_s: float = 3.0

    #: Delivery literature: outside this band, comprehension drops.
    teacher_wpm_low: float = 120.0
    teacher_wpm_high: float = 160.0

    #: A visual change must persist at least this long to count as "frozen"
    #: rather than as a static slide.
    freeze_min_s: float = 20.0

    #: Luma below this is unusable in a thumbnail-sized webcam tile.
    dark_luma: float = 16.0

    #: Transcript gates. `good/B435` has an 11-minute hole and 5.5 cues/min;
    #: both trips fire on it, which is the point.
    min_cues_per_min: float = 8.0
    max_transcript_gap_s: float = 180.0


THRESHOLDS = Thresholds()

SOURCES: dict[str, str] = {
    "substantive_turn_s": "TeachFX (LAK26) — 7 s defines a substantive student contribution",
    "wait_time_1_min_s": "Rowe; IRIS Center — 3 s minimum, 3-5 s ideal, up to 10 s for higher-order",
    "wait_time_2_min_s": "Rowe — 3 s after a student answer",
    "teacher_wpm_low": "delivery literature — 120-160 WPM comprehension band",
    "teacher_wpm_high": "delivery literature — 120-160 WPM comprehension band",
    "freeze_min_s": "engineering choice — separates a static slide from a broken share",
    "dark_luma": "engineering choice — 8-bit luma floor for visible detail",
    "min_cues_per_min": "observed — good/B435 sits at 5.5",
    "max_transcript_gap_s": "observed — good/B435 has an 11-minute gap",
}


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
    """Map measured features onto five sub-scores.

    Phase 3. Deliberately unimplemented rather than stubbed with a plausible
    formula: a placeholder that returns 50 would pass every smoke test and then
    silently ship as the real scorer.
    """
    raise NotImplementedError(
        "Rubric scoring lands in Phase 3 — see PLAN.md §1a. "
        f"Received features for {features.recording_id}."
    )
