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

The working parser from the research probe lives at `analysis/vtt_probe.py`;
Phase 2 ports it here with tests rather than rewriting it.
"""

from __future__ import annotations

from pathlib import Path

from src.models import SpeakerTurn

#: Pseudo-speaker the platform emits for audio played over a screen share.
#: It out-talked the real teacher in `good/B435`, so it must never be counted as
#: student participation.
SHARED_AUDIO_MARKERS = ("audio shared by", "shared audio", "audio from")


def parse_transcript(data: bytes, *, suffix: str) -> list[SpeakerTurn]:
    """Parse WEBVTT or SubRip into ordered, timestamped turns. Phase 2.

    Decoding is `utf-8` with replacement, never strict: a single malformed byte
    in an 89-minute transcript must not fail the upload.
    """
    raise NotImplementedError("VTT/SRT parsing lands in Phase 2.")


def assign_roles(turns: list[SpeakerTurn], *, duration_min: float) -> list[SpeakerTurn]:
    """Decide who is the teacher, who is a student, and who is screen-share audio.

    Three signals, weakest last: question authorship, then total talk time, then
    turn position. Returns a new list; input is not mutated. Phase 2.
    """
    raise NotImplementedError("teacher identification lands in Phase 2.")


def transcribe_with_asr(audio_path: Path, *, api_key: str) -> list[SpeakerTurn]:
    """ElevenLabs Scribe fallback, used only when `ASR_ENABLED` is explicit.

    Audio only, never video, and the payload is deleted immediately afterwards.
    Zero Retention Mode is an Enterprise feature and is **not** claimed here; the
    honest statement is "we send audio to one vendor, with logging disabled, and
    the organiser has been told". Phase 2.
    """
    raise NotImplementedError("ElevenLabs adapter lands in Phase 2.")
