"""The data contract for the classroom quality analyser.

Every stage of the pipeline — feature extraction, scoring, the LLM judge, the
report — speaks in these models. Three properties matter more than convenience:

1. **A claim cannot exist without its evidence.** `Observation` requires at least
   one `Evidence` item, and evidence is either a measured metric (name + value)
   or a timestamped quote. There is no third option, so "the class felt flat"
   cannot be represented.

2. **The LLM cannot move the verdict.** The judge returns a `score_adjustment`
   constrained to -10..+10. The final score is *derived* from
   `computed_score + score_adjustment`, never supplied, so the clamp holds by
   construction rather than by validation.

3. **The band cannot disagree with the score.** `band`, `action` and
   `final_score` are computed fields, so an inconsistent report is unrepresentable.

Source of the numbers: PLAN.md §4 (rubric) and §7a (judge contract).
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

# ─────────────────────────────────────────────────────────────────────────────
# Verdict vocabulary
# ─────────────────────────────────────────────────────────────────────────────

class Band(str, Enum):
    """The four verdicts the challenge asks for."""

    POOR = "poor"
    AVERAGE = "average"
    GOOD = "good"
    EXCELLENT = "excellent"

    @classmethod
    def from_score(cls, score: float) -> "Band":
        """Map a 0-100 score onto a band.

        Boundaries are inclusive at the bottom: 80.0 is Excellent, 79.99 is Good.
        """
        if score >= 80.0:
            return cls.EXCELLENT
        if score >= 65.0:
            return cls.GOOD
        if score >= 50.0:
            return cls.AVERAGE
        return cls.POOR

    @property
    def action(self) -> "Action":
        """What someone should *do* about this verdict.

        Borrowed from Wise's session-health pattern: a band that carries an
        action gets acted on, a band that carries an adjective gets ignored.
        """
        return {
            Band.EXCELLENT: Action.HEALTHY,
            Band.GOOD: Action.MONITOR,
            Band.AVERAGE: Action.REVIEW,
            Band.POOR: Action.CRITICAL,
        }[self]

    @property
    def label(self) -> str:
        return self.value.capitalize()


class Action(str, Enum):
    """Operational response attached to a band."""

    HEALTHY = "healthy"
    MONITOR = "monitor"
    REVIEW = "review"
    CRITICAL = "critical"

    @property
    def description(self) -> str:
        return {
            Action.HEALTHY: "No review needed.",
            Action.MONITOR: "Worth a quick look.",
            Action.REVIEW: "Look at this one this week.",
            Action.CRITICAL: "Look at this one today.",
        }[self]


class Dimension(str, Enum):
    """The five scored dimensions. Weights live in `src.rubric`."""

    PARTICIPATION = "participation"
    INSTRUCTION = "instruction"
    RAPPORT = "rapport"
    DELIVERY = "delivery"
    TECHNICAL = "technical"

    @property
    def title(self) -> str:
        return {
            Dimension.PARTICIPATION: "Participation & Interaction",
            Dimension.INSTRUCTION: "Instructional Quality (ICAP)",
            Dimension.RAPPORT: "Rapport & Responsiveness",
            Dimension.DELIVERY: "Delivery & Presence",
            Dimension.TECHNICAL: "Technical Readiness",
        }[self]


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# ─────────────────────────────────────────────────────────────────────────────
# Transcript
# ─────────────────────────────────────────────────────────────────────────────

SpeakerRole = Literal["teacher", "student", "unknown", "shared_audio"]


class SpeakerTurn(BaseModel):
    """One cue from a VTT/SRT file, or one diarised segment from an ASR call.

    `role` is deliberately separate from `speaker`: the raw label is what the
    platform claimed, `role` is what we concluded after cross-checking talk time
    and question authorship. In `B392` and `B441` the two disagree — the captioner
    attributes the teacher's lines to student names — so the raw name is never
    trusted on its own (PLAN.md §3b).
    """

    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=0)
    start_s: float = Field(ge=0)
    end_s: float
    speaker: str = Field(min_length=1)
    role: SpeakerRole = "unknown"
    text: str = ""
    word_count: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _timing(self) -> "SpeakerTurn":
        if self.end_s < self.start_s:
            raise ValueError(
                f"turn {self.index}: end_s ({self.end_s}) precedes start_s ({self.start_s})"
            )
        return self

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s


# ─────────────────────────────────────────────────────────────────────────────
# Features
# ─────────────────────────────────────────────────────────────────────────────


class SpeechFeatures(BaseModel):
    """Everything derivable from timings + speaker labels alone.

    Ratios are shares of total class time and must be in [0, 1]. Fields that
    cannot be computed (no questions asked, no words transcribed) are `None`
    rather than zero — zero would read as a measured failure, and `None` lets
    the rubric drop the signal instead of penalising it.
    """

    model_config = ConfigDict(extra="forbid")

    duration_min: float = Field(gt=0)
    cues_per_min: float = Field(ge=0)

    teacher_talk_ratio: float = Field(ge=0, le=1)
    student_talk_ratio: float = Field(ge=0, le=1)
    shared_audio_ratio: float = Field(default=0.0, ge=0, le=1)

    student_turns: int = Field(ge=0)
    substantive_turns: int = Field(default=0, ge=0)  # >= 7 s, TeachFX threshold
    substantive_ratio: float = Field(default=0.0, ge=0, le=1)

    dead_air_ratio: float = Field(default=0.0, ge=0, le=1)
    max_gap_s: float = Field(default=0.0, ge=0)

    questions_total: int = Field(default=0, ge=0)
    open_questions: int = Field(default=0, ge=0)
    closed_questions: int = Field(default=0, ge=0)
    opportunities_to_respond: int = Field(default=0, ge=0)

    specific_praise: int = Field(default=0, ge=0)
    general_praise: int = Field(default=0, ge=0)

    distinct_students_addressed: int | None = Field(default=None, ge=0)

    #: Median seconds of silence after a teacher question. Rowe's baseline for
    #: an average teacher is ~1 s, so 1.0 is a *bad* score, not a neutral one.
    wait_time_1_s: float | None = Field(default=None, ge=0)
    #: Median seconds of silence after a student answer.
    wait_time_2_s: float | None = Field(default=None, ge=0)

    teacher_wpm: float | None = Field(default=None, ge=0)
    filler_rate_per_100w: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _ratios_fit(self) -> "SpeechFeatures":
        total = self.teacher_talk_ratio + self.student_talk_ratio + self.shared_audio_ratio
        if total > 1.02:
            raise ValueError(f"talk ratios sum to {total:.3f}, which exceeds 1.0")
        if self.substantive_turns > self.student_turns:
            raise ValueError("substantive_turns cannot exceed student_turns")
        if self.open_questions + self.closed_questions > self.questions_total:
            raise ValueError("open + closed question counts exceed questions_total")
        return self


Layout = Literal["screenshare_plus_cam", "fullscreen_cam", "unknown"]


class VideoFeatures(BaseModel):
    """Keyframe-sampled visual signals.

    Sampling is keyframe-only because the free Render tier gives us 0.1 CPU;
    full 1080p decode of a 45-minute class takes 2-4 hours there, while ~540
    keyframes take 15-30 s (PLAN.md §8a). Sub-5-second visual events are
    therefore invisible, and that limitation is stated in the report.
    """

    model_config = ConfigDict(extra="forbid")

    frames_sampled: int = Field(ge=0)
    effective_fps: float | None = Field(default=None, ge=0)

    mean_luma: float = Field(ge=0, le=255)
    dark_ratio: float = Field(default=0.0, ge=0, le=1)

    #: Share of consecutive keyframes whose grid changed materially.
    activity_rate: float = Field(default=0.0, ge=0, le=1)
    longest_freeze_s: float = Field(default=0.0, ge=0)
    frozen_ratio: float = Field(default=0.0, ge=0, le=1)

    layout: Layout = "unknown"
    webcam_luma: float | None = Field(default=None, ge=0, le=255)
    backdrop_match_ratio: float | None = Field(default=None, ge=0, le=1)
    webcam_present_ratio: float | None = Field(default=None, ge=0, le=1)


class AudioFeatures(BaseModel):
    """Raw-signal health, computed locally on 16 kHz mono. Never leaves the box."""

    model_config = ConfigDict(extra="forbid")

    mean_rms_dbfs: float
    noise_floor_dbfs: float
    snr_db: float | None = None
    clipping_ratio: float = Field(default=0.0, ge=0, le=1)
    dropout_ratio: float = Field(default=0.0, ge=0, le=1)

    @model_validator(mode="after")
    def _snr_plausible(self) -> "AudioFeatures":
        if self.snr_db is not None and self.snr_db < -20:
            raise ValueError("snr_db below -20 dB usually means the measurement failed")
        return self


class QualityFlags(BaseModel):
    """What we are and are not allowed to conclude from this input.

    These gates exist because of specific observed failures: `good/B435` has an
    11-minute hole in its transcript, and feeding that to a scorer produces
    "47% dead air" for a class the human reviewer rated Good.
    """

    model_config = ConfigDict(extra="forbid")

    transcript_confidence: Confidence = Confidence.MEDIUM
    diarisation_confidence: Confidence = Confidence.MEDIUM
    video_confidence: Confidence | None = None

    #: Names of the gates that fired, e.g. "transcript_gap_>180s".
    gates: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @property
    def degraded(self) -> bool:
        return self.transcript_confidence is Confidence.LOW


FeatureSource = Literal["vtt", "srt", "asr"]


class FeatureSet(BaseModel):
    """The single artifact passed from extraction to scoring.

    Kept serialisable so the eval can dump 12 of these to disk and re-score them
    without re-running ffmpeg.
    """

    model_config = ConfigDict(extra="forbid")

    recording_id: str = Field(min_length=1)
    source: FeatureSource
    duration_min: float = Field(gt=0)
    window_min: float | None = Field(default=None, gt=0)

    speech: SpeechFeatures
    video: VideoFeatures | None = None
    audio: AudioFeatures | None = None
    quality: QualityFlags = Field(default_factory=QualityFlags)

    extractor_version: str = "0.1.0"
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def _window_within_duration(self) -> "FeatureSet":
        if self.window_min is not None and self.window_min > self.duration_min + 0.01:
            raise ValueError("window_min cannot exceed duration_min")
        return self


# ─────────────────────────────────────────────────────────────────────────────
# Evidence — the anti-hallucination primitive
# ─────────────────────────────────────────────────────────────────────────────


class Evidence(BaseModel):
    """One verifiable anchor. Either a measured metric, or a timestamped quote.

    There is no unanchored variant. If the judge cannot point at a number we
    measured or a moment in the transcript, it has nothing to say.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Literal["metric", "quote"]
    text: str = Field(min_length=1, max_length=400)

    #: Seconds from the start of the analysed window, for quotes.
    timestamp_s: float | None = Field(default=None, ge=0)
    #: Feature name as it appears in `SpeechFeatures`/`VideoFeatures`, for metrics.
    metric: str | None = Field(default=None, max_length=60)
    value: float | None = None

    @model_validator(mode="after")
    def _anchored(self) -> "Evidence":
        if self.kind == "metric":
            if self.metric is None or self.value is None:
                raise ValueError("metric evidence requires both `metric` and `value`")
            if self.timestamp_s is not None:
                raise ValueError("metric evidence should not carry a timestamp")
        else:
            if self.timestamp_s is None:
                raise ValueError(
                    "quote evidence requires `timestamp_s`; an unanchored quote is not evidence"
                )
        return self


