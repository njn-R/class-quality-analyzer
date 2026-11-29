# Class Quality Analyser

Assesses an 8x8 online class recording as **Poor · Average · Good · Excellent**, with
every finding tied to a measurement or a timestamp.

**Live: https://class-quality-analyzer.onrender.com** · built for the Humaniti AI
24-Hour Build Challenge. Free tier — first load after idle takes about a minute.

---

## The problem

A teacher records eight classes a day. Someone is supposed to watch them and say
whether they were any good. Nobody has the hours, so nobody does, and the feedback
that reaches the teacher is either absent or so generic it could apply to anybody.

The version of this that fails is a model that outputs "Good, 7/10" and cannot say
why. It gets argued with once and then ignored. So the requirement here is not a
grade — it is a grade plus the sentence that makes it defensible: *"student talk was
32% of the class and the median wait after a question was 1 second; at 14:22 you
asked three questions in a row without pausing."*

---

## Architecture

```mermaid
flowchart TD
    U["Upload .vtt / .srt / .mp4"] --> G{"Upload guard<br/>type + size"}
    G -->|rejected| ERR["Explained error<br/>no stack trace"]
    G -->|accepted| JOB["Job runner<br/>thread + status<br/>never blocks the request"]

    JOB --> TR["Transcript<br/>VTT / SRT parser"]
    JOB --> AU["Audio<br/>ffmpeg to 16 kHz mono"]
    JOB --> VI["Video<br/>ffmpeg keyframes only"]

    TR --> QG{"Quality gate<br/>cues/min, gaps,<br/>speaker dominance"}
    QG -->|degraded| LOW["Confidence: low<br/>floor at Average"]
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
    REP --> UI["React dashboard<br/>composition, talk strip,<br/>one-line findings<br/>with evidence"]

    style RUB fill:#2E6F5E,color:#ffffff
    style FSS fill:#1f4e79,color:#ffffff
```

**The one design rule: measure first, judge second.**

The LLM never estimates a metric. It receives measured numbers and timestamped
excerpts, and its job is articulation. The local scorer owns the number; the model
owns the words. Three consequences, all enforced in code rather than in a prompt:

| Guarantee | How |
|---|---|
| A claim cannot exist without evidence | `Observation` requires ≥1 `Evidence`; evidence is a discriminated union — a metric with a name and a value, or a quote with a timestamp. No third kind, so the shape is unrepresentable. |
| Evidence cannot be invented | Every citation is checked against the evidence pack that was sent: the metric must have been measured at that value (1% tolerance), and the quote must appear in an excerpt (≥82% similarity). |
| The model cannot move the verdict | It returns `score_adjustment` in −10..+10, not a score. `final_score` is derived. |
| The band cannot contradict the numbers | `band`, `action` and `final_score` are computed fields on `Report`. |

The judge is called with a **strict JSON schema** generated from the same pydantic
model used to validate the response, not with a prose description of one. That
change came from the first live run: with JSON mode only, the model returned
`comment` instead of `detail` and evidence as a single string, and every observation
was dropped. The schema now forbids the shape before the model writes it.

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
| 1 | Participation & Interaction | 28 | student share of human talk, turns ≥ 7 s, opportunities to respond, turns per student, dead air |
| 2 | Instructional Quality (ICAP) | 24 | open-question rate, open vs closed ratio, Wait Time 1, OTR rate |
| 3 | Rapport & Responsiveness | 16 | specific praise, general praise, students addressed by name |
| 4 | Delivery & Presence | 12 | teacher 115–180 WPM, filler rate, continuity |
| 5 | Technical Readiness | 20 | screen activity, luma, dark frames, freeze runs, audio SNR and clipping |

| Band | Score | Action |
|---|---|---|
| Excellent | ≥ 80 | Healthy — no review needed |
| Good | 65–79 | Monitor — worth a quick look |
| Average | 50–64 | Review — look at this one this week |
| Poor | < 50 | Critical — look at this one today |

Two product rules sit outside the arithmetic, both with a stated reason in the report:

