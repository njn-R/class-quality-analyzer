"""The LLM judge: articulation, not measurement.

The division of labour is the whole design:

- `src.rubric` measures and scores. It is deterministic, cheap, and auditable.
- This module asks `deepseek-v4.1-flash` to explain those numbers using the
  transcript. It receives measured values and timestamped excerpts, and its output
  is validated against a pydantic schema before anything reaches a user.

Two failure modes are designed against explicitly:

1. **Invented specifics.** The model may only emit `Evidence` items, which are
   either a named metric with a measured value or a quote with a timestamp. An
   observation that fails that test is dropped, not softened.
2. **Score drift.** The model returns `score_adjustment` in -10..+10, not a score.
   The final score is `computed_score + score_adjustment` (a computed field in
   `src.models.Report`), so a model that wants to say 92 about a 61-point class
   cannot represent the thought.

Note the model actually in use, verified against the catalogue: `deepseek-v4.1-flash`,
1M context / 384k output, $0.15/$0.60 per M tokens with cache reads at $0.003.
A typical run costs about $0.0015 (PLAN.md §7).
"""

from __future__ import annotations

from typing import Any

from src.models import (
    DimensionScore,
    Evidence,
    FeatureSet,
    JudgeOutput,
    Observation,
)

#: Bump whenever the evidence pack or prompt changes, so a stored report says
#: which version of the contract produced it.
EVIDENCE_PACK_VERSION = "1"


def build_evidence_pack(features: FeatureSet, dimensions: list[DimensionScore]) -> dict[str, Any]:
    """Assemble the compact JSON the judge sees: measured values + excerpts.

    Deliberately small. The model does not need 89 minutes of transcript, and at
    $0.15/M input tokens it does not get it — it gets the numbers most likely to
    be cited, plus a handful of timestamped turns chosen to represent the
    beginning, the middle and the end of the lesson. Phase 5.
    """
    raise NotImplementedError("evidence pack assembly lands in Phase 5.")


def call_judge(pack: dict[str, Any], *, api_key: str, base_url: str, model: str) -> str:
    """One OpenAI-compatible chat completion, JSON mode, returning raw text.

    Sends `x-opencode-session` and a custom `User-Agent`, which OpenCode uses for
    routing and for prompt-cache stickiness. Reasoning effort is set explicitly
    rather than defaulted, because the 2x weekday multiplier (01:00-04:00 and
    06:00-10:00 UTC) makes an expensive default expensive twice over. Phase 5.
    """
    raise NotImplementedError("judge call lands in Phase 5.")


def parse_output(raw: dict[str, Any]) -> tuple[JudgeOutput, list[str]]:
    """Validate the model's JSON, dropping observations that are not anchored.

    Returns the accepted output and the titles of anything discarded, because a
    silent drop is indistinguishable from a model that never made the claim —
    and the first is a bug, the second is fine.

    An observation survives only if **every** one of its evidence items validates.
    A claim with one real quote and one invented metric is still a claim with an
    invented metric, so it does not get to keep half its credibility.
    """
    if not isinstance(raw, dict):
        raise ValueError(f"expected a JSON object from the judge, got {type(raw).__name__}")

    dropped: list[str] = []
    kept: list[dict[str, Any]] = []

    for item in raw.get("observations") or []:
        title = str((item or {}).get("title", ""))[:120]
        evidence = (item or {}).get("evidence") or []
        try:
            if not evidence:
                raise ValueError("no evidence")
            for entry in evidence:
                Evidence.model_validate(entry)
            Observation.model_validate(item)
        except Exception:  # noqa: BLE001 - any validation failure means "drop it"
            dropped.append(title or "<untitled observation>")
            continue
        kept.append(item)

    repaired = {**raw, "observations": kept}
    if not kept:
        raise ValueError(
            "the judge returned no anchored observations; "
            f"dropped: {dropped or 'nothing'}"
        )

    return JudgeOutput.model_validate(repaired), dropped


def limitations_for(features: FeatureSet) -> list[str]:
    """State what this run could not see, in the user's language.

    A named blind spot is a limitation; an unnamed one is a defect. These strings
    are appended to whatever the judge says, not passed to it, so the model cannot
    quietly drop them.
    """
    notes: list[str] = []
    if features.quality.degraded:
        notes.append(
            "Transcript quality is low for this recording, so statements about "
            "talk balance and pauses are unreliable."
        )
    if features.video is None:
        notes.append(
            "No usable video track was analysed; technical findings cover audio only."
        )
    if features.video is not None:
        notes.append(
            "Visual analysis samples keyframes only, so events shorter than the "
            "keyframe interval are not measured."
        )
    return notes
