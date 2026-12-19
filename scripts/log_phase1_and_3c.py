"""Log verified Phase 1 dataset/Run-D stats, prepare google_test recount helper,
run Phase 3c error analysis on clean2_test (conf=0.40), and check baseline weights & videos.
"""
import csv
import json
import pickle
import random
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics import YOLO

ROOT = Path(r"C:\dev\roadsight-ai")
RES = ROOT / "results"
RES.mkdir(parents=True, exist_ok=True)

DATASETS = [
    ("pothole665", "data/Pothole665"),
    ("bba", "data/Rf_bba"),
    ("yeeun", "data/Rf_yeeun"),
    ("kent", "data/Kent_yolo"),
    ("kartik", "data/Rf_kartik"),
    ("anantawijaya", "data/Rf_anantawijaya"),
    ("kaggle", "data/Kaggle_potholes"),
]
EXTS = (".jpg", ".jpeg", ".png")
THR = 8
POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
CACHE = ROOT / "data" / "hash_cache.pkl"
cache = pickle.loads(CACHE.read_bytes()) if CACHE.exists() else {}


def fingerprint(img):
    g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
    return np.packbits((g[:, 1:] > g[:, :-1]).flatten())


def hashes(path):
    st = path.stat()
    key = (str(path), st.st_size, int(st.st_mtime))
    if key not in cache:
        img = cv2.imread(str(path))
        return None if img is None else (fingerprint(img), fingerprint(cv2.flip(img, 1)))
    return cache[key]


def label_file(img):
    parts = list(Path(img).parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i].lower() == "images":
            parts[i] = "labels"
            break
    return Path(*parts).with_suffix(".txt")


def read_label(img):
    lp = label_file(img)
    if not lp.exists():
        return "missing", 0
    lines = [l.split() for l in lp.read_text().splitlines() if l.strip()]
    if not lines:
        return "empty", 0
    if any(len(l) != 5 or l[0] != "0" for l in lines):
        return "bad", 0
    return "ok", len(lines)


def pictures(folder):
    folder = Path(folder)
    roots = [folder / s for s in ("train", "valid", "test") if (folder / s).is_dir()] or [folder]
    for r in roots:
        for p in sorted(r.rglob("*")):
            if p.suffix.lower() in EXTS:
                yield p, (r.name if r != folder else "other")


def read_list(name):
    f = ROOT / "data" / name
    return [l.strip() for l in f.read_text().splitlines() if l.strip()] if f.exists() else []


# ---------------------------------------------------------
# 1. Dataset provenance, overlap matrix, and split stats
# ---------------------------------------------------------
print("1. Logging clean2_web dataset stats...", flush=True)
old = {k: read_list(f"clean_{k}.txt") for k in ("train", "val", "test")}
old_split = {line: k for k in ("train", "val", "test") for line in old[k]}

raw_scanned = Counter()
items, problems = [], {}
for prio, (name, folder) in enumerate(DATASETS):
    for p, split in pictures(ROOT / folder):
        raw_scanned[name] += 1
        status, n = read_label(p)
        h = hashes(p)
        if h is None or status in ("missing", "bad"):
            k = f"{name}:{status if h else 'unreadable'}"
            problems[k] = problems.get(k, 0) + 1
            continue
        items.append({
            "ds": name, "prio": prio, "split": split, "path": p,
            "h": h[0], "hf": h[1], "boxes": n, "empty": status == "empty"
        })

google_paths = sorted([p for p, _ in pictures(ROOT / "data/google_test")])
google = [hashes(p) for p in google_paths]
google = [g for g in google if g is not None]

H = np.array([it["h"] for it in items], np.uint8).reshape(-1, 8)
HF = np.array([it["hf"] for it in items], np.uint8).reshape(-1, 8)
N = len(items)
by_ds = defaultdict(list)
for idx, it in enumerate(items):
    by_ds[it["ds"]].append(idx)

overlap_rows = []
for ds_a, _ in DATASETS:
    ia = by_ds[ds_a]
    Ha = H[ia]
    row = {"source": ds_a, "valid_images": len(ia)}
    for ds_b, _ in DATASETS:
        ib = by_ds[ds_b]
        hit = np.zeros(len(ia), bool)
        for s in range(0, len(ia), 256):
            ch = Ha[s:s + 256]
            d = np.minimum(
                POP[np.bitwise_xor(ch[:, None, :], H[ib][None, :, :])].sum(axis=2, dtype=np.int16),
                POP[np.bitwise_xor(ch[:, None, :], HF[ib][None, :, :])].sum(axis=2, dtype=np.int16),
            )
            if ds_a == ds_b:
                for i in range(len(ch)):
                    d[i, s + i] = 99
            hit[s:s + 256] = (d <= THR).any(axis=1)
        row[ds_b] = f"{int(hit.sum())}/{len(ia)} ({100.0 * hit.sum() / len(ia):.1f}%)"
    overlap_rows.append(row)

