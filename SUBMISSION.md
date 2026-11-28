# Submission

## The 300-word note

> **Class Quality Analyser** assesses an 8x8 recording as Poor, Average, Good or
> Excellent, and every finding is tied to a measurement or a timestamp.
>
> **Approach.** Measure first, judge second. A deterministic rubric scores five
> weighted dimensions from the transcript, the audio stream and sampled keyframes.
> The LLM (DeepSeek V4.1 Flash via OpenCode Go) only writes the explanation, and it
> cannot invent: every observation must carry either a metric with a value or a quote
> with a timestamp, and its disagreement with the computed score is bounded to ±10
> with a written reason. Both constraints are pydantic types, not prompt text, so a
> violation is unparseable rather than unnoticed.
>
> **What the data said.** Across all twelve recordings, turn density, student talk
> share and dead air separate Excellent from the rest; nothing separates Good from
> Average. That negative result shaped the design — a rubric with an ICAP dimension
> and a judge, rather than a classifier fitted to eight labels.
>
> **Results.** 4/10 exact, 9/10 within one band, zero Excellent↔Poor inversions.
> Always-Average scores 2/10. The misses are named in `eval/REPORT.md`: the top three
> files are within three points of each other on every speech feature but carry three
> different labels, and one quality-issue recording is missed because its defect is
> the platform's own diarisation.
>
> **Limits.** Keyframe-only video, because the free tier has 0.1 CPU. No face
> analysis — privacy, and an accuracy ceiling near 70% even on adults in good light.
> Published work puts human agreement at R≈0.55; this is a triage tool, not a verdict
> on a teacher.
>
> **Privacy.** Video never leaves the machine, transcripts are parsed in memory, and
> speech-to-text is off by default behind a kill switch.

---

## Demo script (90 seconds)

1. Open the URL. First load may take ~60 s on the free tier — the app says so.
2. Upload `B472 intermediate -transcript-1.1.vtt`. It analyses in under a second
   with no network call: band, five dimension scores, findings with timestamps.
3. Point at the evidence panel: each observation carries either `metric = value` or
   `mm:ss — "quote"`. Nothing else can reach the page.
4. Upload the matching `.mp4` too, and re-run. Technical Readiness becomes assessed
   instead of "not analysed", and the report gains luma / freeze / activity findings.
5. If a key is configured, the same run produces prose written by
   `deepseek-v4.1-flash`. Disconnect the key and the app still produces a complete,
   evidence-anchored report — that is the fallback ladder working.
6. Download the Markdown report.

The strongest thing to demonstrate is the negative case: a recording whose transcript
is broken (`good/B435`) produces "we cannot demonstrate a problem" rather than a
confident, wrong "Poor".

---

## Checklist

| Item | Location |
|---|---|
| Hosted app | Render blueprint in `render.yaml` |
| Public repo | this repository |
| AI interaction history | `prompts/`, `DECISIONS.md`, `PLAN.md`, and the commit history |
| 300-word note | above |
| Test suite | `tests/` — 87 tests, no network |
| Evaluation | `eval/REPORT.md`, reproducible from `eval/features/` |
| Privacy statement | `README.md` and the app's own expander |

## What is deliberately not claimed

- **No Zero Retention Mode.** It is an ElevenLabs Enterprise feature; claiming it on
  self-serve would be a false statement about children's audio.
- **No face recognition, no emotion detection.** Presence of a moving region at most.
- **No accuracy headline beyond the measured 4/10 / 9/10.** Published work on this
  exact task tops out near human inter-rater agreement.