- **A broken recording caps the verdict at Poor.** A screen frozen for 16 minutes or
  a file that is mostly black is not a lesson you can assess, however good the
  teaching was.
- **An unreliable transcript floors it at Average.** `good/B435` has an eleven-minute
  hole; scoring its silence as dead air produces "Poor" for a class a human rated
  Good. Failing a teacher on missing data is worse than abstaining.

Thresholds are published ones, fixed before any recording was scored: 7-second
substantive turns (TeachFX), 3-second wait time with ~1 s as the *bad* baseline
(Rowe), 120–160 WPM (delivery literature).

---

## Results

Measured against the organiser's labels — 10 labelled recordings, 2 unlabelled
`demo` files excluded. Full table in [`eval/REPORT.md`](eval/REPORT.md).

| Metric | Result |
|---|---|
| Exact band | **4/10** |
| Within one band | **9/10** |
| Always-Average baseline | 2/10 |
| Excellent↔Poor inversions | **0** |
| Quality-issue recordings flagged | 1/2 |

There is no leave-one-out loop, and that is deliberate: the rubric has no fitted
parameters, so there is nothing for a held-out fold to leak. LOO would print the
same numbers twice and imply rigour we are not using.

The misses are the interesting part, and they are in the report: the top three files
sit within 3 points of each other on every speech feature while carrying three
different labels; one `quality issue` recording is caught by the technical cap and
the other is not, because its defect is the platform's own diarisation.

Published ceiling for this task, for context: CLASS-via-LLM R ≈ 0.48 against human
inter-rater 0.55; TUM 2026 macro-F1 0.577, explicitly "not deployment-ready". The
target is agreement with a human, not truth.

---

## Interface

React 18 + TypeScript + shadcn/ui, built by Vite and served as static files by the
same FastAPI process that runs the pipeline. Three faces, one data contract:

- **Workspace** — transcript, optional recording, window and video toggle. While a
  job runs, the stage and elapsed time update by polling; the page never blocks on
  the model call.
- **Dashboard** — band and score, a composition bar showing which weighted
  dimension produced the total, a per-minute talk strip (teacher / students /
  shared audio / silence), and findings as one line each. The detail and the full
  evidence sit behind a disclosure, so the scan stays quiet and the proof is one
  click away.
- **Report** — the same result as a single print-ready column, with a Markdown
  download for email.

Deliberate UI rules: an unassessed dimension reads "not assessed" and is hatched,
never shown as a grey pass mark; a cap, a floor or a judge adjustment is a visible
line with a reason, not a footnote; and no video frame is ever rendered. The
`design/ui-mockups.html` file is the approved visual direction these components
were built from.

---

## Quick start

The deployed app is a React dashboard served by FastAPI. Streamlit is kept as a
fallback; the pipeline is the same file either way.

```bash
python -m venv .venv && .venv\Scripts\activate     # Windows
pip install -r requirements.txt
copy .env.example .env                              # keys optional
cd web && npm install && npm run build && cd ..
python -m uvicorn server.main:app --port 8000       # http://127.0.0.1:8000
```

For frontend development, run the API and Vite side by side; Vite proxies `/api`
to port 8000:

```bash
python -m uvicorn server.main:app --reload --port 8000
cd web && npm run dev                               # http://127.0.0.1:5173
```

Streamlit fallback:

```bash
streamlit run app.py
```

Tests, and a re-run of the evaluation without needing the corpus:

```bash
pip install -r requirements-dev.txt
python -m pytest                                   # 121 tests
python -m src.evaluate --features eval/features     # writes eval/REPORT.md
```

Rebuild the cached features from a local copy of the corpus (~1 minute for 12 files,
because video is keyframe-only):

```bash
python -m src.cache --corpus "class recordings_" --out eval/features
```

Docker, which is how it is deployed (two-stage: Node builds `web/dist`, Python
serves it):

```bash
docker build -t class-quality .
docker run -p 8000:8000 --env-file .env class-quality
```

---

## Deploy to Render

