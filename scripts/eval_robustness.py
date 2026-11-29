"""
eval_robustness.py - how many REAL potholes does the model find in dark / fog, and what helps?

Uses labelled pictures (your data/clean2_test.txt: pictures the model never trained on, with
their YOLO label files). Each picture is degraded with the same simulated dark/fog as the video
experiment, then run through the model under several settings. Because the labels are real,
this gives true recall (found / labelled) and false alarms, not just "retention vs clean".

Settings you can compare (the levers that can raise the numbers without retraining):
  conf    lower confidence threshold  -> finds more, but more false alarms
  imgsz   1280 instead of 640         -> helps small / far potholes, slower
  clahe   contrast boost BEFORE the model sees the picture (helps in dark, may add false alarms)

Run from the project root (no backend needed):
  python scripts/eval_robustness.py --out outputs/robust

Result: <out>/robustness.csv and a printed table. Dark and fog are simulated.
"""
import argparse
import random
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import condition_sim as cs  # noqa: E402

DEFAULT_SETTINGS = [
    "conf=0.40,imgsz=640",                     # what the app uses now
    "conf=0.25,imgsz=640",
    "conf=0.25,imgsz=1280",
    "conf=0.25,imgsz=640,clahe=1",
    "conf=0.25,imgsz=1280,clahe=1",
]
EXTS = (".jpg", ".jpeg", ".png")


def label_file(img):
    parts = list(Path(img).parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i].lower() == "images":
            parts[i] = "labels"
            break
    return Path(*parts).with_suffix(".txt")


def read_gt(img_path, w, h):
    lp = label_file(img_path)
    out = []
    if lp.exists():
        for line in lp.read_text().splitlines():
            t = line.split()
            if len(t) == 5 and t[0] == "0":
                xc, yc, bw, bh = (float(v) for v in t[1:])
                out.append([(xc - bw / 2) * w, (yc - bh / 2) * h, (xc + bw / 2) * w, (yc + bh / 2) * h])
    return np.array(out, dtype=float).reshape(-1, 4)


def iou_matrix(a, b):
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    tl = np.maximum(a[:, None, :2], b[None, :, :2])
    br = np.minimum(a[:, None, 2:], b[None, :, 2:])
    inter = np.clip(br - tl, 0, None).prod(2)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    ab = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (aa[:, None] + ab[None, :] - inter + 1e-9)


def score_picture(pred, conf, gt, thr):
    """pred: Nx4 boxes, conf: N scores (already filtered). Returns tp, fp, fn."""
    if len(pred) == 0:
        return 0, 0, len(gt)
    order = np.argsort(-conf)
    pred = pred[order]
    m = iou_matrix(pred, gt)
    used, tp = set(), 0
    for i in range(len(pred)):
        if m.shape[1] == 0:
            break
        j = int(np.argmax(np.where([k in used for k in range(m.shape[1])], -1, m[i])))
        if j not in used and m[i, j] >= thr:
            used.add(j)
            tp += 1
    return tp, len(pred) - tp, len(gt) - tp


def parse_setting(s):
    d = dict(kv.split("=") for kv in s.split(","))
    return {"conf": float(d["conf"]), "imgsz": int(d["imgsz"]), "clahe": int(d.get("clahe", 0)), "name": s}


def load_pictures(list_path, n_pos, n_neg, seed):
    lines = [l.strip() for l in Path(list_path).read_text().splitlines() if l.strip()]
    pos, neg = [], []
    for l in lines:
        if not l.lower().endswith(EXTS) or not Path(l).exists():
            continue
        lp = label_file(l)
        has = lp.exists() and any(x.split()[:1] == ["0"] for x in lp.read_text().splitlines() if x.strip())
        (pos if has else neg).append(l)
    rng = random.Random(seed)
    rng.shuffle(pos)
    rng.shuffle(neg)
    return pos[:n_pos], neg[:n_neg]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="models/registry/runD-clean2_best.pt")
    ap.add_argument("--list", default="data/clean2_test.txt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-pos", type=int, default=300, help="pictures with potholes")
    ap.add_argument("--n-neg", type=int, default=100, help="pictures without potholes")
    ap.add_argument("--conds", nargs="+", default=["clean", "dark_light", "dark_heavy", "fog_med", "fog_dense"])
    ap.add_argument("--settings", nargs="+", default=DEFAULT_SETTINGS)
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    settings = [parse_setting(s) for s in a.settings]
    pos, neg = load_pictures(a.list, a.n_pos, a.n_neg, a.seed)
    if not pos:
        raise SystemExit(f"no labelled pictures with potholes found via {a.list}")
    print(f"{len(pos)} pictures with potholes, {len(neg)} without. conditions: {', '.join(a.conds)}")

    from ultralytics import YOLO
    model = YOLO(a.model)
    pics = [(p, True) for p in pos] + [(p, False) for p in neg]
    groups = defaultdict(list)               # (imgsz, clahe) -> settings sharing one model run
    for s in settings:
        groups[(s["imgsz"], s["clahe"])].append(s)

    rows = []
    for cond in a.conds:
        fn = cs.make_fn(cond)
        tot = {s["name"]: {"tp": 0, "fp": 0, "fn": 0, "neg_alarm": 0} for s in settings}
        for pi, (path, is_pos) in enumerate(pics, 1):
            img = cv2.imread(path)
            if img is None:
                continue
            h, w = img.shape[:2]
            gt = read_gt(path, w, h)
            deg = fn(img)
            for (imgsz, clahe), ss in groups.items():
                x = cs.apply_clahe(deg) if clahe else deg
                r = model.predict(x, imgsz=imgsz, conf=min(s["conf"] for s in ss), verbose=False)[0]
                xy = r.boxes.xyxy.cpu().numpy().reshape(-1, 4)
                cf = r.boxes.conf.cpu().numpy().reshape(-1)
                for s in ss:
                    keep = cf >= s["conf"]
                    t = tot[s["name"]]
                    if is_pos:
                        tp, fp, fnn = score_picture(xy[keep], cf[keep], gt, a.iou)
                        t["tp"] += tp
                        t["fp"] += fp
                        t["fn"] += fnn
                    else:
                        t["neg_alarm"] += int(keep.any())
            if pi % 100 == 0:
                print(f"  {cond}: {pi}/{len(pics)}", flush=True)
        for s in settings:
            t = tot[s["name"]]
            gtn = t["tp"] + t["fn"]
            rows.append({"condition": cond, "setting": s["name"],
                         "recall": t["tp"] / gtn if gtn else 0.0,
                         "precision": t["tp"] / (t["tp"] + t["fp"]) if (t["tp"] + t["fp"]) else 0.0,
                         "false_alarm_pictures_%": 100 * t["neg_alarm"] / max(len(neg), 1),
                         "labelled": gtn, "found": t["tp"], "extra_boxes": t["fp"]})

    import pandas as pd
    df = pd.DataFrame(rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "robustness.csv", index=False)
    pd.set_option("display.width", 200)
    print("\nrecall = labelled potholes found | precision = found boxes that are real | "
          "false_alarm_pictures_% = empty-road pictures that got a box")
    print(df.round(3).to_string(index=False))
    print(f"\nSaved {out / 'robustness.csv'}   (dark and fog are simulated)")


if __name__ == "__main__":
    main()
