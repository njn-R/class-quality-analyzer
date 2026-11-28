"""Build and cache feature sets for the labelled corpus.

`python -m src.cache --corpus "class recordings_" --out eval/features`

Cached so the rubric can be tuned and re-scored in milliseconds instead of
re-running ffmpeg. The JSON contains measurements only — no transcript text, no
names, no identifying detail — which is why the eval fixtures are safe to commit
and why a reviewer can reproduce the reported numbers without the recordings.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from src.models import FeatureSet
from src.ingest import find_sibling_transcript
from src.pipeline import analyse_path

TIERS = ("excellent", "good", "average", "weak", "quality issue", "demo")
#: Directories that are smoke tests, not labelled data.
UNLABELLED = {"demo"}


def tier_of(path: Path) -> str:
    parts = [p.lower() for p in path.parts]
    for tier in TIERS:
        if tier in parts or any(part.startswith(tier) for part in parts):
            return tier
    return "unknown"


def label_for(path: Path) -> str:
    """Map a directory to the challenge's vocabulary."""
    tier = tier_of(path)
    if tier == "weak":
        return "poor"
    if tier == "quality issue":
        return "poor"
    return tier


def discover(root: Path) -> list[Path]:
    """One representative file per recording: the media, since it carries audio and video.

    Transcripts that already belong to a media file are skipped, using the same
    matcher the pipeline uses, so no recording is measured twice.
    """
    media = [p for p in root.rglob("*") if p.suffix.lower() in {".mp4", ".mkv", ".mov", ".webm"}]
    paired = {find_sibling_transcript(p) for p in media}
    transcripts = [
        p
        for p in root.rglob("*.vtt")
        if p not in paired and p.suffix.lower() in {".vtt", ".srt"}
    ]
    return sorted(media) + sorted(transcripts)


def build_one(path: Path, *, window_min: float | None, out: Path) -> FeatureSet:
    features = analyse_path(path, window_min=window_min)
    tier = tier_of(path)
    target = out / f"{tier}__{features.recording_id}.json"
    target.write_text(
        json.dumps(
            {"tier": tier, "label": label_for(path), "features": features.model_dump(mode="json")},
            indent=2,
        ),
        encoding="utf-8",
    )
    return features


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", default="class recordings_", type=Path)
    parser.add_argument("--out", default=Path("eval/features"), type=Path)
    parser.add_argument(
        "--window", default=0.0, type=float, help="Analysed window in minutes; 0 = full file"
    )
    parser.add_argument("--skip-video", action="store_true")
    parser.add_argument("--limit", default=0, type=int)
    args = parser.parse_args(argv)

    if not args.corpus.exists():
        print(f"corpus not found: {args.corpus}", file=sys.stderr)
        return 2

    args.out.mkdir(parents=True, exist_ok=True)
    window = args.window or None

    files = discover(args.corpus)
    if args.limit:
        files = files[: args.limit]

    print(f"{len(files)} recordings -> {args.out}")
    failures = 0
    for index, path in enumerate(files, start=1):
        started = time.perf_counter()
        try:
            features = build_one(path, window_min=window, out=args.out)
        except Exception as exc:  # noqa: BLE001 - one bad file must not stop the batch
            failures += 1
            print(f"[{index:2d}/{len(files)}] FAIL {path.name}: {exc}")
            continue

        video = "video" if features.video else "no-video"
        print(
            f"[{index:2d}/{len(files)}] {tier_of(path):<13} {features.recording_id:<22} "
            f"{features.speech.duration_min:5.1f}m cues/min {features.speech.cues_per_min:5.1f} "
            f"stu {features.speech.student_talk_ratio:.2f} {video:<8} "
            f"{time.perf_counter() - started:5.1f}s"
        )

    print(f"done, {failures} failure(s)")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