Live at **https://class-quality-analyzer.onrender.com**, created from `render.yaml`
as a Blueprint. Verified after deploy: health check green, judge key present, a real
transcript analysed through the browser with model commentary and timestamped
evidence.

| Setting | Value |
|---|---|
| Runtime | Docker (`./Dockerfile`) — the native runtime has no ffmpeg |
| Plan | `free` — 0.1 CPU / 512 MB |
| Region | Singapore |
| Health check | `/api/health` |
| Access | `APP_PASSWORD` gate — set in the dashboard, shared with reviewers separately |
| Secrets | `OPENCODE_API_KEY`, `ELEVENLABS_API_KEY` — set in the dashboard, never in git |

**The gate.** Every analysis makes a paid model call, so the deployment asks for a
password before it will accept an upload. `APP_PASSWORD` unset means the app is open,
which is what localhost wants; set, it is a signed `HttpOnly` cookie valid for twelve
hours, and a `?k=<password>` link authorises once and then strips itself from the
address bar. Ten wrong guesses per address per ten minutes are throttled, and
rotating the password invalidates every issued cookie. `/api/health` and `/login`
stay reachable so Render's health check and the keep-alive workflow keep working.

The password is shared in the submission text, never in this README: this repository
is public, so a password here would not be a gate at all. The gate is a deterrent
against crawlers; the spend limit on the API key is what actually bounds the bill.

**Cost.** Console is prepaid, so the balance is already a hard ceiling: paid requests
fail with HTTP 402 when the credit runs out. On top of that, a monthly budget
(Console → Controls → Add policy → Budget rule) turns the ceiling into an HTTP 429 at
the cap. The deployment should use its own service-account key with its own small
budget, so a runaway site cannot spend the allowance used for development. At the cap
the judge call fails and the report falls back to measured scores — the product still
works, it just loses the prose.

Two operational notes:

- **The free tier sleeps after 15 minutes idle** and takes about a minute to wake.
  `.github/workflows/keepalive.yml` pings `/api/health` every 10 minutes so a
  reviewer never meets a cold start. That consumes most of the 750 monthly free
  instance hours, so run exactly one free service.
- **0.1 CPU is the real constraint.** It is why video analysis samples keyframes
  instead of frames, why the transcript path is the one to demo, and why the UI is a
  static bundle polling a JSON endpoint. Serving flat files is cheaper than
  Streamlit's websocket script loop, which is where the observed 75-second stall
  came from.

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
ElevenLabs trains on self-serve data by default — the opt-out must be switched off
before the first upload, and it is prospective only.

---

## Repository layout

```
app.py                 Streamlit fallback — render only, no business logic
server/main.py         FastAPI: upload, poll, report, static bundle
server/payload.py      the JSON contract the dashboard reads
web/                   React + shadcn/ui (Vite, TypeScript, Tailwind)
src/models.py          the data contract: evidence, scores, report
src/config.py          environment settings, ASR kill switch
src/ingest.py          ffprobe, windowed audio, keyframes, upload guard
src/transcribe.py      VTT/SRT parsing, role inference, ASR adapter
src/features/          speech, video, audio — pure functions
src/quality.py         transcript and diarisation gates
src/rubric.py          anchors, thresholds, cap and floor rules
src/judge.py           evidence pack, prompt, schema validation, drops
src/report.py          assembly, template fallback, markdown
src/service.py         one upload in, one report out
src/timeline.py        per-minute talk strip for the dashboard
src/jobs.py            background thread + poll
src/cache.py           build the eval fixtures
src/evaluate.py        confusion matrix and error analysis
eval/features/         12 cached feature sets (no text, no names)
eval/REPORT.md         the measured results
prompts/judge_v1.md    versioned prompt
tests/                 121 tests
```

## Documentation

- [`PLAN.md`](PLAN.md) — architecture, dataset analysis, rubric, deployment, risks
- [`DECISIONS.md`](DECISIONS.md) — why each significant choice was made, and what it cost
- [`eval/REPORT.md`](eval/REPORT.md) — the measured evaluation, misses included
- [`prompts/judge_v1.md`](prompts/judge_v1.md) — the judge prompt and its post-processing
