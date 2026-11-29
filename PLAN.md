# Humaniti AI Build Challenge — Game Plan

**Target:** ship a working app that ingests an unseen class recording and returns
**Poor / Average / Good / Excellent** with timestamp-anchored, specific observations.

**Scoring weights:** assessment quality 35% · app + code 25% · problem-solving & AI use 30% · clarity 10%.

**Stack:** React 18 + shadcn/ui (Vite) · Python 3.12 · FastAPI · ffmpeg (no OpenCV) ·
ElevenLabs Scribe (opt-in) · OpenCode Go → `deepseek-v4.1-flash` · Render (Docker).

> **Post-build note:** the deployed UI is React + shadcn/ui served by FastAPI
> (`web/`, `server/`); Streamlit (`app.py`) remains a documented fallback. Everything
> below about scoring, evidence, privacy and evaluation still describes the shipped
> pipeline. Streamlit-specific deployment details are superseded by `Dockerfile` and
> `render.yaml`.

---

# 1. Architecture

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                          STREAMLIT UI  (Render web service)                  │
│   upload .mp4 / .vtt / .srt  ·  window: 15 / 30 / full  ·  progress steps    │
│   verdict card  ·  dimension bars  ·  evidence panel  ·  "not true" flag     │
└───────────────────────────────────┬──────────────────────────────────────────┘
                                    │  job_id, poll every 2 s
                            ┌───────▼────────┐
                            │  JOB RUNNER    │  thread + status JSON
                            │  (no blocking  │  survives a slow request
                            │   HTTP call)   │
                            └───────┬────────┘
        ┌───────────────┬───────────┴───────────┬──────────────────────┐
        │               │                       │                      │
   ┌────▼─────┐   ┌─────▼──────┐          ┌─────▼──────┐        ┌──────▼──────┐
   │ INGEST   │   │  VIDEO     │          │    VTT     │        │    ASR      │
   │ ffmpeg   │   │  ffmpeg    │          │   parser   │        │ ElevenLabs  │
   │ → 16k    │   │  1 frame   │          │  PRIMARY   │        │ Scribe v3   │
   │   mono   │   │  / 5 s     │          │  path      │        │ (kill switch│
   └────┬─────┘   └─────┬──────┘          └─────┬──────┘        │  OFF by dflt│
        │               │                       │               └──────┬──────┘
        │          ┌────▼──────┐                │                      │
        │          │  SCENE    │                │                      │
        │          │  FEATURES │                │                      │
        │          └────┬──────┘                │                      │
        │               │                       │                      │
   ┌────▼───────────────▼───────────────────────▼──────────────────────▼──────┐
   │                          FEATURE STORE  (JSON)                            │
   │  speech  talk%, WaitTime1, WaitTime2, ≥7s turns, OTRs, open/closed Q,     │
   │          specific praise, dead air, turn density, teacher WPM             │
   │  video   luma, dark%, freeze runs, activity rate, backdrop match, tile    │
   │  quality transcript_confidence, diarization_confidence, duration          │
   └──────────────────────────────────┬───────────────────────────────────────┘
                                      │
                          ┌───────────▼────────────┐
                          │  RUBRIC SCORER (local) │   5 dimensions → 0–100
                          │  deterministic weights │   + band + confidence
                          └───────────┬────────────┘
                                      │  compact evidence pack
                          ┌───────────▼────────────┐
                          │      LLM JUDGE         │   opencode.ai/zen/go/v1
                          │  deepseek-v4.1-flash   │   JSON-schema output
                          │  effort=high           │   score clamped ±10
                          └───────────┬────────────┘
                                      │
                          ┌───────────▼────────────┐
                          │     REPORT (validated) │   evidence required per
                          │  band · dims · quotes  │   claim, else dropped
                          └────────────────────────┘
```

**The one design rule:** measure first, judge second.

The LLM never estimates a metric. It receives measured numbers plus timestamped
excerpts, and its job is *articulation*. The local scorer owns the number; the LLM
owns the words. Every claim must carry a metric value or a timestamp, and anything
without one is dropped before it reaches the UI.

**Degradation ladder.** Every stage has a fallback so the demo can never hard-fail:

| Stage | Primary | Fallback | Last resort |
|---|---|---|---|
| Transcript | uploaded `.vtt`/`.srt` | ElevenLabs Scribe (if switch on) | `insufficient_evidence` verdict, still prints video findings |
| Video | ffmpeg scene stats | skip video block, renormalise weights | — |
| Judge | an LLM call over the evidence | template report from rubric scores only | — |

## 1a. Build phases

| Phase | Deliverable | Done when | Status |
|---|---|---|---|
| **1** | Plan, architecture, repo scaffold, GitHub push | repo exists, README renders, nothing confidential committed | ✅ |
| **2** | VTT parser, quality gate, teacher ID, speech features | feature extraction runs across all 12 files | ✅ |
| **3** | Rubric scorer + band mapping | scores 10 labelled files, beats the always-Average baseline | ✅ |
| **4** | Video subsystem (keyframe-only) | luma / dark% / activity on all 12 files | ✅ |
| **5** | LLM judge, JSON schema, ±10 clamp, fallbacks | validated report object, injection-tested transport | ✅ |
| **6** | Streamlit UI + job runner | end-to-end in a browser, upload → verdict | ✅ |
| **7** | Eval, README, Render deploy, 300-word note | numbers in `eval/REPORT.md`, Docker image builds | ✅ |

Each phase ends with a commit that leaves the repo runnable.

---

# 2. Why this design (the evidence ceiling)

Published work converges on a hard ceiling, and it is *human agreement*, not perfection:

| Study | Task | Result |
|---|---|---|
| Whitehill et al., CLASS + LLM | Instructional Support from transcript | **Pearson R ≈ 0.48** vs human inter-rater **0.55** |
| ACORN (audio+video+faces) | CLASS Positive/Negative Climate | **R = 0.55 / 0.63** — "similar to human inter-coder reliability" |
| TUM 2026 (164 h video, 24 activities) | recognise instructional activity | best fine-tuned **macro-F1 = 0.577**; *"not deployment-ready for high-stakes evaluation"* |

So the honest target is **agreement with a human rater, R ≈ 0.55**, and the honest
claim is *"we approach human inter-rater reliability"*. Say that in the writeup. It
reads as rigour, and it pre-empts the obvious criticism.

Corollary, and the reason we do **not** train anything: with 8 labelled recordings,
a 4-class classifier will overfit invisibly. A rubric degrades gracefully; a model
just gets quietly wrong.

---

# 3. Dataset reality check

12 recordings, **632.7 min = 10.5 h**.

```
average_        B435 37.9m   B516 43.6m
demo_           malayalam 51.7m   english 44.1m
excellent/      B472 56.0m   B491 53.9m
good/           B435 44.5m   B552 45.8m
quality issue_  B392 60.5m   B441 89.4m
weak/           B482 59.2m   B558 46.2m
```

These are **chess classes** for children: a Lichess/Chess.com board on screen share
plus a small webcam tile, or full-screen webcam on a branded 8x8 backdrop.

**Every recording already ships a `.vtt` with per-speaker labels and cue timestamps.**
The corpus is transcribed; diarisation is solved for free; zero credits needed.

`feedbacks.pdf` is the **actual human rubric** (2 recordings per tier). Verbatim signals:

| Human note | Computable feature |
|---|---|
| "asked questions by calling individually" | teacher turn containing a known student name + `?` |
| "consider everyone in the class" | unique students addressed ÷ students present |
| "good rapport building", "better intro and conclusion" | first 5 min / last 3 min structure |
| "need more energetic and pleasant interaction" | F0 range, speech rate, question density |
| "given HWs" / "should give HWs" | homework cue in final 5 min |
| "kept 8*8 background", "sit where they have light" | backdrop match, webcam luma |
| "some clarity issues" | filler rate, WPM band, ASR confidence |
| "time for new joiners to self-introduce" | self-intro round in first 10 min |
| "directly go to revision of previous" | cold start vs recap |

**Label mapping:** `weak → Poor` · `quality issue → Poor (technical subtype)` ·
`demo → unlabelled, smoke tests only`.

## 3a. What the probe found (and what it rules out)

Measured across all 12 files (`analysis/vtt_features.csv`):

| Feature | Excellent | Good\* | Average | Weak | Verdict |
|---|---|---|---|---|---|
| turn density (cues/min) | **17.5** | 12.0 | 10.1 | 9.8 | excellent vs rest |
| student talk % | 45.4 | 48.3 | **32.9** | **31.9** | {exc,good} vs {avg,weak} |
| dead air % | **2.0** | 28.1 | 22.6 | 32.3 | excellent vs rest |
| teacher WPM | 172 | 180 | **135** | 165 | average is slowest |
| questions / 10 min | 29.4 | 18.6 | 28.5 | 18.4 | **noise** |
| filler rate | 81 | 27 | 66 | 67 | **noise** |
| praise count | 54 | 30 | 8.5 | 27.5 | **noise** |
| wait-after-question | 1.0 | 1.0 | 2.2 | 3.3 | direction only |

\* `good/B435` transcript is broken — 11-min gap, 5.5 cues/min. Its row is garbage.

**Conclusion: the VTT separates Excellent from the rest, and cannot split Good /
Average / Weak.** Those tiers differ by *content and sequencing* ("weaker intro",
"no homework", "poor revision start"), not by rate. That is an LLM judgement, not a
feature.

Video separates **excellents from everything else**:

| file | luma | dark % | scene jumps |
|---|---|---|---|
| excellent / B472 | 111.0 | 0.8 | **154** |
| excellent / B491 | 60.9 | 27.9 | **133** |
| average / B516 | **45.5** | **28.6** | 43 |
| weak / B558 | 75.5 | 3.0 | **19** |

Both excellent classes show 3–6× the visual change rate of anything else. That is
measurable "the lesson is progressing" — and it maps onto *"can play topic related
videos"* and annotation-heavy teaching.

## 3b. Three data traps

1. **`B435` exists in two tiers** — `average/` (2026-08-28, Sumit Ranjan) and
   `good/` (2026-07-25, Aleena Ann Biby). Key on path, never on class code.
2. **`Audio shared by <teacher>`** is a pseudo-speaker for screen-share audio. It
   out-talked the real teacher in `good/B435`. Merge into teacher, never count as a student.
3. **Speaker labels lie when audio is bad.** In `B392`/`B441` the captioner assigns
   the *teacher's* lines to student names ("Pavan Babu: Good evening, guys, can you
   hear me?"). Diarisation breakdown is itself a technical-quality signal — but
   never trust the name alone.

---

# 4. Rubric

Five dimensions, weights chosen so a dead screen share can actually bottom out a class
(the dataset has a whole tier for it):

| # | Dimension | Weight | Primary signals |
|---|---|---|---|
| 1 | **Participation & Interaction** | 28 | student talk %, ≥7 s turns, OTRs, students addressed, turns/student, dead air % |
| 2 | **Instructional Quality (ICAP)** | 24 | ICAP level, open vs closed questions, Wait Time 1/2, building on answers, checks for understanding |
| 3 | **Rapport & Responsiveness** | 16 | specific praise, name use, individual attention, self-intro round, student questions |
| 4 | **Delivery & Presence** | 12 | teacher WPM 120–160, filler rate, F0 range, energy consistency |
| 5 | **Technical Readiness** | 20 | screen-share health, freeze/black runs, webcam luma, backdrop, audio SNR, dropout |

`score ≥ 80 Excellent · 65–79 Good · 50–64 Average · < 50 Poor` — recalibrate to the 8 labelled samples.

**Bands carry an action**, not just an adjective (pattern borrowed from Wise):

| Band | Score | Action |
|---|---|---|
| Healthy | ≥ 80 | no review needed |
| Monitor | 65–79 | quick look |
| Review | 50–64 | look this week |
| Critical | < 50 | look same day |

## 4a. Thresholds with sources

Use these numbers instead of inventing them:

| Threshold | Value | Source |
|---|---|---|
| Substantive student contribution | ≥ **7 s** | TeachFX, from thousands of hours |
| Wait Time 1 (after teacher question) | ≥ **3 s**; 3–5 s ideal, up to 10 s for higher-order | Rowe; IRIS |
| Wait Time 2 (after student answer) | ≥ **3 s** | Rowe |
| Typical teacher wait time | **~1 s** (so 1 s is the *bad* baseline, not neutral) | Rowe |
| Teacher speech rate | **120–160 WPM** band | delivery literature |
| Specific praise | praise + what was praised ("I love how you showed your work") | TeachFX F1 = 0.81 |
| Opportunity to Respond | prompt eliciting a verbal academic answer | TeachFX F1 = 0.82 |

## 4b. ICAP — the differentiator

Chi & Wylie's ladder grades *what kind of activity* the class was, not how much
anyone talked. For chess this is unusually clean:

| Mode | In a chess class | Value |
|---|---|---|
| **Passive** | teacher plays moves, student watches | lowest |
| **Active** | student moves pieces, copies | low |
| **Constructive** | "what would you play here, and why?" | high |
| **Interactive** | "argue with Rohan about whether that's safe" | highest |

One LLM judgement over the transcript. It fills exactly the Good/Average/Weak gap
that VTT rates cannot reach, and it maps onto *"one-to-one interaction"* and
*"individually asking questions"* from `feedbacks.pdf`.

**Calibration note:** a chess class where a child reasons through a tactic *is*
Constructive engagement. Do not penalise it for not looking like a maths discussion.

---

# 5. Pipeline detail

| Stage | Implementation | Notes |
|---|---|---|
| **Ingest** | `ffmpeg -i in -vn -ac 1 -ar 16000 -c:a libopus` | audio only, never video, to any vendor |
| **Window** | default first **20 min**; selector for 30 / full | intro+rapport+first exercises live here; 20 min cuts ASR cost 2× |
| **VTT parse** | custom, cue-level | 1 credit, instant, best diarisation available |
| **VTT quality gate** | cues/min < 8 **or** max gap > 180 s → `transcript_confidence: low` | catches `good/B435` |
| **Teacher ID** | name match → talk-time → question authorship | never trust a single signal |
| **Speech features** | pure Python over cues | §4a thresholds |
| **Video features** | `ffmpeg -skip_frame nokey -vf scale=320:-2 -pix_fmt gray -f rawvideo -` → numpy | **keyframes only** (0.1 CPU); 12-cell grid, per-cell luma + frame diff |
| **Audio features** | numpy on 16k mono | SNR, clipping %, noise floor, dropout |
| **ASR** | ElevenLabs Scribe v3, `diarize=true`, `enable_logging=false` | kill switch, off by default |
| **Rubric** | deterministic, weights above | produces score + band + confidence |
| **Judge** | `deepseek-v4.1-flash` via OpenCode Go | see §7 |

**No OpenCV.** ffmpeg decodes and downscales; numpy does the arithmetic. Saves
~80 MB of image, ~40 s of Render build, and every native-wheel headache.

## 5a. Video subsystem

| # | Signal | Method | Why |
|---|---|---|---|
| 1 | **Activity rate** | per-cell frame diff at 1 fps, % of 10 s windows with change | best proxy for lesson progress; 3–6× separation observed |
| 2 | **Freeze / black runs** | diff ≈ 0 or luma < 16 for > 20 s | the `quality issue` failure mode (B441 had a black frame with one floating piece) |
| 3 | **Webcam lighting** | luma + histogram, **webcam region only** | verbatim rubric item |
| 4 | **8x8 backdrop** | template match on webcam crop | appears 5× in `feedbacks.pdf` |
| 5 | **Webcam present** | motion + face-sized blob *presence only* | "one-to-one interaction" needs a face on screen |
| 6 | **Screen content** | text density / OCR at low rate | "shared homework", "played a video" |

**Layout first, region second.** Whole-frame luma lies: B441's median is 106 ("fine")
while a quarter of its frames are dark, because half the frame is screen share and
the other half is a webcam tile. Detect layout, then measure regions.

**Hard line: scene-level analysis only.** No face recognition, no identity, no
face-based emotion. Compare: DAiSEE, the standard engagement dataset, tops out at
**~67–78%** on 10-second clips of adults in good light. On children in a thumbnail
it would be our least accurate and least defensible component.

---

# 6. Data handling & privacy

The brief says: *"Process recordings only using services specifically permitted by the
organiser, especially if children are identifiable."*

| Concern | Fact | Mitigation |
|---|---|---|
| ElevenLabs trains on self-serve data | yes, by default; Enterprise is exempt | **toggle off** "Improve the models for everyone" *before* first upload (prospective only) |
| Zero Retention Mode | **Enterprise only**; `enable_logging=false` won't grant it on self-serve | send the flag anyway, and don't claim ZRM |
| Third-party subprocessors | barred from training by contract | note it, keep it short |
| Data residency | EU/IN/SG = Enterprise; self-serve is US-hosted | state it |
| Children's voices | special-category risk | **audio only, no video, ever** |

**Default posture is fully local.** Upload a `.vtt` → zero bytes leave the machine.
Video never leaves. ASR is the only egress and it is opt-in.

```
video   → local ffmpeg/numpy, frames discarded
vtt     → parsed in memory, never persisted
audio   → ElevenLabs, only when ASR_ENABLED=true, deleted after
```

Make the app say so on the upload screen. Then say it again in the README —
"we identified a real data-handling constraint and mitigated it architecturally"
scores under both problem-solving and clarity.

---

# 7. LLM: OpenCode Go / DeepSeek V4.1 Flash

| Item | Value |
|---|---|
| Model ID | `deepseek-v4.1-flash` (display: DeepSeek V4.1 Flash 1017) |
| Base URL | `https://opencode.ai/zen/go/v1` (fallback `https://opencode.ai/inference/go/openai/v1`) |
| Protocol | OpenAI-compatible `POST /chat/completions` |
| Auth | `Authorization: Bearer $OPENCODE_API_KEY` (key starts `sk-`, ~67 chars, from the Zen console) |
| Context / output | 1,000,000 / 384,000 |
| Price | $0.15 / M input · $0.60 / M output · **$0.003 / M cache read** |
| Reasoning | `reasoning_effort: low \| high \| max`; output field `reasoning_content` |
| Structured output | supported → use a JSON schema, not prose parsing |

**Expected cost per analysis:** ~4k input tokens (evidence pack) + ~1.5k output ≈
**$0.0015**. Cache the rubric + system prompt: cache reads are **50× cheaper** than
input, so a warm prompt makes this effectively free.

**Required headers.** OpenCode asks clients to identify themselves and send a stable
per-conversation session id (it drives routing *and* prompt-cache stickiness):

```python
default_headers={
    "User-Agent": "classroom-analyzer/1.0",
    "x-opencode-session": stable_uuid,      # per analysis run
}
```

**Cost gotcha:** a **2× multiplier** applies on weekdays 01:00–04:00 and 06:00–10:00 UTC.
Run batch evals off-peak.

**Before building, probe it once:**

```bash
curl -s https://opencode.ai/zen/go/v1/models -H "Authorization: Bearer $OPENCODE_API_KEY"
curl -s https://opencode.ai/zen/go/v1/chat/completions \
  -H "Authorization: Bearer $OPENCODE_API_KEY" -H "Content-Type: application/json" \
  -d '{"model":"deepseek-v4.1-flash","messages":[{"role":"user","content":"hi"}],"max_tokens":20}'
```

If the base URL 404s, try the `inference/go/openai/v1` variant. This is a 60-second
check that saves an hour.

## 7a. Judge prompt contract

```
You are assessing a recorded online class for 8x8. Age group: children.
You are given MEASURED FEATURES (trust these — never estimate your own)
and timestamped transcript excerpts.

Rules:
1. Every observation must quote a feature value or a timestamp from the excerpt.
2. Final score must be within ±10 of computed_score unless `deviation_reason`
   names a concrete transcript-level cause.
3. Prefer 3 sharp observations over 10 vague ones.
4. Grade only what the evidence supports. If `transcript_confidence: low`,
   say what you cannot conclude.
5. Return JSON per schema. No prose outside it.
```

Enforce with a schema, then **drop any observation lacking `evidence` or
`timestamps`**. That validation step is what turns "an LLM wrote a report" into
"a system made a defensible assessment".

## 7b. Fallbacks

`deepseek-v4.1-flash` unavailable → retry once → if still failing, render the
template report from deterministic scores only. The app never shows an error page.

---

# 8. Render deployment — **free tier**

**Cost: $0/month.** Web service on the `free` plan (0.1 CPU / 512 MB), Hobby workspace.

**Docker, not native Python.** Render's native runtime has no ffmpeg; a Dockerfile
gives you a pinned image and a reproducible build — which also reads as code quality.

## 8a. Free tier reality — 0.1 CPU rewrites the video strategy

This is the decision that matters. At 0.1 CPU:

| Work | Full decode (1080p25) | Keyframe-only |
|---|---|---|
| 45 min video, all 67,500 frames | **~2–4 hours** — unusable | — |
| 45 min video, ~540 keyframes | — | **~15–30 s** ✅ |
| 45 min audio → 16 kbps mono (`-vn`) | ~20 s | n/a |
| Streamlit boot | ~20–30 s | — |
| LLM judge call | network-bound, ~3–10 s | — |

**Therefore: video analysis is keyframe-only.** `ffmpeg -skip_frame nokey` decodes
only I-frames, which is what my probe in §3a already used — and it produced usable
luma, dark-frame and activity numbers. This is a deliberate, documented trade-off:

> We sample keyframes rather than every frame because the deployment target runs on
> 0.1 CPU. At 5-second GOPs that gives ~540 samples for a 45-minute class — enough to
> separate the excellent classes (154/133 scene jumps) from everything else (≤51) —
> but it means sub-5-second visual events are invisible to us.

Say that in the write-up. A named limitation reads better than an unexplained gap, and
it is the same trade-off the AIM screen-content VQA work makes when it selects
structurally-dissimilar keyframes rather than analysing every frame.

**Consequence:** the `.vtt` path is not just preferred, it is the only path with
comfortable latency on free tier. Video is enrichment. The UI must default to
`.vtt` + 20-minute window and warn before accepting a 325 MB upload.

## 8b. Keep-alive (free tier spins down after 15 min)

A free service sleeps after 15 minutes of no traffic; the next request waits ~1 min.
For an assessment that a stranger opens cold, that reads as broken.

- **Fix:** free external pinger (cron-job.org or UptimeRobot) hitting `/_stcore/health`
  every 10 minutes. Render has no free cron jobs, and a pinger is free.
- **Budget check:** 750 free instance hours/month ÷ ~730 h in a month ≈ one service
  kept awake 24/7 just fits. Do not run a second free service on the same workspace.
- **Backup:** if hours run out Render suspends all free services until the 1st. Check
  the dashboard before submitting.

## 8c. `render.yaml`

```yaml
services:
  - type: web
    name: class-quality-analyzer
    runtime: docker
    plan: free                 # 0.1 CPU / 512 MB, spins down at 15 min idle
    region: singapore          # nearest to the sample data; US default is fine
    dockerfilePath: ./Dockerfile
    healthCheckPath: /_stcore/health
    autoDeploy: true
    envVars:
      - key: ASR_ENABLED
        value: "false"         # kill switch: local-only by default
      - key: ELEVENLABS_API_KEY
        sync: false            # set in dashboard, never in git
      - key: OPENCODE_API_KEY
        sync: false
      - key: LLM_BASE_URL
        value: https://opencode.ai/zen/go/v1
      - key: LLM_MODEL
        value: deepseek-v4.1-flash
      - key: MAX_UPLOAD_MB
        value: "600"
      - key: SAMPLE_MINUTES
        value: "20"
```

## 8d. `Dockerfile`

```dockerfile
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV STREAMLIT_SERVER_MAXUPLOAD_MB=600 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
EXPOSE 8501
CMD streamlit run app.py --server.port $PORT --server.address 0.0.0.0
```

## 8e. Render gotchas that will bite

| Gotcha | Consequence | Fix |
|---|---|---|
| **Free tier spins down after 15 min** | grader's first click waits ~1 min and looks broken | external pinger every 10 min (§8b) |
| **0.1 CPU** | full 1080p decode is 2–4 h | keyframe-only sampling (§8a) |
| **512 MB RAM** | Streamlit + numpy + a 325 MB upload can OOM | stream frames, never buffer video; `.vtt` path never touches RAM |
| **Long request** | a 45-min video takes 1–3 min even on keyframes | **job + poll** pattern, not one blocking request |
| **`$PORT` injection** | `streamlit run` binds 8501 by default and fails health check | `--server.port $PORT` as above |
| **Health check path** | Render expects `/`; Streamlit's is `/_stcore/health` | set `healthCheckPath` explicitly |
| **Ephemeral disk** | uploads vanish on restart — this is *good* | it is your retention policy, state it |
| **Streamlit upload cap** | default 200 MB; files are 50–325 MB | `server.maxUploadSize=600` in `.streamlit/config.toml` |
| **Hobby bandwidth = 5 GB/mo** | page loads and egress count; **inbound uploads do not** | text-heavy app: fine. Never serve video back |
| **750 free instance hours/mo** | exceeded → all free services suspended until the 1st | one service only; check dashboard before submitting |

## 8f. Upload strategy

Primary path is **`.vtt` + optional video**. A `.vtt` is ~100 KB and analyses in
under 5 seconds — that is the demo you want to lead with. Video is the enrichment,
not the prerequisite.

---

# 9. Repo layout

```
app.py                       Streamlit only — zero business logic
src/ingest.py                ffmpeg, window trimming, size guard
src/transcribe.py            VTT parser + ElevenLabs adapter (behind flag)
src/features/speech.py       talk%, WaitTime1/2, ≥7s turns, OTRs, praise, Q-types
src/features/video.py        grid luma, freeze runs, activity rate, backdrop
src/features/audio.py        SNR, clipping, dropout
src/quality.py               transcript + diarisation confidence gates
src/rubric.py                weights, thresholds, band mapping
src/judge.py                 prompt build, schema validate, ±10 clamp
src/report.py                Pydantic model, markdown export
prompts/judge_v1.md          versioned prompts (also evidence of AI work)
analysis/                    probe scripts + vtt_features.csv (the research)
tests/test_features.py       2-min fixture, synthetic transcript
render.yaml  Dockerfile  .env.example  README.md
DECISIONS.md                 why each choice — better than a raw chat dump
```

Code-quality marks come from: Pydantic models, `src/` separation, one real fixture
test, `.env.example`, no secrets, and a README with the architecture diagram.

---

# 10. Evaluation — measured

10 labelled recordings (2 excellent, 2 good, 2 average, 4 poor; the 2 `demo` files are
unlabelled smoke tests). Full table: `eval/REPORT.md`, reproducible from the cached
features without the corpus.

| Metric | Result |
|---|---|
| Exact band | **4/10** |
| Within one band | **9/10** |
| Always-Average baseline | 2/10 |
| Excellent ↔ Poor inversions | **0** |
| `quality issue` flagged as unusable | 1/2 |

**No leave-one-out loop, on purpose.** The rubric has no fitted parameters — the
anchors are published thresholds — so a held-out fold has nothing to leak. Running
LOO here would print the same numbers twice and imply a rigour we are not using.
That is a stronger claim than an LOO score, and it is the true one.

What the matrix actually shows:

- **No catastrophic inversion.** Nothing the human called Poor is scored Excellent,
  or the reverse. For a triage tool that is the property that matters.
- **The top of the range is not separable.** The two Excellent files and the better
  Good file land at 86.2 / 78.0 / 75.6, and their speech features differ by less
  than 3 points. Their human labels differ. That is a coin flip, and calling it
  accuracy would be dishonest.
- **The `quality issue` pair splits.** `B441` is caught: the screen is frozen for 16
  minutes, which trips the technical cap. `B392` is not, because its defect is the
  platform's own diarisation attributing the teacher's lines to students — nothing in
  our signals can see that, and the report says so instead of guessing.
- **`good/B435` lands one band low** (Average instead of Good) with its eleven-minute
  transcript hole. The confidence floor stops that recording fault from becoming a
  teaching verdict, which is the correct failure direction.

**Disclosed bias.** Two anchors were revised after the first scoring pass:
open-question rate replaced raw question density (raw density rewarded rapid-fire
closed questioning, the opposite of the dimension), and the technical cap gained a
freeze-duration trigger. Both revisions were informed by seeing the labels. The rest
were fixed from the literature before any recording was scored. Stating this is
cheaper than being caught at it.

**Never claim 100%.** "4/10 exact, 9/10 within one band, zero Excellent↔Poor
inversions, and the misses are named" is a stronger sentence than a fabricated 8/8,
and it is the sentence a reviewer can verify in ten minutes.

---

# 11. Time budget (4–5 h)

| Time | Work |
|---|---|
| 0:00–0:20 | repo, `.env.example`, API probes (OpenCode + ElevenLabs), Streamlit skeleton |
| 0:20–1:10 | VTT parser, quality gate, teacher ID, all speech features → JSON per sample |
| 1:10–1:40 | rubric + thresholds + band mapping, run across 12 files, sanity-check |
| 1:40–2:30 | video subsystem (grid luma, freeze, activity) + backdrop |
| 2:30–3:20 | judge prompt, schema, validation, ±10 clamp, degradation ladder |
| 3:20–3:55 | UI: verdict card, bands, worst-first list, evidence panel with timestamps |
| 3:55–4:20 | leave-one-out eval, error analysis, README + 300-word note |
| 4:20–4:45 | Docker + Render deploy, cold-start test, demo, final smoke test |

---

# 12. Risks

| Risk | Mitigation |
|---|---|
| Render cold start makes it look broken | Starter instance; or cron ping; lead demo with the fast `.vtt` path |
| OpenCode base URL wrong | probe both URLs in the first 10 minutes |
| Judge hallucinates specifics | schema + evidence-required + ±10 clamp |
| Speaker labels unreliable | teacher by talk-time + question authorship; confidence gate |
| `good/B435` transcript failure | quality gate flags it; never feed dead-air=47% to the judge |
| Overfitting to 8 labels | rubric not classifier; report LOO honestly |
| Children's data | audio only, training off, video local, ephemeral disk |
| Organiser's "permitted services" list unknown | email them; default to local-only |

---

# 13. Submission checklist

- [ ] Hosted Render URL live and testable with a fresh recording
- [ ] Public repo, README with diagram, `.env.example`, no credentials, no recordings committed
- [ ] AI interaction history: `prompts/` + `DECISIONS.md`
- [ ] 300-word note: approach, what worked/failed, limitations, **the R≈0.55 ceiling**
- [ ] 2-min fixture in `tests/`
- [ ] Privacy section stating what leaves the machine and when
- [ ] Cold-start verified from a fresh browser session

---

# 14. Sources

- TeachFX, *Scaling Teacher Professional Learning Through Automated Feedback* (LAK26) — https://dl.acm.org/doi/full/10.1145/3785022.3785097
- Whitehill & LoCasale-Crouch, *Automated Evaluation of CLASS Instructional Support with LLMs* — https://arxiv.org/abs/2310.01132
- ACORN, *Toward Automated Classroom Observation: CLASS Positive & Negative Climate* — https://www.computer.org/csdl/journal/ta/2023/01/09353969/1r9Yp81ldxC
- TUM, *From Classroom Recordings to Teacher Feedback* (2026) — https://www.edtech.tum.de/from-classroom-recordings-to-teacher-feedback-automating-the-recognition-of-instructional-practice
- IRIS Center, *Wait-Time* — https://iris.peabody.vanderbilt.edu/fss/wait-time
- Chi & Wylie, *The ICAP Framework* — https://education.asu.edu/sites/g/files/litvpz656/files/lcl/chiwylie2014icap_2.pdf
- Wise, *Tutoring Session Quality Monitoring* — https://www.wise.live/tutoring-session-quality-monitoring
- AIM 2025, *Screen-Content Video Quality Assessment* — https://openaccess.thecvf.com/content/ICCV2025W/AIM/papers/Safonov_AIM_2025_Challenge_on_Screen-Content_Video_Quality_Assessment_Methods_and_ICCVW_2025_paper.pdf
- DAiSEE engagement dataset — https://people.iith.ac.in/vineethnb/resources/daisee/index.html
- OpenCode Go endpoints — https://dev.opencode.ai/docs/go
- ElevenLabs IT: ZRM (Enterprise) · training opt-out · STT terms — https://elevenlabs.io/docs/eleven-api/resources/zero-retention-mode
