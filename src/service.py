"""Service layer: one upload in, one report out.

The UI calls exactly one function. Everything expensive, fallible or
side-effecting lives here, which is what keeps `app.py` render-only and makes the
whole pipeline callable from a test or a script.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from src.config import Settings
from src.ingest import MEDIA_SUFFIXES, TRANSCRIPT_SUFFIXES, guard_upload
from src.judge import build_evidence_pack, judge
from src.models import FeatureSet, Report, SpeakerTurn
from src.pipeline import from_transcript
from src.report import build_report
from src.rubric import Grade, grade
from src.transcribe import assign_roles, parse_transcript

Progress = Callable[[str], None]


@dataclass(slots=True)
class Analysis:
    """Everything the UI needs to render a result, plus what produced it."""

    report: Report
    features: FeatureSet
    grade_result: Grade
    turns: list[SpeakerTurn] = field(default_factory=list)
    pack: dict | None = None
    dropped: list[str] = field(default_factory=list)
    judge_error: str | None = None

    @property
    def used_llm(self) -> bool:
        return self.report.model is not None


def analyse(
    filename: str,
    data: bytes,
    *,
    settings: Settings,
    transcript: bytes | None = None,
    transcript_name: str = "",
    window_min: float | None = 20.0,
    with_video: bool = True,
    progress: Progress | None = None,
) -> Analysis:
    """Run the full pipeline for one upload.

    `transcript` is optional and separate because that is how the corpus — and
    most real usage — arrives: a recording plus a subtitle file. If only a
    transcript is given, no audio or video is read at all.
    """
    say = progress or (lambda _message: None)
    guard_upload(filename, len(data), max_upload_mb=settings.max_upload_mb)

    suffix = Path(filename).suffix.lower()

    if suffix in TRANSCRIPT_SUFFIXES:
        say("Parsing transcript")
        features = from_transcript(
            data,
            recording_id=Path(filename).stem,
            suffix=suffix,
            window_min=window_min,
                source="srt" if suffix == ".srt" else "vtt",
        )
        turns = _windowed(data, suffix, features)
        return _finish(features, turns, settings, say)

    if suffix not in MEDIA_SUFFIXES:
        raise ValueError(f"Unsupported file type: {suffix}")

    if transcript is None and not settings.asr_available:
        raise ValueError(
            "This recording has no transcript. Upload its .vtt/.srt alongside it, "
            "or enable speech-to-text deliberately — audio would then leave this machine."
        )

    say("Reading media")
    with tempfile.TemporaryDirectory(prefix="classq-") as workspace:
        media_path = Path(workspace) / Path(filename).name
        media_path.write_bytes(data)

        transcript_bytes = transcript
        transcript_suffix = Path(transcript_name).suffix.lower() or ".vtt"

        if transcript_bytes is None:
            say("Transcribing audio")
            transcript_bytes = _transcribe(media_path, settings=settings)

        say("Extracting features")
        features = _from_media_with(
            media_path, transcript_bytes, transcript_suffix, window_min, with_video
        )

    turns = assign_roles(
        parse_transcript(transcript_bytes, suffix=transcript_suffix)
        if transcript_bytes is not None
        else []
    )
    turns = _windowed_turns(turns, features)
    return _finish(features, turns, settings, say)


def _windowed(data: bytes, suffix: str, features: FeatureSet) -> list[SpeakerTurn]:
    turns = assign_roles(parse_transcript(data, suffix=suffix))
    return _windowed_turns(turns, features)


def _windowed_turns(turns: list[SpeakerTurn], features: FeatureSet) -> list[SpeakerTurn]:
    """Clip the transcript to the analysed window before anyone reads it.

    The first live judge call quoted a moment at 3342 s — 55 minutes in — while
    the features described only the first 20. The excerpts and the measurements
    must come from the same minutes, or the report compares two different classes
    and timestamps point at footage the report never analysed.
    """
    from src.pipeline import truncate_turns

    window = features.window_min or features.duration_min
    return truncate_turns(turns, window) if window else turns


def _from_media_with(
    path: Path,
    transcript: bytes,
    suffix: str,
    window_min: float | None,
    with_video: bool,
) -> FeatureSet:
    from src.pipeline import from_media

    return from_media(
        path,
        transcript=transcript,
        transcript_suffix=suffix,
        window_min=window_min,
        with_video=with_video,
        with_audio=True,
    )


def _transcribe(path: Path, *, settings: Settings) -> bytes:
    """ASR fallback. Only reachable when `ASR_ENABLED=true` and a key is present."""
    from src.pipeline import extract_audio_track
    from src.transcribe import transcribe_with_asr

    with tempfile.TemporaryDirectory(prefix="classq-audio-") as workspace:
        audio = extract_audio_track(path, Path(workspace) / "audio.wav")
        turns = transcribe_with_asr(audio, api_key=settings.elevenlabs_api_key or "")
    lines = ["WEBVTT", ""]
    for index, turn in enumerate(turns):
        lines.append(str(index + 1))
        lines.append(f"{_stamp(turn.start_s, comma=False)} --> {_stamp(turn.end_s, comma=False)}")
        lines.append(f"{turn.speaker}: {turn.text}")
        lines.append("")
    return "\n".join(lines).encode("utf-8")


def _stamp(seconds: float, *, comma: bool) -> str:
    millis = int(round(seconds * 1000))
    hours, remainder = divmod(millis, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, ms = divmod(remainder, 1000)
    separator = "," if comma else "."
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{ms:03d}"


def _finish(
    features: FeatureSet,
    turns: list[SpeakerTurn],
    settings: Settings,
    say: Progress,
) -> Analysis:
    say("Scoring rubric")
    grade_result = grade(features)

    judgement = None
    dropped: list[str] = []
    judge_error: str | None = None

    if settings.llm_configured:
        say("Writing the explanation")
        judgement, notes = judge(features, grade_result, settings=settings, turns=turns)
        if judgement is None:
            judge_error = notes[0] if notes else "judge unavailable"
        else:
            dropped = notes

    say("Building report")
    report = build_report(
        features,
        grade_result,
        judgement,
        model=settings.llm_model if judgement else None,
        dropped=dropped,
    )
    pack = build_evidence_pack(features, grade_result, turns) if turns else None

    return Analysis(
        report=report,
        features=features,
        grade_result=grade_result,
        turns=turns,
        pack=pack,
        dropped=dropped,
        judge_error=judge_error,
    )
