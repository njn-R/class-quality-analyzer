# Research probe

Throwaway scripts written before the app existed, kept because the numbers in
`PLAN.md` §3a came out of them and a reviewer should be able to check the claim
rather than take it on trust.

| File | What it does |
|---|---|
| `vtt_probe.py` | Parses the `.vtt` subtitles and emits `vtt_features.csv`. This is the ancestor of `src/transcribe.py` + `src/features/speech.py`. |
| `separate.py` | Groups the measured features by human-assigned tier and reports which ones actually separate the classes. Also probes video luma. |
| `frames.py` | Keyframe extraction used for the luma and scene-change probe. |
| `vtt_features.csv` | One row per recording. 12 rows. |

Run against a local copy of the corpus:

```bash
python analysis/vtt_probe.py
python analysis/separate.py
```

`../class recordings_/` is expected to exist next to this directory, and is never
committed — the recordings contain identifiable children.

## What was removed before publishing

The **teacher name column was dropped**. The corpus is small enough that a name next
to a quality tier identifies a real person's work, and the repo is public. Class
codes (`B472`, `B491`, …) are internal identifiers and are kept so the rows remain
traceable to the recordings on the organiser's side.

No student names were ever extracted. Only counts: how many students spoke, how many
were addressed.

## What the numbers said

Three features separate Excellent from everything else — turn density, student talk
share, and dead air. None of them split Good / Average / Weak, which differ by
content and sequencing rather than by rate. That negative result is the reason the
app has an ICAP dimension and an LLM judge instead of a threshold table, and it is
worth more than the positive one.
