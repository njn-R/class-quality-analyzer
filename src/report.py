"""Report assembly and rendering.

`Report` (in `src.models`) is the validated contract; this module builds one and
turns it into the text a teacher would actually read.

The degradation ladder matters here. If the judge call fails — bad key, timeout,
rate limit, model retirement — we still return a report built from the
deterministic scores. It is anchored evidence with no prose flourish, which is
strictly better than an error page and honest about its own limits.
"""

from __future__ import annotations

from src.judge import EVIDENCE_PACK_VERSION, limitations_for
from src.models import (
    Dimension,
    Evidence,
    FeatureSet,
    JudgeOutput,
    MetricEvidence,
    Observation,
    Report,
)
from src.rubric import Grade, grade, unassessed


def template_report(features: FeatureSet, grade_result: Grade | None = None) -> Report:
    """A report with no LLM in it: the last rung of the ladder.

    Still evidence-anchored — every observation cites a measured sub-score — so
    even this path never prints a claim that cannot be checked.
    """
    scored = grade_result or grade(features)
    skipped = unassessed(features)
    ranked = sorted(
        (d for d in scored.dimensions if d.dimension not in skipped),
        key=lambda d: d.score,
    ) or sorted(scored.dimensions, key=lambda d: d.score)
    weakest, strongest = ranked[0], ranked[-1]

    summary = (
        f"{weakest.dimension.title} is the weakest dimension at {weakest.score:.0f}/100, "
        f"while {strongest.dimension.title} is the strongest at {strongest.score:.0f}/100. "
        "This assessment comes from measured signals only: the language-model "
        "commentary was unavailable for this run."
    )

    observations = [
        Observation(
            title=f"{label} dimension: {dimension.dimension.title}",
            detail=(
                f"Measured {dimension.score:.0f}/100 at weight {dimension.weight:.0f}. "
                + (
                    "Signals used: " + ", ".join(dimension.signals_used) + "."
                    if dimension.signals_used
                    else "No individual signal dominated this score."
                )
            ),
            dimension=dimension.dimension,
            direction=direction,
            evidence=[
                MetricEvidence(
                    kind="metric",
                    text=f"{dimension.dimension.title} sub-score",
                    metric=f"dimension.{dimension.dimension.value}",
                    value=dimension.score,
                )
            ],
        )
        for label, dimension, direction in (
            ("Lowest scoring", weakest, "weakness" if weakest.score < 65 else "neutral"),
            ("Highest scoring", strongest, "strength" if strongest.score >= 65 else "neutral"),
        )
    ]

    return Report(
        recording_id=features.recording_id,
        computed_score=scored.raw_score,
        score_cap=scored.score_cap,
        cap_reason=scored.cap_reason,
        score_floor=scored.score_floor,
        floor_reason=scored.floor_reason,
        confidence=features.quality.transcript_confidence,
        summary=summary,
        dimensions=scored.dimensions,
        observations=observations,
        limitations=limitations_for(features),
        evidence_pack_version=EVIDENCE_PACK_VERSION,
        model=None,
    )


def build_report(
    features: FeatureSet,
    grade_result: Grade,
    judgement: JudgeOutput | None,
    *,
    model: str | None = None,
    dropped: list[str] | None = None,
) -> Report:
    """Combine deterministic scores with validated commentary.

    A missing judgement is not a failure: the template path is used and the
    report says the commentary was unavailable.
    """
    if judgement is None:
        return template_report(features, grade_result)

    limitations = limitations_for(features) + [
        item for item in judgement.limitations if item.strip()
    ]
    if dropped:
        limitations.append(
            f"{len(dropped)} observation(s) were withheld because they could not be "
            "anchored to a measurement or a timestamp."
        )

    return Report(
        recording_id=features.recording_id,
        computed_score=grade_result.raw_score,
        score_adjustment=judgement.score_adjustment,
        adjustment_reason=judgement.adjustment_reason,
        score_cap=grade_result.score_cap,
        cap_reason=grade_result.cap_reason,
        score_floor=grade_result.score_floor,
        floor_reason=grade_result.floor_reason,
        confidence=features.quality.transcript_confidence,
        summary=judgement.summary,
        dimensions=grade_result.dimensions,
        observations=judgement.observations,
        limitations=limitations,
        evidence_pack_version=EVIDENCE_PACK_VERSION,
        model=model,
    )


def render_markdown(report: Report, *, unassessed_dimensions: set[Dimension] | None = None) -> str:
    """The report as shareable text, for the UI's download button."""
    skipped = unassessed_dimensions or set()
    lines: list[str] = [
        f"# Class quality: {report.verdict}",
        "",
        f"**Score {report.final_score:.1f}/100** · {report.action.value.upper()} — "
        f"{report.action.description}",
        f"Confidence: {report.confidence.value}",
        "",
        report.summary,
        "",
        "## Dimensions",
        "",
        "| Dimension | Score | Weight |",
        "|---|---|---|",
    ]

    for item in sorted(report.dimensions, key=lambda d: d.score):
        if item.dimension in skipped:
            lines.append(f"| {item.dimension.title} | not assessed | {item.weight:.0f} |")
            continue
        lines.append(f"| {item.dimension.title} | {item.score:.0f} | {item.weight:.0f} |")

    if report.observations:
        lines += ["", "## Observations", ""]
        for obs in report.observations:
            lines.append(f"### {obs.title}")
            lines.append("")
            lines.append(obs.detail)
            lines.append("")
            for ev in obs.evidence:
                lines.append(_evidence_line(ev))
            lines.append("")

    if report.score_cap is not None:
        lines += ["", f"> Score capped at {report.score_cap:.0f}: {report.cap_reason}"]
    if report.score_floor is not None:
        lines += ["", f"> Score held at {report.score_floor:.0f}: {report.floor_reason}"]

    if report.limitations:
        lines += ["", "## What this analysis could not see", ""]
        lines += [f"- {item}" for item in report.limitations]

    if report.score_adjustment:
        lines += [
            "",
            f"_Score adjusted by {report.score_adjustment:+d} from the measured "
            f"{report.computed_score:.1f}: {report.adjustment_reason}_",
        ]

    return "\n".join(lines).strip() + "\n"


def _evidence_line(evidence: Evidence) -> str:
    if evidence.kind == "metric":
        return f"- measured `{evidence.metric}` = {evidence.value:g} — {evidence.text}"
    return f"- at {format_timestamp(evidence.timestamp_s)} — “{evidence.text}”"


def format_timestamp(seconds: float | None) -> str:
    """``12:34`` for the evidence panel."""
    if seconds is None:
        return "unknown time"
    total = int(seconds)
    return f"{total // 60}:{total % 60:02d}"
