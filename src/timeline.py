"""Per-minute talk timeline.

The pipeline measures talk *ratios over the whole window*, which answers "how
much" but not "when". A class can hold a healthy 30% student share and still be
forty minutes of lecture followed by five minutes of questions. The dashboard
shows that shape, so this module turns speaker turns into one row per bucket.

Pure and framework-free on purpose: it is called by the API and tested without
an upload, and it cannot change the score. The rubric owns the score; this is a
second view of the same turns.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from src.models import SpeakerTurn

#: One column per minute, but never more than this many columns. A 90-minute
#: class would otherwise be a hundred hairlines on a laptop screen.
MAX_BUCKETS = 60

#: Roles that get their own colour. `unknown` is a caption with no usable
#: speaker, so it is kept separate rather than guessed into teacher or student.
_CATEGORIES = {
    "teacher": "teacher",
    "student": "students",
    "shared_audio": "shared",
    "unknown": "unattributed",
}


def talk_timeline(
    turns: Sequence[SpeakerTurn],
    *,
    window_min: float,
    bucket_s: float = 60.0,
    max_buckets: int = MAX_BUCKETS,
) -> list[dict[str, float]]:
    """Split the analysed window into buckets of talking and silence.

    Each row carries *shares of that bucket*, so a minute interrupted by a
    recording gap still adds up. Shares are rounded to four decimals; the
    remainder is reported as `silence`, which includes both dead air and any
    time the transcript simply did not cover.
    """
    window_s = max(float(window_min), 0.0) * 60.0
    if window_s <= 0:
        return []

    bucket_s = max(float(bucket_s), window_s / max(1, max_buckets))
    count = max(1, math.ceil(window_s / bucket_s))

    rows: list[dict[str, float]] = []
    for index in range(count):
        start_s = index * bucket_s
        length_s = min(bucket_s, window_s - start_s)
        rows.append(
            {
                "start_s": round(start_s, 2),
                "teacher": 0.0,
                "students": 0.0,
                "shared": 0.0,
                "unattributed": 0.0,
                "silence": 0.0,
                "_length_s": length_s,
            }
        )

    for turn in turns:
        start = max(float(turn.start_s), 0.0)
        end = min(float(turn.end_s), window_s)
        if end <= start:
            continue
        category = _CATEGORIES.get(turn.role, "unattributed")
        first = int(start // bucket_s)
        last = int((end - 1e-9) // bucket_s)
        for index in range(first, min(last, count - 1) + 1):
            row = rows[index]
            bucket_start = index * bucket_s
            bucket_end = bucket_start + row["_length_s"]
            overlap = min(end, bucket_end) - max(start, bucket_start)
            if overlap > 0:
                row[category] += overlap

    for row in rows:
        length = row.pop("_length_s")
        seconds = {key: row[key] for key in ("teacher", "students", "shared", "unattributed")}
        talking_s = sum(seconds.values())
        # Cues can overlap (a child answering over the teacher). The strip is a
        # share of the clock, so overlapping speech is rescaled rather than
        # drawn past the top of its own minute.
        scale = length / talking_s if talking_s > length else 1.0
        for key, value in seconds.items():
            row[key] = round(value * scale / length, 4) if length > 0 else 0.0
        talking = sum(row[key] for key in ("teacher", "students", "shared", "unattributed"))
        row["silence"] = round(max(0.0, 1.0 - talking), 4)

    return rows
