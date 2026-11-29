"""Runs the model WITH TRACKING on one or more videos and makes demo material for your teacher.
Run from C:\\dev\\roadsight-ai, for example:
  python scripts/demo_videos.py sample=data/Kaggle_potholes/sample_video.mp4 --find data/Kent_potholes
For each video it writes (into outputs/demo):
  <name>_tracked.mp4   the video with boxes, track numbers, and a bar with live counts
  <name>_frames/       12 evenly spaced pictures from that video, for checking the boxes by eye
and it prints (and saves in summary.txt) one table with the numbers.
There are no true labels for these videos, so the table is NOT an accuracy score. It shows what the model
does on real video. 'Unique potholes' counts tracks that lasted at least --min-track frames, which is only
approximate: one pothole can get two numbers if it is hidden for a moment or its box flickers."""
import argparse
import re
import time
from pathlib import Path

import cv2
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("videos", nargs="*", help="name=path")
ap.add_argument("--find", help="folder to search (recursively) for .mp4 files")
ap.add_argument("--model", default="models/registry/runD-clean2_best.pt")
ap.add_argument("--conf", type=float, default=0.4)
ap.add_argument("--imgsz", type=int, default=640, help="size the model looks at (1280 helps with small, far potholes)")
ap.add_argument("--roi", default=None, help="only look at this part of the picture: x1,y1,x2,y2 as fractions, e.g. 0.15,0.45,0.85,1.0")
ap.add_argument("--min-track", type=int, default=5, help="a track must last this many frames to be counted")
ap.add_argument("--out", default="outputs/demo")
ap.add_argument("--max-frames", type=int, default=0, help="stop after this many frames (0 = whole video)")
args = ap.parse_args()

roi = None
if args.roi:
    roi = [float(v) for v in args.roi.split(",")]
    if len(roi) != 4 or not (0 <= roi[0] < roi[2] <= 1 and 0 <= roi[1] < roi[3] <= 1):
        raise SystemExit("--roi must be four fractions x1,y1,x2,y2 with x1<x2 and y1<y2, all between 0 and 1")

specs = []
for s in args.videos:
    name, _, path = s.partition("=")
    specs.append((name, Path(path)))
if args.find:
    for p in sorted(Path(args.find).rglob("*.mp4")):
        specs.append((re.sub(r"[^A-Za-z0-9_-]+", "_", p.stem)[:30], p))
if not specs:
    raise SystemExit("Give at least one name=path, or --find <folder>.")

out_dir = Path(args.out)
out_dir.mkdir(parents=True, exist_ok=True)


def box_iou(a, b):
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def drop_overlaps(dets, limit=0.5):
    """dets = list of (box, conf, id). Keep the most confident of any heavily overlapping boxes."""
    kept = []
    for d in sorted(dets, key=lambda d: -d[1]):
        if all(box_iou(d[0], k[0]) <= limit for k in kept):
            kept.append(d)
    return kept


def label(img, text, org, scale, color, bg=True):
    (w, h), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    if bg:
        cv2.rectangle(img, (org[0], org[1] - h - base), (org[0] + w + 6, org[1] + base), (30, 30, 30), -1)
    cv2.putText(img, text, (org[0] + 3, org[1]), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


rows = []
for name, path in specs:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        print(f"Cannot open {path} (skipping)")
        continue
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    if args.max_frames:
        total = min(total, args.max_frames) if total else args.max_frames
    print(f"\n{name}: {w}x{h}, {fps:.1f} fps, about {total} frames", flush=True)
    writer = cv2.VideoWriter(str(out_dir / f"{name}_tracked.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    frames_dir = out_dir / f"{name}_frames"
    frames_dir.mkdir(exist_ok=True)
    keep_at = {int(total * (k + 0.5) / 12) for k in range(12)} if total else set()

    model = YOLO(args.model)                      # a fresh model per video, so track numbers restart
    scale = max(0.5, w / 1600)
    track_len, n_frames, frames_with, n_boxes = {}, 0, 0, 0
    confirmed = set()
    t0 = time.perf_counter()
    while True:
        ok, frame = cap.read()
        if not ok or (args.max_frames and n_frames >= args.max_frames):
            break
        if roi:
            x0, y0, x1, y1 = int(roi[0] * w), int(roi[1] * h), int(roi[2] * w), int(roi[3] * h)
            view = frame[y0:y1, x0:x1]
        else:
            x0 = y0 = 0
            view = frame
        r = model.track(view, persist=True, tracker="bytetrack.yaml", conf=args.conf, imgsz=args.imgsz, verbose=False)[0]
        xyxy = [[b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0] for b in r.boxes.xyxy.tolist()]
        confs = r.boxes.conf.tolist()
        ids = r.boxes.id.int().tolist() if r.boxes.id is not None else [None] * len(xyxy)
        dets = drop_overlaps(list(zip(xyxy, confs, ids)))
        n_frames += 1
        n_boxes += len(dets)
        frames_with += 1 if dets else 0
        for b, c, i in dets:
            if i is not None:
                track_len[i] = track_len.get(i, 0) + 1
                if track_len[i] >= args.min_track:
                    confirmed.add(i)
            p1, p2 = (int(b[0]), int(b[1])), (int(b[2]), int(b[3]))
            cv2.rectangle(frame, p1, p2, (60, 170, 255), max(2, int(2 * scale)))
            label(frame, f"#{i if i is not None else '?'} {c:.2f}", (p1[0], max(18, p1[1] - 4)), 0.5 * scale, (60, 200, 255))
        if roi:
            cv2.rectangle(frame, (x0, y0), (x1, y1), (150, 150, 150), 1)
        bar = f"RoadSight AI | {Path(args.model).stem} | conf {args.conf:.2f} | size {args.imgsz} | frame {n_frames} | boxes now {len(dets)} | unique potholes so far {len(confirmed)}"
        label(frame, bar, (8, int(26 * scale) + 4), 0.6 * scale, (255, 255, 255))
        writer.write(frame)
        if (n_frames - 1) in keep_at:
            cv2.imwrite(str(frames_dir / f"frame_{n_frames:05d}.jpg"), frame)
        if n_frames % 100 == 0:
            print(f"  ... {n_frames} frames", flush=True)
    secs = time.perf_counter() - t0
    cap.release()
    writer.release()
    rows.append((name, n_frames, n_frames / fps, frames_with, n_boxes, len(track_len), len(confirmed),
                 1000 * secs / max(n_frames, 1)))

lines = [f"Model: {args.model}   confidence: {args.conf}   image size: {args.imgsz}   area: {args.roi or 'whole picture'}   a track counts after {args.min_track} frames",
         f"{'video':<22}{'frames':>7}{'seconds':>8}{'frames with box':>17}{'boxes':>7}{'boxes/frame':>12}{'all tracks':>11}{'unique potholes':>16}{'ms/frame':>9}"]
for name, nf, sec, fw, nb, tracks, conf_tracks, ms in rows:
    lines.append(f"{name:<22}{nf:>7}{sec:>8.1f}{f'{fw} ({100 * fw / max(nf, 1):.0f}%)':>17}{nb:>7}{nb / max(nf, 1):>12.1f}{tracks:>11}{conf_tracks:>16}{ms:>9.1f}")
lines.append("ms/frame includes reading, tracking, drawing and writing the video. 'unique potholes' is approximate.")
lines.append("There are no true labels for these videos, so this table is not an accuracy score.")
text = "\n".join(lines)
print("\n" + text)
(out_dir / "summary.txt").write_text(text + "\n")
print(f"\nSaved the videos, 12 pictures per video and summary.txt in: {out_dir}")
