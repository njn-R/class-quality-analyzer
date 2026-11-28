"""Throwaway: does any VTT feature separate the tiers? + per-video luma/black-frame stats."""
import os, glob, csv, re, subprocess, json, statistics as st
from collections import defaultdict

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..", "class recordings_")

# ---------- 1. VTT feature separation ----------
rows = list(csv.DictReader(open(os.path.join(HERE, "vtt_features.csv"), encoding="utf-8")))
TRUST = {  # transcripts we believe (drop the corrupted ones)
    "B435 intermediate Part": False,   # 11-min gap, 5.5 cues/min -> captioner dropout
}
num = lambda v: float(v) if re.fullmatch(r"-?\d+(\.\d+)?", str(v)) else 0.0
for r in rows:
    r["cues/min"] = num(r["cues"]) / max(num(r["min"]), 1)
    r["turns_per_stu_10m"] = num(r["turns_per_student"]) / max(num(r["min"])/10, .5)
    r["ok"] = TRUST.get(r["file"], True)

feats = ["s_talk%","t_talk%","cues/min","turns_per_stu_10m","q/10min","openQ%","wait_s",
         "named/q","t_wpm","filler/w","praise","dead%","max_gap","avg_cue_s"]
tiers = ["excellent","good","average","weak","quality issue"]

print("=== tier means (median; n=2 per tier, so treat as anecdote) ===")
print(f"{'feature':<20}" + "".join(f"{t[:9]:>11}" for t in tiers) + "   shape")
for f in feats:
    med = {t: st.median([num(r[f]) for r in rows if r["tier"]==t and r["ok"]]) for t in tiers}
    vals = [med[t] for t in tiers[:4]]           # quality-issue is a different axis
    mono = all(vals[i] >= vals[i+1] for i in range(3)) or all(vals[i] <= vals[i+1] for i in range(3))
    print(f"{f:<20}" + "".join(f"{med[t]:>11.1f}" for t in tiers) + ("   monotone" if mono else ""))

# ---------- 2. per-video luma / black frames / scene changes ----------
print("\n=== video probe (keyframe sample, full duration) ===")
print(f"{'file':<40}{'luma_med':>9}{'dark%':>8}{'black%':>8}{'scenes':>8}")
for f in sorted(glob.glob(os.path.join(ROOT, "**", "*.mp4"), recursive=True)):
    cmd = ["ffmpeg","-v","error","-skip_frame","nokey","-i",f,
           "-vf","scale=320:-2,signalstats,metadata=print:file=-","-an","-f","null","-"]
    out = subprocess.run(cmd, capture_output=True, text=True, errors="ignore").stdout
    y = [float(m) for m in re.findall(r"lavfi\.signalstats\.YAVG=([\d.]+)", out)]
    if not y:
        print(f"{os.path.basename(f)[:39]:<40}{'n/a':>9}")
        continue
    dark  = 100*sum(1 for v in y if v < 40)/len(y)
    black = 100*sum(1 for v in y if v < 16)/len(y)
    # scene changes between sampled frames
    sc = sum(1 for a,b in zip(y,y[1:]) if abs(b-a) > 18)
    print(f"{os.path.basename(f)[:39]:<40}{st.median(y):>9.1f}{dark:>8.1f}{black:>8.1f}{sc:>8}")
