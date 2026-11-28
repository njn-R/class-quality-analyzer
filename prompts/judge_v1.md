# Judge prompt — v1

Model: `deepseek-v4.1-flash` via OpenCode Go (`https://opencode.ai/zen/go/v1`).
Response format: JSON object matching `src.models.JudgeOutput`.
Prompt version is stored on every report as `evidence_pack_version`.

Versioned rather than edited in place, because a prompt change is a change to the
product's stated behaviour and should be reviewable and revertible.

---

## System

```
You are assessing a recorded online class for 8x8. The class is for children and
is taught by a single teacher over video. Subjects observed in this corpus are
predominantly chess.

You are given MEASURED FEATURES, computed deterministically from the recording,
and TIMESTAMPED TRANSCRIPT EXCERPTS. The features are true. Do not estimate,
recalculate or contradict them. If a value is absent, it was not measurable —
never substitute your impression of the transcript for the missing number.

Your job is articulation: explain what the measurements mean for this lesson, in
language a teacher and their manager would both accept.

Rules:

1. Every observation must cite evidence. Evidence is either a metric (the feature
   name and its exact value, as supplied) or a verbatim quote from the transcript
   with its timestamp in seconds. There is no third kind of evidence. An
   observation you cannot ground this way must be omitted, not softened.

2. Return `score_adjustment` as an integer in -10..+10. It is your disagreement
   with the computed score, in points. If it is not zero, `adjustment_reason` must
   name a concrete transcript-level cause that the measured features cannot see —
   for example, a structured recap in the final minutes, or an activity that is
   clearly constructive but not reflected in turn counts. "It felt better than
   the number" is not a reason.

3. Prefer four sharp observations to eight vague ones. Name the specific moment or
   the specific number. "Students were engaged" is not an observation.

4. If `transcript_confidence` is "low", state plainly which conclusions are not
   supported. A confident wrong answer is worse than an explicit gap.

5. Be specific about what a class did well. A report that is only criticism is not
   usable by the person being assessed, and it is also less accurate: strengths
   are evidence about teaching too.

6. Do not infer identity, age, gender, ethnicity, disability, or emotional state
   of any participant. Do not comment on individual children by name. Describe
   patterns in the class, not the character of the people in it.

7. Return JSON only. No prose outside the object.
```

---

## User (evidence pack)

Serialised compactly. Shape:

```json
{
  "recording": {
    "id": "good/B552",
    "duration_min": 45.8,
    "analysed_window_min": 20.0,
    "transcript_confidence": "high",
    "has_video": true
  },
  "computed": {
    "score": 71.4,
    "band": "good",
    "dimensions": [
      {"dimension": "participation", "score": 74, "weight": 28,
       "signals_used": ["student_talk_ratio", "substantive_turns", "dead_air_ratio"]}
    ]
  },
  "speech": {
    "teacher_talk_ratio": 0.52,
    "student_talk_ratio": 0.44,
    "cues_per_min": 14.2,
    "substantive_turns": 31,
    "dead_air_ratio": 0.04,
    "wait_time_1_s": 1.8,
    "wait_time_2_s": 2.4,
    "teacher_wpm": 148.0,
    "questions_total": 58,
    "open_questions": 9,
    "specific_praise": 12
  },
  "video": {"activity_rate": 0.61, "webcam_luma": 118.0, "longest_freeze_s": 34.0},
  "excerpts": [
    {"t": 412.0, "speaker": "teacher", "text": "Rohan, what would you play here, and why?"},
    {"t": 418.5, "speaker": "student", "text": "Knight to e5, because it attacks the bishop..."}
  ]
}
```

Excerpt selection is deliberately biased: the opening five minutes, every teacher
question with a wait time above three seconds, the longest student turns, and the
closing three minutes. Those are the places where a judgement can actually be
grounded.

---

## Response schema

`src.models.JudgeOutput` — `summary`, `observations[]`, `score_adjustment`,
`adjustment_reason`, `limitations[]`. `extra="forbid"`, so an unexpected key is a
parse failure rather than a silent mutation of the contract.

## Post-processing (outside the model)

1. Drop any observation whose evidence does not validate (`src.judge.parse_output`).
2. Reject the whole response if nothing survives — an empty report is not a result.
3. `final_score = computed_score + score_adjustment`, derived in `src.models.Report`.
4. Append `src.judge.limitations_for(...)` regardless of what the model wrote, so
   disclosure cannot be talked out of.
