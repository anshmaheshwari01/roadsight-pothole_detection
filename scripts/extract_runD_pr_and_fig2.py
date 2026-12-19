"""Extract exact Precision-Recall curve points and conf=0.40 operating point for deployed Run-D
on clean2_test, save to results/runD_pr_curve.json, and regenerate Fig. 2 + Fig. 4 cleanly.
"""
import json
import sys
from pathlib import Path

import numpy as np
from ultralytics import YOLO

ROOT = Path(r"C:\dev\roadsight-ai")
RES = ROOT / "results"
sys.path.insert(0, str(ROOT / "scripts"))
import make_paper_figures as mpf  # noqa: E402


def main():
    model = YOLO(str(ROOT / "models" / "registry" / "runD-clean2_best.pt"))
    metrics = model.val(
        data=str(ROOT / "data" / "clean2_web.yaml"),
        split="test",
        imgsz=640,
        batch=16,
        workers=0,
        plots=False,
        save_json=False,
        verbose=False,
    )
    # curves_results in Ultralytics Box metrics: [PR, F1, P, R]
    pr_x, pr_y, _, _ = metrics.box.curves_results[0]
    p_x, p_y, _, _ = metrics.box.curves_results[2]
    r_x, r_y, _, _ = metrics.box.curves_results[3]

    rec_arr = np.asarray(pr_x, dtype=float).flatten()
    prec_arr = np.asarray(pr_y, dtype=float).flatten()
    conf_grid = np.asarray(p_x, dtype=float).flatten()
    p_conf = np.asarray(p_y, dtype=float).flatten()
    r_conf = np.asarray(r_y, dtype=float).flatten()

    idx_040 = int(np.argmin(np.abs(conf_grid - 0.40)))
    out = {
        "checkpoint": "models/registry/runD-clean2_best.pt",
        "split": "clean2_test (396 evaluated images, 891 boxes)",
        "mAP50": round(float(metrics.box.map50), 6),
        "mAP50_95": round(float(metrics.box.map), 6),
        "conf_eval_grid_040": round(float(conf_grid[idx_040]), 4),
        "conf040_precision": round(float(p_conf[idx_040]), 4),
        "conf040_recall": round(float(r_conf[idx_040]), 4),
        "recall": [round(float(v), 5) for v in rec_arr],
        "precision": [round(float(v), 5) for v in prec_arr],
    }
    out_path = RES / "runD_pr_curve.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Saved {out_path} (mAP50={out['mAP50']}, op conf~0.40: P={out['conf040_precision']}, R={out['conf040_recall']})")

    # Regenerate all figures cleanly including polished fig4 and full fig2!
    mpf.make_fig1()
    mpf.make_fig2_curves_only(str(out_path))
    mpf.make_fig3()
    mpf.make_fig4()
    mpf.make_fig5()


if __name__ == "__main__":
    main()
