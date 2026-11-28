"""Pipeline orchestration: file in, `FeatureSet` out.

Deliberately the only module that knows about all the extractors. Everything else
is a pure function over decoded data, which is what makes the whole thing testable
without a 45-minute video.

The window rule lives here and nowhere else: a 45-minute class is analysed over
its first 20 minutes by default, because the intro, the rapport building and the
first exercises live there — and because it halves the cost of every later stage.
"""

from __future__ import annotations

from pathlib import Path

from src.features import audio as audio_features
from src.features import speech as speech_features
from src.features import video as video_features
from src.ingest import (
    MEDIA_SUFFIXES,
    TRANSCRIPT_SUFFIXES,
    MediaProbe,
    find_sibling_transcript,
    extract_audio,
    iter_audio,
    probe,
)
from src.models import FeatureSet, QualityFlags, SpeakerTurn
from src.quality import assess_transcript, assess_video
from src.transcribe import assign_roles, parse_transcript


def truncate_turns(turns: list[SpeakerTurn], window_min: float) -> list[SpeakerTurn]:
    """Keep only the analysed window and clamp any turn that straddles the edge."""
    cut_off = window_min * 60.0
    kept: list[SpeakerTurn] = []
    for turn in turns:
        if turn.start_s >= cut_off:
            continue
        end = min(turn.end_s, cut_off)
        kept.append(
            turn.model_copy(update={"index": len(kept), "end_s": max(end, turn.start_s)})
        )
    return kept


def from_transcript(
    data: bytes,
    *,
    recording_id: str,
    suffix: str = ".vtt",
    window_min: float | None = None,
    source: str = "vtt",
) -> FeatureSet:
    """The fast path: subtitles only. Touches neither ffmpeg nor the network."""
    turns = assign_roles(parse_transcript(data, suffix=suffix))
    if not turns:
        raise ValueError("No cues could be parsed from this transcript.")

    full_min = max(t.end_s for t in turns) / 60.0
    window = min(window_min, full_min) if window_min else full_min
    window = max(window, 1.0 / 60.0)
    windowed = truncate_turns(turns, window)

    speech = speech_features.extract_speech_features(windowed, duration_min=window)
    quality = assess_transcript(windowed, duration_min=window, source=source)

    return FeatureSet(
        recording_id=recording_id,
        source=source,  # type: ignore[arg-type]
        duration_min=round(full_min, 3),
        window_min=round(window, 3),
        speech=speech,
        video=None,
        audio=None,
        quality=quality,
    )


def from_media(
    path: Path,
    *,
    recording_id: str | None = None,
    transcript: bytes | None = None,
    transcript_suffix: str = ".vtt",
    window_min: float | None = None,
    with_video: bool = True,
    with_audio: bool = True,
) -> FeatureSet:
    """The rich path: ffmpeg for audio and keyframes, plus a transcript if we have one.

    Video and audio are each optional, and the report renormalises rather than
    pretending a missing block scored zero.
    """
    info: MediaProbe = probe(path)
    recording_id = recording_id or path.stem

    full_min = info.duration_s / 60.0 if info.duration_s else 20.0
    window = min(window_min, full_min) if window_min else full_min

    turns: list[SpeakerTurn] = []
    source = "vtt"
    if transcript is not None:
        turns = assign_roles(parse_transcript(transcript, suffix=transcript_suffix))
        source = "srt" if transcript_suffix == ".srt" else "vtt"

    if not turns:
        raise ValueError(
            "A recording without a transcript needs speech-to-text, which is disabled. "
            "Upload the .vtt alongside it, or enable ASR deliberately."
        )

    windowed = truncate_turns(turns, window)
    speech = speech_features.extract_speech_features(windowed, duration_min=window)

    video = None
    if with_video and info.has_video:
        try:
            video = video_features.extract_video_features(
                path, window_min=window, probe_info=info
            )
        except (ValueError, RuntimeError):
            video = None

    audio_block = None
    if with_audio and info.has_audio:
        try:
            audio_block = audio_features.analyse_blocks(iter_audio(path, window_min=window))
        except (ValueError, RuntimeError):
            audio_block = None

    quality: QualityFlags = assess_transcript(windowed, duration_min=window, source=source)
    if video is not None:
        quality = quality.model_copy(
            update={"video_confidence": assess_video(video.frames_sampled, duration_min=window)}
        )

    return FeatureSet(
        recording_id=recording_id,
        source=source,  # type: ignore[arg-type]
        duration_min=round(full_min, 3),
        window_min=round(window, 3),
        speech=speech,
        video=video,
        audio=audio_block,
        quality=quality,
    )


def analyse_path(
    path: Path,
    *,
    recording_id: str | None = None,
    window_min: float | None = None,
    with_video: bool = True,
    with_audio: bool = True,
) -> FeatureSet:
    """Dispatch on the file type: transcript, or media plus its sibling transcript."""
    suffix = path.suffix.lower()
    if suffix in TRANSCRIPT_SUFFIXES:
        return from_transcript(
            path.read_bytes(),
            recording_id=recording_id or path.stem,
            suffix=suffix,
            window_min=window_min,
            source="srt" if suffix == ".srt" else "vtt",
        )
    if suffix in MEDIA_SUFFIXES:
        sibling = find_sibling_transcript(path)
        transcript = sibling.read_bytes() if sibling else None
        return from_media(
            path,
            recording_id=recording_id or path.stem,
            transcript=transcript,
            transcript_suffix=sibling.suffix.lower() if sibling else ".vtt",
            window_min=window_min,
            with_video=with_video,
            with_audio=with_audio,
        )
    raise ValueError(f"Unsupported file type: {suffix}")


def extract_audio_track(source: Path, destination: Path, *, window_min: float | None = None) -> Path:
    """Public wrapper so the ASR path does not import ffmpeg details directly."""
    return extract_audio(source, destination, window_min=window_min)
