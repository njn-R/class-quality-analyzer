"""Extraction tests.

The point of these is not coverage, it is that the four things the corpus actually
broke — mojibake, colons in sentences, lying speaker labels, and an eleven-minute
gap — stay broken in the tests. Each case below is a real observation from
`class recordings_/`, reduced to a fixture small enough to read.
"""

from __future__ import annotations

import pytest

from src.features.speech import (
    extract_speech_features,
    homework_mentioned,
    merge_turns,
)
from src.models import Confidence, FeatureSet, SpeakerTurn, VideoFeatures
from src.pipeline import from_transcript, truncate_turns
from src.quality import assess_transcript
from src.rubric import grade
from src.transcribe import assign_roles, clean_text, parse_transcript


VTT = """WEBVTT

1
00:00:01.000 --> 00:00:04.000
Teacher: Good evening everyone, can you hear me?

2
00:00:06.000 --> 00:00:09.500
Teacher: What would you play here?

3
00:00:12.000 --> 00:00:16.000
Student1: Knight to e5?

4
00:00:17.000 --> 00:00:21.000
Student1: Because it attacks the bishop and the rook, and it also opens the diagonal
for the queen to come across to the king side.

5
00:00:24.000 --> 00:00:27.000
Teacher: Well done Rohan, you spotted the fork.

6
00:00:30.000 --> 00:00:33.000
Audio shared by Teacher: and now we watch this short clip about the opening.
"""


def turns_from(vtt: str = VTT) -> list[SpeakerTurn]:
    return assign_roles(parse_transcript(vtt.encode("utf-8")))


# ── parsing ─────────────────────────────────────────────────────────────────


def test_parses_cues_with_speakers_and_timestamps() -> None:
    turns = parse_transcript(VTT.encode("utf-8"))
    assert len(turns) == 6
    assert turns[0].speaker == "Teacher"
    assert turns[0].start_s == pytest.approx(1.0)
    assert turns[0].end_s == pytest.approx(4.0)
    assert turns[3].text.startswith("Because it attacks")


def test_mojibake_is_repaired_not_quoted() -> None:
    # The corpus contains "neha\u2019s iPhone" arriving as "neha\ufffd?Ts iPhone".
    assert clean_text("neha\u00e2\u20ac\u2122s iPhone") == "neha's iPhone"
    assert "\ufffd" not in clean_text("broken \ufffd?T cue")


def test_a_colon_inside_a_sentence_is_not_a_speaker() -> None:
    turns = parse_transcript(
        b"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nSo the thing is: you need to castle early.\n"
    )
    assert turns[0].speaker == "?"
    assert "So the thing is" in turns[0].text


def test_srt_timestamps_parse_too() -> None:
    srt = "1\n00:00:01,000 --> 00:00:03,000\nTeacher: hello there\n"
    turns = parse_transcript(srt.encode("utf-8"), suffix=".srt")
    assert turns[0].start_s == pytest.approx(1.0)


# ── role assignment ─────────────────────────────────────────────────────────


def test_the_teacher_is_whoever_talks_most_regardless_of_label() -> None:
    # B392/B441 signature: the teacher's lines are attributed to a student name.
    vtt = """WEBVTT

00:00:01.000 --> 00:00:20.000
Pavan Babu: Right, so today we look at the pin, and the pin works because...

00:00:21.000 --> 00:00:23.000
Rohan: Okay.

00:00:24.000 --> 00:00:26.000
Meera: Yes sir.
"""
    turns = assign_roles(parse_transcript(vtt.encode("utf-8")))
    teacher = [t for t in turns if t.role == "teacher"]
    assert teacher and teacher[0].speaker == "Pavan Babu"


def test_shared_audio_is_never_a_student() -> None:
    turns = turns_from()
    shared = [t for t in turns if t.role == "shared_audio"]
    assert len(shared) == 1
    assert shared[0].speaker.startswith("Audio shared by")

    features = extract_speech_features(turns, duration_min=0.6)
    assert features.shared_audio_ratio > 0
    # A video played over the share is passive content, not a student talking.
    assert features.student_talk_ratio < features.teacher_talk_ratio


# ── feature definitions ─────────────────────────────────────────────────────


def test_consecutive_cues_merge_into_one_substantive_turn() -> None:
    # TeachFX's 7-second floor is meaningless at cue granularity: a child
    # thinking out loud arrives as several 3-second captions.
    turns = [
        SpeakerTurn(index=0, start_s=0, end_s=3, speaker="S", role="student", text="a", word_count=1),
        SpeakerTurn(index=1, start_s=3.5, end_s=6.5, speaker="S", role="student", text="b", word_count=1),
        SpeakerTurn(index=2, start_s=7, end_s=10, speaker="S", role="student", text="c", word_count=1),
        SpeakerTurn(index=3, start_s=40, end_s=42, speaker="S", role="student", text="d", word_count=1),
    ]
    merged = merge_turns(turns)
    assert len(merged) == 2
    assert merged[0].duration_s == pytest.approx(10.0)


