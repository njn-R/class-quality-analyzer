"""Transcript acquisition: parse what we were given, or (optionally) transcribe.

**Transcripts are the primary path.** Every recording in the sample corpus ships
a `.vtt` with per-speaker labels and cue timestamps, so diarisation — normally the
hardest and most expensive part of this pipeline — is already solved upstream, at
zero cost and zero privacy exposure. ASR exists as a fallback for recordings that
arrive without subtitles, behind a kill switch (`ASR_ENABLED`, default false).

Two things the parser must survive, both observed in the corpus:

- **cp1252 mojibake.** Files are UTF-8 but carry sequences like
  ``neha\\ufffd?Ts iPhone``, so decoding is lenient and labels are normalised
  rather than trusted.
- **Labels that lie.** In `B392` and `B441` the captioner attributes the
  teacher's own lines to student names. Speaker identity is therefore inferred
  from talk time and question authorship, and `role` is never derived from the
  raw name alone (PLAN.md §3b).
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from src.models import SpeakerTurn

#: Pseudo-speaker the platform emits for audio played over a screen share.
#: It out-talked the real teacher in `good/B435`, so it must never be counted as
#: student participation.
SHARED_AUDIO_MARKERS = ("audio shared by", "shared audio", "audio from", "audio:")

_TIMESTAMP = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})")
_CUE_ID = re.compile(r"^(?:\d+|[0-9a-f]{8}-[0-9a-f-]{27})$", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_SPEAKER_PREFIX = re.compile(r"^([^:]{1,40}?):\s*(.*)$", re.DOTALL)

#: Words that appear in sentences but never in a person's name. A label with one
#: of these is a colon inside prose, not a speaker.
_NOT_A_NAME = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "it", "that", "this",
    "you", "i", "we", "they", "he", "she", "to", "and", "or", "of", "in", "on", "at",
    "for", "but", "so", "if", "not", "can", "do", "does", "did", "have", "has", "with",
})


def _seconds(match: re.Match[str]) -> float:
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    millis = int(match.group(4))
    return hours * 3600 + minutes * 60 + seconds + millis / 1000.0


def clean_text(raw: str) -> str:
    """Repair the mojibake, normalise unicode, collapse whitespace.

    The 8x8 export appears to be UTF-8 that was at some point decoded as cp1252,
    which is why names arrive as ``neha\\ufffd?Ts iPhone``. Round-tripping through
    cp1252 recovers the original bytes for the sequences that survive; anything
    that does not is dropped rather than smuggling a replacement char into a quote.
    """
    text = _TAG.sub(" ", raw)
    try:
        repaired = text.encode("cp1252", errors="strict").decode("utf-8", errors="strict")
        text = repaired
    except (UnicodeEncodeError, UnicodeDecodeError):
        # Keep the readable part rather than failing the whole file over one cue.
        text = text.replace("\ufffd", "")

    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", text).strip()


def _blocks(data: str) -> list[tuple[float, float, list[str]]]:
    """Split a WEBVTT or SubRip file into (start, end, text lines).

    WEBVTT and SRT share a cue grammar: an optional id line, a timing line, then
    text until a blank line. The only difference that matters here is the decimal
    separator, which the timestamp regex accepts either way.
    """
    cues: list[tuple[float, float, list[str]]] = []
    start: float | None = None
    end: float | None = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal start, end, buffer
        if start is not None and end is not None and buffer:
            cues.append((start, end, buffer))
        start, end, buffer = None, None, []

    for raw_line in data.splitlines():
        line = raw_line.strip("\ufeff").strip()
        if "-->" in line:
            flush()
            found = _TIMESTAMP.findall(line)
            matches = list(_TIMESTAMP.finditer(line))
            if len(matches) >= 2:
                start, end = _seconds(matches[0]), _seconds(matches[1])
            continue
        if not line:
            flush()
            continue
        if start is not None:
            buffer.append(line)
        elif not _CUE_ID.match(line) and line.upper() not in {"WEBVTT", "NOTE"}:
            # Text before any timing line is a malformed header; ignore it.
            continue

    flush()
    return cues


def parse_transcript(data: bytes, *, suffix: str = ".vtt") -> list[SpeakerTurn]:
    """Parse WEBVTT or SubRip into ordered, timestamped turns.

    Decoding is `utf-8` with replacement, never strict: a single malformed byte
    in an 89-minute transcript must not fail the upload.
    """
    text = data.decode("utf-8", errors="replace")
    turns: list[SpeakerTurn] = []

    for index, (start, end, lines) in enumerate(_blocks(text)):
        body = clean_text(" ".join(lines))
        if not body:
            continue

        speaker, spoken = _split_speaker(body)
        spoken = clean_text(spoken)
        if not spoken:
            continue

        turns.append(
            SpeakerTurn(
                index=len(turns),
                start_s=round(start, 3),
                end_s=round(max(end, start), 3),
                speaker=speaker,
                text=spoken,
                word_count=len(spoken.split()),
            )
        )

    return turns


def _split_speaker(body: str) -> tuple[str, str]:
    """Separate ``Speaker: text`` without mangling sentences that contain colons."""
    match = _SPEAKER_PREFIX.match(body)
    if not match:
        return "?", body

    candidate, rest = match.group(1).strip(), match.group(2)
    if not candidate:
        return "?", body

    # Screen-share audio arrives as "Audio shared by <teacher>", which is four
    # words and contains a preposition. Whitelist it before the name heuristics.
    if is_shared_audio(candidate):
        return candidate, rest

    words = candidate.split()
    # A speaker label is short, and it never contains a determiner or a verb.
    # "So the thing is: you need to castle" must not become a speaker called
    # "So the thing is".
    if len(words) > 3 or any(word.lower() in _NOT_A_NAME for word in words):
        return "?", body
    if any(ch in candidate for ch in ".?!"):
        return "?", body
    return candidate, rest


def is_shared_audio(speaker: str) -> bool:
    lowered = speaker.lower()
    return any(marker in lowered for marker in SHARED_AUDIO_MARKERS)


def assign_roles(turns: list[SpeakerTurn]) -> list[SpeakerTurn]:
    """Decide who is the teacher, who is a student, and who is screen-share audio.

    Talk time dominates because it survives the label problem: in `B392` the
    captioner credits the teacher's lines to a student name, but whichever label
    owns 60% of the speaking time is still the teacher. Question authorship is a
    tiebreaker, not the primary signal, because a class where one child asks a lot
    of questions is exactly the class we are trying to find.

    Returns new `SpeakerTurn` objects; the input is not mutated.
    """
    talk: dict[str, float] = defaultdict(float)
    questions: dict[str, int] = defaultdict(int)
    counts: dict[str, int] = defaultdict(int)

    for turn in turns:
        if is_shared_audio(turn.speaker) or turn.speaker == "?":
            continue
        talk[turn.speaker] += turn.duration_s
        counts[turn.speaker] += 1
        if "?" in turn.text:
            questions[turn.speaker] += 1

    teacher: str | None = None
    if talk:
        ranked = max(
            talk,
            key=lambda sp: talk[sp] * (1.0 + 0.15 * questions[sp]) + 0.5 * counts[sp],
        )
        teacher = ranked

    out: list[SpeakerTurn] = []
    for turn in turns:
        if is_shared_audio(turn.speaker):
            role = "shared_audio"
        elif turn.speaker == "?":
            role = "unknown"
        elif turn.speaker == teacher:
            role = "teacher"
        else:
            role = "student"
        out.append(turn.model_copy(update={"role": role}))
    return out


# ─────────────────────────────────────────────────────────────────────────────
# ASR fallback
# ─────────────────────────────────────────────────────────────────────────────


def transcribe_with_asr(
    audio_path: Path,
    *,
    api_key: str,
    base_url: str = "https://api.elevenlabs.io/v1",
    timeout_s: float = 300.0,
) -> list[SpeakerTurn]:
    """ElevenLabs Scribe fallback, used only when `ASR_ENABLED` is explicit.

    Audio only, never video, and the payload is deleted immediately afterwards.
    Zero Retention Mode is an Enterprise feature and is **not** claimed here; the
    honest statement is "we send audio to one vendor, with logging disabled".

    Returns turns with speaker labels from the diarisation model, but roles are
    left unresolved — `assign_roles` runs afterwards, for the same reason it runs
    on a platform transcript: the vendor's labels are not evidence either.
    """
    import httpx

    with audio_path.open("rb") as handle:
        response = httpx.post(
            f"{base_url}/speech-to-text",
            headers={"xi-api-key": api_key},
            data={
                "model_id": "scribe_v1",
                "diarize": "true",
                "enable_logging": "false",
                "timestamps_granularity": "word",
            },
            files={"file": (audio_path.name, handle, "audio/wav")},
            timeout=timeout_s,
        )

    response.raise_for_status()
    payload = response.json()
    return turns_from_scribe(payload)


def turns_from_scribe(payload: dict) -> list[SpeakerTurn]:
    """Group Scribe's word-level output into speaker turns."""
    words = payload.get("words") or []
    turns: list[SpeakerTurn] = []
    current: dict | None = None

    for word in words:
        speaker = word.get("speaker_id") or "unknown"
        start = float(word.get("start") or 0.0)
        end = float(word.get("end") or start)
        text = str(word.get("text") or "")

        if current and current["speaker"] == speaker and start - current["end"] < 1.2:
            current["end"] = end
            current["parts"].append(text)
            continue

        if current and current["parts"]:
            turns.append(_scribe_turn(len(turns), current))
        current = {"speaker": speaker, "start": start, "end": end, "parts": [text]}

    if current and current["parts"]:
        turns.append(_scribe_turn(len(turns), current))
    return turns


def _scribe_turn(index: int, raw: dict) -> SpeakerTurn:
    text = clean_text(" ".join(raw["parts"]))
    return SpeakerTurn(
        index=index,
        start_s=round(raw["start"], 3),
        end_s=round(raw["end"], 3),
        speaker=str(raw["speaker"]),
        text=text,
        word_count=len(text.split()),
    )


def format_timestamp(seconds: float) -> str:
    """``1:02:03`` — used in reports and in the UI's evidence panel."""
    return str(timedelta(seconds=int(max(0.0, seconds))))
