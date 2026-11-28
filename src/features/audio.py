"""Audio-signal health, computed locally. Nothing here ever leaves the process.

This is not speech recognition and not prosody analysis — it is the plumbing
check a teacher cannot do themselves: is the microphone clipping, is there a
noise floor, does the audio drop out. It answers the `feedbacks.pdf` complaints
that are about equipment rather than pedagogy.

Runs on the 16 kHz mono stream produced by `src.ingest`, so the decoder work is
paid once and shared with the (opt-in) ASR path.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from src.models import AudioFeatures

#: Frames at or above this amplitude are treated as clipped.
CLIP_THRESHOLD = 0.99


def extract_audio_features(audio: np.ndarray, *, sample_rate: int = 16_000) -> AudioFeatures:
    """SNR, clipping, dropout and noise floor from float32 mono samples. Phase 2.

    Expects samples in [-1, 1]. Uses percentiles rather than means so that one
    loud cough does not move the noise floor.
    """
    raise NotImplementedError("audio feature extraction lands in Phase 2.")


def load_audio(path: Path, *, sample_rate: int = 16_000) -> np.ndarray:
    """Decode a 16 kHz mono wav to float32 without buffering more than we need."""
    raise NotImplementedError("audio loading lands in Phase 2.")
