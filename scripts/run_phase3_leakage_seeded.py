"""Phase 3: 3-seed split-leakage experiment with 2x2 cross-test evaluation.

Reuses existing split files in results/leakage_experiment/:
  - image_level.yaml (train=7094, val=912, test=862)
  - group_level.yaml (train=7085, val=893, test=890; 889 evaluated)

Reuses seed=0 checkpoints if and only if args.yaml settings and 40-epoch results.csv
match the unified configuration identically; trains seeds 1 and 2 (4 new runs) with:
  40 epochs, patience=0, imgsz=640, batch=16, AdamW lr0=5e-4, lrf=0.1,
  warmup_epochs=1, close_mosaic=10, workers=2, deterministic=True.

Evaluates all 6 trained models (2 train splits x 3 seeds) on BOTH test sets
(2 test splits) to separate split leakage from test-set difficulty, and computes
exact train-vs-test 64-bit dHash overlap (Hamming <= 8 with horizontal flip)
for all four (train_split, test_split) pairs.

Saves outputs to results/leakage_seeded_raw.csv, results/leakage_seeded_summary.csv,
results/leakage_seeded_summary.json, and results/phase3_leakage_seeded.log.
"""
import csv
import gc
import json
import pickle
import statistics
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import torch
import yaml
from ultralytics import YOLO

ROOT = Path(r"C:\dev\roadsight-ai")
RES = ROOT / "results"
LEAK_DIR = RES / "leakage_experiment"
OUT_PROJ = ROOT / "outputs" / "training" / "phase3_leakage"
OUT_PROJ.mkdir(parents=True, exist_ok=True)
LOG_FILE = RES / "phase3_leakage_seeded.log"

WEIGHTS = ROOT / "weights" / "yolo26n.pt"
CACHE_PKL = ROOT / "data" / "hash_cache.pkl"
POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
THR = 8

SEEDS = [0, 1, 2]
SPLITS = {
    "image_level": str(LEAK_DIR / "image_level.yaml"),
    "group_level": str(LEAK_DIR / "group_level.yaml"),
}

EXPECTED_CFG = {
    "epochs": 40,
    "patience": 0,
    "batch": 16,
    "imgsz": 640,
    "workers": 2,
    "optimizer": "AdamW",
    "lr0": 0.0005,
    "lrf": 0.1,
    "warmup_epochs": 1,
    "close_mosaic": 10,
    "deterministic": True,
}


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def fingerprint(img):
    g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
    return np.packbits((g[:, 1:] > g[:, :-1]).flatten())


def compute_4way_overlap():
    """Compute exact web-image train-vs-test near-copy overlap for all 4 (train, test) pairs."""
    cache = pickle.loads(CACHE_PKL.read_bytes()) if CACHE_PKL.exists() else {}

    def get_hash(path_str):
        p = Path(path_str)
        st = p.stat()
        key = (str(p), st.st_size, int(st.st_mtime))
        if key in cache:
            return cache[key]
        img = cv2.imread(str(p))
        if img is None:
            return None
        return fingerprint(img), fingerprint(cv2.flip(img, 1))

    lists = {}
    for sp in ("image_level", "group_level"):
        for part in ("train", "test"):
            lines = (LEAK_DIR / f"{sp}_{part}.txt").read_text(encoding="utf-8").splitlines()
            web_paths = [l.strip() for l in lines if l.strip() and "RDD2022Pothole" not in l]
            hs = [get_hash(p) for p in web_paths]
            hs = [h for h in hs if h is not None]
            lists[(sp, part)] = (
                np.array([h[0] for h in hs], np.uint8).reshape(-1, 8),
                np.array([h[1] for h in hs], np.uint8).reshape(-1, 8),
                len(web_paths),
            )

    overlap = {}
    for tr_sp in ("image_level", "group_level"):
        H_tr, HF_tr, n_tr = lists[(tr_sp, "train")]
        for te_sp in ("image_level", "group_level"):
            H_te, _, n_te = lists[(te_sp, "test")]
            leaked = 0
            for s in range(0, len(H_te), 256):
                ch = H_te[s:s + 256]
                d = np.minimum(
                    POP[np.bitwise_xor(ch[:, None, :], H_tr[None, :, :])].sum(axis=2, dtype=np.int16),
                    POP[np.bitwise_xor(ch[:, None, :], HF_tr[None, :, :])].sum(axis=2, dtype=np.int16),
                )
                leaked += int((d <= THR).any(axis=1).sum())
            overlap[f"{tr_sp}__to__{te_sp}"] = {
                "train_split": tr_sp,
                "test_split": te_sp,
                "train_web_images": n_tr,
                "test_web_images": n_te,
                "test_web_near_copy_in_train": leaked,
                "overlap_pct": round(100.0 * leaked / max(n_te, 1), 2),
            }
            log(
                f"Overlap {tr_sp}_train -> {te_sp}_test: "
                f"{leaked}/{n_te} ({overlap[f'{tr_sp}__to__{te_sp}']['overlap_pct']}%)"
            )
    return overlap


