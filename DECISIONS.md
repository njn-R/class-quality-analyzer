# Decision log

Each entry is a choice that could reasonably have gone the other way. The point of
keeping this file is that "why" is the part a reviewer cannot reconstruct from the
code, and it is also the part that gets forgotten first.

Format: **Decision** → why → what it costs.

---

## 1. A rubric, not a trained classifier

**Decision:** score against weighted, sourced thresholds; do not train a model on
the sample corpus.

**Why:** there are 8 labelled recordings, 2 per tier. A 4-class model on 8 samples
will fit the validation set it was tuned on and fail invisibly on recording 9. A
rubric degrades predictably: you can inspect which signal moved the score and
argue with it. Published work puts the ceiling on this task near human
inter-rater agreement (CLASS + LLM, R ≈ 0.48 against human 0.55), so the marginal
value of a fitted model is small and the risk of silent overfitting is large.

**Cost:** the rubric cannot discover a signal nobody thought of. Accepted — the
alternative is claiming precision we cannot demonstrate.

---

## 2. Transcripts first, ASR optional

**Decision:** the primary input is a `.vtt`/`.srt`. Speech-to-text is a fallback
behind `ASR_ENABLED`, default `false`.

**Why:** every recording in the corpus already ships subtitles with speaker labels
and cue timestamps. Diarisation — normally the hardest and most expensive stage —
is solved upstream for free. It also means the default path sends zero bytes to a
third party, which matters because the brief explicitly asks about identifiable
children.

**Cost:** a recording without subtitles is degraded unless someone turns ASR on.
Stated in the UI and the report rather than papered over.

---

## 3. No OpenCV

**Decision:** ffmpeg decodes and downscales; numpy does the arithmetic.

**Why:** OpenCV adds ~80 MB to the image, a native build on every cold deploy, and
a wheel-version dependency that breaks on slim base images. Nothing in this
pipeline needs feature detection — it needs frame means, differences and region
statistics, all of which are three lines of numpy.

**Cost:** no optical flow, no template matching library, no face detector. The
backdrop check is a coarse colour-and-edge match instead of a proper template
match.

---

## 4. Keyframe-only video sampling

**Decision:** `ffmpeg -skip_frame nokey`, not every frame.

**Why:** the deployment target is Render's free tier — 0.1 CPU. Full 1080p decode
of a 45-minute class is 2–4 hours of wall clock there. Keyframes are ~540 samples
and take 15–30 seconds, and the research probe showed they carry enough signal to
separate the excellent classes (154 / 133 scene changes) from everything else
(≤51).

**Cost:** events shorter than the keyframe interval are invisible. This is stated
in every report that includes video findings, because an unnamed blind spot is a
defect.

---

## 5. No face recognition, no facial engagement scoring

**Decision:** use presence of a face-sized moving region at most; never identity,
never emotion.

**Why:** two independent reasons pointing the same way. Privacy: the subjects are
children, and the brief singles out identifiable minors. Accuracy: the standard
benchmark for this (DAiSEE) reaches ~67–78% on 10-second clips of cooperative
adults in good light. On a thumbnail of a child at a chess board it would be both
the least accurate and least defensible part of the system.

**Cost:** we cannot say "the student looked engaged". We say "student talk was
45% of the class and 12 turns exceeded 7 seconds", which is checkable.

---

## 6. The LLM explains; it does not score

**Decision:** the local rubric produces the score. The model receives measured
values plus timestamped excerpts and returns commentary, constrained to a
`score_adjustment` of ±10 with a mandatory written reason.

**Why:** a model asked for a number produces a confident number with no audit
trail, and the number is the part a teacher will disagree with. Separating
articulation from measurement means every sentence can be traced to a metric or a
moment, and the one place the model *can* move the verdict is bounded and
documented.

**Cost:** two subsystems instead of one prompt. Worth it — the failure mode of
the alternative is a report that reads beautifully and is wrong.

---

## 7. Constraints are enforced by types, not by prompt text

**Decision:** `score_adjustment` is a pydantic field bounded to ±10; `final_score`,
`band` and `action` are computed fields; `Observation` requires at least one
`Evidence`; `Evidence` is either a named metric with a value or a quote with a
timestamp.

**Why:** an instruction in a prompt is a suggestion. "Output must be within ±10"
in a system message fails silently the first time the model is stubborn. Encoding
it in the schema makes the bad state unrepresentable, and makes the failure loud
at parse time.

**Cost:** less flexibility in the prompt, and a schema change whenever the output
shape changes. That is the correct trade for an assessment tool.

---

## 8. Bands carry an action

**Decision:** Healthy / Monitor / Review / Critical alongside Excellent / Good /
Average / Poor.

**Why:** borrowed from Wise's session-health design. A band that only carries an
adjective gets admired; a band that carries "look at this today" gets acted on.
The challenge asks for a grade, but a grade nobody uses is decoration.

**Cost:** one more concept in the UI. Cheap.

---

## 9. Default to a 20-minute window

**Decision:** analyse the first 20 minutes by default; 30 and full are options.

**Why:** the intro, the rapport building and the first exercises all live there,
so the sample is not arbitrary. It also halves ASR cost, keeps the free tier
responsive, and makes a 325 MB upload tolerable.

**Cost:** a class that only falls apart at minute 40 scores well. Mitigated by
showing the analysed window in the report header, and by letting the user choose
full.

---

## 10. Docker on Render, not the native Python runtime

**Decision:** ship a `Dockerfile` based on `python:3.12-slim` with ffmpeg
installed.

**Why:** Render's native runtime has no ffmpeg, and the pipeline is ffmpeg-shaped.
A pinned base also makes the build reproducible, which is the difference between
"it worked on my machine" and a URL a stranger can open next week.

**Cost:** slower cold builds, and the image needs updating when the base does.

---

## 11. Free tier, with the consequences accepted out loud

**Decision:** Render `plan: free` — 0.1 CPU, 512 MB, spins down after 15 minutes.

**Why:** the constraint is real and stated, so the architecture should be shaped
by it rather than pretending it away. That is what drove keyframe sampling, the
job-and-poll pattern, and the transcript-first upload path.

**Cost:** a cold start takes about a minute, so an external pinger is required
during the assessment window, and full-video analysis is slow by design. Both are
documented in `PLAN.md` §8 rather than discovered by a reviewer.

---

## 12. Do not claim Zero Retention Mode

**Decision:** send `enable_logging=false` to ElevenLabs if ASR is ever enabled,
and never describe the setup as zero-retention.

**Why:** ZRM is an Enterprise-tier feature. On self-serve it is not available, so
claiming it would be a false statement about how children's audio was handled —
the single worst thing this submission could get wrong.

**Cost:** a weaker privacy claim. The honest version ("audio goes to one vendor,
logging disabled, training opt-out enabled before first upload") is still
defensible, and it is the version the README uses.