class Observation(BaseModel):
    """One finding shown to the user: a claim plus the proof of it."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=120)
    detail: str = Field(min_length=20, max_length=700)
    dimension: Dimension
    direction: Literal["strength", "weakness", "neutral"]
    evidence: list[Evidence] = Field(min_length=1, max_length=6)


class DimensionScore(BaseModel):
    """A deterministic sub-score. Produced by `src.rubric`, never by the LLM."""

    model_config = ConfigDict(extra="forbid")

    dimension: Dimension
    score: float = Field(ge=0, le=100)
    weight: float = Field(gt=0, le=100)
    #: Feature names that actually contributed, so the UI can explain the number.
    signals_used: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# LLM output contract
# ─────────────────────────────────────────────────────────────────────────────


class JudgeOutput(BaseModel):
    """Exactly what `src.judge` asks the model for, and nothing more.

    This is the JSON schema handed to the API, so `extra="forbid"` is load-bearing:
    drift in the model's output fails loudly at parse time instead of quietly
    leaking into the report.
    """

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=40, max_length=1200)
    observations: list[Observation] = Field(min_length=1, max_length=8)

    #: How far the model thinks the computed score is wrong, clamped structurally.
    score_adjustment: int = Field(default=0, ge=-10, le=10)
    adjustment_reason: str | None = Field(default=None, max_length=400)

    limitations: list[str] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def _adjustment_justified(self) -> "JudgeOutput":
        if self.score_adjustment != 0:
            reason = (self.adjustment_reason or "").strip()
            if len(reason) < 15:
                raise ValueError(
                    "a non-zero score_adjustment requires a concrete adjustment_reason "
                    "of at least 15 characters"
                )
        return self


# ─────────────────────────────────────────────────────────────────────────────
# Report
# ─────────────────────────────────────────────────────────────────────────────


class Report(BaseModel):
    """The user-facing artifact.

    `final_score`, `band` and `action` are derived, so they can never contradict
    the numbers that produced them.
    """

    model_config = ConfigDict(extra="forbid")

    recording_id: str = Field(min_length=1)

    computed_score: float = Field(ge=0, le=100)
    score_adjustment: int = Field(default=0, ge=-10, le=10)
    adjustment_reason: str | None = Field(default=None, max_length=400)

    #: A hard ceiling applied when the recording itself is unusable. The weighted
    #: score can be 61 and the verdict still Poor, because a class you cannot see
    #: or hear is not a usable class. Carried separately from the dimension scores
    #: so the arithmetic stays honest and the reason stays visible.
    score_cap: float | None = Field(default=None, ge=0, le=100)
    cap_reason: str | None = Field(default=None, max_length=400)

    #: A hard floor applied when the transcript is too unreliable to demonstrate a
    #: failure. Absence of evidence is not evidence of absence, and a review system
    #: that fails people on missing data is worse than one that abstains.
    score_floor: float | None = Field(default=None, ge=0, le=100)
    floor_reason: str | None = Field(default=None, max_length=400)

    confidence: Confidence
    summary: str = Field(min_length=1, max_length=2000)
    dimensions: list[DimensionScore] = Field(min_length=5, max_length=5)
    observations: list[Observation] = Field(default_factory=list, max_length=8)
    limitations: list[str] = Field(default_factory=list)

    evidence_pack_version: str = "1"
    model: str | None = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # ── consistency ──────────────────────────────────────────────────────────

    @model_validator(mode="after")
    def _dimensions_complete(self) -> "Report":
        seen = [d.dimension for d in self.dimensions]
        if len(set(seen)) != len(seen):
            raise ValueError("each dimension may appear only once")
        missing = set(Dimension) - set(seen)
        if missing:
            raise ValueError(f"missing dimensions: {sorted(d.value for d in missing)}")
        weight = sum(d.weight for d in self.dimensions)
        if abs(weight - 100.0) > 0.01:
            raise ValueError(f"dimension weights must sum to 100, got {weight}")
        return self

    @model_validator(mode="after")
    def _score_matches_components(self) -> "Report":
        """The published score must equal the weighted sum of what we published.

        Without this, a subtitle like "Excellent" could sit above five bars that
        average 58. Tolerance is loose enough for rounding, tight enough to catch
        a genuine divergence.
        """
        weighted = sum(d.score * d.weight for d in self.dimensions) / 100.0
        if abs(weighted - self.computed_score) > 0.6:
            raise ValueError(
                f"computed_score {self.computed_score:.1f} does not match the weighted "
                f"dimension scores {weighted:.1f}"
            )
        return self

    @model_validator(mode="after")
    def _adjustment_justified(self) -> "Report":
        if self.score_adjustment != 0 and len((self.adjustment_reason or "").strip()) < 15:
            raise ValueError(
                "a non-zero score_adjustment requires a concrete adjustment_reason"
            )
        if self.score_cap is not None and len((self.cap_reason or "").strip()) < 15:
            raise ValueError("a score_cap requires a concrete cap_reason")
        if self.score_floor is not None and len((self.floor_reason or "").strip()) < 15:
            raise ValueError("a score_floor requires a concrete floor_reason")
        return self

    # ── derived ──────────────────────────────────────────────────────────────

    @computed_field  # type: ignore[prop-decorator]
    @property
    def final_score(self) -> float:
        adjusted = min(100.0, max(0.0, self.computed_score + self.score_adjustment))
        if self.score_cap is not None:
            adjusted = min(adjusted, self.score_cap)
        if self.score_floor is not None:
            adjusted = max(adjusted, self.score_floor)
        return round(adjusted, 1)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def band(self) -> Band:
        return Band.from_score(self.final_score)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def action(self) -> Action:
        return self.band.action

    @computed_field  # type: ignore[prop-decorator]
    @property
    def verdict(self) -> str:
        return self.band.label

    def dimension(self, dimension: Dimension) -> DimensionScore:
        for item in self.dimensions:
            if item.dimension is dimension:
                return item
        raise KeyError(dimension)  # unreachable: validated complete
