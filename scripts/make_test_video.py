import argparse
from collections import defaultdict
from pathlib import Path

import cv2

ap = argparse.ArgumentParser()
ap.add_argument("source", help="folder with frames, searched recursively")
ap.add_argument("out", help="output mp4 path")
ap.add_argument("--clip", default=None, help="clip name; default is the clip with most frames")
ap.add_argument("--fps", type=int, default=5)
args = ap.parse_args()

src = Path(args.source)
exts = (".jpg", ".jpeg", ".png")
clips = defaultdict(list)
for p in sorted(src.rglob("*")):
    if p.suffix.lower() in exts:
        name, _, num = p.stem.rpartition("_")
        if not name:
            name, num = p.stem, ""
        order = int(num) if num.isdigit() else 0
        clips[name].append((order, p.name, p))

if not clips:
    raise SystemExit("No images found in the source folder.")

clip = args.clip or max(clips, key=lambda k: len(clips[k]))
frames = sorted(clips[clip])
print(f"Clip: {clip}", flush=True)
print(f"Frames: {len(frames)}", flush=True)

first = cv2.imread(str(frames[0][2]))
h, w = first.shape[:2]
out = Path(args.out)
out.parent.mkdir(parents=True, exist_ok=True)
writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), args.fps, (w, h))
for _, _, p in frames:
    img = cv2.imread(str(p))
    if img is None:
        continue
    if img.shape[:2] != (h, w):
        img = cv2.resize(img, (w, h))
    writer.write(img)
writer.release()
print(f"Saved: {out}")
