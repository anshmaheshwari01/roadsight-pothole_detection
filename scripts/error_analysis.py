import random
import statistics
from pathlib import Path

import cv2
from ultralytics import YOLO

root = Path("data/RDD2022/data")
model = YOLO("outputs/training/baseline-4class/weights/best.pt")
out = Path("outputs/errors")
for sub in ("missed", "false_alarm"):
    (out / sub).mkdir(parents=True, exist_ok=True)

POTHOLE = 3       # class id of pothole in the 4-class dataset
CONF = 0.25       # minimum confidence for a prediction to count
IOU_MATCH = 0.5   # overlap needed to say a prediction matches a label


def read_gt(label_path):
    """Read labelled potholes from a YOLO label file, as corner boxes (0-1)."""
    boxes = []
    if label_path.exists():
        for line in label_path.read_text().splitlines():
            p = line.split()
            if len(p) == 5 and int(p[0]) == POTHOLE:
                xc, yc, w, h = map(float, p[1:])
                boxes.append((xc - w / 2, yc - h / 2, xc + w / 2, yc + h / 2))
    return boxes


def area(r):
    return (r[2] - r[0]) * (r[3] - r[1])


def iou(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    union = area(a) + area(b) - inter
    return inter / union if union > 0 else 0


def draw(path, gt, preds, dest):
    """Green = labelled pothole, red = model prediction with confidence."""
    img = cv2.imread(str(path))
    h, w = img.shape[:2]
    for g in gt:
        cv2.rectangle(img, (int(g[0] * w), int(g[1] * h)),
                      (int(g[2] * w), int(g[3] * h)), (0, 200, 0), 1)
    for pb, c in preds:
        x1, y1 = int(pb[0] * w), int(pb[1] * h)
        x2, y2 = int(pb[2] * w), int(pb[3] * h)
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 1)
        cv2.putText(img, f"{c:.2f}", (x1, max(y1 - 4, 10)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 1)
    cv2.imwrite(str(dest), img)


def predict_chunks(items, size=32):
    """Run the model on small chunks so memory use stays low."""
    for s in range(0, len(items), size):
        chunk = items[s:s + size]
        res = model.predict([str(p) for p, _ in chunk], imgsz=640,
                            conf=CONF, batch=16, verbose=False)
        for it, r in zip(chunk, res):
            yield it, r


images = sorted(p for p in (root / "images" / "test").rglob("*")
                if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
items = []
for p in images:
    lp = root / "labels" / p.relative_to(root / "images").with_suffix(".txt")
    items.append((p, read_gt(lp)))
print(f"Test images: {len(items)}", flush=True)

found = missed = false_alarms = total_preds = 0
found_areas, missed_areas = [], []
missed_items, fa_items = [], []

for i, ((p, gt), r) in enumerate(predict_chunks(items), 1):
    xy = r.boxes.xyxyn.tolist()
    cl = r.boxes.cls.tolist()
    cf = r.boxes.conf.tolist()
    preds = [(xy[k], cf[k]) for k in range(len(xy)) if int(cl[k]) == POTHOLE]
    total_preds += len(preds)

    img_missed = img_fa = False
    for g in gt:
        if any(iou(g, pb) >= IOU_MATCH for pb, _ in preds):
            found += 1
            found_areas.append(area(g))
        else:
            missed += 1
            missed_areas.append(area(g))
            img_missed = True
    for pb, _ in preds:
        if not any(iou(pb, g) >= IOU_MATCH for g in gt):
            false_alarms += 1
            img_fa = True
    if img_missed:
        missed_items.append((p, gt, preds))
    if img_fa:
        fa_items.append((p, gt, preds))
    if i % 1000 == 0:
        print(f"  ... {i}/{len(items)} done", flush=True)

total_gt = found + missed
print("\n--- Pothole results on the test split "
      f"(conf>={CONF}, IoU>={IOU_MATCH}) ---")
print(f"Labelled potholes: {total_gt}")
print(f"  found:  {found}  ({found / max(total_gt, 1):.1%})")
print(f"  missed: {missed}  ({missed / max(total_gt, 1):.1%})")
print(f"Predicted potholes: {total_preds}")
print(f"  false alarms (no labelled pothole matched): {false_alarms}"
      f"  ({false_alarms / max(total_preds, 1):.1%})")
if found_areas and missed_areas:
    print(f"Median box area (fraction of image): "
          f"found {statistics.median(found_areas):.4f} | "
          f"missed {statistics.median(missed_areas):.4f}")

random.seed(42)
for name, lst in (("missed", missed_items), ("false_alarm", fa_items)):
    for p, gt, preds in random.sample(lst, min(24, len(lst))):
        draw(p, gt, preds, out / name / p.name)
print("\nSaved example images to outputs/errors/missed and outputs/errors/false_alarm")
print("Green = labelled pothole, red = model prediction with confidence")