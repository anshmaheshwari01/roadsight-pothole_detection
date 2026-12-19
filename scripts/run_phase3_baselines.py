"""Phase 3a: Train baseline detectors with 3 fixed seeds on clean2_web.yaml using identical settings:
  40 epochs, imgsz=640, AdamW, lr0=5e-4, lrf=0.1, warmup_epochs=1, batch=16, close_mosaic=10, workers=2
Models:
  1. yolo26n_coco      (weights/yolo26n.pt)
  2. yolov8n_coco      (weights/yolov8n.pt)
  3. yolo11n_coco      (weights/yolo11n.pt)
  4. yolo26n_runD_init (models/registry/runA-pothole_best.pt)

Resumable: skips any (model_key, seed) already recorded in results/baselines_raw.csv.
Evaluates each best.pt on clean2_web.yaml split='test' (workers=0) and logs mean +- std to results/.
"""
import csv
import gc
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

import torch
from ultralytics import YOLO

ROOT = Path(r"C:\dev\roadsight-ai")
RES = ROOT / "results"
RES.mkdir(parents=True, exist_ok=True)
LOG_FILE = RES / "phase3_baselines.log"
RAW_CSV = RES / "baselines_raw.csv"
SUMMARY_CSV = RES / "baselines_summary.csv"
SUMMARY_JSON = RES / "baselines_summary.json"
DATA_YAML = str(ROOT / "data" / "clean2_web.yaml")

