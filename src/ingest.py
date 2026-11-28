"""Ingest: turn an uploaded file into a bounded, cheap-to-process artefact.

Two rules, both forced by a 0.1-CPU / 512 MB deployment target (PLAN.md §8a):

- Video is never decoded in full. We sample keyframes only.
- Audio is downmixed to 16 kHz mono before anything reads it.

`ffmpeg` and `ffprobe` are the only external binaries. There is no OpenCV in this
project: ffmpeg decodes and downscales, numpy does the arithmetic. That removes
~80 MB of image, a native build step, and a class of wheel-version problems.

Everything here streams. A 325 MB upload on a 512 MB instance survives only
because no stage ever holds more than a few seconds of decoded data.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

#: Extensions we accept, and what we do with each.
TRANSCRIPT_SUFFIXES = frozenset({".vtt", ".srt"})
MEDIA_SUFFIXES = frozenset({
    ".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4a", ".mp3", ".wav", ".ogg", ".flac",
})

#: Keyframes are downscaled to this width before any arithmetic. Big enough to
#: resolve a 3x4 layout grid, small enough that a frame is ~60 KB of RAM.
ANALYSIS_WIDTH = 320


@dataclass(frozen=True, slots=True)
class MediaProbe:
    """What ffprobe told us, before we decide how much of it to read."""

    duration_s: float
    has_video: bool
    has_audio: bool
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    video_codec: str | None = None

    @property
    def duration_min(self) -> float:
        return self.duration_s / 60.0


class IngestError(RuntimeError):
    """A file could not be read. Message is shown to the user verbatim."""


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


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


_STOP_TOKENS = {"part", "transcript", "recording", "video", "audio", "session"}


def _name_tokens(stem: str) -> set[str]:
    """Meaningful tokens of a filename, for fuzzy sibling matching.

    The corpus names its subtitles inconsistently — `B472 intermediate Part -
    2026-08-24.mp4` sits next to `B472 intermediate -transcript-1.1.vtt` — so
    exact stem matching fails on every recording. Dates, version numbers and the
    words "part"/"transcript" carry no identity and are dropped.
    """
    lowered = re.sub(r"[^a-z0-9]+", " ", stem.lower())
    tokens = set()
    for token in lowered.split():
        if token.isdigit() or token in _STOP_TOKENS or len(token) <= 1:
            continue
        tokens.add(token)
    return tokens


def find_sibling_transcript(media: Path) -> Path | None:
    """Find the transcript that belongs to a media file in the same directory.

    Scores candidates by token overlap with the media filename and takes the best
    above a floor, so a directory holding two classes cannot silently pair the
    wrong transcript with the wrong recording.
    """
    media_tokens = _name_tokens(media.stem)
    if not media_tokens:
        return None

    best: tuple[float, Path | None] = (0.0, None)
    for candidate in media.parent.glob("*"):
        if candidate.suffix.lower() not in TRANSCRIPT_SUFFIXES:
            continue
        shared = len(media_tokens & _name_tokens(candidate.stem))
        score = shared / len(media_tokens)
        if score > best[0]:
            best = (score, candidate)

    return best[1] if best[0] >= 0.5 else None


def _run(args: list[str], *, text: bool = True) -> subprocess.CompletedProcess:
    creation = 0
    if sys.platform == "win32":  # pragma: no cover - platform specific
        creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(
        args,
        capture_output=True,
        text=text,
        creationflags=creation,
        check=False,
    )


def probe(path: Path) -> MediaProbe:
    """Read container metadata with ffprobe."""
    if not ffmpeg_available():
        raise IngestError("ffmpeg is not installed in this environment.")
    if not path.exists():
        raise IngestError(f"{path.name} is not readable.")

    result = _run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ])
    if result.returncode != 0:
        raise IngestError(f"ffprobe could not read {path.name}: {result.stderr.strip()[:200]}")

    payload = json.loads(result.stdout or "{}")
    streams = payload.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration = float((payload.get("format") or {}).get("duration") or 0.0)
    if duration <= 0 and video:
        duration = float(video.get("duration") or 0.0)

    fps = None
    if video:
        rate = str(video.get("avg_frame_rate") or "0/1")
        try:
            numerator, denominator = rate.split("/")
            fps = round(float(numerator) / float(denominator), 3) if float(denominator) else None
        except (ValueError, ZeroDivisionError):
            fps = None

    return MediaProbe(
        duration_s=duration,
        has_video=video is not None,
        has_audio=audio is not None,
        width=int(video["width"]) if video and video.get("width") else None,
        height=int(video["height"]) if video and video.get("height") else None,
        fps=fps,
        video_codec=video.get("codec_name") if video else None,
    )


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
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    args = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(source)]
    if window_min:
        args += ["-t", f"{window_min * 60:.3f}"]
    args += ["-vn", "-ac", "1", "-ar", str(sample_rate), "-c:a", "pcm_s16le", str(destination)]

    result = _run(args)
    if result.returncode != 0 or not destination.exists():
        raise IngestError(
            f"Could not extract audio from {source.name}: {result.stderr.strip()[:200]}"
        )
    return destination


def iter_audio(
    source: Path,
    *,
    window_min: float | None = None,
    sample_rate: int = 16_000,
    block_seconds: float = 10.0,
) -> Iterator:
    """Yield float32 mono blocks straight from ffmpeg's stdout.

    Streaming, not loading: a 20-minute window is 76 MB as float32, which is a
    third of the instance, so the audio layer consumes it 10 seconds at a time.
    """
    import numpy as np

    args = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(source)]
    if window_min:
        args += ["-t", f"{window_min * 60:.3f}"]
    args += ["-vn", "-ac", "1", "-ar", str(sample_rate), "-f", "f32le", "-"]

    creation = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    process = subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=creation
    )
    assert process.stdout is not None

    block_bytes = int(sample_rate * block_seconds) * 4
    try:
        while True:
            raw = process.stdout.read(block_bytes)
            if not raw:
                break
            usable = len(raw) - (len(raw) % 4)
            if usable <= 0:
                continue
            yield np.frombuffer(raw[:usable], dtype="<f4")
    finally:
        process.stdout.close()
        process.wait(timeout=30)


def keyframe_timestamps(path: Path, *, window_min: float | None = None) -> list[float]:
    """Timestamps of the keyframes ffmpeg would decode, without decoding pixels.

    Cheap: ffprobe reads the container's index, not the video. The pixel pass
    then decodes only these frames, which is what makes visual analysis viable on
    0.1 CPU.
    """
    args = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey"]
    args += ["-show_entries", "frame=pts_time", "-of", "csv=p=0", str(path)]
    result = _run(args)
    if result.returncode != 0:
        return []

    stamps: list[float] = []
    for line in (result.stdout or "").splitlines():
        token = line.strip().strip(",")
        try:
            value = float(token)
        except ValueError:
            continue
        if window_min and value > window_min * 60.0:
            break
        stamps.append(round(value, 3))
    return stamps


def iter_keyframes(
    path: Path,
    *,
    width: int = ANALYSIS_WIDTH,
    probe_info: MediaProbe | None = None,
    window_min: float | None = None,
) -> Iterator:
    """Yield grayscale keyframes as 2-D uint8 arrays.

    `-skip_frame nokey` is the whole trick: ffmpeg decodes I-frames and discards
    the rest without touching them.
    """
    import numpy as np

    info = probe_info or probe(path)
    if not info.has_video or not info.width or not info.height:
        return

    height = max(2, int(round(width * info.height / info.width / 2)) * 2)
    frame_bytes = width * height

    args = ["ffmpeg", "-nostdin", "-v", "error"]
    if window_min:
        args += ["-t", f"{window_min * 60:.3f}"]
    args += [
        "-skip_frame", "nokey", "-i", str(path),
        "-vsync", "0", "-vf", f"scale={width}:{height}",
        "-pix_fmt", "gray", "-f", "rawvideo", "-",
    ]

    creation = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    process = subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=creation
    )
    assert process.stdout is not None

    try:
        while True:
            raw = process.stdout.read(frame_bytes)
            if len(raw) < frame_bytes:
                break
            yield np.frombuffer(raw, dtype=np.uint8).reshape(height, width)
    finally:
        process.stdout.close()
        process.wait(timeout=30)
