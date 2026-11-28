# Class Quality Analyser

Assesses an 8x8 online class recording as **Poor · Average · Good · Excellent**, with
every finding tied to a measurement or a timestamp.

Built for the Humaniti AI 24-Hour Build Challenge. **Status: Phase 1 of 7** — plan,
architecture and scaffold. The rubric, the scoring contract and the report model are
implemented and tested; extraction and the UI land in the following phases
(see [Build phases](#build-phases)).

---

## The problem

A teacher records eight classes a day. Someone is supposed to watch them and say
whether they were any good. Nobody has the hours, so nobody does, and the feedback
that reaches the teacher is either absent or so generic it could apply to anybody.

The version of this that fails is a model that outputs "Good, 7/10" and cannot say
why. It gets argued with once and then ignored. So the requirement here is not a
grade — it is a grade plus the sentence that makes it defensible: *"student talk was
32% of the class and the median wait time after a question was 1 second; at 14:22 you
asked three questions in a row without pausing."*

---

## Architecture

```mermaid
flowchart TD
    U["Upload .vtt / .srt / .mp4"] --> G{"Upload guard<br/>type + size"}
    G -->|rejected| ERR["Explained error<br/>no stack trace"]
    G -->|accepted| JOB["Job runner<br/>thread + status file<br/>never blocks the request"]

    JOB --> TR["Transcript<br/>VTT / SRT parser"]
    JOB --> AU["Audio<br/>ffmpeg to 16 kHz mono"]
    JOB --> VI["Video<br/>ffmpeg keyframes only"]

    TR --> QG{"Quality gate<br/>cues per min, gaps,<br/>diarisation skew"}
    QG -->|degraded| LOW["Confidence: low"]
    QG -->|ok| SF["Speech features<br/>talk share, 7 s turns,<br/>wait time, OTRs, praise"]

    AU --> AF["Audio features<br/>SNR, clipping, dropout"]
    VI --> VF["Video features<br/>luma, freeze, activity"]

    SF --> FSS[("FeatureSet<br/>pydantic, serialisable")]
    AF --> FSS
    VF --> FSS
    LOW --> FSS

    FSS --> RUB["Rubric scorer<br/>deterministic, 5 weighted dimensions"]
    RUB --> LLM["Judge: deepseek-v4.1-flash<br/>articulation only, plus or minus 10"]
    LLM --> VAL{"Every claim carries a<br/>metric or a timestamp?"}
    VAL -->|no| DROP["Observation dropped"]
    VAL -->|yes| REP["Report<br/>band, action, evidence"]
    DROP --> REP
    REP --> UI["Verdict card<br/>dimension bars<br/>evidence with timestamps"]

    style RUB fill:#2E6F5E,color:#ffffff
    style FSS fill:#1f4e79,color:#ffffff
```

**The one design rule: measure first, judge second.**

The LLM never estimates a metric. It receives measured numbers and timestamped
excerpts, and its job is articulation. The local scorer owns the number; the model
owns the words. Three consequences, all enforced in code rather than in a prompt:

| Guarantee | How |
|---|---|
| A claim cannot exist without evidence | `Observation` requires ≥1 `Evidence`; evidence is a metric with a value, or a quote with a timestamp. No third kind. |
| The model cannot move the verdict | It returns `score_adjustment` in −10..+10, not a score. `final_score` is derived. |
| The band cannot contradict the numbers | `band`, `action` and `final_score` are computed fields on `Report`. |

Every stage also has a fallback, so a demo cannot hard-fail:

| Stage | Primary | Fallback | Last resort |
|---|---|---|---|
| Transcript | uploaded `.vtt` / `.srt` | ElevenLabs Scribe, if enabled | `insufficient_evidence`, video findings still reported |
| Video | ffmpeg keyframe statistics | skip the video block, renormalise weights | — |
| Judge | one LLM call over the evidence pack | `template_report()` — measured scores, no prose | — |

---

## Rubric

| # | Dimension | Weight | Primary signals |
|---|---|---|---|
| 1 | Participation & Interaction | 28 | student talk share, turns ≥ 7 s, opportunities to respond, students addressed, dead air |
| 2 | Instructional Quality (ICAP) | 24 | ICAP level, open vs closed questions, Wait Time 1 and 2, building on answers |
| 3 | Rapport & Responsiveness | 16 | specific praise, name use, individual attention, self-introduction, student questions |
| 4 | Delivery & Presence | 12 | teacher 120–160 WPM, filler rate, energy consistency |
| 5 | Technical Readiness | 20 | screen-share health, freeze and black runs, webcam luma, backdrop, audio SNR |

Weights are not arbitrary: Technical Readiness carries a fifth of the score because a
whole tier of the sample corpus exists for technical failure, and the human reviewer's
notes repeatedly cite backdrop, lighting and screen-share health.

| Band | Score | Action |
|---|---|---|
| Excellent | ≥ 80 | Healthy — no review needed |
| Good | 65–79 | Monitor — worth a quick look |
| Average | 50–64 | Review — look at this one this week |
| Poor | < 50 | Critical — look at this one today |

Thresholds are published ones, chosen before looking at the sample labels so the
rubric cannot be a fit to eight recordings: 7-second substantive turns (TeachFX),
3-second wait time with ~1 s as the *bad* baseline (Rowe), 120–160 WPM.

---

## Quick start

```bash
python -m venv .venv && .venv\Scripts\activate     # Windows
pip install -r requirements.txt
copy .env.example .env                              # keys optional for Phase 1
streamlit run app.py
```

Run the tests:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Docker, which is how it is deployed:

```bash
docker build -t class-quality .
docker run -p 8501:8501 --env-file .env class-quality
```

---

## Deploy to Render

The blueprint is `render.yaml`; Render picks it up from the repo, or create a
Blueprint instance and point it at the repository.

| Setting | Value |
|---|---|
| Runtime | Docker (`./Dockerfile`) — the native runtime has no ffmpeg |
| Plan | `free` — 0.1 CPU / 512 MB |
| Health check | `/_stcore/health` |
| Secrets | `OPENCODE_API_KEY`, `ELEVENLABS_API_KEY` — set in the dashboard, never in git |

Two operational notes that matter in practice:

- **The free tier sleeps after 15 minutes idle** and takes about a minute to wake.
  Point a free pinger (cron-job.org, UptimeRobot) at `/_stcore/health` every 10
  minutes during the assessment window. 750 free instance hours per month is roughly
  one always-on service, so run exactly one.
- **0.1 CPU is the real constraint.** It is why video analysis samples keyframes
  instead of frames, and why the transcript path is the one to demo.

---

## Privacy

The brief asks that recordings are processed only by permitted services, especially
where children are identifiable. The default configuration touches no third party at
all.

| Input | Where it goes | When |
|---|---|---|
| Video | Nowhere. Decoded locally, frames discarded. | never |
| Transcript | Parsed in memory, not persisted. | never |
| Audio | ElevenLabs, audio only, `enable_logging=false` | only if `ASR_ENABLED=true` |
| Measured numbers + excerpts | OpenCode Go → `deepseek-v4.1-flash` | to write the explanation |

Deliberate non-claims: **no Zero Retention Mode** (Enterprise-only; claiming it would
be false), **no face recognition or identity inference**, and no comment on individual
children. Uploads land on ephemeral disk, so a restart is the retention policy.

ElevenLabs trains on self-serve data by default — the training opt-out must be
switched off in the account before the first upload, and it is prospective only.

---

## Honest limits

Published work on automated classroom observation converges on a ceiling near human
inter-rater agreement, not perfection:

| Study | Result |
|---|---|
| Whitehill et al., CLASS Instructional Support via LLM | R ≈ 0.48 vs human inter-rater 0.55 |
| ACORN, CLASS climate from audio + video | R = 0.55 / 0.63 — "similar to human inter-coder reliability" |
| TUM 2026, 164 h of classroom video | best macro-F1 0.577; "not deployment-ready for high-stakes evaluation" |

So the target is agreement with a human rater, not truth. This app is a triage tool
that tells a human where to look, and it says so. Additional limits, stated in the
product rather than the footnotes:

- Video is sampled at keyframes, so short visual events are invisible.
- The default window is the first 20 minutes; a class that falls apart at minute 40
  is not penalised for it unless the full file is requested.
- A broken transcript produces a low-confidence report, not a confident wrong one.

---

## Build phases

| Phase | Deliverable | Status |
|---|---|---|
| 1 | Plan, architecture, repo scaffold | done |
| 2 | VTT parser, quality gates, speech features | next |
| 3 | Deterministic rubric and band mapping | planned |
| 4 | Keyframe video analysis | planned |
| 5 | Constrained LLM judge with schema validation | planned |
| 6 | Full UI with evidence panel and job runner | planned |
| 7 | Evaluation, deploy, submission note | planned |

Each phase ends in a commit that leaves the repository runnable.

---

## Repository layout

```
app.py                 Streamlit only — no business logic
src/models.py          the data contract: evidence, scores, report
src/config.py          environment settings, ASR kill switch
src/ingest.py          ffmpeg probe, windowed audio extraction, upload guard
src/transcribe.py      VTT/SRT parsing, speaker role inference, ASR adapter
src/features/          speech, video, audio — pure functions over decoded data
src/quality.py         transcript and diarisation confidence gates
src/rubric.py          weights, sourced thresholds, weighted aggregation
src/judge.py           evidence pack, prompt, schema validation, drops
src/report.py          report assembly, template fallback, markdown export
prompts/judge_v1.md    versioned prompt
tests/                 contract and judge-output tests
analysis/              research probe scripts and measured features
```

## Documentation

- [`PLAN.md`](PLAN.md) — full plan: architecture, dataset analysis, rubric, deployment, evaluation
- [`DECISIONS.md`](DECISIONS.md) — why each significant choice was made, and what it cost
- [`prompts/judge_v1.md`](prompts/judge_v1.md) — the judge prompt and its post-processing contract
