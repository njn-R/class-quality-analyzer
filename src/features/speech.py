"""Speech features from timings and speaker roles. No audio decoding required.

This is the module that carries the most weight, because it is the one thing the
research probe actually validated. Across the 12 sample recordings the VTT alone
separates Excellent from everything else (PLAN.md §3a):

| signal                  | excellent | everything else |
|-------------------------|-----------|-----------------|
| turn density (cues/min)| 17.5      | 9.8 - 12.0      |
| student talk share      | 45.4%     | 31.9% - 48.3%   |
| dead air share          | 2.0%      | 22.6% - 32.3%   |

It does **not** split Good / Average / Weak — those differ by content and
sequencing, which is a judgement call, not a rate. That is exactly why the
rubric has an ICAP dimension and the LLM judge exists.

Definition choices that matter:

- `dead_air_ratio` counts silence longer than 5 s but ignores gaps over 180 s,
  which are dropouts rather than pauses. Counting a dropout as "dead air" gives
  `good/B435` a 47% score for a class a human rated Good.
- `substantive_turns` uses TeachFX's 7-second floor, applied to student turns
  only. A teacher monologue is not participation.
"""

from __future__ import annotations

from src.models import SpeakerTurn, SpeechFeatures

#: Silence longer than this reads as a pause rather than a natural turn change.
DEAD_AIR_MIN_S = 5.0
#: Gaps beyond this are recording faults, not classroom pauses.
DROPOUT_MIN_S = 180.0


def extract_speech_features(
    turns: list[SpeakerTurn],
    *,
    duration_min: float,
) -> SpeechFeatures:
    """Compute every timing-derived signal in one pass. Phase 2.

    Pure: takes turns, returns a model, touches no files and no network, so the
    12-file eval can re-score from cached JSON in milliseconds.
    """
    raise NotImplementedError("speech feature extraction lands in Phase 2.")
