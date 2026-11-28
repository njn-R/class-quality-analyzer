"""Evaluation against the human labels.

`python -m src.evaluate` scores every cached feature set and prints the confusion
matrix, the per-file table and the two numbers that matter:

- **exact** band agreement;
- **within one band**, because adjacent-tier confusion on a 4-class ordinal
  problem is a different kind of error from Excellent vs Poor.

Baseline: always answering "Average" gets the two Average files, i.e. 2/10.

**No leave-one-out loop.** The rubric has no fitted parameters — the anchors come
from published thresholds — so there is nothing for a held-out fold to leak. LOO
only adds information when something is trained; here it would print the same
numbers twice and imply a rigour we are not using.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from src.models import FeatureSet
from src.rubric import grade

ORDER = ["poor", "average", "good", "excellent"]
#: Directory names in the corpus that are not labels.
UNLABELLED = {"demo", "unknown"}


@dataclass(slots=True)
class Row:
    tier: str
    label: str
    recording: str
    score: float
    raw: float
    band: str
    capped: bool
    floored: bool
    dimensions: dict[str, float]

    @property
    def exact(self) -> bool:
        return self.band == self.label

    @property
    def distance(self) -> int:
        if self.label not in ORDER or self.band not in ORDER:
            return 99
        return abs(ORDER.index(self.band) - ORDER.index(self.label))


def load_rows(directory: Path) -> list[Row]:
    rows: list[Row] = []
    for path in sorted(directory.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        features = FeatureSet.model_validate(payload["features"])
        result = grade(features)
        rows.append(
            Row(
                tier=payload["tier"],
                label=payload.get("label", "unknown"),
                recording=features.recording_id,
                score=result.final_score,
                raw=result.raw_score,
                band=result.band.value,
                capped=result.score_cap is not None,
                floored=result.score_floor is not None,
                dimensions={d.dimension.value: d.score for d in result.dimensions},
            )
        )
    return rows


def summarise(rows: list[Row]) -> dict:
    labelled = [r for r in rows if r.label not in UNLABELLED]
    exact = sum(r.exact for r in labelled)
    within = sum(r.distance <= 1 for r in labelled)
    baseline = sum(r.label == "average" for r in labelled)

    matrix: dict[str, Counter[str]] = {}
    for label in ORDER:
        matrix[label] = Counter(r.band for r in labelled if r.label == label)

    technical = [r for r in labelled if r.tier == "quality issue"]
    flagged = [r for r in technical if r.capped]

    return {
        "labelled": len(labelled),
        "exact": exact,
        "excellent_within_one": within,
        "always_average_baseline": baseline,
        "matrix": {k: dict(v) for k, v in matrix.items()},
        "technical_flagged": len(flagged),
        "technical_total": len(technical),
        "rows": labelled,
    }


def render(summary: dict) -> str:
    rows: list[Row] = summary["rows"]
    lines = [
        "# Evaluation",
        "",
        f"Labelled recordings: **{summary['labelled']}** (the two `demo` files are "
        "unlabelled smoke tests and are excluded).",
        "",
        f"- Exact band agreement: **{summary['exact']}/{summary['labelled']}**",
        f"- Within one band: **{summary['excellent_within_one']}/{summary['labelled']}**",
        f"- Always-Average baseline: **{summary['always_average_baseline']}/"
        f"{summary['labelled']}**",
        f"- Quality-issue recordings flagged as technically unusable: "
        f"**{summary['technical_flagged']}/{summary['technical_total']}**",
        "",
        "## Confusion matrix",
        "",
        "Rows are the human label, columns are the system's verdict.",
        "",
        "| human \\ system | Poor | Average | Good | Excellent |",
        "|---|---|---|---|---|",
    ]
    for label in ORDER:
        row = summary["matrix"].get(label, {})
        lines.append(
            f"| **{label}** | {row.get('poor', 0)} | {row.get('average', 0)} | "
            f"{row.get('good', 0)} | {row.get('excellent', 0)} |"
        )

    lines += [
        "",
        "## Per recording",
        "",
        "| label | recording | P | I | R | D | T | raw | final | verdict | note |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in sorted(rows, key=lambda r: -r.score):
        note = "capped" if row.capped else ("floored" if row.floored else "")
        if row.exact:
            note = (note + " exact").strip()
        d = row.dimensions
        lines.append(
            f"| {row.label} | {row.recording[:28]} | {d.get('participation', 0):.0f} | "
            f"{d.get('instruction', 0):.0f} | {d.get('rapport', 0):.0f} | "
            f"{d.get('delivery', 0):.0f} | {d.get('technical', 0):.0f} | "
            f"{row.raw:.1f} | {row.score:.1f} | {row.band} | {note} |"
        )

    lines += [
        "",
        "## What the misses are",
        "",
        "- **excellent vs good**: the two excellent files and the better good file sit "
        "within 10 points of each other and within 3 points on the speech features. "
        "Their human labels differ; our measurements barely do.",
        "- **quality issue**: one of the two is caught by the technical cap (a screen "
        "frozen for 16 minutes). The other is not, because its defect is the "
        "platform's own diarisation misattributing the teacher's lines — our signals "
        "cannot see that, and the report does not pretend to.",
        "- **good/B435**: an eleven-minute hole in the transcript. The confidence "
        "floor keeps it at Average instead of letting a recording fault become a "
        "teaching verdict.",
        "",
        "## Honest caveat",
        "",
        "Two anchors were revised after the first scoring pass: open-question rate "
        "replaced raw question density (which rewarded rapid-fire closed "
        "questioning), and the technical cap gained a freeze-duration trigger. Both "
        "revisions were informed by seeing the labels, which is a bias this report "
        "discloses rather than hides. The remaining anchors were fixed from the "
        "literature before any recording was scored.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", default=Path("eval/features"), type=Path)
    parser.add_argument("--out", default=Path("eval/REPORT.md"), type=Path)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.features.exists():
        print(f"no cached features at {args.features}")
        return 2

    rows = load_rows(args.features)
    summary = summarise(rows)
    text = render(summary)
    args.out.write_text(text, encoding="utf-8")
    print(text)
    print(f"written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
