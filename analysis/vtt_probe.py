"""
Throwaway exploratory probe — NOT the app.
Question: how far do the shipped .vtt files get us toward the 4-tier label?
"""
import re, os, glob, sys, json, unicodedata
from collections import defaultdict, Counter

ROOT = os.path.join(os.path.dirname(__file__), "..", "class recordings_")
TS = re.compile(r"(\d+):(\d{2}):(\d{2})[.,](\d{3})")

def secs(g):
    return int(g[0])*3600 + int(g[1])*60 + int(g[2]) + int(g[3])/1000

def clean(s):
    # mojibake from 8x8 export (UTF-8 read as cp1252)
    try:
        s = s.encode("cp1252", errors="ignore").decode("utf-8", errors="ignore") or s
    except Exception:
        pass
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"\s+", " ", s).strip()

def parse_vtt(path):
    cues, buf, cur = [], [], None
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = raw.rstrip("\n").replace("\ufeff", "")
        if "-->" in line:
            g = [m.groups() for m in TS.finditer(line)]
            if len(g) >= 2:
                cur = (secs(g[0]), secs(g[1]))
                buf = []
            continue
        if not line.strip():
            if cur and buf:
                cues.append((cur[0], cur[1], " ".join(buf)))
            cur, buf = (cur if not cur else cur), []
            if cur and not buf:
                pass
            continue
        if cur is not None:
            buf.append(line)
    if cur and buf:
        cues.append((cur[0], cur[1], " ".join(buf)))

    out = []
    for st, en, text in cues:
        text = clean(text)
        if not text:
            continue
        spk, _, body = text.partition(": ")
        if not body:
            spk, body = "?", text
        out.append({"start": st, "end": en, "speaker": spk.strip(), "text": body.strip()})
    return out

def tier_of(path):
    p = path.replace("/", "\\")
    for t in ("excellent", "good", "average", "weak", "quality issue", "demo"):
        if f"\\{t}\\" in p or f"\\{t}" in p.lower():
            return t
    return "?"

FILLERS = r"\b(um+|uh+|erm+|hmm+|okay|ok|right|so|yeah)\b"
PRAISE = r"\b(good|very good|excellent|well done|perfect|great|nice|correct|superb|awesome)\b"
OPENQ = r"^(what|why|how|which|describe|tell me|explain|can you tell|what do you think|how do you)"

def analyse(path):
    cues = parse_vtt(path)
    if not cues:
        return None
    dur = max(c["end"] for c in cues)
    talk = defaultdict(float)
    for c in cues:
        talk[c["speaker"]] += max(0, c["end"] - c["start"])
    total_talk = sum(talk.values())
    teacher = max(talk, key=talk.get)

    def is_t(sp): return sp == teacher
    t_cues = [c for c in cues if is_t(c["speaker"])]
    s_cues = [c for c in cues if not is_t(c["speaker"])]

    t_words = sum(len(c["text"].split()) for c in t_cues)
    s_words = sum(len(c["text"].split()) for c in s_cues)

    # gaps
    gaps = []
    for a, b in zip(cues, cues[1:]):
        gaps.append(max(0, b["start"] - a["end"]))
    dead = sum(g for g in gaps if g > 10)
    overlaps = sum(1 for a, b in zip(cues, cues[1:]) if b["start"] < a["end"] - 0.05)

    # questions + wait time
    q_idx = [i for i, c in enumerate(cues) if is_t(c["speaker"]) and "?" in c["text"]]
    waits, openq = [], 0
    for i in q_idx:
        if re.match(OPENQ, cues[i]["text"].strip().lower()):
            openq += 1
        nxt = cues[i+1] if i + 1 < len(cues) else None
        waits.append(max(0, nxt["start"] - cues[i]["end"]) if nxt else 0)

    # names addressed: teacher turn mentions a known student
    students = {c["speaker"] for c in s_cues}
    first_names = {s.split()[0].lower() for s in students if s and s != "?"}
    named = sum(1 for c in t_cues
                if any(n in c["text"].lower() for n in first_names if len(n) > 3))

    text_all = " ".join(c["text"] for c in cues).lower()
    t_text = " ".join(c["text"] for c in t_cues) if False else " ".join(c["text"] for c in t_cues)

    # first 10 / last 5 min
    first10 = [c for c in cues if c["start"] < 600]
    last5 = [c for c in cues if c["start"] > dur - 300]
    hw = bool(re.search(r"\b(homework|hw|assignment|worksheet|practice|revise|revision|next class)\b", " ".join(c["text"] for c in last5).lower()))

    return {
        "file": os.path.basename(path).replace("-transcript-1.1.vtt", ""),
        "tier": tier_of(path),
        "min": dur/60,
        "teacher": teacher[:18],
        "cues": len(cues),
        "talk_min": total_talk/60,
        "t_talk%": 100*talk[teacher]/max(total_talk,1),
        "s_talk%": 100*(total_talk-talk[teacher])/max(total_talk,1),
        "turns": len(cues),
        "t_turns": len(t_cues),
        "students_spoke": len(students),
        "turns_per_student": len(s_cues)/max(len(students),1),
        "dead%": 100*dead/max(dur,1),
        "gaps>10s": len([g for g in gaps if g > 10]),
        "max_gap": round(max(gaps or [0]), 1),
        "overlap": overlaps,
        "q": len(q_idx),
        "q/10min": round(len(q_idx)/max(dur/600, .01), 1),
        "openQ%": round(100*openq/max(len(q_idx),1)),
        "wait_s": round(sum(waits)/max(len(waits),1), 1),
        "named": named,
        "named/q": round(named/max(len(q_idx),1), 2),
        "t_wpm": round(t_words/max(talk[teacher]/60, .01)),
        "s_wpm": round(s_words/max((total_talk-talk[teacher])/60, .01)),
        "fillers": len(re.findall(FILLERS, t_text.lower())),
        "filler/w": round(1000*len(re.findall(FILLERS, t_text.lower()))/max(t_words,1), 1),
        "praise": len(re.findall(PRAISE, t_text.lower())),
        "hw": int(hw),
        "avg_cue_s": round(total_talk/max(len(cues),1), 1),
    }

rows = [r for f in glob.glob(os.path.join(ROOT, "**", "*.vtt"), recursive=True)
        if (r := analyse(f))]
order = {"excellent": 0, "good": 1, "average": 2, "weak": 3, "quality issue": 4, "demo": 9}
rows.sort(key=lambda r: (order.get(r["tier"], 8), r["file"]))

cols = ["tier","file","min","teacher","t_talk%","s_talk%","students_spoke","turns_per_student",
        "q/10min","openQ%","wait_s","named","named/q","t_wpm","filler/w","praise","hw",
        "dead%","max_gap","overlap","avg_cue_s","cues"]
import csv
out = os.path.join(os.path.dirname(__file__), "vtt_features.csv")
with open(out, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
    w.writeheader(); w.writerows(rows)

pd_rows = "\n".join(" | ".join(f"{r.get(c,'')!s:>6}" for c in cols) for r in rows)
print(" | ".join(f"{c:>6}" for c in cols))
print("-" * 160)
print(pd_rows)
print(f"\nwrote {out}")
