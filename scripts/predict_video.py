import argparse
import time
from pathlib import Path

import cv2
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("model", help="path to best.pt")
ap.add_argument("video", help="input video")
ap.add_argument("out", help="output mp4 path")
ap.add_argument("--conf", type=float, default=0.25)
ap.add_argument("--imgsz", type=int, default=640)
args = ap.parse_args()

cap = cv2.VideoCapture(args.video)
if not cap.isOpened():
    raise SystemExit(f"Cannot open video: {args.video}")
fps = cap.get(cv2.CAP_PROP_FPS) or 25
w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
print(f"Video: {w}x{h}, {fps:.1f} fps, about {total} frames", flush=True)

out = Path(args.out)
out.parent.mkdir(parents=True, exist_ok=True)
writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

model = YOLO(args.model)
frames = 0
boxes = 0
frames_with_box = 0
t0 = time.perf_counter()
while True:
    ok, frame = cap.read()
    if not ok:
        break
    r = model.predict(frame, imgsz=args.imgsz, conf=args.conf, verbose=False)[0]
    n = len(r.boxes)
    frames += 1
    boxes += n
    if n > 0:
        frames_with_box += 1
    writer.write(r.plot())
    if frames % 50 == 0:
        print(f"  ... {frames} frames done", flush=True)
cap.release()
writer.release()
secs = time.perf_counter() - t0

print(f"\nFrames: {frames}, frames with at least one box: {frames_with_box}, boxes in total: {boxes}")
if frames:
    print(f"Average time per frame: {1000 * secs / frames:.1f} ms "
          f"(includes drawing and writing, so it is not the model speed)")
print(f"Saved: {out}")