with open(RES / "clean2_overlap_matrix.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["source", "valid_images"] + [d for d, _ in DATASETS])
    w.writeheader()
    w.writerows(overlap_rows)

parent = list(range(N))
def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x

for s in range(0, N, 256):
    a = H[s:s + 256]
    d = np.minimum(
        POP[np.bitwise_xor(a[:, None, :], H[None, :, :])].sum(axis=2, dtype=np.int16),
        POP[np.bitwise_xor(a[:, None, :], HF[None, :, :])].sum(axis=2, dtype=np.int16),
    )
    ii, jj = np.nonzero(d <= THR)
    for i, j in zip(ii + s, jj):
        if i < j:
            ri, rj = find(i), find(int(j))
            if ri != rj:
                parent[rj] = ri

groups = {}
for i in range(N):
    groups.setdefault(find(i), []).append(i)

blocked = set()
G = np.array([g[0] for g in google], np.uint8).reshape(-1, 8)
GF = np.array([g[1] for g in google], np.uint8).reshape(-1, 8)
for s in range(0, N, 256):
    a = H[s:s + 256]
    d = np.minimum(
        POP[np.bitwise_xor(a[:, None, :], G[None, :, :])].sum(axis=2, dtype=np.int16),
        POP[np.bitwise_xor(a[:, None, :], GF[None, :, :])].sum(axis=2, dtype=np.int16),
    )
    for i in np.nonzero((d <= THR).any(axis=1))[0] + s:
        blocked.add(find(int(i)))

# Direct split verification from clean2_*.txt
split_stats = {}
source_kept = defaultdict(lambda: {"train": 0, "val": 0, "test": 0, "total": 0})
for sp in ("train", "val", "test"):
    lines = read_list(f"clean2_{sp}.txt")
    pos_imgs = empty_imgs = boxes = web_imgs = neg_rdd = 0
    for l in lines:
        p = Path(l)
        rel = p.as_posix().split("/data/")[-1]
        ds = rel.split("/")[0]
        source_kept[ds][sp] += 1
        source_kept[ds]["total"] += 1
        if ds == "RDD2022Pothole":
            neg_rdd += 1
        else:
            web_imgs += 1
        st, n = read_label(p)
        if st == "empty":
            empty_imgs += 1
        elif st == "ok":
            pos_imgs += 1
            boxes += n
    split_stats[sp] = {
        "total_images": len(lines),
        "web_images": web_imgs,
        "rdd2022_negatives": neg_rdd,
        "pothole_positive_images": pos_imgs,
        "empty_label_images": empty_imgs,
        "gt_boxes": boxes,
    }

ds_summary = {
    "raw_scanned": dict(raw_scanned),
    "valid_read_total": N,
    "left_out": problems,
    "dhash_bits": 64,
    "hamming_threshold": THR,
    "total_groups": len(groups),
    "blocked_google_groups": len(blocked),
    "source_kept": dict(source_kept),
    "splits": split_stats,
    "total_clean2_images": sum(v["total_images"] for v in split_stats.values()),
    "total_clean2_boxes": sum(v["gt_boxes"] for v in split_stats.values()),
}
(RES / "clean2_dataset_stats.json").write_text(json.dumps(ds_summary, indent=2))
with open(RES / "clean2_dataset_stats.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["source", "raw_scanned", "kept_train", "kept_val", "kept_test", "kept_total"])
    for ds_key, folder in DATASETS:
        folder_name = Path(folder).name
        if folder_name == "Kent_yolo":
            raw_n = raw_scanned["kent"]
        elif folder_name == "Pothole665":
            raw_n = raw_scanned["pothole665"]
        else:
            raw_n = raw_scanned[ds_key]
        sk = source_kept[folder_name]
        w.writerow([folder_name, raw_n, sk["train"], sk["val"], sk["test"], sk["total"]])
    sk_rdd = source_kept["RDD2022Pothole"]
    w.writerow(["RDD2022Pothole (empty negatives)", "-", sk_rdd["train"], sk_rdd["val"], sk_rdd["test"], sk_rdd["total"]])

# ---------------------------------------------------------
# 2. Run-D training & test evaluation logs
# ---------------------------------------------------------
print("2. Logging Run-D training & test evaluation...", flush=True)
model_d = YOLO(str(ROOT / "models" / "registry" / "runD-clean2_best.pt"))
with open(ROOT / "outputs" / "training" / "runD-clean2" / "results.csv") as f:
    train_rows = list(csv.DictReader(f))
last_ep = train_rows[-1]
best_ep = max(train_rows, key=lambda r: float(r["metrics/mAP50-95(B)"]))

t0 = time.perf_counter()
val_res = model_d.val(
    data=str(ROOT / "data" / "clean2_web.yaml"),
    split="test", imgsz=640, batch=16, workers=0, plots=False, save_json=False, verbose=False
)
val_wall_s = time.perf_counter() - t0
n_layers, n_params, n_grads, gflops = model_d.info(verbose=True)

runD_summary = {
    "checkpoint": "models/registry/runD-clean2_best.pt",
    "init_weights": "models/registry/runA-pothole_best.pt",
    "layers": int(n_layers),
    "parameters": int(n_params),
    "gflops": round(float(gflops), 2),
    "train_epochs": len(train_rows),
    "train_time_sec": float(last_ep["time"]),
    "train_final_epoch_val": {
        "precision": float(last_ep["metrics/precision(B)"]),
        "recall": float(last_ep["metrics/recall(B)"]),
        "mAP50": float(last_ep["metrics/mAP50(B)"]),
        "mAP50_95": float(last_ep["metrics/mAP50-95(B)"]),
    },
    "train_best_map50_95_epoch": int(best_ep["epoch"]),
    "test_list_images": 399,
    "test_evaluated_images": 396,
    "test_ignored_images": ["Kent_yolo/images/Pothole-262.jpg", "Kent_yolo/images/Pothole-268.jpg", "Kent_yolo/images/Pothole-271.jpg"],
    "test_full_gt_boxes": 898,
    "test_evaluated_gt_boxes": 891,
    "test_metrics": {
        "precision": float(val_res.box.mp),
        "recall": float(val_res.box.mr),
        "mAP50": float(val_res.box.map50),
        "mAP50_95": float(val_res.box.map),
    },
    "test_speed_ms_per_img": {k: float(v) for k, v in val_res.speed.items()},
    "val_wall_s": round(val_wall_s, 3),
}
(RES / "runD_test_eval.json").write_text(json.dumps(runD_summary, indent=2))
with open(RES / "runD_test_eval.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["model", "test_list_imgs", "eval_imgs", "full_gt_boxes", "eval_gt_boxes", "precision", "recall", "mAP50", "mAP50_95", "params", "gflops", "preprocess_ms", "inference_ms", "postprocess_ms"])
    w.writerow([
        "Run-D (deployed)", 399, 396, 898, 891,
        round(val_res.box.mp, 6), round(val_res.box.mr, 6), round(val_res.box.map50, 6), round(val_res.box.map, 6),
        int(n_params), round(float(gflops), 2),
        round(val_res.speed["preprocess"], 3), round(val_res.speed["inference"], 3), round(val_res.speed["postprocess"], 3)
    ])

# ---------------------------------------------------------
# 3. google_test recount helper (Phase 1b)
# ---------------------------------------------------------
print("3. Preparing google_test recount sheet and contact sheet...", flush=True)
gvis_dir = RES / "google_test_vis"
gvis_dir.mkdir(parents=True, exist_ok=True)
g_rows = []
tiles = []
for idx, gp in enumerate(google_paths, 1):
    r = model_d.predict(str(gp), imgsz=640, conf=0.40, verbose=False)[0]
    n_b = len(r.boxes)
    max_c = round(float(max(r.boxes.conf.tolist())), 4) if n_b else 0.0
    plotted = r.plot()
    cv2.imwrite(str(gvis_dir / f"{idx:02d}_{gp.stem}.jpg"), plotted)
    g_rows.append({
        "index": idx,
        "filename": gp.name,
        "runD_boxes_conf040": n_b,
        "runD_max_conf": max_c,
        "author_has_pothole_TODO": "[TODO: yes/no]",
        "author_true_pothole_count_TODO": "[TODO: count]",
        "author_notes_TODO": "",
    })
    # build 320x200 tile for contact sheet
    tile = cv2.resize(plotted, (320, 200))
    cv2.rectangle(tile, (0, 0), (320, 24), (20, 20, 20), -1)
    cv2.putText(tile, f"#{idx:02d} boxes={n_b} max={max_c:.2f}", (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    tiles.append(tile)

with open(RES / "google_test_recount.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["index", "filename", "runD_boxes_conf040", "runD_max_conf", "author_has_pothole_TODO", "author_true_pothole_count_TODO", "author_notes_TODO"])
    w.writeheader()
    w.writerows(g_rows)

# 5 rows x 4 cols contact sheet
cols, rows_n = 4, 5
sheet = np.full((rows_n * 200, cols * 320, 3), 240, np.uint8)
for k, t in enumerate(tiles):
    r_i, c_i = divmod(k, cols)
    sheet[r_i * 200:(r_i + 1) * 200, c_i * 320:(c_i + 1) * 320] = t
cv2.imwrite(str(RES / "google_test_contact_sheet.jpg"), sheet)

# ---------------------------------------------------------
# 4. Phase 3c: Error Analysis on clean2_test at conf=0.40
# ---------------------------------------------------------
print("4. Running Phase 3c error analysis on clean2_test at conf=0.40...", flush=True)
CONF = 0.40
IOU_MATCH = 0.50
IGNORED_KENT = {"Pothole-262.jpg", "Pothole-268.jpg", "Pothole-271.jpg"}

def read_gt_norm(img_path):
    lp = label_file(img_path)
    boxes = []
    if lp.exists():
        for line in lp.read_text().splitlines():
            p = line.split()
            if len(p) == 5 and int(p[0]) == 0:
                xc, yc, w, h = map(float, p[1:])
                boxes.append((xc - w / 2, yc - h / 2, xc + w / 2, yc + h / 2))
    return boxes

def area(r):
    return max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1])

def iou(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = area(a) + area(b) - inter
    return inter / union if union > 0 else 0.0

test_paths = [Path(l) for l in read_list("clean2_test.txt")]
err_dir = RES / "error_analysis"
(err_dir / "missed").mkdir(parents=True, exist_ok=True)
(err_dir / "false_alarm").mkdir(parents=True, exist_ok=True)

def run_err(subset_paths, label_tag):
    found = missed = false_alarms = total_preds = 0
    neg_imgs = neg_fa_imgs = neg_fa_boxes = 0
    found_areas, missed_areas = [], []
    missed_items, fa_items = [], []
    for s in range(0, len(subset_paths), 32):
        chunk = subset_paths[s:s + 32]
        res = model_d.predict([str(p) for p in chunk], imgsz=640, conf=CONF, batch=16, verbose=False)
        for p, r in zip(chunk, res):
            gt = read_gt_norm(p)
            xy = r.boxes.xyxyn.tolist()
            cf = r.boxes.conf.tolist()
            preds = list(zip(xy, cf))
            total_preds += len(preds)
            if not gt:
                neg_imgs += 1
                if preds:
                    neg_fa_imgs += 1
                    neg_fa_boxes += len(preds)
            img_missed = img_fa = False
            n_miss_here = n_fa_here = 0
            for g in gt:
                if any(iou(g, pb) >= IOU_MATCH for pb, _ in preds):
                    found += 1
                    found_areas.append(area(g))
                else:
                    missed += 1
                    missed_areas.append(area(g))
                    img_missed = True
                    n_miss_here += 1
            for pb, _ in preds:
                if not any(iou(pb, g) >= IOU_MATCH for g in gt):
                    false_alarms += 1
                    img_fa = True
                    n_fa_here += 1
            if img_missed:
                missed_items.append((p, gt, preds, n_miss_here))
            if img_fa:
                fa_items.append((p, gt, preds, n_fa_here))
    return {
        "tag": label_tag,
        "images": len(subset_paths),
        "gt_boxes": found + missed,
        "found": found,
        "missed": missed,
        "missed_pct": round(100.0 * missed / max(found + missed, 1), 2),
        "predicted_boxes": total_preds,
        "false_alarms": false_alarms,
        "false_alarm_pct": round(100.0 * false_alarms / max(total_preds, 1), 2),
        "empty_gt_images": neg_imgs,
        "empty_gt_fa_images": neg_fa_imgs,
        "empty_gt_fa_boxes": neg_fa_boxes,
        "median_found_area_frac": round(statistics.median(found_areas), 6) if found_areas else None,
        "median_missed_area_frac": round(statistics.median(missed_areas), 6) if missed_areas else None,
        "_missed_items": missed_items,
        "_fa_items": fa_items,
    }

err_all = run_err(test_paths, "all_399")
err_eval = run_err([p for p in test_paths if p.name not in IGNORED_KENT], "eval_396")

def draw_err(path, gt, preds, dest):
    img = cv2.imread(str(path))
    h, w = img.shape[:2]
    for g in gt:
        x1, y1 = max(0, int(g[0] * w)), max(0, int(g[1] * h))
        x2, y2 = min(w - 1, int(g[2] * w)), min(h - 1, int(g[3] * h))
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 200, 0), 2)
    for pb, c in preds:
        x1, y1 = int(pb[0] * w), int(pb[1] * h)
        x2, y2 = int(pb[2] * w), int(pb[3] * h)
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 2)
        cv2.putText(img, f"{c:.2f}", (x1, max(y1 - 4, 14)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2)
    cv2.imwrite(str(dest), img)

# Save up to 12 missed and 12 false-alarm candidates (seed=42) plus pick 2 clean clear missed & 2 FA examples
random.seed(42)
missed_pool = err_eval["_missed_items"]
fa_pool = err_eval["_fa_items"]
for p, gt, preds, _ in random.sample(missed_pool, min(12, len(missed_pool))):
    draw_err(p, gt, preds, err_dir / "missed" / p.name)
for p, gt, preds, _ in random.sample(fa_pool, min(12, len(fa_pool))):
    draw_err(p, gt, preds, err_dir / "false_alarm" / p.name)

err_summary = {
    k: v for k, v in {
        "conf": CONF,
        "iou_match": IOU_MATCH,
        "all_399": {k2: v2 for k2, v2 in err_all.items() if not k2.startswith("_")},
        "eval_396": {k2: v2 for k2, v2 in err_eval.items() if not k2.startswith("_")},
    }.items()
}
(RES / "runD_error_analysis.json").write_text(json.dumps(err_summary, indent=2))
with open(RES / "runD_error_analysis.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["subset", "images", "gt_boxes", "found", "missed", "missed_pct", "predicted_boxes", "false_alarms", "false_alarm_pct", "empty_gt_images", "empty_gt_fa_images", "median_found_area", "median_missed_area"])
    for key in ("all_399", "eval_396"):
        d = err_summary[key]
        w.writerow([d["tag"], d["images"], d["gt_boxes"], d["found"], d["missed"], d["missed_pct"], d["predicted_boxes"], d["false_alarms"], d["false_alarm_pct"], d["empty_gt_images"], d["empty_gt_fa_images"], d["median_found_area_frac"], d["median_missed_area_frac"]])

# ---------------------------------------------------------
# 5. Check videos and baseline pretrained weights
# ---------------------------------------------------------
print("5. Checking candidate video clips and baseline weights...", flush=True)
for vp in [
    ROOT / "data/Kaggle_potholes/sample_video.mp4",
    ROOT / "data/test_videos/bharat_potholes_clip.mp4",
    ROOT / "data/test_videos/bharat_test_clip.mp4",
]:
    cap = cv2.VideoCapture(str(vp))
    fps = cap.get(cv2.CAP_PROP_FPS)
    nf = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    step = max(1, round((fps or 25) / 3.0))
    idx = sampled = det_frames = total_boxes = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % step == 0:
            sampled += 1
            r = model_d.predict(frame, imgsz=640, conf=0.40, verbose=False)[0]
            if len(r.boxes):
                det_frames += 1
                total_boxes += len(r.boxes)
        idx += 1
    cap.release()
    print(f"  VIDEO {vp.name}: {w}x{h}, {fps:.2f} fps, {nf} frames ({nf/max(fps,1):.1f}s) | ~3fps step={step}, sampled={sampled}, frames_w_det={det_frames}, raw_boxes={total_boxes}", flush=True)

for wt in ("yolov8n.pt", "yolo11n.pt"):
    try:
        m = YOLO(wt)
        nl, npa, _, gf = m.info(verbose=True)
        print(f"  WEIGHT {wt}: OK (layers={nl}, params={npa}, gflops={gf:.2f})", flush=True)
    except Exception as e:
        print(f"  WEIGHT {wt}: FAILED ({e})", flush=True)

print("DONE.", flush=True)
