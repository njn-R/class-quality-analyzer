"""Input-trust gates.

Extracted from the eval for one concrete reason: `good/B435` looks, by the
numbers, like a terrible class — 5.5 cues/min, a 11-minute hole, 47% dead air —
because its transcript is broken, not because the lesson was. A human rated it
Good. Without a gate, a deterministic scorer confidently reproduces a recording
fault as a teaching failure, and it does so in the tier where the reviewer's
complaint was about something else entirely.

So: measure the input before measuring the class, and downgrade confidence rather
than inventing a verdict. A low-confidence transcript still produces a report —
it just states what cannot be concluded (PLAN.md §7a, rule 4).
"""

from __future__ import annotations

from src.models import Confidence, QualityFlags, SpeakerTurn
from src.rubric import THRESHOLDS


def assess_transcript(
    turns: list[SpeakerTurn],
    *,
    duration_min: float,
    source: str = "vtt",
) -> QualityFlags:
    """Apply the transcript and diarisation gates. Phase 2.

    Fires on, at minimum: cues/min below 8, any gap over 180 s, and a single
    speaker accounting for over 90% of student-labelled talk (which is the
    signature of captioner mislabelling, not of a quiet class).
    """
    raise NotImplementedError("quality gates land in Phase 2.")


def gates_for(turns: list[SpeakerTurn], *, duration_min: float) -> list[str]:
    """Names of the gates that would fire, for the report's limitations list."""
    fired: list[str] = []
    if duration_min > 0:
        cues_per_min = len(turns) / duration_min
        if cues_per_min < THRESHOLDS.min_cues_per_min:
            fired.append(f"low_turn_density<{THRESHOLDS.min_cues_per_min:g}/min")
    return fired


def confidence_from_gates(gates: list[str]) -> Confidence:
    if not gates:
        return Confidence.HIGH
    if len(gates) >= 2:
        return Confidence.LOW
    return Confidence.MEDIUM
