"""Video features from keyframes only.

Forced by the deployment target: on the free Render tier (0.1 CPU) a full 1080p
decode of a 45-minute class takes 2-4 hours, while the ~540 keyframes in the same
file take 15-30 seconds. `ffmpeg -skip_frame nokey` does the sampling for us.

The cost is a documented blind spot: events shorter than the keyframe interval
are invisible. We accept it and say so, rather than pretending to per-frame
analysis we cannot afford.

**Layout first, region second.** Whole-frame averages lie on this dataset. `B441`
has a median luma of 106 — which reads as fine — while a quarter of its frames are
dark, because half the frame is a screen share and the other half is a webcam
tile with the light off. So we locate the regions, then measure inside them.

**No face recognition, no identity, no face-based emotion.** The standard
engagement dataset (DAiSEE) reaches ~67-78% on 10-second clips of adults in good
light; on a child in a thumbnail it would be both our least accurate and least
defensible component. Presence of a face-sized moving region is used; who it is,
is not.
"""

from __future__ import annotations

from pathlib import Path

from src.models import VideoFeatures

#: Decode width. Small enough that a keyframe costs ~100 KB of RAM, large enough
#: to resolve a 12-cell layout grid.
ANALYSIS_WIDTH = 320


def extract_video_features(
    path: Path,
    *,
    window_min: float | None = None,
    grid: tuple[int, int] = (3, 4),
) -> VideoFeatures:
    """Sample keyframes, measure luma/darkness/change per grid cell. Phase 4.

    Streams frames through numpy and keeps only running statistics — never a
    frame buffer — so a 325 MB upload cannot OOM a 512 MB instance.
    """
    raise NotImplementedError("video feature extraction lands in Phase 4.")
