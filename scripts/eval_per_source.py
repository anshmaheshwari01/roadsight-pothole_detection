import csv
from pathlib import Path
from collections import defaultdict
import numpy as np
from ultralytics import YOLO

ROOT = Path(r"C:\dev\roadsight-ai")
DATA = ROOT / "data" / "RDD2022Pothole"
IMG_DIR = DATA / "images" / "test"
LBL_DIR = DATA / "labels" / "test"
OUT = ROOT / "outputs" / "eval" / "step6"
OUT.mkdir(parents=True, exist_ok=True)

MODELS = {
    "runA": ROOT / "outputs/training/runA-pothole/weights/best.pt",
    "runB": ROOT / "outputs/training/runB-bharat/weights/best.pt",
}
CONF, IOU_T = 0.25, 0.5


def source_of(p):
    return p.stem.rsplit("_", 1)[0]  # India_000123 -> India, China_Drone_000001 -> China_Drone


def read_gt(img):
    f = LBL_DIR / (img.stem + ".txt")
    boxes = []
    if f.exists():
        for line in f.read_text().splitlines():
            p = line.split()
            if len(p) >= 5 and int(float(p[0])) == 0:
                x, y, w, h = map(float, p[1:5])
                boxes.append([x - w / 2, y - h / 2, x + w / 2, y + h / 2])
    return np.array(boxes).reshape(-1, 4)


def iou_matrix(a, b):
    tl = np.maximum(a[:, None, :2], b[None, :, :2])
    br = np.minimum(a[:, None, 2:], b[None, :, 2:])
    inter = np.clip(br - tl, 0, None).prod(2)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    ab = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (aa[:, None] + ab[None, :] - inter + 1e-9)


def match_stats(model, images):
    stats = defaultdict(lambda: dict(imgs=0, gt=0, tp=0, preds=0, neg_imgs=0, neg_fp_imgs=0))
    gts = {p: read_gt(p) for p in images}
    results = model.predict([str(p) for p in images], conf=CONF, imgsz=640,
                            batch=16, stream=True, verbose=False)
    for r in results:
        p = Path(r.path)
        gt = gts[p]
        pb = r.boxes.xyxyn.cpu().numpy()
        cf = r.boxes.conf.cpu().numpy()
        pb = pb[np.argsort(-cf)]
        used, tp = set(), 0
        if len(gt) and len(pb):
            ious = iou_matrix(pb, gt)
            for i in range(len(pb)):
                mask = np.array([k in used for k in range(len(gt))])
                j = int(np.argmax(np.where(mask, -1, ious[i])))
                if not mask[j] and ious[i, j] >= IOU_T:
                    used.add(j)
                    tp += 1
        for key in (source_of(p), "ALL"):
            s = stats[key]
            s["imgs"] += 1
            s["gt"] += len(gt)
            s["tp"] += tp
            s["preds"] += len(pb)
            if len(gt) == 0:
                s["neg_imgs"] += 1
                s["neg_fp_imgs"] += int(len(pb) > 0)
    return stats


def per_source_map(model, images, stats):
    groups = defaultdict(list)
    for p in images:
        groups[source_of(p)].append(p)
        groups["ALL"].append(p)
    maps = {}
    for src, imgs in groups.items():
        if stats[src]["gt"] == 0:
            continue
        lst = OUT / f"{src}_test.txt"
        lst.write_text("\n".join(p.as_posix() for p in imgs))
        yml = OUT / f"{src}.yaml"
        yml.write_text(
            f"path: {DATA.as_posix()}\ntrain: {lst.as_posix()}\nval: {lst.as_posix()}\n"
            f"names:\n  0: pothole\n"
        )
        m = model.val(data=str(yml), imgsz=640, batch=16, workers=0,
                      plots=False, verbose=False)
        maps[src] = float(m.box.map50)
    return maps


images = sorted(list(IMG_DIR.glob("*.jpg")) + list(IMG_DIR.glob("*.png")))
print(f"{len(images)} test images")
rows = []
for name, w in MODELS.items():
    model = YOLO(str(w))
    stats = match_stats(model, images)
    maps = per_source_map(model, images, stats)
    print(f"\n=== {name} (conf {CONF}, IoU {IOU_T}) ===")
    for src in sorted(stats, key=lambda k: (k == "ALL", k)):
        s = stats[src]
        if s["gt"] > 0:
            rec = s["tp"] / s["gt"]
            unm = 1 - s["tp"] / s["preds"] if s["preds"] else 0.0
            mp = maps.get(src, float("nan"))
            print(f"{src:<16} imgs {s['imgs']:>5}  GT {s['gt']:>5}  found {rec:6.1%}  "
                  f"unmatched preds {unm:6.1%}  mAP50 {mp:.3f}")
            rows.append([name, src, s["imgs"], s["gt"], s["tp"], s["preds"], rec, unm, mp])
        else:
            print(f"{src:<16} imgs {s['imgs']:>5}  no potholes labelled  "
                  f"false-alarm images {s['neg_fp_imgs']}/{s['neg_imgs']}  total preds {s['preds']}")
            rows.append([name, src, s["imgs"], 0, 0, s["preds"], "", "", ""])

with open(OUT / "per_source_results.csv", "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["model", "source", "imgs", "gt", "tp", "preds", "found", "unmatched", "map50"])
    wr.writerows(rows)
print("\nSaved:", OUT / "per_source_results.csv")