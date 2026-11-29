"""Plays a video file into the live system, exactly like a phone would (no camera needed).
Start the server first (uvicorn backend.main:app --port 8000), open http://127.0.0.1:8000/viewer,
then run, from C:\\dev\\roadsight-ai:
  python scripts/replay_video.py data/Kaggle_potholes/sample_video.mp4
The viewer page shows the live picture and the counters while the video plays.
Options: --session demo   --rate 8 (pictures per second)   --save (save one report per new pothole)
         --width 640   --loop   --max-frames 0   --server http://127.0.0.1:8000"""
import argparse
import time

import cv2
import requests

ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("--server", default="http://127.0.0.1:8000")
ap.add_argument("--session", default="demo")
ap.add_argument("--rate", type=float, default=8.0, help="pictures sent per second (a phone sends about 6 to 8)")
ap.add_argument("--width", type=int, default=640, help="width of the pictures sent")
ap.add_argument("--save", action="store_true", help="save one report for each new pothole")
ap.add_argument("--loop", action="store_true", help="start again when the video ends")
ap.add_argument("--max-frames", type=int, default=0, help="stop after this many pictures sent (0 = no limit)")
args = ap.parse_args()

try:
    requests.post(f"{args.server}/live/reset", params={"session": args.session}, timeout=10)
    requests.get(f"{args.server}/health", timeout=10).raise_for_status()
except Exception as e:
    raise SystemExit(f"Cannot reach the server at {args.server} ({e}). Start it first with: uvicorn backend.main:app --port 8000")

cap = cv2.VideoCapture(args.video)
if not cap.isOpened():
    raise SystemExit(f"Cannot open the video: {args.video}")
fps = cap.get(cv2.CAP_PROP_FPS) or 25
step = max(1, round(fps / args.rate))                 # send every step-th frame
print(f"Video {int(cap.get(3))}x{int(cap.get(4))} at {fps:.0f} fps; sending every {step}th frame (about {fps / step:.1f} per second)")
print(f"Open {args.server}/viewer?s={args.session} to watch.  Press Ctrl + C to stop.\n")

sent, idx, t_start, round_trips, last = 0, 0, time.time(), [], {}
try:
    while True:
        ok, frame = cap.read()
        if not ok:
            if args.loop:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                idx = 0
                continue
            break
        idx += 1
        if (idx - 1) % step:
            continue
        h, w = frame.shape[:2]
        small = cv2.resize(frame, (args.width, round(h * args.width / w)))
        ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
        t0 = time.perf_counter()
        r = requests.post(f"{args.server}/live/frame", files={"file": ("f.jpg", buf.tobytes(), "image/jpeg")},
                          data={"session": args.session, "save": "true" if args.save else "false"}, timeout=60)
        r.raise_for_status()
        last = r.json()
        round_trips.append(1000 * (time.perf_counter() - t0))
        sent += 1
        if last["new_potholes"]:
            print(f"  picture {sent}: NEW pothole counted (total {last['unique_potholes']})"
                  + (f", report #{last['report_id']} saved" if last["report_id"] else ""), flush=True)
        elif sent % 20 == 0:
            print(f"  picture {sent}: {last['boxes_now']} box(es), {last['unique_potholes']} counted so far, "
                  f"{round_trips[-1]:.0f} ms", flush=True)
        if args.max_frames and sent >= args.max_frames:
            break
        wait = (sent / (fps / step)) - (time.time() - t_start)     # keep real-time pace
        if wait > 0:
            time.sleep(wait)
except KeyboardInterrupt:
    print("\nStopped.")

secs = max(time.time() - t_start, 1e-3)
if sent:
    print(f"\nSent {sent} pictures in {secs:.1f} s ({sent / secs:.1f} per second). "
          f"Unique potholes counted: {last.get('unique_potholes', 0)}. "
          f"Average round trip {sum(round_trips) / len(round_trips):.0f} ms (picture out, boxes back).")
