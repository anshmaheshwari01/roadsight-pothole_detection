"""Phase 3d (optional leakage experiment, approved by author):
Compare YOLO26n (weights/yolo26n.pt, COCO init, seed=0) trained for 40 epochs with identical
hyperparameters (imgsz=640, batch=16, AdamW lr0=5e-4, lrf=0.1, warmup_epochs=1, close_mosaic=10, workers=2) on:
  1) split_image_level: 80:10:10 split at the IMAGE level across the full valid web pool (Google-blocked groups excluded),
     plus the same 1,000 / 150 / 100 RDD2022 empty-road negatives.
  2) split_group_level: 80:10:10 split at the 64-bit dHash GROUP level across the exact same full valid web pool,
     plus the same 1,000 / 150 / 100 RDD2022 empty-road negatives (all group members stay in their group's split).
Also reports the train-vs-test near-copy leakage rate (Hamming <= 8 with flip check) and mAP@50 / mAP@50-95
for each split on its own test set, alongside the deduplicated clean2_web reference (keep-one-per-group).
"""
import csv
import gc
import json
import pickle
import random
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import torch
from ultralytics import YOLO

ROOT = Path(r"C:\dev\roadsight-ai")
RES = ROOT / "results"
RES.mkdir(parents=True, exist_ok=True)
LEAK_DIR = RES / "leakage_experiment"
LEAK_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = RES / "phase3d_leakage.log"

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


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def fingerprint(img):
    g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
    return np.packbits((g[:, 1:] > g[:, :-1]).flatten())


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
                yield p


def build_splits():
    log("Building image-level and group-level splits from the 7-dataset pool...")
    cache = pickle.loads(CACHE.read_bytes()) if CACHE.exists() else {}

    def hashes(path):
        st = path.stat()
        key = (str(path), st.st_size, int(st.st_mtime))
        if key not in cache:
            img = cv2.imread(str(path))
            return None if img is None else (fingerprint(img), fingerprint(cv2.flip(img, 1)))
        return cache[key]

    items = []
    for name, folder in DATASETS:
        for p in pictures(ROOT / folder):
            status, _ = read_label(p)
            h = hashes(p)
            if h is None or status in ("missing", "bad"):
                continue
            items.append({"ds": name, "path": p, "h": h[0], "hf": h[1]})

    google = [hashes(p) for p in pictures(ROOT / "data/google_test")]
    google = [g for g in google if g is not None]

    H = np.array([it["h"] for it in items], np.uint8).reshape(-1, 8)
    HF = np.array([it["hf"] for it in items], np.uint8).reshape(-1, 8)
    N = len(items)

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

    valid_groups = [members for root_id, members in sorted(groups.items()) if root_id not in blocked]
    pool_indices = [i for members in valid_groups for i in members]
    log(f"Full valid non-Google pool: {len(pool_indices)} images across {len(valid_groups)} groups (blocked={len(blocked)} groups).")

    # Same RDD2022 empty-road negatives as clean2_web
    neg = {}
    for sp in ("train", "val", "test"):
        lines = (ROOT / "data" / f"clean2_{sp}.txt").read_text().splitlines()
        neg[sp] = [l.strip() for l in lines if "RDD2022Pothole" in l]

    rng = random.Random(0)
    # 1) Image-level split 80:10:10
    img_pool = list(pool_indices)
    rng.shuffle(img_pool)
    c1, c2 = int(0.8 * len(img_pool)), int(0.9 * len(img_pool))
    img_split = {"train": img_pool[:c1], "val": img_pool[c1:c2], "test": img_pool[c2:]}

    # 2) Group-level split 80:10:10 (all members of each group stay together)
    grp_list = [list(m) for m in valid_groups]
    rng2 = random.Random(0)
    rng2.shuffle(grp_list)
    g1, g2 = int(0.8 * len(grp_list)), int(0.9 * len(grp_list))
    grp_split = {
        "train": [i for m in grp_list[:g1] for i in m],
        "val": [i for m in grp_list[g1:g2] for i in m],
        "test": [i for m in grp_list[g2:] for i in m],
    }

    def test_leakage_rate(split_dict):
        te = split_dict["test"]
        tr = split_dict["train"]
        H_te = H[te]
        H_tr, HF_tr = H[tr], HF[tr]
        leaked = 0
        for s in range(0, len(te), 256):
            ch = H_te[s:s + 256]
            d = np.minimum(
                POP[np.bitwise_xor(ch[:, None, :], H_tr[None, :, :])].sum(axis=2, dtype=np.int16),
                POP[np.bitwise_xor(ch[:, None, :], HF_tr[None, :, :])].sum(axis=2, dtype=np.int16),
            )
            leaked += int((d <= THR).any(axis=1).sum())
        return leaked, len(te), round(100.0 * leaked / max(len(te), 1), 2)

    configs = {}
    for tag, sp_dict in (("image_level", img_split), ("group_level", grp_split)):
        leaked_n, te_web_n, leaked_pct = test_leakage_rate(sp_dict)
        split_counts = {}
        for k in ("train", "val", "test"):
            paths = [items[i]["path"].as_posix() for i in sp_dict[k]] + list(neg[k])
            rng_s = random.Random(0)
            rng_s.shuffle(paths)
            (LEAK_DIR / f"{tag}_{k}.txt").write_text("\n".join(paths) + "\n")
            split_counts[k] = {"web": len(sp_dict[k]), "neg": len(neg[k]), "total": len(paths)}
        yml_path = LEAK_DIR / f"{tag}.yaml"
        yml_path.write_text(
            f"train: {(LEAK_DIR / f'{tag}_train.txt').as_posix()}\n"
            f"val: {(LEAK_DIR / f'{tag}_val.txt').as_posix()}\n"
            f"test: {(LEAK_DIR / f'{tag}_test.txt').as_posix()}\n"
            "names:\n  0: pothole\n"
        )
        configs[tag] = {
            "yaml": str(yml_path),
            "counts": split_counts,
            "test_web_near_copy_in_train": leaked_n,
            "test_web_total": te_web_n,
            "test_leakage_pct": leaked_pct,
        }
        log(f"  {tag}: train={split_counts['train']['total']}, val={split_counts['val']['total']}, "
            f"test={split_counts['test']['total']} | test web images with near-copy in train: {leaked_n}/{te_web_n} ({leaked_pct}%)")

    return configs


