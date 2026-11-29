"""JSON the dashboard and report views read.

Kept out of the HTTP layer so it can be tested with a fixture and no server:
the frontend contract is the thing most likely to drift, and a test that never
starts uvicorn is the cheapest way to notice.
"""

from __future__ import annotations

from typing import Any

from src.models import Dimension
from src.report import render_markdown
from src.rubric import unassessed
from src.service import Analysis
from src.timeline import talk_timeline


def build_payload(job_id: str, analysis: Analysis) -> dict[str, Any]:
    """Everything one result view needs, in one round trip."""
    report = analysis.report
    features = analysis.features
    skipped = unassessed(features)
    window_min = features.window_min or features.duration_min

    dimensions = [_dimension_payload(item, skipped) for item in report.dimensions]
    assessed = [item for item in dimensions if item["assessed"]]
    ranked = sorted(assessed, key=lambda item: item["score"]) or dimensions

    return {
        "id": job_id,
        "recording_id": report.recording_id,
        "report": report.model_dump(mode="json"),
        "dimensions": dimensions,
        "headline": {
            "weakest": ranked[0],
            "strongest": ranked[-1],
        },
        "timeline": talk_timeline(analysis.turns, window_min=window_min),
        "meta": {
            "source": features.source,
            "duration_min": features.duration_min,
            "window_min": features.window_min,
            "confidence": report.confidence.value,
            "gates": list(features.quality.gates),
            "model": report.model,
            "used_llm": analysis.used_llm,
            "judge_error": analysis.judge_error,
            "dropped": list(analysis.dropped),
            "has_video": features.video is not None,
            "has_audio": features.audio is not None,
            "evidence_pack_version": report.evidence_pack_version,
            "generated_at": report.generated_at.isoformat(),
        },
        "markdown": render_markdown(report, unassessed_dimensions=skipped),
    }


def _dimension_payload(
    item,
    skipped: set[Dimension],
) -> dict[str, Any]:
    assessed = item.dimension not in skipped
    return {
        "key": item.dimension.value,
        "title": item.dimension.title,
        "score": item.score if assessed else None,
        # The arithmetic contribution is always real: an unassessed dimension
        # still carries its weight with a neutral 50. Saying "not assessed" and
        # hiding the number would make the bar disagree with the total.
        "contribution": round(item.score * item.weight / 100.0, 4),
        "weight": item.weight,
        "assessed": assessed,
        "signals": list(item.signals_used),
    }
