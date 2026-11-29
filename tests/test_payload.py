"""Timeline and API-payload tests.

Both are pure functions over a finished analysis, so these run in milliseconds
and never touch ffmpeg, the network or a browser.
"""

from __future__ import annotations

from server.payload import build_payload
from src.config import Settings
from src.models import SpeakerTurn
from src.service import analyse
from src.timeline import talk_timeline

VTT = """WEBVTT

00:00:01.000 --> 00:00:05.000
Teacher: Good evening everyone, can you hear me?

00:00:07.000 --> 00:00:11.000
Teacher: What would you play here, and why?

00:00:15.000 --> 00:00:22.000
Rohan: I would play the knight to e5 because it attacks the bishop and opens the diagonal.

00:00:26.000 --> 00:00:30.000
Teacher: Well done Rohan, you found the fork.

00:00:33.000 --> 00:00:37.000
Meera: Can I try the other side?

00:00:40.000 --> 00:00:46.000
Teacher: Yes, go ahead Meera, show us your idea on the board.
"""


def turn(index: int, start: float, end: float, role: str) -> SpeakerTurn:
    return SpeakerTurn(
        index=index,
        start_s=start,
        end_s=end,
        speaker={"teacher": "Teacher", "student": "Rohan"}.get(role, "?"),
        role=role,  # type: ignore[arg-type]
        text="line",
    )


# ── timeline ────────────────────────────────────────────────────────────────


def test_minutes_are_shares_of_the_clock() -> None:
    rows = talk_timeline(
        [turn(0, 0, 30, "teacher"), turn(1, 30, 60, "student")],
        window_min=2,
    )
    assert len(rows) == 2
    assert rows[0]["teacher"] == 0.5
    assert rows[0]["students"] == 0.5
    assert rows[0]["silence"] == 0.0
    assert rows[1] == {"start_s": 60.0, "teacher": 0.0, "students": 0.0, "shared": 0.0,
                       "unattributed": 0.0, "silence": 1.0}


def test_a_turn_is_clipped_to_the_window() -> None:
    rows = talk_timeline([turn(0, 0, 120, "teacher")], window_min=1)
    assert len(rows) == 1
    assert rows[0]["teacher"] == 1.0
    assert rows[0]["silence"] == 0.0


def test_shares_never_exceed_one() -> None:
    rows = talk_timeline(
        [turn(0, 0, 40, "teacher"), turn(1, 20, 50, "student"), turn(2, 10, 30, "shared_audio")],
        window_min=1,
    )
    for row in rows:
        total = sum(row[key] for key in ("teacher", "students", "shared", "unattributed"))
        assert total <= 1.0001
        assert row["silence"] == round(max(0.0, 1.0 - total), 4)


def test_long_classes_are_capped_to_sixty_columns() -> None:
    rows = talk_timeline([], window_min=180)
    assert len(rows) == 60
    assert rows[1]["start_s"] == 180.0


def test_unknown_speakers_are_not_guessed_into_a_role() -> None:
    rows = talk_timeline([turn(0, 0, 20, "unknown")], window_min=1)
    assert rows[0]["unattributed"] == 0.3333
    assert rows[0]["teacher"] == 0.0
    assert rows[0]["students"] == 0.0


# ── payload ─────────────────────────────────────────────────────────────────


def test_payload_is_consistent_and_marks_technical_unassessed() -> None:
    result = analyse("class.vtt", VTT.encode("utf-8"), settings=Settings(), window_min=None)
    payload = build_payload("job123", result)

    assert payload["id"] == "job123"
    assert payload["meta"]["used_llm"] is False
    assert payload["meta"]["source"] == "vtt"
    assert len(payload["dimensions"]) == 5

    technical = next(d for d in payload["dimensions"] if d["key"] == "technical")
    assert technical["assessed"] is False
    assert technical["score"] is None
    assert technical["contribution"] == 10.0  # neutral 50 at 20% weight

    contributions = sum(item["contribution"] for item in payload["dimensions"])
    assert abs(contributions - payload["report"]["computed_score"]) < 0.05

    assert payload["headline"]["weakest"]["key"] != "technical"
    assert payload["headline"]["strongest"]["key"] != "technical"

    assert payload["timeline"], "a transcript must produce a timeline"
    assert "not assessed" in payload["markdown"]
    assert payload["report"]["final_score"] >= 0