def verify_existing_run(run_dir: Path, split_tag: str, seed: int):
    """Return (ok, train_time_s, detail) only if args.yaml and 40-epoch results match identically."""
    best_pt = run_dir / "weights" / "best.pt"
    args_yml = run_dir / "args.yaml"
    res_csv = run_dir / "results.csv"
    if not (best_pt.exists() and args_yml.exists() and res_csv.exists()):
        return False, None, "missing best.pt / args.yaml / results.csv"

    args = yaml.safe_load(args_yml.read_text(encoding="utf-8"))
    if Path(str(args.get("model", ""))).resolve() != WEIGHTS.resolve():
        return False, None, f"model mismatch: {args.get('model')}"
    if Path(str(args.get("data", ""))).resolve() != Path(SPLITS[split_tag]).resolve():
        return False, None, f"data yaml mismatch: {args.get('data')}"
    if args.get("seed") != seed:
        return False, None, f"seed mismatch: {args.get('seed')}"
    for k, v in EXPECTED_CFG.items():
        if args.get(k) != v:
            return False, None, f"param mismatch {k}: {args.get(k)} != {v}"

    with open(res_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if len(rows) < 40:
        return False, None, f"only {len(rows)} epochs in results.csv"
    train_time_s = round(float(rows[-1]["time"]), 2)
    return True, train_time_s, "verified identical args.yaml and 40 completed epochs"


def train_if_needed(split_tag: str, seed: int):
    run_name = f"leakage_{split_tag}_seed{seed}"
    run_dir = OUT_PROJ / run_name
    ok, train_time_s, detail = verify_existing_run(run_dir, split_tag, seed)
    if ok:
        log(f"REUSE {run_name} ({train_time_s/60:.2f} min) | {detail}")
        return run_dir / "weights" / "best.pt", train_time_s, True, detail

    log(f"TRAIN {run_name} (reason not reused: {detail})...")
    t0 = time.perf_counter()
    m = YOLO(str(WEIGHTS))
    m.train(
        data=SPLITS[split_tag],
        epochs=EXPECTED_CFG["epochs"],
        patience=EXPECTED_CFG["patience"],
        batch=EXPECTED_CFG["batch"],
        imgsz=EXPECTED_CFG["imgsz"],
        workers=EXPECTED_CFG["workers"],
        optimizer=EXPECTED_CFG["optimizer"],
        lr0=EXPECTED_CFG["lr0"],
        lrf=EXPECTED_CFG["lrf"],
        warmup_epochs=EXPECTED_CFG["warmup_epochs"],
        close_mosaic=EXPECTED_CFG["close_mosaic"],
        seed=seed,
        deterministic=EXPECTED_CFG["deterministic"],
        project=str(OUT_PROJ.resolve()),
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

    best_pt = run_dir / "weights" / "best.pt"
    if not best_pt.exists():
        raise RuntimeError(f"Training completed for {run_name} but {best_pt} missing")
    log(f"DONE_TRAIN {run_name} in {train_time_s/60:.2f} min ({train_time_s} s)")
    return best_pt, train_time_s, False, "trained fresh"


def evaluate_model(best_pt: Path, test_split_tag: str):
    m = YOLO(str(best_pt))
    res = m.val(
        data=SPLITS[test_split_tag],
        split="test",
        imgsz=640,
        batch=16,
        workers=0,
        plots=False,
        save_json=False,
        verbose=False,
    )
    nt_cls = getattr(res, "nt_per_class", None)
    out = {
        "precision": round(float(res.box.mp), 6),
        "recall": round(float(res.box.mr), 6),
        "mAP50": round(float(res.box.map50), 6),
        "mAP50_95": round(float(res.box.map), 6),
        "evaluated_instances": int(nt_cls[0]) if nt_cls is not None and len(nt_cls) else 0,
    }
    del m
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return out


def mean_std(vals):
    return round(statistics.mean(vals), 4), round(statistics.stdev(vals), 4) if len(vals) > 1 else 0.0


def main():
    total_t0 = time.perf_counter()
    log("=== Starting Phase 3 Seeded Leakage Experiment (2 splits x 3 seeds, 2x2 cross-eval) ===")
    overlap_4way = compute_4way_overlap()

    trained_info = {}
    for sp in ("image_level", "group_level"):
        for sd in SEEDS:
            best_pt, t_sec, reused, detail = train_if_needed(sp, sd)
            trained_info[(sp, sd)] = {
                "best_pt": str(best_pt.relative_to(ROOT)),
                "train_time_s": t_sec,
                "reused": reused,
                "detail": detail,
            }

    raw_rows = []
    log("--- Running 2x2 Cross-Test Evaluations (12 evaluations total) ---")
    for tr_sp in ("image_level", "group_level"):
        for sd in SEEDS:
            info = trained_info[(tr_sp, sd)]
            best_pt = ROOT / info["best_pt"]
            for te_sp in ("image_level", "group_level"):
                metrics = evaluate_model(best_pt, te_sp)
                ov = overlap_4way[f"{tr_sp}__to__{te_sp}"]
                row = {
                    "train_split": tr_sp,
                    "seed": sd,
                    "test_split": te_sp,
                    "same_split_eval": tr_sp == te_sp,
                    "reused_checkpoint": info["reused"],
                    "train_time_s": info["train_time_s"],
                    "overlap_pct": ov["overlap_pct"],
                    "overlap_count": f"{ov['test_web_near_copy_in_train']}/{ov['test_web_images']}",
                    "precision": round(metrics["precision"], 4),
                    "recall": round(metrics["recall"], 4),
                    "mAP50": round(metrics["mAP50"], 4),
                    "mAP50_95": round(metrics["mAP50_95"], 4),
                    "evaluated_instances": metrics["evaluated_instances"],
                    "best_pt": info["best_pt"],
                }
                raw_rows.append(row)
                log(
                    f"EVAL train={tr_sp:11s} seed={sd} on test={te_sp:11s} | "
                    f"P={row['precision']:.4f} R={row['recall']:.4f} "
                    f"mAP50={row['mAP50']:.4f} mAP50-95={row['mAP50_95']:.4f} "
                    f"(overlap={row['overlap_count']} {row['overlap_pct']}%)"
                )

    raw_csv = RES / "leakage_seeded_raw.csv"
    with open(raw_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(raw_rows[0].keys()))
        w.writeheader()
        w.writerows(raw_rows)

    summary_rows = []
    for tr_sp in ("image_level", "group_level"):
        for te_sp in ("image_level", "group_level"):
            sub = [r for r in raw_rows if r["train_split"] == tr_sp and r["test_split"] == te_sp]
            p_m, p_s = mean_std([r["precision"] for r in sub])
            r_m, r_s = mean_std([r["recall"] for r in sub])
            m50_m, m50_s = mean_std([r["mAP50"] for r in sub])
            m95_m, m95_s = mean_std([r["mAP50_95"] for r in sub])
            ov = overlap_4way[f"{tr_sp}__to__{te_sp}"]
            srow = {
                "train_split": tr_sp,
                "test_split": te_sp,
                "n_seeds": len(sub),
                "overlap_pct": ov["overlap_pct"],
                "overlap_count": f"{ov['test_web_near_copy_in_train']}/{ov['test_web_images']}",
                "P_mean": p_m, "P_std": p_s,
                "R_mean": r_m, "R_std": r_s,
                "mAP50_mean": m50_m, "mAP50_std": m50_s,
                "mAP50_95_mean": m95_m, "mAP50_95_std": m95_s,
            }
            summary_rows.append(srow)

    sum_csv = RES / "leakage_seeded_summary.csv"
    with open(sum_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    summary_json = {
        "expected_hyperparameters": EXPECTED_CFG,
        "trained_checkpoints": {f"{k[0]}_seed{k[1]}": v for k, v in trained_info.items()},
        "overlap_4way": overlap_4way,
        "summary_2x2": summary_rows,
        "raw_evaluations": raw_rows,
        "total_wall_min": round((time.perf_counter() - total_t0) / 60.0, 2),
    }
    (RES / "leakage_seeded_summary.json").write_text(
        json.dumps(summary_json, indent=2), encoding="utf-8"
    )
    log(f"ALL PHASE 3 SEEDED LEAKAGE WORK COMPLETE in {summary_json['total_wall_min']} min.")


if __name__ == "__main__":
    main()
