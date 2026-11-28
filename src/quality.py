"""Input-trust gates.

Extracted from the eval for one concrete reason: `good/B435` looks, by the
numbers, like a terrible class — 5.5 cues/min, an 11-minute hole, 47% dead air —
because its transcript is broken, not because the lesson was. A human rated it
Good. Without a gate, a deterministic scorer confidently reproduces a recording
fault as a teaching failure.

So: measure the input before measuring the class, and downgrade confidence rather
than inventing a verdict. A low-confidence transcript still produces a report —
it just states what cannot be concluded (PLAN.md §7a, rule 4).
"""

from __future__ import annotations

from collections import Counter

from src.models import Confidence, QualityFlags, SpeakerTurn
from src.rubric import THRESHOLDS

#: A speaker holding more than this share of talk is either a monologue or a
#: diarisation failure. Both should stop the scorer from trusting turn balance.
DOMINANCE_CEILING = 0.90
#: Below this many distinct voices, "student talk share" is a measurement of one
#: person, not of a class.
MIN_SPEAKERS = 3


def assess_transcript(
    turns: list[SpeakerTurn],
    *,
    duration_min: float,
    source: str = "vtt",
) -> QualityFlags:
    """Apply the transcript and diarisation gates.

    Gates are named rather than scored so a report can say *which* assumption
    broke — "low confidence" alone gives the reader nothing to act on.
    """
    gates: list[str] = []
    notes: list[str] = []

    if not turns:
        return QualityFlags(
            transcript_confidence=Confidence.LOW,
            diarisation_confidence=Confidence.LOW,
            gates=["empty_transcript"],
            notes=["No transcript could be read from this file."],
        )

    cues_per_min = len(turns) / max(duration_min, 0.01)
    if cues_per_min < THRESHOLDS.min_cues_per_min:
        gates.append(f"low_turn_density<{THRESHOLDS.min_cues_per_min:g}/min")
        notes.append(
            f"Only {cues_per_min:.1f} cues per minute; subtitles are probably incomplete."
        )

    gaps = [
        b.start_s - a.end_s
        for a, b in zip(sorted(turns, key=lambda t: t.start_s)[:-1], sorted(turns, key=lambda t: t.start_s)[1:])
    ]
    longest = max(gaps) if gaps else 0.0
    if longest > THRESHOLDS.max_transcript_gap_s:
        gates.append(f"transcript_gap>{THRESHOLDS.max_transcript_gap_s:g}s")
        notes.append(
            f"A {longest / 60:.0f}-minute stretch of the recording has no subtitles, "
            "so pauses in that window are not real pauses."
        )

    talk: Counter[str] = Counter()
    for turn in turns:
        if turn.role == "shared_audio":
            continue
        talk[turn.speaker] += turn.duration_s
    total = sum(talk.values()) or 1.0
    dominance = max(talk.values(), default=0.0) / total
    diarisation = Confidence.HIGH

    if dominance > DOMINANCE_CEILING:
        diarisation = Confidence.LOW
        gates.append("single_speaker_dominance>90%")
        notes.append(
            "One voice holds almost all the speech, which usually means diarisation "
            "collapsed rather than that the class was a monologue."
        )
    elif len([s for s in talk if talk[s] > 30.0]) < MIN_SPEAKERS:
        diarisation = Confidence.MEDIUM
        gates.append("few_distinct_speakers")
        notes.append("Fewer than three distinct voices were detected.")

    if duration_min < 5.0:
        gates.append("short_recording<5min")
        notes.append("The analysed window is short; rates are noisier than usual.")

    if source == "asr":
        diarisation = _weaken(diarisation)
        notes.append("Speakers were labelled by a speech-to-text vendor, not by the platform.")

    return QualityFlags(
        transcript_confidence=confidence_from_gates(gates),
        diarisation_confidence=diarisation,
        gates=gates,
        notes=notes,
    )


def assess_video(frames_sampled: int, *, duration_min: float) -> Confidence | None:
    """How much to trust the visual findings, or ``None`` when there is no video."""
    if frames_sampled == 0:
        return None
    expected = max(1.0, duration_min * 60.0 / 5.0)  # one keyframe per ~5 s
    coverage = frames_sampled / expected
    if coverage < 0.25:
        return Confidence.LOW
    if coverage < 0.6:
        return Confidence.MEDIUM
    return Confidence.HIGH


def confidence_from_gates(gates: list[str]) -> Confidence:
    if not gates:
        return Confidence.HIGH
    if len(gates) >= 2:
        return Confidence.LOW
    return Confidence.MEDIUM


def _weaken(confidence: Confidence) -> Confidence:
    return {
        Confidence.HIGH: Confidence.MEDIUM,
        Confidence.MEDIUM: Confidence.LOW,
        Confidence.LOW: Confidence.LOW,
    }[confidence]


def gates_for(turns: list[SpeakerTurn], *, duration_min: float) -> list[str]:
    """Names of the gates that would fire, without building the full flag set."""
    return assess_transcript(turns, duration_min=duration_min).gates
