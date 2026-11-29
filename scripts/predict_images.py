import argparse
import random
from pathlib import Path

import cv2
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("model", help="path to best.pt")
ap.add_argument("source", help="folder with images, searched recursively")
ap.add_argument("out", help="output folder for annotated images")
ap.add_argument("--pattern", default="*", help="file name pattern, e.g. India_*")
ap.add_argument("--n", type=int, default=24, help="how many random images")
ap.add_argument("--conf", type=float, default=0.25)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--labelled-only", action="store_true",
                help="only images that have at least one labelled pothole; "
                     "the labels are drawn in GREEN, the model boxes in the model colour")
args = ap.parse_args()

src = Path(args.source)
out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)


def label_path(img_path):
    parts = list(img_path.parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i].lower() == "images":
            parts[i] = "labels"
            break
    return Path(*parts).with_suffix(".txt")


def read_labels(img_path):
    lp = label_path(img_path)
    boxes = []
    if lp.exists():
        for line in lp.read_text().splitlines():
            p = line.split()
            if len(p) == 5:
                xc, yc, w, h = map(float, p[1:])
                boxes.append((xc, yc, w, h))
    return boxes


exts = (".jpg", ".jpeg", ".png")
images = sorted(p for p in src.rglob(args.pattern) if p.suffix.lower() in exts)
print(f"Found {len(images)} images matching '{args.pattern}' in {src}", flush=True)
if args.labelled_only:
    images = [p for p in images if read_labels(p)]
    print(f"Of these, {len(images)} have at least one labelled pothole", flush=True)
if not images:
    raise SystemExit("No images found. Check the folder, the pattern and the labels.")

random.Random(args.seed).shuffle(images)
chosen = images[: args.n]

model = YOLO(args.model)
total_boxes = 0
total_labels = 0
for i, p in enumerate(chosen, 1):
    r = model.predict(str(p), imgsz=640, conf=args.conf, verbose=False)[0]
    total_boxes += len(r.boxes)
    img = r.plot()
    note = ""
    if args.labelled_only:
        h, w = img.shape[:2]
        gt = read_labels(p)
        total_labels += len(gt)
        for xc, yc, bw, bh in gt:
            x1, y1 = int((xc - bw / 2) * w), int((yc - bh / 2) * h)
            x2, y2 = int((xc + bw / 2) * w), int((yc + bh / 2) * h)
            cv2.rectangle(img, (x1, y1), (x2, y2), (0, 200, 0), 2)
        note = f", {len(gt)} labelled"
    cv2.imwrite(str(out / p.name), img)
    print(f"  {i}/{len(chosen)} {p.name}: {len(r.boxes)} model boxes{note}", flush=True)

print(f"\nDone. {len(chosen)} images, {total_boxes} model boxes in total.")
if args.labelled_only:
    print(f"Labelled potholes in these images: {total_labels}")
print(f"Annotated images saved in: {out}")