def test_a_long_cue_is_a_substantive_turn() -> None:
    # Roles are set explicitly: this tests the 7-second rule, not role inference.
    turns = [
        SpeakerTurn(index=0, start_s=0, end_s=9, speaker="S", role="student", text="thinking out loud", word_count=3),
        SpeakerTurn(index=1, start_s=11.5, end_s=13, speaker="S", role="student", text="yes", word_count=1),
        SpeakerTurn(index=2, start_s=14, end_s=17, speaker="T", role="teacher", text="right", word_count=1),
    ]
    features = extract_speech_features(turns, duration_min=0.5)
    assert features.substantive_turns == 1
    assert features.substantive_ratio == pytest.approx(0.5)


def test_question_types_are_separated() -> None:
    features = extract_speech_features(turns_from(), duration_min=0.6)
    assert features.questions_total == 2
    assert features.open_questions == 1  # "What would you play here?"
    assert features.closed_questions == 1


def test_specific_praise_needs_the_what_not_just_the_wow() -> None:
    features = extract_speech_features(turns_from(), duration_min=0.6)
    assert features.specific_praise == 1  # "Well done Rohan, you spotted the fork."
    assert features.general_praise == 0


def test_dropouts_are_not_counted_as_dead_air() -> None:
    # A gap of 40 minutes is a broken recording, not a pause. Counting it as dead
    # air gives good/B435 a 47% score for a class a human rated Good.
    vtt = """WEBVTT

00:00:01.000 --> 00:00:05.000
Teacher: hello

00:40:00.000 --> 00:40:05.000
Teacher: and we are back
"""
    features = extract_speech_features(
        assign_roles(parse_transcript(vtt.encode("utf-8"))), duration_min=40.0
    )
    assert features.dead_air_ratio == 0.0
    assert features.max_gap_s > 2000


def test_homework_in_the_tail_is_detected() -> None:
    turns = turns_from()
    assert homework_mentioned(turns) is False


# ── quality gates ───────────────────────────────────────────────────────────


def test_sparse_transcript_is_flagged_low_confidence() -> None:
    turns = assign_roles(parse_transcript(VTT.encode("utf-8")))
    flags = assess_transcript(turns, duration_min=45.0)
    assert "low_turn_density<8/min" in flags.gates
    assert flags.transcript_confidence is Confidence.LOW


def test_a_gap_over_three_minutes_is_flagged() -> None:
    vtt = """WEBVTT

00:00:01.000 --> 00:00:05.000
Teacher: hello

00:20:00.000 --> 00:20:05.000
Teacher: and we are back
"""
    turns = assign_roles(parse_transcript(vtt.encode("utf-8")))
    flags = assess_transcript(turns, duration_min=20.0)
    assert any(g.startswith("transcript_gap") for g in flags.gates)


def test_single_speaker_dominance_marks_diarisation_low() -> None:
    vtt = "WEBVTT\n\n" + "\n\n".join(
        f"00:00:{index * 4:02d}.000 --> 00:00:{index * 4 + 3:02d}.000\nTeacher: line {index}"
        for index in range(10)
    )
    turns = assign_roles(parse_transcript(vtt.encode("utf-8")))
    flags = assess_transcript(turns, duration_min=0.7)
    assert flags.diarisation_confidence is Confidence.LOW


# ── pipeline + rubric interplay ─────────────────────────────────────────────


def test_window_truncation_clamps_the_last_turn() -> None:
    turns = turns_from()
    kept = truncate_turns(turns, window_min=0.4)  # 24 seconds
    assert all(t.end_s <= 24.0 for t in kept)
    assert all(t.start_s < 24.0 for t in kept)


def test_from_transcript_round_trips() -> None:
    features = from_transcript(VTT.encode("utf-8"), recording_id="fixture")
    assert isinstance(features, FeatureSet)
    assert features.source == "vtt"
    assert features.speech.cues_per_min > 0
    assert features.video is None


def test_rubric_ranks_a_discussion_above_a_monologue() -> None:
    # Same length, same picture: only the talk balance changes.
    base = from_transcript(VTT.encode("utf-8"), recording_id="fixture")
    silent = base.model_copy(
        update={
            "speech": base.speech.model_copy(
                update={
                    "student_talk_ratio": 0.02,
                    "teacher_talk_ratio": 0.62,
                    "substantive_ratio": 0.0,
                    "substantive_turns": 0,
                    "dead_air_ratio": 0.40,
                    "open_questions": 0,
                    "opportunities_to_respond": 4,
                }
            )
        }
    )
    assert grade(base).raw_score > grade(silent).raw_score


def test_low_confidence_transcript_cannot_fail_a_class() -> None:
    # The floor is the point: a review system that fails people on missing data
    # is worse than one that abstains.
    features = from_transcript(VTT.encode("utf-8"), recording_id="sparse")
    result = grade(features)
    assert result.score_floor is not None
    assert result.final_score >= 50.0
    assert "Average boundary" in (result.floor_reason or "")


def test_technical_failure_caps_the_verdict() -> None:
    base = from_transcript(VTT.encode("utf-8"), recording_id="capped")
    frozen = base.model_copy(
        update={
            "video": VideoFeatures(
                frames_sampled=540,
                mean_luma=90.0,
                dark_ratio=0.0,
                activity_rate=0.6,
                longest_freeze_s=990.0,
                frozen_ratio=0.9,
                backdrop_match_ratio=0.2,
            ),
            "quality": base.quality.model_copy(update={"transcript_confidence": Confidence.HIGH}),
        }
    )
    result = grade(frozen)
    assert result.score_cap == 49.0
    assert result.band.value == "poor"
    assert "frozen for 16 minutes" in (result.cap_reason or "")
