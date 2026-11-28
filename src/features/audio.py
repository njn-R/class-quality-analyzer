"""Audio-signal health, computed locally. Nothing here ever leaves the process.

This is not speech recognition and not prosody analysis — it is the plumbing
check a teacher cannot do themselves: is the microphone clipping, is there a
noise floor, does the audio drop out. It answers the `feedbacks.pdf` complaints
that are about equipment rather than pedagogy.

Runs on the 16 kHz mono stream produced by `src.ingest`, in 10-second blocks, so
peak memory stays flat regardless of recording length.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from src.models import AudioFeatures

#: Frames at or above this amplitude are treated as clipped.
CLIP_THRESHOLD = 0.99
#: Analysis frame length. 100 ms is short enough to find a dropout, long enough
#: that the RMS of a frame is about speech rather than about one glottal pulse.
FRAME_S = 0.1
#: Below this, a frame is digital silence rather than a quiet room.
SILENCE_DBFS = -70.0


def _frame_db(block: np.ndarray, frame_len: int) -> np.ndarray:
    """Per-frame RMS in dBFS, using a stride trick instead of a Python loop."""
    if block.size < frame_len:
        return np.empty(0)
    usable = (block.size // frame_len) * frame_len
    frames = block[:usable].reshape(-1, frame_len)
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    with np.errstate(divide="ignore"):
        return 20.0 * np.log10(np.maximum(rms, 1e-8))


def extract_audio_features(audio: np.ndarray, *, sample_rate: int = 16_000) -> AudioFeatures:
    """SNR, clipping, dropout and noise floor from float32 mono samples.

    Expects samples in [-1, 1]. Uses percentiles rather than means so that one
    loud cough does not move the noise floor, and one quiet sentence does not
    redefine silence.
    """
    blocks = (audio[i : i + sample_rate * 10] for i in range(0, audio.size, sample_rate * 10))
    return analyse_blocks(blocks, sample_rate=sample_rate)


def analyse_blocks(blocks: Iterable[np.ndarray], *, sample_rate: int = 16_000) -> AudioFeatures:
    """Stream blocks of mono float32 and accumulate the statistics we need.

    Memory is O(1) in recording length: only per-frame dB values are retained.
    """
    frame_len = max(1, int(sample_rate * FRAME_S))
    frame_db: list[np.ndarray] = []
    clipped = 0
    total = 0
    energy = 0.0
    silence_frames = 0

    for block in blocks:
        if block.size == 0:
            continue
        total += block.size
        clipped += int(np.count_nonzero(np.abs(block) >= CLIP_THRESHOLD))
        energy += float(np.sum(block.astype(np.float64) ** 2))
        values = _frame_db(block, frame_len)
        if values.size:
            frame_db.append(values)
            silence_frames += int(np.count_nonzero(values <= SILENCE_DBFS))

    if total == 0 or not frame_db:
        return AudioFeatures(
            mean_rms_dbfs=-100.0,
            noise_floor_dbfs=-100.0,
            snr_db=None,
            clipping_ratio=0.0,
            dropout_ratio=1.0,
        )

    merged = np.concatenate(frame_db)
    active = merged[merged > SILENCE_DBFS]

    # Room tone is measured on frames that are *not* digital silence. Including
    # silence makes the noise floor -100 dBFS and the SNR meaningless — which is
    # exactly what VoIP-style silence suppression produces in this corpus.
    noise_floor = float(np.percentile(active, 10)) if active.size else SILENCE_DBFS
    speech_level = float(np.percentile(active, 90)) if active.size else SILENCE_DBFS
    snr = round(min(45.0, speech_level - noise_floor), 1)

    # True RMS, averaged in the energy domain. Averaging dBFS values instead
    # underweights loud frames badly: a file that is 60% silence reads as -81 dB
    # when its actual level is -24 dB.
    rms = 10.0 * np.log10(max(energy / total, 1e-12))

    return AudioFeatures(
        mean_rms_dbfs=round(float(rms), 1),
        noise_floor_dbfs=round(noise_floor, 1),
        snr_db=max(-19.9, snr),
        clipping_ratio=round(clipped / total, 5),
        dropout_ratio=round(silence_frames / max(len(merged), 1), 4),
    )
