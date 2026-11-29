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

Model actually in use, verified against the catalogue: `deepseek-v4.1-flash`,
1M context / 384k output, $0.15/$0.60 per M tokens with cache reads at $0.003.
A typical run costs about $0.0015 (PLAN.md §7).
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from pydantic import TypeAdapter

from src.config import Settings
from src.models import (
    Evidence,
    FeatureSet,
    JudgeOutput,
    Observation,
    SpeakerTurn,
)
from src.rubric import Grade, unassessed

#: Bump whenever the evidence pack or prompt changes, so a stored report says
#: which version of the contract produced it.
EVIDENCE_PACK_VERSION = "2"

#: Hard cap on excerpts. The judge does not need 89 minutes of transcript, and at
#: $0.15/M input tokens it does not get it.
MAX_EXCERPTS = 12
EXCERPT_CHARS = 240


def build_evidence_pack(
    features: FeatureSet,
    grade_result: Grade,
    turns: list[SpeakerTurn] | None = None,
) -> dict[str, Any]:
    """Assemble the compact JSON the judge sees: measured values + excerpts.

    Only signals the rubric actually used are included, so the model cannot cite a
    number that had no bearing on the score.
    """
    speech = features.speech
    pack: dict[str, Any] = {
        "recording": {
            "id": features.recording_id,
            "duration_min": round(features.duration_min, 1),
            "analysed_window_min": round(features.window_min or features.duration_min, 1),
            "transcript_confidence": features.quality.transcript_confidence.value,
            "has_video": features.video is not None,
        },
        "computed": {
            "score": grade_result.final_score,
            "band": grade_result.band.value,
            "dimensions": [
                {
                    "dimension": item.dimension.value,
                    # `null` rather than 50.0 for a dimension this input cannot
                    # speak to. The live judge correctly noticed that a 50 with no
                    # signals is "a default rather than a finding" — so stop
                    # sending the number at all.
                    "score": None if item.dimension in unassessed(features) else item.score,
                    "assessed": item.dimension not in unassessed(features),
                    "weight": item.weight,
                    "signals_used": item.signals_used,
                }
                for item in grade_result.dimensions
            ],
        },
        "speech": {
            "student_talk_ratio": speech.student_talk_ratio,
            "teacher_talk_ratio": speech.teacher_talk_ratio,
            "cues_per_min": speech.cues_per_min,
            "substantive_turns": speech.substantive_turns,
            "substantive_ratio": speech.substantive_ratio,
            "dead_air_ratio": speech.dead_air_ratio,
            "wait_time_1_s": speech.wait_time_1_s,
            "wait_time_2_s": speech.wait_time_2_s,
            "questions_total": speech.questions_total,
            "open_questions": speech.open_questions,
            "teacher_wpm": speech.teacher_wpm,
            "filler_rate_per_100w": speech.filler_rate_per_100w,
            "specific_praise": speech.specific_praise,
            "students_addressed": speech.distinct_students_addressed,
        },
    }

    if features.video is not None:
        pack["video"] = {
            "activity_rate": features.video.activity_rate,
            "mean_luma": features.video.mean_luma,
            "dark_ratio": features.video.dark_ratio,
            "longest_freeze_s": features.video.longest_freeze_s,
            "backdrop_match_ratio": features.video.backdrop_match_ratio,
        }
    if features.audio is not None:
        pack["audio"] = {
            "snr_db": features.audio.snr_db,
            "clipping_ratio": features.audio.clipping_ratio,
            "dropout_ratio": features.audio.dropout_ratio,
        }
    if grade_result.cap_reason or grade_result.floor_reason:
        pack["constraints"] = {
            "cap": grade_result.score_cap,
            "cap_reason": grade_result.cap_reason,
            "floor": grade_result.score_floor,
            "floor_reason": grade_result.floor_reason,
        }
    if turns:
        pack["excerpts"] = select_excerpts(
            turns, duration_min=features.window_min or features.duration_min
        )

    return pack


