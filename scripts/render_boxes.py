"""
render_boxes.py - watch what the model saw in each condition of a drift experiment.

The experiment saves boxes in CSV logs (backend/storage/obs/<session>.csv), not as videos.
This script draws them back onto the simulated videos in <out>/sim and writes:

  <out>/boxes/<clip>__<cond>_boxes.mp4        one annotated video per condition
  <out>/boxes/<clip>__clean_vs_<cond>.mp4     (with --compare) clean on the left, condition on the right

Each box shows  #track-id  confidence  severity.  Only the pictures that were sent to the
backend (every --step-th frame of the original) are drawn, so videos play at the original
speed divided by step; use --slow to play them at a watchable speed.

Run from the project root, after run_drift_experiment.py:
  python scripts/render_boxes.py --out outputs/drift/kaggle_sample --compare
"""
import argparse
import re
from pathlib import Path

import cv2
import pandas as pd


def session_for(stem, cond):                       # same rule as run_drift_experiment.py
    return re.sub(r"[^A-Za-z0-9_-]", "", f"dx_{stem}_{cond}")[:30]


def draw(frame, rows, cond, idx):
    h, w = frame.shape[:2]
    sc = max(0.5, w / 1000)
    for r in rows.itertuples():
        k = w / r.img_w                              # boxes were logged at the sent picture size
        p1, p2 = (int(r.x1 * k), int(r.y1 * k)), (int(r.x2 * k), int(r.y2 * k))
        cv2.rectangle(frame, p1, p2, (60, 160, 255), max(2, int(2 * sc)))
        tag = f"#{r.track_id} c{r.conf:.2f} s{r.severity:.2f}"
        cv2.putText(frame, tag, (p1[0], max(16, p1[1] - 6)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5 * sc, (60, 220, 255), max(1, int(sc)), cv2.LINE_AA)
    bar = f"{cond} | frame {idx} | boxes {len(rows)}   (#id  c=confidence  s=severity)"
    cv2.rectangle(frame, (0, 0), (w, int(28 * sc)), (25, 25, 25), -1)
    cv2.putText(frame, bar, (8, int(20 * sc)), cv2.FONT_HERSHEY_SIMPLEX, 0.55 * sc, (255, 255, 255), 1, cv2.LINE_AA)
    return frame


def frames_of(video_path, obs, cond, step):
    """Yield (frame_idx, annotated_frame) for the frames that were sent."""
    cap = cv2.VideoCapture(str(video_path))
    by_frame = {int(f): g for f, g in obs.groupby("frame_idx")} if len(obs) else {}
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        idx += 1
        if (idx - 1) % step:
            continue
        rows = by_frame.get(idx)
        yield idx, draw(frame, rows if rows is not None else obs.iloc[0:0], cond, idx)
    cap.release()


def write_video(path, frame_iter, fps):
    vw = None
    n = 0
    for _, fr in frame_iter:
        if vw is None:
            vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (fr.shape[1], fr.shape[0]))
        vw.write(fr)
        n += 1
    if vw:
        vw.release()
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="the --out folder used for run_drift_experiment.py")
    ap.add_argument("--obs-dir", default="backend/storage/obs")
    ap.add_argument("--step", type=int, default=3, help="same --step as the experiment run")
    ap.add_argument("--conds", nargs="*", help="only these conditions (default: all found)")
    ap.add_argument("--compare", action="store_true", help="also write clean-vs-condition side-by-side videos")
    ap.add_argument("--slow", type=float, default=6.0, help="playback pictures per second")
    a = ap.parse_args()

    out = Path(a.out)
    sims = sorted((out / "sim").glob("*__*.mp4"))
    if not sims:
        raise SystemExit(f"no videos in {out / 'sim'}. Run run_drift_experiment.py first.")
    stem = sims[0].name.split("__")[0]
    conds = [p.stem.split("__", 1)[1] for p in sims]
    if a.conds:
        conds = [c for c in conds if c in a.conds]
    dest = out / "boxes"
    dest.mkdir(exist_ok=True)

    def obs_of(cond):
        p = Path(a.obs_dir) / f"{session_for(stem, cond)}.csv"
        if not p.exists():
            raise SystemExit(f"log not found: {p}. Was the experiment run on this machine with obs logging?")
        return pd.read_csv(p)

    for cond in conds:
        path = dest / f"{stem}__{cond}_boxes.mp4"
        n = write_video(path, frames_of(out / "sim" / f"{stem}__{cond}.mp4", obs_of(cond), cond, a.step), a.slow)
        print(f"{path}  ({n} pictures)")

    if a.compare and (out / "sim" / f"{stem}__clean.mp4").exists():
        clean_obs = obs_of("clean")
        for cond in conds:
            if cond == "clean":
                continue
            left = frames_of(out / "sim" / f"{stem}__clean.mp4", clean_obs, "clean", a.step)
            right = frames_of(out / "sim" / f"{stem}__{cond}.mp4", obs_of(cond), cond, a.step)

            def pairs():
                for (i, l), (_, r) in zip(left, right):
                    w = 640
                    l = cv2.resize(l, (w, round(l.shape[0] * w / l.shape[1])))
                    r = cv2.resize(r, (w, round(r.shape[0] * w / r.shape[1])))
                    yield i, cv2.hconcat([l, r])

            path = dest / f"{stem}__clean_vs_{cond}.mp4"
            n = write_video(path, pairs(), a.slow)
            print(f"{path}  ({n} pictures)")
    print(f"\nOpen the folder: {dest}")


if __name__ == "__main__":
    main()
