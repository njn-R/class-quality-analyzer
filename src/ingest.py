"""Ingest: turn an uploaded file into a bounded, cheap-to-process artefact.

Two rules, both forced by a 0.1-CPU / 512 MB deployment target (PLAN.md §8a):

- Video is never decoded in full. We sample keyframes only.
- Audio is downmixed to 16 kHz mono before anything reads it.

`ffmpeg` and `ffprobe` are the only external binaries. There is no OpenCV in this
project: ffmpeg decodes and downscales, numpy does the arithmetic. That removes
~80 MB of image, a native build step, and a class of wheel-version problems.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

#: Extensions we accept, and what we do with each.
TRANSCRIPT_SUFFIXES = frozenset({".vtt", ".srt"})
MEDIA_SUFFIXES = frozenset({".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4a", ".mp3", ".wav"})


@dataclass(frozen=True, slots=True)
class MediaProbe:
    """What ffprobe told us, before we decide how much of it to read."""

    duration_s: float
    has_video: bool
    has_audio: bool
    width: int | None = None
    height: int | None = None
    fps: float | None = None


def guard_upload(filename: str, size_bytes: int, *, max_upload_mb: int = 600) -> None:
    """Reject an upload before it reaches disk.

    Raises `ValueError` with a message written for the person who uploaded it,
    because the most likely failure here is a 325 MB phone video on a cold
    connection, not a bug.
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in TRANSCRIPT_SUFFIXES | MEDIA_SUFFIXES:
        raise ValueError(
            f"{suffix or 'that file'} is not supported. "
            f"Upload a transcript ({', '.join(sorted(TRANSCRIPT_SUFFIXES))}) "
            f"or a recording ({', '.join(sorted(MEDIA_SUFFIXES))})."
        )
    limit = max_upload_mb * 1024 * 1024
    if size_bytes > limit:
        raise ValueError(
            f"{size_bytes / 1e6:.0f} MB exceeds the {max_upload_mb} MB limit. "
            "A transcript (.vtt) analyses in seconds and needs no upload budget."
        )


def probe(path: Path) -> MediaProbe:
    """Read container metadata with ffprobe. Phase 2."""
    raise NotImplementedError("ffprobe wrapper lands in Phase 2.")


def extract_audio(
    source: Path,
    destination: Path,
    *,
    window_min: float | None = None,
    sample_rate: int = 16_000,
) -> Path:
    """Produce mono 16 kHz audio for a bounded window of the recording.

    `-vn` is deliberate and load-bearing: no video frame ever enters a buffer,
    and no vendor ever receives pixels. Trimming happens here rather than later
    so a 45-minute file costs the same as the 20 minutes we actually analyse.
    Phase 2.
    """
    raise NotImplementedError("ffmpeg audio extraction lands in Phase 2.")