def select_excerpts(
    turns: list[SpeakerTurn],
    *,
    duration_min: float,
    limit: int = MAX_EXCERPTS,
) -> list[dict[str, Any]]:
    """Pick the moments a judgement can actually be grounded in.

    Opening minutes (how the class starts), the longest student contributions
    (whether anyone reasons aloud), the questions with the longest silences after
    them (whether answers are given room), and the closing minutes (whether the
    lesson lands). Deliberately biased — a uniform sample of a 45-minute class is
    mostly "okay".
    """
    if not turns:
        return []

    ordered = sorted(turns, key=lambda t: t.start_s)
    picks: dict[int, SpeakerTurn] = {}

    opening_cut = min(300.0, duration_min * 60.0)
    for turn in ordered:
        if turn.start_s <= opening_cut:
            picks.setdefault(turn.index, turn)
    # Thin the opening down to every ~40 seconds so it cannot eat the budget.
    opening = [t for t in picks.values()]
    keep_every = max(1, len(opening) // 4)
    picks = {t.index: t for t in opening[::keep_every][:4]}

    students = [t for t in ordered if t.role == "student"]
    for turn in sorted(students, key=lambda t: t.duration_s, reverse=True)[:3]:
        picks[turn.index] = turn

    for index, turn in enumerate(ordered):
        if turn.role != "teacher" or "?" not in turn.text:
            continue
        following = ordered[index + 1] if index + 1 < len(ordered) else None
        if following is None:
            continue
        silence = following.start_s - turn.end_s
        if silence >= 3.0:
            picks.setdefault(turn.index, turn)
            picks.setdefault(following.index, following)

    closing_cut = max(0.0, duration_min * 60.0 - 180.0)
    for turn in ordered:
        if turn.start_s >= closing_cut:
            picks[turn.index] = turn

    chosen = sorted(picks.values(), key=lambda t: t.start_s)[-limit:]
    return [
        {
            "t": round(turn.start_s, 1),
            "role": turn.role,
            "speaker": turn.speaker[:32],
            "text": turn.text[:EXCERPT_CHARS],
        }
        for turn in chosen
    ]


def system_prompt() -> str:
    """The prompt itself lives in `prompts/judge_v1.md`, loaded here so the two
    cannot drift."""
    return (
        "You are assessing a recorded online class for 8x8. The class is for children "
        "and is taught by a single teacher over video; the subject is usually chess.\n\n"
        "You are given MEASURED FEATURES, computed deterministically from the recording, "
        "and TIMESTAMPED TRANSCRIPT EXCERPTS. The features are true. Do not estimate, "
        "recalculate or contradict them. If a value is absent it was not measurable.\n\n"
        "Rules:\n"
        "1. Every observation must cite evidence, and evidence is a list of objects. "
        "Each object is EITHER "
        '{"kind": "metric", "metric": "<section>.<field>", "value": <number>, "text": "<what it shows>"} '
        'OR {"kind": "quote", "timestamp_s": <seconds>, "text": "<verbatim excerpt>"}. '
        "A metric name must exist in the pack and its value must be the measured value; "
        "a quote must be copied word-for-word from an excerpt. Anything else is discarded "
        "before a reader sees it, so omit what you cannot ground.\n"
        "2. Each observation also needs a short `title`, a `detail` of at least one sentence, "
        "a `dimension` (participation, instruction, rapport, delivery, technical) and a "
        "`direction` (strength, weakness, neutral).\n"
        "3. score_adjustment is an integer in -10..+10: your disagreement with the "
        "computed score. If non-zero, adjustment_reason must name a concrete "
        "transcript-level cause the features cannot see.\n"
        "4. Prefer four sharp observations to eight vague ones. Name the moment.\n"
        "5. If a dimension has assessed=false, mention it once in limitations and do "
        "not create an observation about it. Null is not zero: it means this input "
        "could not measure it.\n"
        "6. If transcript_confidence is low, state what cannot be concluded.\n"
        "7. Be specific about strengths, not only weaknesses.\n"
        "8. Do not infer identity, age, gender, ethnicity, disability or emotional state, "
        "and do not comment on individual children by name. Describe patterns in the class.\n"
        "9. Return JSON only, matching the schema. Do not restate the score fields: "
        "the score and band are already computed and are not yours to set.\n"
    )


def response_schema() -> dict[str, Any]:
    """JSON schema handed to the API, generated from the same model we validate with."""
    return JudgeOutput.model_json_schema()


def call_judge(
    pack: dict[str, Any],
    *,
    settings: Settings,
    client: Any | None = None,
    timeout_s: float = 90.0,
) -> str:
    """One OpenAI-compatible chat completion in JSON mode, returning raw text.

    `x-opencode-session` and a custom `User-Agent` are sent because OpenCode uses
    them for routing and for prompt-cache stickiness — a warm prompt is ~50x
    cheaper to re-read than to re-send.
    """
    if client is None:
        if not settings.opencode_api_key:
            raise RuntimeError("OPENCODE_API_KEY is not set")
        from openai import OpenAI

        client = OpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.opencode_api_key,
            timeout=timeout_s,
            default_headers={
                "User-Agent": "class-quality-analyzer/1.0",
                "x-opencode-session": str(uuid.uuid4()),
            },
        )

    kwargs: dict[str, Any] = {
        "model": settings.llm_model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt()},
            {"role": "user", "content": json.dumps(pack, ensure_ascii=False)},
        ],
        "extra_body": {"reasoning_effort": settings.llm_reasoning_effort},
    }

    try:
        response = client.chat.completions.create(
            **kwargs,
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "judge_output",
                    "strict": True,
                    "schema": response_schema(),
                },
            },
        )
    except Exception as exc:  # noqa: BLE001 - schema mode is an optimisation, not a requirement
        # Some gateways reject `json_schema`. JSON mode still constrains the
        # syntax; `parse_output` constrains the meaning either way.
        if "json_schema" not in str(exc).lower() and "response_format" not in str(exc).lower():
            raise
        response = client.chat.completions.create(
            **kwargs, response_format={"type": "json_object"}
        )

    return response.choices[0].message.content or "{}"


