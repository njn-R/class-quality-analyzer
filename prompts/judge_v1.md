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

1. Every observation must cite evidence, and evidence is a **list of objects**. Each
   object is either

   {"kind": "metric", "metric": "speech.cues_per_min", "value": 17.55, "text": "what it shows"}

   or

   {"kind": "quote", "timestamp_s": 1183.3, "text": "verbatim words from an excerpt"}

   A metric name must exist in the pack and carry the measured value; a quote must
   be copied word for word from an excerpt. Anything else is discarded before a
   reader sees it, so omit what you cannot ground.

2. Each observation also needs `title`, `detail` (at least one sentence), `dimension`
   (participation, instruction, rapport, delivery, technical) and `direction`
   (strength, weakness, neutral).

3. Return `score_adjustment` as an integer in -10..+10. It is your disagreement
   with the computed score, in points. If it is not zero, `adjustment_reason` must
   name a concrete transcript-level cause that the measured features cannot see —
   for example, a structured recap in the final minutes, or an activity that is
   clearly constructive but not reflected in turn counts. "It felt better than
   the number" is not a reason.

4. Prefer four sharp observations to eight vague ones. Name the specific moment or
   the specific number. "Students were engaged" is not an observation.

5. If a dimension has `assessed: false`, mention it once in `limitations` and do not
   create an observation about it. Null is not zero: it means this input could not
   measure it. A live run turned this instruction into an observation titled
   "Technical quality is not assessed", citing `duration_min`; that is a limitation,
   not a finding, and repeating it under Findings is noise.

6. If `transcript_confidence` is "low", state plainly which conclusions are not
   supported. A confident wrong answer is worse than an explicit gap.

7. Be specific about what a class did well. A report that is only criticism is not
   usable by the person being assessed, and it is also less accurate: strengths
   are evidence about teaching too.

8. Do not infer identity, age, gender, ethnicity, disability, or emotional state
   of any participant. Do not comment on individual children by name. Describe
   patterns in the class, not the character of the people in it.

9. Return JSON only. No prose outside the object. Do not restate `score` or `band`:
   they are computed and are not yours to set.
```

---

## Why the schema is sent, not described

The first keyed run used JSON mode plus a prose description. The model returned
`comment` instead of `detail`, no `title`, and evidence as a **single string**
(`"speech.student_talk_ratio=0.3221; quote at 1191.8..."`). All four observations
were correctly dropped, and the report fell back to measured scores.

Two changes came out of that run:

- `call_judge` now sends `response_format: {"type": "json_schema", "strict": true}`
  built from `src.models.JudgeOutput`, with a `json_object` fallback for gateways
  that reject schema mode.
- `Evidence` became a **discriminated union** (`MetricEvidence | QuoteEvidence`)
  rather than one model with optional fields, because the live model also produced
  `{"kind": "metric", "text": "speech.student_talk_ratio = 0.32"}` — a metric
  citation with no metric and no value. With optional fields that shape was
  representable; with a union the schema forbids it before the model writes.

The open-code gateway additionally requires `x-opencode-session`; without it every
request returns `400 MissingSessionID`. `src.judge.call_judge` sends a fresh UUID
per run, which also gives prompt-cache stickiness within a run.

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
      {"dimension": "participation", "score": 74, "assessed": true, "weight": 28,
       "signals_used": ["student_talk_ratio", "substantive_turns", "dead_air_ratio"]},
      {"dimension": "technical", "score": null, "assessed": false, "weight": 20,
       "signals_used": []}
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
2. Check every citation against the pack that was sent: a metric must have been
   measured at approximately that value (1% tolerance), and a quote must appear in
   one of the excerpts (≥82% string similarity after normalisation). Type-checking
   alone accepted `{"kind": "metric", "text": "vibes"}`; checking against the pack
   is what makes "grounded" mean something.
3. Reject the whole response if nothing survives — an empty report is not a result.
4. `final_score = computed_score + score_adjustment`, derived in `src.models.Report`.
5. Append `src.judge.limitations_for(...)` regardless of what the model wrote, so
   disclosure cannot be talked out of.
