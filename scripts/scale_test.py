import argparse
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("model", help="path to best.pt")
ap.add_argument("source", help="folder with images")
ap.add_argument("out", help="output folder for annotated images")
ap.add_argument("--conf", type=float, default=0.15)
args = ap.parse_args()

model = YOLO(args.model)
out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
exts = (".jpg", ".jpeg", ".png")
images = sorted(p for p in Path(args.source).rglob("*") if p.suffix.lower() in exts)
print(f"Found {len(images)} images", flush=True)


def pad(img, k):
    """Put the picture in the middle of a grey canvas k times wider and taller,
    so everything in it looks k times smaller to the model."""
    h, w = img.shape[:2]
    canvas = np.full((h * k, w * k, 3), 114, np.uint8)
    y0, x0 = (h * k - h) // 2, (w * k - w) // 2
    canvas[y0:y0 + h, x0:x0 + w] = img
    return canvas


totals = {1: 0, 2: 0, 3: 0}
print(f"{'image':<32}{'original':>14}{'2x smaller':>14}{'3x smaller':>14}   (boxes / best confidence)")
for p in images:
    img = cv2.imread(str(p))
    if img is None:
        print(f"{p.name[:30]:<32}  could not read this file")
        continue
    cells = []
    for k in (1, 2, 3):
        im = img if k == 1 else pad(img, k)
        r = model.predict(im, imgsz=640, conf=args.conf, verbose=False)[0]
        n = len(r.boxes)
        best = max(r.boxes.conf.tolist()) if n else 0.0
        if n:
            totals[k] += 1
            cv2.imwrite(str(out / f"{p.stem}_x{k}.jpg"), r.plot())
        cells.append(f"{n} / {best:.2f}" if n else "-")
    print(f"{p.name[:30]:<32}{cells[0]:>14}{cells[1]:>14}{cells[2]:>14}", flush=True)

n = len(images)
print(f"\nImages with at least one box: original {totals[1]}/{n}, "
      f"2x smaller {totals[2]}/{n}, 3x smaller {totals[3]}/{n}")
print(f"Annotated pictures (only where a box was found) are in: {out}")
