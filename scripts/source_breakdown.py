from collections import defaultdict
from pathlib import Path

from ultralytics import YOLO

root = Path("data/RDD2022/data")
model = YOLO("outputs/training/baseline-4class/weights/best.pt")

POTHOLE = 3
CONF = 0.25
IOUS = (0.5, 0.3)


def read_gt(label_path):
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


def source_of(path):
    return path.stem.rsplit("_", 1)[0]


def predict_chunks(items, size=32):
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

stats = defaultdict(lambda: {"images": 0, "gt": 0, "preds": 0,
                             "found": {t: 0 for t in IOUS},
                             "fa": {t: 0 for t in IOUS}})

for i, ((p, gt), r) in enumerate(predict_chunks(items), 1):
    xy = r.boxes.xyxyn.tolist()
    cl = r.boxes.cls.tolist()
    preds = [xy[k] for k in range(len(xy)) if int(cl[k]) == POTHOLE]
    s = stats[source_of(p)]
    s["images"] += 1
    s["gt"] += len(gt)
    s["preds"] += len(preds)
    for t in IOUS:
        s["found"][t] += sum(1 for g in gt if any(iou(g, pb) >= t for pb in preds))
        s["fa"][t] += sum(1 for pb in preds if not any(iou(pb, g) >= t for g in gt))
    if i % 1000 == 0:
        print(f"  ... {i}/{len(items)} done", flush=True)


def pct(a, b):
    return f"{100 * a / b:.1f}" if b else "-"


header = (f"{'source':<16}{'images':>7}{'labelled':>9}{'found%@.5':>10}"
          f"{'found%@.3':>10}{'preds':>7}{'falseAl%@.5':>12}{'falseAl%@.3':>12}")
print("\nPothole results by source (test split, conf>=%.2f)" % CONF)
print(header)
print("-" * len(header))

total = {"images": 0, "gt": 0, "preds": 0,
         "found": {t: 0 for t in IOUS}, "fa": {t: 0 for t in IOUS}}
for src, s in sorted(stats.items(), key=lambda kv: -kv[1]["gt"]):
    print(f"{src:<16}{s['images']:>7}{s['gt']:>9}"
          f"{pct(s['found'][0.5], s['gt']):>10}{pct(s['found'][0.3], s['gt']):>10}"
          f"{s['preds']:>7}{pct(s['fa'][0.5], s['preds']):>12}"
          f"{pct(s['fa'][0.3], s['preds']):>12}")
    for k in ("images", "gt", "preds"):
        total[k] += s[k]
    for t in IOUS:
        total["found"][t] += s["found"][t]
        total["fa"][t] += s["fa"][t]

print("-" * len(header))
print(f"{'ALL':<16}{total['images']:>7}{total['gt']:>9}"
      f"{pct(total['found'][0.5], total['gt']):>10}"
      f"{pct(total['found'][0.3], total['gt']):>10}"
      f"{total['preds']:>7}{pct(total['fa'][0.5], total['preds']):>12}"
      f"{pct(total['fa'][0.3], total['preds']):>12}")