MODELS = [
    ("yolo26n_coco", "YOLO26n (COCO init)", str(ROOT / "weights" / "yolo26n.pt")),
    ("yolov8n_coco", "YOLOv8n (COCO init)", str(ROOT / "weights" / "yolov8n.pt")),
    ("yolo11n_coco", "YOLO11n (COCO init)", str(ROOT / "weights" / "yolo11n.pt")),
    ("yolo26n_runD_init", "YOLO26n (RDD2022-pothole init)", str(ROOT / "models" / "registry" / "runA-pothole_best.pt")),
]
SEEDS = [0, 1, 2]
RAW_FIELDS = [
    "model_key", "display_name", "init_weights", "seed", "epochs", "train_time_s",
    "precision", "recall", "mAP50", "mAP50_95",
    "params", "gflops", "preprocess_ms", "inference_ms", "postprocess_ms", "best_pt",
]


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_done():
    done = {}
    if RAW_CSV.exists():
        with open(RAW_CSV, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                done[(r["model_key"], int(r["seed"]))] = r
    return done


def save_raw(rows_dict):
    ordered = []
    for mk, _, _ in MODELS:
        for sd in SEEDS:
            if (mk, sd) in rows_dict:
                ordered.append(rows_dict[(mk, sd)])
    with open(RAW_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=RAW_FIELDS)
        w.writeheader()
        w.writerows(ordered)


def eval_checkpoint(pt_path):
    m = YOLO(str(pt_path))
    _, n_params, _, gflops = m.info(verbose=True)
    res = m.val(
        data=DATA_YAML, split="test", imgsz=640, batch=16, workers=0,
        plots=False, save_json=False, verbose=False,
    )
    return {
        "precision": float(res.box.mp),
        "recall": float(res.box.mr),
        "mAP50": float(res.box.map50),
        "mAP50_95": float(res.box.map),
        "params": int(n_params),
        "gflops": round(float(gflops), 2),
        "preprocess_ms": round(float(res.speed["preprocess"]), 3),
        "inference_ms": round(float(res.speed["inference"]), 3),
        "postprocess_ms": round(float(res.speed["postprocess"]), 3),
    }


def write_summary(rows_dict):
    summary_rows = []
    for mk, disp, init_w in MODELS:
        sub = [rows_dict[(mk, sd)] for sd in SEEDS if (mk, sd) in rows_dict]
        if not sub:
            continue
        def ms(col):
            vals = [float(r[col]) for r in sub]
            mean_v = statistics.mean(vals)
            std_v = statistics.stdev(vals) if len(vals) > 1 else 0.0
            return round(mean_v, 4), round(std_v, 4)

        p_m, p_s = ms("precision")
        r_m, r_s = ms("recall")
        m50_m, m50_s = ms("mAP50")
        m95_m, m95_s = ms("mAP50_95")
        inf_m, inf_s = ms("inference_ms")
        t_m, t_s = ms("train_time_s")
        summary_rows.append({
            "model_key": mk,
            "display_name": disp,
            "init_weights": Path(init_w).name,
            "n_seeds": len(sub),
            "P_mean": p_m, "P_std": p_s,
            "R_mean": r_m, "R_std": r_s,
            "mAP50_mean": m50_m, "mAP50_std": m50_s,
            "mAP50_95_mean": m95_m, "mAP50_95_std": m95_s,
            "params": int(sub[0]["params"]),
            "gflops": float(sub[0]["gflops"]),
            "inference_ms_mean": inf_m, "inference_ms_std": inf_s,
            "train_time_s_mean": round(t_m, 1), "train_time_s_std": round(t_s, 1),
        })

    # Also evaluate and record deployed Run-D checkpoint separately
    rund_pt = ROOT / "models" / "registry" / "runD-clean2_best.pt"
    rund_ev = eval_checkpoint(rund_pt)
    deployed_rund = {
        "model_key": "runD_deployed",
        "display_name": "Run-D deployed checkpoint",
        "init_weights": "runA-pothole_best.pt",
        "n_seeds": 1,
        "P_mean": round(rund_ev["precision"], 4), "P_std": None,
        "R_mean": round(rund_ev["recall"], 4), "R_std": None,
        "mAP50_mean": round(rund_ev["mAP50"], 4), "mAP50_std": None,
        "mAP50_95_mean": round(rund_ev["mAP50_95"], 4), "mAP50_95_std": None,
        "params": rund_ev["params"],
        "gflops": rund_ev["gflops"],
        "inference_ms_mean": rund_ev["inference_ms"], "inference_ms_std": None,
        "train_time_s_mean": 1891.74, "train_time_s_std": None,
    }

    all_rows = summary_rows + [deployed_rund]
    fields = list(deployed_rund.keys())
    with open(SUMMARY_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(all_rows)
    SUMMARY_JSON.write_text(json.dumps({"baselines": summary_rows, "deployed_runD": deployed_rund}, indent=2))


def main():
    log(f"Starting Phase 3a baselines on {torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'}")
    done = load_done()
    total_start = time.perf_counter()

    for mk, disp, init_w in MODELS:
        if not Path(init_w).exists():
            raise FileNotFoundError(f"Missing init weights: {init_w}")
        for sd in SEEDS:
            if (mk, sd) in done:
                log(f"SKIP {mk} seed={sd} (already in baselines_raw.csv)")
                continue

            run_name = f"{mk}_seed{sd}"
            run_dir = ROOT / "outputs" / "training" / "phase3_baselines" / run_name
            best_pt = run_dir / "weights" / "best.pt"

            if best_pt.exists():
                # Check if results.csv has 40 epochs
                rcsv = run_dir / "results.csv"
                if rcsv.exists():
                    with open(rcsv, newline="", encoding="utf-8") as f:
                        r_rows = list(csv.DictReader(f))
                    if len(r_rows) >= 40:
                        t_sec = float(r_rows[-1]["time"])
                        log(f"RECOVER {run_name} from existing 40-epoch weights ({t_sec:.1f}s)")
                        ev = eval_checkpoint(best_pt)
                        done[(mk, sd)] = {
                            "model_key": mk, "display_name": disp, "init_weights": Path(init_w).name,
                            "seed": sd, "epochs": 40, "train_time_s": round(t_sec, 2),
                            **{k: (round(v, 6) if isinstance(v, float) else v) for k, v in ev.items()},
                            "best_pt": str(best_pt.relative_to(ROOT)),
                        }
                        save_raw(done)
                        continue

            log(f"TRAIN {run_name} | init={Path(init_w).name} | seed={sd}")
            t0 = time.perf_counter()
            m = YOLO(init_w)
            m.train(
                data=DATA_YAML,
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
                seed=sd,
                deterministic=True,
                project=str((ROOT / "outputs" / "training" / "phase3_baselines").resolve()),
                name=run_name,
                exist_ok=True,
                plots=True,
                verbose=False,
            )
            train_wall_s = time.perf_counter() - t0
            del m
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

            if not best_pt.exists():
                raise RuntimeError(f"Training ended for {run_name} but {best_pt} not found")

            ev = eval_checkpoint(best_pt)
            done[(mk, sd)] = {
                "model_key": mk, "display_name": disp, "init_weights": Path(init_w).name,
                "seed": sd, "epochs": 40, "train_time_s": round(train_wall_s, 2),
                **{k: (round(v, 6) if isinstance(v, float) else v) for k, v in ev.items()},
                "best_pt": str(best_pt.relative_to(ROOT)),
            }
            save_raw(done)
            write_summary(done)
            log(f"DONE  {run_name} in {train_wall_s/60:.2f} min | "
                f"P={ev['precision']:.3f} R={ev['recall']:.3f} mAP50={ev['mAP50']:.3f} mAP50-95={ev['mAP50_95']:.3f}")
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    write_summary(done)
    total_min = (time.perf_counter() - total_start) / 60.0
    log(f"ALL PHASE 3a RUNS COMPLETE in {total_min:.2f} min.")


if __name__ == "__main__":
    main()
