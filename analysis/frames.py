"""Throwaway: 1 frame per recording -> downscaled contact sheet. Deleted after inspection."""
import os, glob, subprocess, json
from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(__file__), "..", "class recordings_")
OUT  = os.path.dirname(__file__)
TMP  = os.path.join(OUT, "_frames"); os.makedirs(TMP, exist_ok=True)

def dur(p):
    r = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p],
                       capture_output=True, text=True)
    return float(r.stdout.strip())

files = sorted(glob.glob(os.path.join(ROOT,"**","*.mp4"), recursive=True))
W, H = 400, 225
tiles = []
for f in files:
    d = dur(f)
    label = os.path.relpath(f, ROOT).replace("\\","/").replace(".mp4","")[:34]
    for frac, tag in ((0.5, ""),):
        t = max(30, d*frac)
        img = os.path.join(TMP, f"{abs(hash(f))}_{int(frac*100)}.jpg")
        subprocess.run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",f,
                        "-frames:v","1","-vf",f"scale={W}:{H}","-q:v","4",img])
        if os.path.exists(img):
            im = Image.open(img).convert("RGB")
            dr = ImageDraw.Draw(im)
            dr.rectangle([0,0,W,16], fill=(0,0,0))
            dr.text((4,3), f"{label} @{int(t/60)}min", fill=(255,255,255))
            tiles.append(im)

cols = 3; rows = (len(tiles)+cols-1)//cols
sheet = Image.new("RGB", (cols*W, rows*H), (20,20,20))
for i, im in enumerate(tiles):
    sheet.paste(im, ((i%cols)*W, (i//cols)*H))
p = os.path.join(TMP, "sheet.jpg")
sheet.save(p, quality=82)
print(p, sheet.size, len(tiles))