def main():
    configs = build_splits()
    out_rows = []
    for tag in ("image_level", "group_level"):
        cfg = configs[tag]
        run_name = f"leakage_{tag}_seed0"
        run_dir = ROOT / "outputs" / "training" / "phase3_leakage" / run_name
        best_pt = run_dir / "weights" / "best.pt"
        if best_pt.exists():
            log(f"Evaluating existing {run_name}...")
            train_time_s = None
        else:
            log(f"TRAINING {run_name} (40 epochs, imgsz=640, batch=16, AdamW lr0=5e-4, seed=0)...")
            t0 = time.perf_counter()
            m = YOLO(str(ROOT / "weights" / "yolo26n.pt"))
            m.train(
                data=cfg["yaml"],
                epochs=40,
                patience=0,
                batch=16,
                imgsz=640,
                workers=2,
                optimizer="AdamW",
                lr0=0.0005,
                lrf=0.1,
                warmup_epochs=1,
                close_mosaic=10,
                seed=0,
                deterministic=True,
                project=str((ROOT / "outputs" / "training" / "phase3_leakage").resolve()),
                name=run_name,
                exist_ok=True,
                plots=True,
                verbose=False,
            )
            train_time_s = round(time.perf_counter() - t0, 2)
            del m
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

        ev_m = YOLO(str(best_pt))
        res = ev_m.val(
            data=cfg["yaml"], split="test", imgsz=640, batch=16, workers=0,
            plots=False, save_json=False, verbose=False,
        )
        row = {
            "split_mode": tag,
            "train_images": cfg["counts"]["train"]["total"],
            "val_images": cfg["counts"]["val"]["total"],
            "test_images": cfg["counts"]["test"]["total"],
            "test_leakage_in_train": f"{cfg['test_web_near_copy_in_train']}/{cfg['test_web_total']} ({cfg['test_leakage_pct']}%)",
            "precision": round(float(res.box.mp), 4),
            "recall": round(float(res.box.mr), 4),
            "mAP50": round(float(res.box.map50), 4),
            "mAP50_95": round(float(res.box.map), 4),
            "train_time_s": train_time_s,
        }
        out_rows.append(row)
        log(f"DONE {run_name} ({(train_time_s or 0)/60:.1f} min): P={row['precision']}, R={row['recall']}, mAP50={row['mAP50']}, mAP50-95={row['mAP50_95']}")
        del ev_m
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    (RES / "phase3d_leakage.json").write_text(json.dumps({"configs": configs, "results": out_rows}, indent=2))
    with open(RES / "phase3d_leakage.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)
    log("ALL PHASE 3d LEAKAGE RUNS COMPLETE.")


if __name__ == "__main__":
    main()
