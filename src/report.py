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
    Confidence,
    DimensionScore,
    Evidence,
    FeatureSet,
    JudgeOutput,
    Observation,
    Report,
)
from src.rubric import aggregate


def template_report(features: FeatureSet, dimensions: list[DimensionScore]) -> Report:
    """A report with no LLM in it: the last rung of the ladder.

    Still evidence-anchored — every observation cites a measured sub-score — so
    even this path never prints a claim that cannot be checked.
    """
    score = aggregate(dimensions)
    ranked = sorted(dimensions, key=lambda d: d.score)
    weakest, strongest = ranked[0], ranked[-1]

    summary = (
        f"{weakest.dimension.title} is the weakest dimension at {weakest.score:.0f}/100, "
        f"while {strongest.dimension.title} is the strongest at {strongest.score:.0f}/100. "
        "This assessment comes from measured signals only: the language-model "
        "commentary was unavailable for this run."
    )

    observations = [
        Observation(
            title=f"Lowest scoring dimension: {dimension.dimension.title}",
            detail=(
                f"Measured {dimension.score:.0f}/100 at weight {dimension.weight:.0f}. "
                + (
                    "Signals used: " + ", ".join(dimension.signals_used) + "."
                    if dimension.signals_used
                    else "No individual signal dominated this score."
                )
            ),
            dimension=dimension.dimension,
            direction="weakness" if dimension.score < 65 else "neutral",
            evidence=[
                Evidence(
                    kind="metric",
                    text=f"{dimension.dimension.title} sub-score",
                    metric=f"dimension.{dimension.dimension.value}",
                    value=dimension.score,
                )
            ],
        )
        for dimension in (weakest, strongest)
    ]

    return Report(
        recording_id=features.recording_id,
        computed_score=score,
        confidence=features.quality.transcript_confidence,
        summary=summary,
        dimensions=dimensions,
        observations=observations,
        limitations=limitations_for(features),
        evidence_pack_version=EVIDENCE_PACK_VERSION,
        model=None,
    )


def build_report(
    features: FeatureSet,
    dimensions: list[DimensionScore],
    judgement: JudgeOutput,
    *,
    model: str | None = None,
) -> Report:
    """Combine deterministic scores with validated commentary. Phase 5."""
    raise NotImplementedError("report assembly lands in Phase 5.")


def render_markdown(report: Report) -> str:
    """The report as shareable text, for the UI's download button."""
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
        lines.append(f"| {item.dimension.title} | {item.score:.0f} | {item.weight:.0f} |")

    if report.observations:
        lines += ["", "## Observations", ""]
        for obs in report.observations:
            lines.append(f"### {obs.title}")
            lines.append("")
            lines.append(obs.detail)
            lines.append("")
            for ev in obs.evidence:
                if ev.kind == "metric":
                    lines.append(f"- measured `{ev.metric}` = {ev.value:g} — {ev.text}")
                else:
                    lines.append(f"- at {_timestamp(ev.timestamp_s)} — “{ev.text}”")
            lines.append("")

    if report.limitations:
        lines += ["## What this analysis could not see", ""]
        lines += [f"- {item}" for item in report.limitations]

    if report.score_adjustment:
        lines += [
            "",
            f"_Score adjusted by {report.score_adjustment:+d} from the measured "
            f"{report.computed_score:.1f}: {report.adjustment_reason}_",
        ]

    return "\n".join(lines).strip() + "\n"


def _timestamp(seconds: float | None) -> str:
    if seconds is None:
        return "unknown time"
    total = int(seconds)
    return f"{total // 60}:{total % 60:02d}"
