"""
run_drift_experiment.py - one command from a video clip to the severity-drift numbers.

  1. makes simulated dark / fog / CLAHE versions of the clip (scripts/condition_sim.py)
  2. replays every version through the running backend (/live/frame) with obs_log=true,
     so each detected box is written to backend/storage/obs/<session>.csv
  3. pairs every box in each condition with the box of the CLEAN run at the same frame
     (IoU match), so "the same pothole" is known across conditions
  4. writes the paired table + a detection-recall table, then runs scripts/drift_analysis.py

Start the backend first:  uvicorn backend.main:app --port 8000
Run from the project root:
  python scripts/run_drift_experiment.py --clip data/clips/P1.mp4 --out outputs/drift/P1

The distance variable is a PROXY: the clean run's box bottom edge in the picture (a pothole
nearer the camera sits lower in the frame). dist_bin 0 = nearest, larger = farther. For real
distances, film with fixed marks and use obs_log's dist_m field instead (see README note).

Everything simulated (dark, fog) must be called "simulated" in the paper.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
DEFAULT_CONDS = ["clean", "dark_light", "dark_heavy", "fog_light", "fog_med", "fog_dense",
                 "dark_heavy_clahe", "fog_dense_clahe"]


def session_for(stem, cond):
    return re.sub(r"[^A-Za-z0-9_-]", "", f"dx_{stem}_{cond}")[:30]


def box_iou(a, b):
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def replay(video, session, a, cond):
    """Send every a.step-th frame of `video` to the backend, no real-time pacing."""
    requests.post(f"{a.server}/live/reset", params={"session": session}, timeout=10)
    old = Path(a.obs_dir) / f"{session}.csv"
    if old.exists():
        old.unlink()                                  # a run starts from an empty log
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise SystemExit(f"cannot open {video}")
    sent = idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        idx += 1
        if (idx - 1) % a.step:
            continue
        h, w = frame.shape[:2]
        small = cv2.resize(frame, (a.width, round(h * a.width / w)))
        ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
        data = {"session": session, "save": "false", "obs_log": "true", "frame_idx": str(idx),
                "clip": Path(a.clip).stem, "condition": cond}
        for k, v in (("cam_h_m", a.cam_h), ("pitch_deg", a.pitch)):
            if v is not None:
                data[k] = str(v)
        r = requests.post(f"{a.server}/live/frame", files={"file": ("f.jpg", buf.tobytes(), "image/jpeg")},
                          data=data, timeout=120)
        r.raise_for_status()
        sent += 1
    cap.release()
    print(f"  {cond:<18} {sent} pictures sent (session {session})")
    return sent


def read_obs(obs_dir, session):
    p = Path(obs_dir) / f"{session}.csv"
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


def pair_with_clean(clean, other, iou_thr):
    """For each clean box, the best unused box of `other` in the same frame. Returns (pairs, n_extra)."""
    pairs, used_total = [], 0
    by_frame = {f: g for f, g in other.groupby("frame_idx")} if len(other) else {}
    for f, cg in clean.groupby("frame_idx"):
        og = by_frame.get(f)
        if og is None:
            continue
        used = set()
        for ci, c in cg.iterrows():
            best, bi = 0.0, None
            for oi, o in og.iterrows():
                if oi in used:
                    continue
                v = box_iou((c.x1, c.y1, c.x2, c.y2), (o.x1, o.y1, o.x2, o.y2))
                if v > best:
                    best, bi = v, oi
            if bi is not None and best >= iou_thr:
                used.add(bi)
                pairs.append((ci, bi))
        used_total += len(used)
    return pairs, len(other) - used_total


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clip", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--conds", nargs="+", default=DEFAULT_CONDS)
    ap.add_argument("--server", default="http://127.0.0.1:8000")
    ap.add_argument("--obs-dir", default="backend/storage/obs")
    ap.add_argument("--step", type=int, default=3, help="send every Nth frame")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--nbins", type=int, default=4, help="distance-proxy bins")
    ap.add_argument("--min-obs", type=int, default=4, help="a clean track needs this many boxes to count as a pothole")
    ap.add_argument("--iou", type=float, default=0.3, help="IoU to call two boxes the same pothole")
    ap.add_argument("--cam-h", type=float, default=None, help="camera height above road, metres (logged)")
    ap.add_argument("--pitch", type=float, default=None, help="camera pitch, degrees (logged)")
    ap.add_argument("--t1", type=float, default=None, help="tier cut-off low|medium (default: tertiles of the clean run)")
    ap.add_argument("--t2", type=float, default=None, help="tier cut-off medium|high")
    ap.add_argument("--skip-sim", action="store_true", help="reuse videos already in <out>/sim")
    a = ap.parse_args()
    if "clean" not in a.conds:
        a.conds = ["clean"] + a.conds
    out = Path(a.out)
    sim = out / "sim"
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(a.clip).stem

    try:
        requests.get(f"{a.server}/health", timeout=10).raise_for_status()
    except Exception as e:
        raise SystemExit(f"backend not reachable at {a.server} ({e}). Start: uvicorn backend.main:app --port 8000")

    if not a.skip_sim:
        print("1/4 simulating conditions ...")
        subprocess.run([sys.executable, str(HERE / "condition_sim.py"), "--src", a.clip, "--out", str(sim),
                        "--conds", *a.conds], check=True)
    print("2/4 replaying through the backend ...")
    for cond in a.conds:
        replay(sim / f"{stem}__{cond}.mp4", session_for(stem, cond), a, cond)

    print("3/4 pairing boxes with the clean run ...")
    clean = read_obs(a.obs_dir, session_for(stem, "clean"))
    if clean.empty:
        raise SystemExit("the clean run has no detections: nothing to pair against (try another clip or lower the model threshold)")
    n_tr = clean.groupby("track_id").size()
    clean = clean[clean.track_id.isin(n_tr[n_tr >= a.min_obs].index)].copy()
    if clean.empty:
        raise SystemExit(f"no clean track has {a.min_obs}+ boxes; lower --min-obs or use a slower --step")
    edges = np.quantile(clean.box_bottom, np.linspace(0, 1, a.nbins + 1)[1:-1])
    clean["dist_bin"] = a.nbins - 1 - np.searchsorted(edges, clean.box_bottom.values)
    clean["pothole_id"] = [f"{stem}:T{t}" for t in clean.track_id]

    rows, recall = [], []
    for cond in a.conds:
        if cond == "clean":
            sub = clean.assign(condition="clean")
            rows.append(sub)
            recall.append({"condition": "clean", "clean_boxes": len(clean), "matched": len(clean),
                           "recall_vs_clean": 1.0, "extra_boxes": 0})
            continue
        other = read_obs(a.obs_dir, session_for(stem, cond))
        pairs, extra = pair_with_clean(clean, other, a.iou)
        if pairs:
            ci, oi = zip(*pairs)
            m = other.loc[list(oi)].copy()
            m["pothole_id"] = clean.loc[list(ci), "pothole_id"].values
            m["dist_bin"] = clean.loc[list(ci), "dist_bin"].values
            m["condition"] = cond
            rows.append(m)
        recall.append({"condition": cond, "clean_boxes": len(clean), "matched": len(pairs),
                       "recall_vs_clean": round(len(pairs) / len(clean), 4), "extra_boxes": extra})

    cols = ["pothole_id", "condition", "dist_bin", "frame_idx", "conf", "box_area", "box_bottom",
            "nearby", "road_importance", "severity"]
    paired = pd.concat(rows)[cols].rename(columns={"conf": "conf"})
    paired.to_csv(out / "obs_paired.csv", index=False)
    pd.DataFrame(recall).to_csv(out / "detection_recall_vs_clean.csv", index=False)
    print(pd.DataFrame(recall).to_string(index=False))

    t1, t2 = a.t1, a.t2
    if t1 is None or t2 is None:
        t1, t2 = (round(float(v), 3) for v in np.quantile(clean.severity, [1 / 3, 2 / 3]))
        print(f"tier cut-offs (tertiles of the clean run): {t1} / {t2}")

    print("4/4 drift analysis ...")
    subprocess.run([sys.executable, str(HERE / "drift_analysis.py"), "--csv", str(out / "obs_paired.csv"),
                    "--out", str(out), "--t1", str(t1), "--t2", str(t2)], check=True)
    print(f"\nDone. Results in {out}: obs_paired.csv, detection_recall_vs_clean.csv, "
          "distance_drift.csv, condition_effect.csv, weight_sensitivity.csv, summary.json")


if __name__ == "__main__":
    main()
