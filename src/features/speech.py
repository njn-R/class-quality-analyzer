"""Speech features from timings and speaker roles. No audio decoding required.

This is the module that carries the most weight, because it is the one thing the
research probe actually validated. Across the 12 sample recordings the VTT alone
separates Excellent from everything else (PLAN.md §3a):

| signal                  | excellent | everything else |
|-------------------------|-----------|-----------------|
| turn density (cues/min)| 17.5      | 9.8 - 12.0      |
| dead air share          | 2.0%      | 22.6% - 32.3%   |

It does **not** split Good / Average / Weak — those differ by content and
sequencing, which is a judgement call, not a rate. That is exactly why the rubric
has an ICAP dimension and the LLM judge exists.

Definition choices that matter:

- **Turns are merged before they are counted.** A captioner emits a new cue every
  few seconds, so a child thinking out loud arrives as five 3-second cues. TeachFX's
  7-second substantive-turn threshold is meaningless at cue granularity, so
  consecutive same-speaker cues less than `TURN_MERGE_GAP_S` apart are joined first.
- `dead_air_ratio` counts silence longer than 10 s but ignores gaps over 180 s,
  which are recording faults rather than pauses. Counting a dropout as "dead air"
  gives `good/B435` a 47% score for a class a human rated Good.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from src.models import SpeakerRole, SpeakerTurn, SpeechFeatures

#: Consecutive same-speaker cues closer than this are one utterance.
TURN_MERGE_GAP_S = 1.5
#: Silence longer than this reads as a pause rather than a natural turn change.
DEAD_AIR_MIN_S = 10.0
#: Gaps beyond this are recording faults, not classroom pauses.
DROPOUT_MIN_S = 180.0
#: A student utterance at least this long is a substantive contribution.
SUBSTANTIVE_TURN_S = 7.0

_FILLERS = re.compile(r"\b(um+|uh+|erm+|hmm+|mm+|like|okay|ok|right|so|yeah)\b", re.IGNORECASE)
_GENERAL_PRAISE = re.compile(
    r"\b(good|great|nice|perfect|excellent|well done|correct|superb|awesome|brilliant)\b",
    re.IGNORECASE,
)
#: Praise that names what was done well. "Good" alone is a verbal tic; "good, you
#: spotted the fork" is feedback.
_SPECIFIC_CUE = re.compile(r"\b(your|you|that|this|the way|how you|because)\b", re.IGNORECASE)

_OPEN_STARTERS = (
    "what", "why", "how", "which", "describe", "explain", "compare", "predict",
    "tell me", "what do you think", "can you tell", "what would", "what if",
)
_CLOSED_STARTERS = (
    "is", "are", "do", "does", "did", "can", "could", "will", "would", "have",
    "has", "was", "were", "should", "shall", "anyone", "anybody",
)
_IMPERATIVE_PROMPTS = (
    "tell me", "show me", "explain", "describe", "try", "your turn", "let's see",
    "lets see", "what about", "who can", "can you", "go ahead", "think about",
)

_HOMEWORK = re.compile(
    r"\b(homework|home work|assignment|worksheet|practice|practise|revise|revision|"
    r"next class|next time)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Utterance:
    """Merged same-speaker run of cues. The unit everything downstream counts."""

    start_s: float
    end_s: float
    role: SpeakerRole
    speaker: str
    text: str
    word_count: int

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s


def merge_turns(turns: list[SpeakerTurn], *, max_gap_s: float = TURN_MERGE_GAP_S) -> list[Utterance]:
    """Join consecutive cues from the same speaker separated by less than a beat."""
    merged: list[Utterance] = []
    for turn in sorted(turns, key=lambda t: t.start_s):
        if (
            merged
            and merged[-1].role == turn.role
            and merged[-1].speaker == turn.speaker
            and turn.start_s - merged[-1].end_s <= max_gap_s
        ):
            previous = merged[-1]
            merged[-1] = Utterance(
                start_s=previous.start_s,
                end_s=max(previous.end_s, turn.end_s),
                role=previous.role,
                speaker=previous.speaker,
                text=f"{previous.text} {turn.text}".strip(),
                word_count=previous.word_count + turn.word_count,
            )
        else:
            merged.append(
                Utterance(
                    start_s=turn.start_s,
                    end_s=turn.end_s,
                    role=turn.role,
                    speaker=turn.speaker,
                    text=turn.text,
                    word_count=turn.word_count or len(turn.text.split()),
                )
            )
    return merged


def _is_open_question(text: str) -> bool:
    lowered = text.strip().lower()
    if lowered.startswith(_OPEN_STARTERS):
        return True
    if lowered.startswith(_CLOSED_STARTERS):
        return False
    # A question mark with no recognisable opener is treated as closed: "right?"
    # and "okay?" are checks, not invitations to reason.
    return "?" in lowered and len(lowered.split()) > 6 and lowered.startswith(("what", "how", "why"))


def _is_otr(text: str) -> bool:
    lowered = text.strip().lower()
    return "?" in lowered or lowered.startswith(_IMPERATIVE_PROMPTS) or any(
        lowered.startswith(p) for p in _IMPERATIVE_PROMPTS
    )


_GREETING = re.compile(
    r"\b(good|very good)\s+(morning|afternoon|evening|night)\b|\b(hi|hello|hey)\s+(everyone|everybody|all|guys|sir|ma'am)\b",
    re.IGNORECASE,
)


def _specific_praise(text: str) -> bool:
    """Praise that names the achievement.

    Greetings are stripped first: "Good evening everyone, can you hear me?" has a
    praise word, a second-person pronoun and no praise in it, and without this it
    scores as specific feedback in every single recording.
    """
    stripped = _GREETING.sub(" ", text)
    return bool(_GENERAL_PRAISE.search(stripped) and _SPECIFIC_CUE.search(stripped))


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return round(ordered[mid], 2)
    return round((ordered[mid - 1] + ordered[mid]) / 2, 2)


def extract_speech_features(
    turns: list[SpeakerTurn],
    *,
    duration_min: float,
    window_min: float | None = None,
) -> SpeechFeatures:
    """Compute every timing-derived signal in one pass.

    Pure: takes turns, returns a model, touches no files and no network, so the
    12-file eval can re-score from cached JSON in milliseconds.

    `duration_min` is the length of the analysed window (not of the whole file),
    so ratios stay meaningful when only the first 20 minutes were used.
    """
    if not turns:
        raise ValueError("cannot extract speech features from an empty transcript")

    utterances = merge_turns(turns)
    duration_s = max(duration_min * 60.0, 1.0)

    teacher = [u for u in utterances if u.role == "teacher"]
    students = [u for u in utterances if u.role == "student"]
    shared = [u for u in utterances if u.role == "shared_audio"]

    teacher_s = sum(u.duration_s for u in teacher)
    student_s = sum(u.duration_s for u in students)
    shared_s = sum(u.duration_s for u in shared)

    # Clip to the window: a turn running past the cut-off should not inflate a ratio.
    def ratio(value: float) -> float:
        return round(min(1.0, max(0.0, value / duration_s)), 4)

    teacher_ratio = ratio(teacher_s)
    student_ratio = ratio(student_s)
    shared_ratio = ratio(shared_s)
    if teacher_ratio + student_ratio + shared_ratio > 1.0:  # pragma: no cover - defensive
        scale = 1.0 / (teacher_ratio + student_ratio + shared_ratio)
        teacher_ratio, student_ratio, shared_ratio = (
            teacher_ratio * scale,
            student_ratio * scale,
            shared_ratio * scale,
        )

    # ── pauses ───────────────────────────────────────────────────────────────
    gaps: list[float] = []
    ordered = sorted(turns, key=lambda t: t.start_s)
    cursor = ordered[0].end_s
    for turn in ordered[1:]:
        gap = turn.start_s - cursor
        if gap > 0:
            gaps.append(gap)
        cursor = max(cursor, turn.end_s)

    dead = sum(g for g in gaps if DEAD_AIR_MIN_S < g <= DROPOUT_MIN_S)
    max_gap = max(gaps) if gaps else 0.0

    # ── questions and wait time ──────────────────────────────────────────────
    teacher_questions = [u for u in teacher if "?" in u.text]
    open_questions = sum(1 for u in teacher_questions if _is_open_question(u.text))
    opportunities = sum(1 for u in teacher if _is_otr(u.text))

    wait_1: list[float] = []
    wait_2: list[float] = []
    for index, utterance in enumerate(utterances):
        following = utterances[index + 1] if index + 1 < len(utterances) else None
        if following is None:
            continue
        silence = max(0.0, following.start_s - utterance.end_s)
        if silence > DROPOUT_MIN_S:  # a dropout is not a wait time
            continue
        if utterance.role == "teacher" and "?" in utterance.text and silence > 0:
            wait_1.append(silence)
        elif utterance.role == "student" and following.role == "teacher" and silence > 0:
            wait_2.append(silence)

    # ── participation ────────────────────────────────────────────────────────
    substantive = [u for u in students if u.duration_s >= SUBSTANTIVE_TURN_S]
    student_speakers = {u.speaker for u in students}
    teacher_text = " ".join(u.text for u in teacher)

    named = _count_students_addressed(teacher_text, student_speakers)
    teacher_words = sum(u.word_count for u in teacher)

    # Greetings are stripped before counting: "Good evening everyone" is a
    # greeting, not praise, and without this every recording scores for it.
    praise_text = _GREETING.sub(" ", teacher_text)
    praise_total = len(_GENERAL_PRAISE.findall(praise_text))
    specific = sum(1 for u in teacher if _specific_praise(u.text))

    teacher_minutes = teacher_s / 60.0
    wpm = round(teacher_words / teacher_minutes, 1) if teacher_minutes >= 0.5 else None
    filler_rate = (
        round(1000.0 * len(_FILLERS.findall(teacher_text)) / teacher_words, 1)
        if teacher_words
        else None
    )

    return SpeechFeatures(
        duration_min=round(duration_min, 3),
        cues_per_min=round(len(turns) / duration_min, 2),
        teacher_talk_ratio=teacher_ratio,
        student_talk_ratio=student_ratio,
        shared_audio_ratio=shared_ratio,
        student_turns=len(students),
        substantive_turns=len(substantive),
        substantive_ratio=round(len(substantive) / len(students), 4) if students else 0.0,
        dead_air_ratio=round(min(1.0, dead / duration_s), 4),
        max_gap_s=round(max_gap, 1),
        questions_total=len(teacher_questions),
        open_questions=open_questions,
        closed_questions=len(teacher_questions) - open_questions,
        opportunities_to_respond=opportunities,
        specific_praise=specific,
        general_praise=max(0, praise_total - specific),
        distinct_students_addressed=named,
        wait_time_1_s=_median(wait_1),
        wait_time_2_s=_median(wait_2),
        teacher_wpm=wpm,
        filler_rate_per_100w=filler_rate,
    )


def _count_students_addressed(teacher_text: str, student_speakers: set[str]) -> int | None:
    """Distinct student first names the teacher says out loud.

    Returns ``None`` when no student name is recoverable, because "zero students
    addressed" is a damning finding and must not be produced by a parser failure.
    """
    candidates = set()
    for speaker in student_speakers:
        token = re.split(r"[\s_]+", speaker.strip())[0].strip(".")
        if len(token) > 3 and token.lower() not in {"audio", "shared", "unknown", "guest"}:
            candidates.add(token.lower())
    if not candidates:
        return None

    lowered = teacher_text.lower()
    return sum(1 for name in candidates if re.search(rf"\b{re.escape(name)}\b", lowered))


def homework_mentioned(turns: list[SpeakerTurn], *, tail_min: float = 5.0) -> bool:
    """Whether the closing minutes mention follow-up work.

    A rubric item from the human reviewer's notes ("given HWs" / "should give
    HWs"), so it is a real differentiator in this corpus, not padding.
    """
    if not turns:
        return False
    cut_off = max(t.end_s for t in turns) - tail_min * 60.0
    tail = " ".join(t.text for t in turns if t.start_s >= cut_off)
    return bool(_HOMEWORK.search(tail))


def speaker_summary(turns: list[SpeakerTurn]) -> Counter[str]:
    """Talk time per raw speaker label, for diagnostics and the UI."""
    talk: Counter[str] = Counter()
    for turn in turns:
        talk[turn.speaker] += turn.duration_s
    return talk