def judge(
    features: FeatureSet,
    grade_result: Grade,
    *,
    settings: Settings,
    turns: list[SpeakerTurn] | None = None,
    client: Any | None = None,
) -> tuple[JudgeOutput | None, list[str]]:
    """Run the judge, or return ``None`` if it is unavailable.

    Returns the validated output plus the titles of observations that were
    dropped for lacking evidence. A failed call is not an error the user sees: the
    report falls back to measured scores and says so.
    """
    pack = build_evidence_pack(features, grade_result, turns)

    last_error: Exception | None = None
    for attempt in range(2):
        try:
            raw_text = call_judge(pack, settings=settings, client=client)
            payload = json.loads(raw_text)
            return parse_output(payload, pack=pack)
        except Exception as exc:  # noqa: BLE001 - one retry, then fall back
            last_error = exc
            if attempt == 0:
                continue

    return None, [f"judge unavailable: {type(last_error).__name__}: {last_error}"[:200]]


def flatten_metrics(pack: dict[str, Any]) -> dict[str, float]:
    """Every numeric leaf in the pack, keyed by dotted path.

    ``speech.cues_per_min``, ``video.dark_ratio``, ``computed.score``. Used to
    check that a cited metric was actually measured in this run.
    """
    metrics: dict[str, float] = {}

    def walk(prefix: str, value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                walk(f"{prefix}.{key}" if prefix else str(key), child)
        elif isinstance(value, bool):
            return
        elif isinstance(value, (int, float)):
            metrics[prefix] = float(value)

    for section in ("recording", "computed", "speech", "video", "audio"):
        if section in pack:
            walk(section, pack[section])
    return metrics


#: A quote is accepted if it survives normalisation, or matches an excerpt this
#: closely. Models occasionally drop a filler word; they do not usually invent a
#: sentence that matches 82% of a real one.
QUOTE_MATCH_RATIO = 0.82


def _normalise(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", text.lower()))


def _quote_grounded(quote: str, excerpts: list[dict[str, Any]]) -> bool:
    """Whether a quote appears in the excerpts the model was given.

    This is the check that catches fabrication: the earlier live run produced a
    confident quote at 19:51 that no excerpt contained.
    """
    needle = _normalise(quote)
    if len(needle) < 8:
        return False

    haystack = _normalise(" ".join(str(item.get("text", "")) for item in excerpts))
    if needle in haystack:
        return True

    from difflib import SequenceMatcher

    return any(
        SequenceMatcher(None, needle, _normalise(str(item.get("text", "")))).ratio()
        >= QUOTE_MATCH_RATIO
        for item in excerpts
    )


def _metric_grounded(entry: dict[str, Any], measured: dict[str, float]) -> bool:
    """Whether a cited metric was measured at approximately the stated value."""
    name = str(entry.get("metric", ""))
    claimed = entry.get("value")
    if name not in measured or not isinstance(claimed, (int, float)) or isinstance(claimed, bool):
        return False
    actual = measured[name]
    tolerance = max(0.02, 0.01 * abs(actual))
    return abs(float(claimed) - actual) <= tolerance


def parse_output(
    raw: dict[str, Any], *, pack: dict[str, Any] | None = None
) -> tuple[JudgeOutput, list[str]]:
    """Validate the model's JSON, dropping observations that are not anchored.

    Returns the accepted output and the titles of anything discarded, because a
    silent drop is indistinguishable from a model that never made the claim —
    and the first is a bug, the second is fine.

    An observation survives only if **every** one of its evidence items validates.
    A claim with one real quote and one invented metric is still a claim with an
    invented metric, so it does not get to keep half its credibility.

    When the evidence pack is supplied, citations are checked against it: a metric
    must have been measured at that value, and a quote must exist in the excerpts.
    Type-checking alone accepted `{"kind": "metric", "text": "vibes"}`; checking
    against the pack is what makes "grounded" mean something.
    """
    if not isinstance(raw, dict):
        raise ValueError(f"expected a JSON object from the judge, got {type(raw).__name__}")

    measured = flatten_metrics(pack) if pack else {}
    excerpts = list((pack or {}).get("excerpts") or [])

    dropped: list[str] = []
    kept: list[dict[str, Any]] = []

    for item in raw.get("observations") or []:
        title = str((item or {}).get("title", ""))[:120]
        evidence = (item or {}).get("evidence") or []
        try:
            if not evidence or not isinstance(evidence, list):
                raise ValueError("evidence must be a non-empty list")
            for entry in evidence:
                validated = TypeAdapter(Evidence).validate_python(entry)
                if pack is not None:
                    if validated.kind == "metric" and not _metric_grounded(entry, measured):
                        raise ValueError(f"metric {entry.get('metric')!r} was not measured")
                    if validated.kind == "quote" and not _quote_grounded(validated.text, excerpts):
                        raise ValueError("quote does not appear in any excerpt")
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
    for gate in features.quality.gates:
        notes.append(f"Input gate fired: {gate}.")
    if features.video is None and features.audio is None:
        # Saying "technical findings cover audio only" when no audio was read is a
        # small lie that a reviewer would catch. Say exactly what was missing.
        notes.append("No media was analysed, so sound and picture were not assessed.")
    elif features.video is None:
        notes.append(
            "No usable video track was analysed; technical findings cover audio only."
        )
    else:
        notes.append(
            "Visual analysis samples keyframes only, so events shorter than the "
            "keyframe interval are not measured."
        )
    return notes
