"""Video features from keyframes only.

Forced by the deployment target: on the free Render tier (0.1 CPU) a full 1080p
decode of a 45-minute class takes 2-4 hours, while the ~540 keyframes in the same
file take 15-30 seconds. `ffmpeg -skip_frame nokey` does the sampling for us.

The cost is a documented blind spot: events shorter than the keyframe interval
are invisible. We accept it and say so, rather than pretending to per-frame
analysis we cannot afford.

**No face recognition, no identity, no face-based emotion.** The standard
engagement dataset (DAiSEE) reaches ~67-78% on 10-second clips of adults in good
light; on a child in a thumbnail it would be both our least accurate and least
defensible component.

What is measured instead is what a reviewer would notice in ten seconds: does the
picture change (is anything happening), does it go black or freeze (is the share
broken), is the room dark (can you see the teacher), is there consistent branding
behind them.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from src.ingest import ANALYSIS_WIDTH, MediaProbe, iter_keyframes, keyframe_timestamps, probe
from src.models import VideoFeatures

#: Mean absolute luma change that counts as "the screen moved".
CHANGE_DELTA = 4.0
#: Below this, consecutive keyframes are visually identical.
FROZEN_DELTA = 0.8
#: Luma under this is unusable detail (8-bit luma floor).
DARK_LUMA = 16.0
#: Border variance under this reads as a uniform branded backdrop rather than a
#: cluttered room.
UNIFORM_BORDER_STD = 26.0


def extract_video_features(
    path: Path,
    *,
    window_min: float | None = None,
    grid: tuple[int, int] = (3, 4),
    width: int = ANALYSIS_WIDTH,
    probe_info: MediaProbe | None = None,
) -> VideoFeatures:
    """Sample keyframes, measure luma/darkness/change per grid cell.

    Streams frames and keeps only running statistics — never a frame buffer — so
    a 325 MB upload cannot OOM a 512 MB instance.
    """
    info = probe_info or probe(path)
    if not info.has_video:
        raise ValueError(f"{path.name} has no video stream")

    timestamps = keyframe_timestamps(path, window_min=window_min)

    previous: np.ndarray | None = None
    previous_grid: np.ndarray | None = None

    luma: list[float] = []
    dark = 0
    borders: list[float] = []
    deltas: list[float] = []
    interval_s: list[float] = []

    for index, frame in enumerate(
        iter_keyframes(path, width=width, probe_info=info, window_min=window_min)
    ):
        values = frame.astype(np.float32)
        luma.append(float(values.mean()))
        if values.mean() < DARK_LUMA:
            dark += 1
        borders.append(_border_std(values))

        cell = _grid_means(values, grid)
        if previous_grid is not None:
            deltas.append(float(np.abs(cell - previous_grid).mean()))
            if index < len(timestamps):
                interval_s.append(max(0.0, timestamps[index] - timestamps[index - 1]))
        previous_grid = cell
        previous = values  # noqa: F841 - kept for clarity of intent

    frames = len(luma)
    if frames == 0:
        raise ValueError(f"no keyframes could be decoded from {path.name}")

    median_interval = float(np.median(interval_s)) if interval_s else 5.0
    activity = sum(1 for d in deltas if d > CHANGE_DELTA) / len(deltas) if deltas else 0.0
    frozen = sum(1 for d in deltas if d < FROZEN_DELTA) / len(deltas) if deltas else 0.0
    longest_freeze = _longest_run(deltas, FROZEN_DELTA) * median_interval

    duration_min = (info.duration_s / 60.0) if info.duration_s else max(1.0, frames * 5.0 / 60.0)
    if window_min:
        duration_min = min(duration_min, window_min)

    return VideoFeatures(
        frames_sampled=frames,
        effective_fps=round(frames / (duration_min * 60.0), 4),
        mean_luma=round(float(np.mean(luma)), 1),
        dark_ratio=round(dark / frames, 4),
        activity_rate=round(activity, 4),
        longest_freeze_s=round(longest_freeze, 1),
        frozen_ratio=round(frozen, 4),
        layout="unknown",
        webcam_luma=None,
        backdrop_match_ratio=round(
            sum(1 for b in borders if b < UNIFORM_BORDER_STD) / frames, 4
        ),
        webcam_present_ratio=None,
    )


def _grid_means(frame: np.ndarray, grid: tuple[int, int]) -> np.ndarray:
    """Mean luma per cell of a rows x cols grid, without importing OpenCV."""
    rows, cols = grid
    height, width = frame.shape
    row_edges = np.linspace(0, height, rows + 1, dtype=int)
    col_edges = np.linspace(0, width, cols + 1, dtype=int)

    means = np.empty((rows, cols), dtype=np.float32)
    for r in range(rows):
        for c in range(cols):
            cell = frame[row_edges[r] : row_edges[r + 1], col_edges[c] : col_edges[c + 1]]
            means[r, c] = cell.mean() if cell.size else 0.0
    return means


def _border_std(frame: np.ndarray, fraction: float = 0.1) -> float:
    """Standard deviation of the outer band of the frame.

    A branded backdrop produces a flat border; a real room produces a busy one.
    This is a coarse proxy for "kept the 8x8 background" — it detects uniformity,
    not the specific template, and the report does not claim otherwise.
    """
    height, width = frame.shape
    band_h = max(1, int(height * fraction))
    band_w = max(1, int(width * fraction))
    border = np.concatenate([
        frame[:band_h, :].ravel(),
        frame[-band_h:, :].ravel(),
        frame[:, :band_w].ravel(),
        frame[:, -band_w:].ravel(),
    ])
    return float(border.std())


def _longest_run(values: list[float], threshold: float) -> int:
    """Longest consecutive run below a threshold, in samples."""
    best = 0
    current = 0
    for value in values:
        if value < threshold:
            current += 1
            best = max(best, current)
        else:
            current = 0
    return best
