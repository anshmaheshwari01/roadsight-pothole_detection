"""Phase 3b: Low-frame-rate (~3 fps) tracker comparison (Ultralytics ByteTrack default vs StickyTracker)
and GPU + FastAPI HTTP latency measurements, logged to results/.
Does not modify backend/ or frontend/ files.
"""
import csv
import json
import os
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import requests
from ultralytics import YOLO
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import IterableSimpleNamespace, YAML
from ultralytics.utils.checks import check_yaml

ROOT = Path(r"C:\dev\roadsight-ai")
sys.path.insert(0, str(ROOT))
from backend import config  # noqa: E402
from backend.sticky_tracker import StickyTracker  # noqa: E402

OUT_DIR = ROOT / "results" / "tracker_check"
OUT_DIR.mkdir(parents=True, exist_ok=True)
RES = ROOT / "results"

VIDEO_PATH = ROOT / "data" / "Kaggle_potholes" / "sample_video.mp4"
MODEL_PATH = ROOT / "models" / "registry" / "runD-clean2_best.pt"
CONF = 0.40
IMGSZ = 640
TARGET_FPS = 3.0


def box_iou(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def drop_overlaps_idx(boxes, confs, iou_limit):
    order = sorted(range(len(boxes)), key=lambda i: -confs[i])
    kept = []
    for i in order:
        if all(box_iou(boxes[i], boxes[j]) <= iou_limit for j in kept):
            kept.append(i)
    return kept


def draw_tag(img, box, text, color):
    x1, y1, x2, y2 = (int(round(v)) for v in box)
    cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
    (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
    ty = max(th + 6, y1)
    cv2.rectangle(img, (x1, ty - th - 6), (x1 + tw + 6, ty), color, -1)
    cv2.putText(img, text, (x1 + 3, ty - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 2, cv2.LINE_AA)


def run_tracker_comparison():
    print("1. Running ~3 fps tracker comparison on sample_video.mp4...", flush=True)
    model = YOLO(str(MODEL_PATH))

    bt_cfg = YAML.load(check_yaml("bytetrack.yaml"))
    bt_args = IterableSimpleNamespace(**bt_cfg)
    bt = BYTETracker(bt_args)
    bt.reset()

    sticky = StickyTracker(
        match_iou=config.LIVE_MATCH_IOU,
        center_thresh=config.LIVE_CENTER_THRESH,
        confirm_streak=config.LIVE_CONFIRM_STREAK,
        max_missed=config.LIVE_MAX_MISSED,
    )

    cap = cv2.VideoCapture(str(VIDEO_PATH))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open {VIDEO_PATH}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step = max(1, round(fps / TARGET_FPS))
    effective_fps = fps / step

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    vw_bt = cv2.VideoWriter(str(OUT_DIR / "sample_video_bytetrack_3fps.mp4"), fourcc, effective_fps, (w, h))
    vw_st = cv2.VideoWriter(str(OUT_DIR / "sample_video_sticky_3fps.mp4"), fourcc, effective_fps, (w, h))
    vw_sbs = cv2.VideoWriter(str(OUT_DIR / "sample_video_side_by_side_3fps.mp4"), fourcc, effective_fps, (w, h // 2 * 2 if False else h))

    frame_rows = []
    bt_track_frames = defaultdict(list)
    st_track_frames = defaultdict(list)
    bt_active_ids = set()
    st_confirmed_ids = set()
    st_all_ids = set()

    sbs_tiles = []
    raw_idx = 0
    sample_idx = 0
    total_boxes_fed = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if raw_idx % step == 0:
            sample_idx += 1
            r = model.predict(frame, imgsz=IMGSZ, conf=CONF, verbose=False)[0]
            xyxy_all = r.boxes.xyxy.tolist()
            conf_all = r.boxes.conf.tolist()
            keep = drop_overlaps_idx(xyxy_all, conf_all, config.DEDUP_IOU)

            kept_boxes = [xyxy_all[i] for i in keep]
            kept_confs = [conf_all[i] for i in keep]
            total_boxes_fed += len(kept_boxes)

            # Feed exact same boxes to ByteTrack (default settings)
            if keep:
                boxes_np = r.boxes[keep].cpu().numpy()
                bt_out = bt.update(boxes_np, frame)
            else:
                # empty Boxes object
                bt_out = bt.update(r.boxes.cpu().numpy(), frame)

            bt_by_idx = {}
            for row in bt_out:
                # [x1, y1, x2, y2, track_id, score, cls, idx]
                tid = int(row[4])
                det_i = int(row[7])
                bt_by_idx[det_i] = tid
                bt_active_ids.add(tid)
                bt_track_frames[tid].append(sample_idx)

            # Feed exact same boxes to StickyTracker (config.py values)
            st_out = sticky.update(kept_boxes)

            vis_bt = frame.copy()
            vis_st = frame.copy()
            for bi, ((cid, box, jc), conf) in enumerate(zip(st_out, kept_confs)):
                bt_id = bt_by_idx.get(bi, None)
                st_all_ids.add(cid)
                st_track_frames[cid].append(sample_idx)
                if jc:
                    st_confirmed_ids.add(cid)
                frame_rows.append({
                    "sample_idx": sample_idx,
                    "video_frame": raw_idx + 1,
                    "box_idx": bi,
                    "x1": round(box[0], 1),
                    "y1": round(box[1], 1),
                    "x2": round(box[2], 1),
                    "y2": round(box[3], 1),
                    "conf": round(conf, 4),
                    "bytetrack_id": bt_id if bt_id is not None else "unconfirmed",
                    "sticky_id": cid,
                    "sticky_just_confirmed": int(jc),
                })
                bt_lbl = f"BT#{bt_id}" if bt_id is not None else "BT:none"
                draw_tag(vis_bt, box, f"{bt_lbl} ({conf:.2f})", (80, 220, 80) if bt_id is not None else (160, 160, 160))
                draw_tag(vis_st, box, f"ST#{cid} ({conf:.2f})", (0, 180, 255))

            cv2.rectangle(vis_bt, (0, 0), (w, 34), (20, 20, 20), -1)
            cv2.putText(vis_bt, f"ByteTrack (default) | sample {sample_idx} (frame {raw_idx+1}) | active IDs so far: {len(bt_active_ids)}",
                        (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (80, 220, 80), 2, cv2.LINE_AA)
            cv2.rectangle(vis_st, (0, 0), (w, 34), (20, 20, 20), -1)
            cv2.putText(vis_st, f"StickyTracker (config) | sample {sample_idx} (frame {raw_idx+1}) | confirmed count: {sticky.confirmed_count}",
                        (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 180, 255), 2, cv2.LINE_AA)

            vw_bt.write(vis_bt)
            vw_st.write(vis_st)

            half_bt = cv2.resize(vis_bt, (w // 2, h // 2))
            half_st = cv2.resize(vis_st, (w // 2, h // 2))
            sbs = np.vstack([half_bt, half_st])
            # Pad width to w for side-by-side mp4 or just hstack
            sbs_tile = np.hstack([cv2.resize(vis_bt, (480, 270)), cv2.resize(vis_st, (480, 270))])
            sbs_tiles.append(sbs_tile)
            vw_sbs.write(cv2.resize(sbs_tile, (w, h)))

        raw_idx += 1

    cap.release()
    vw_bt.release()
    vw_st.release()
    vw_sbs.release()

    # Save contact sheets (12 rows x 2 cols per sheet -> 24 frames per sheet)
    for part_i, start in enumerate((0, 24), 1):
        chunk = sbs_tiles[start:start + 24]
        if not chunk:
            continue
        cols_cs = 2
        rows_cs = (len(chunk) + cols_cs - 1) // cols_cs
        th, tw = chunk[0].shape[:2]
        canvas = np.full((rows_cs * th, cols_cs * tw, 3), 240, np.uint8)
        for k, tile in enumerate(chunk):
            r_i, c_i = divmod(k, cols_cs)
            canvas[r_i * th:(r_i + 1) * th, c_i * tw:(c_i + 1) * tw] = tile
        cv2.imwrite(str(OUT_DIR / f"contact_sheet_part{part_i}.jpg"), canvas, [cv2.IMWRITE_JPEG_QUALITY, 90])

    # Write frame log CSV
    with open(OUT_DIR / "tracker_frame_log.csv", "w", newline="") as f:
        fn = ["sample_idx", "video_frame", "box_idx", "x1", "y1", "x2", "y2", "conf", "bytetrack_id", "sticky_id", "sticky_just_confirmed"]
        wr = csv.DictWriter(f, fieldnames=fn)
        wr.writeheader()
        wr.writerows(frame_rows)

    # Write author labelling helper CSVs (ground truth BLANKS)
    with open(OUT_DIR / "tracker_ground_truth_TODO.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["physical_pothole_id", "clip", "first_sample_idx_TODO", "last_sample_idx_TODO", "bytetrack_ids_observed_TODO", "sticky_ids_observed_TODO", "notes_TODO"])
        for i in range(1, 36):
            wr.writerow([f"P{i:02d}", VIDEO_PATH.name, "", "", "", "", ""])

    with open(OUT_DIR / "tracker_id_mapping_TODO.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["tracker", "track_id", "n_observations", "first_sample_idx", "last_sample_idx", "physical_pothole_id_TODO"])
        for tid in sorted(bt_track_frames):
            fr = bt_track_frames[tid]
            wr.writerow(["ByteTrack_default", tid, len(fr), min(fr), max(fr), "[TODO: e.g. P01]"])
        for cid in sorted(st_track_frames):
            fr = st_track_frames[cid]
            wr.writerow(["StickyTracker_config", cid, len(fr), min(fr), max(fr), "[TODO: e.g. P01]"])

    summary = {
        "clip": str(VIDEO_PATH.relative_to(ROOT)),
        "width": w,
        "height": h,
        "source_fps": fps,
        "total_frames": total_frames,
        "duration_s": round(total_frames / fps, 2),
        "subsample_step": step,
        "effective_fps": round(effective_fps, 3),
        "sampled_frames": sample_idx,
        "total_boxes_fed": total_boxes_fed,
        "detector": {"model": str(MODEL_PATH.relative_to(ROOT)), "conf": CONF, "imgsz": IMGSZ, "dedup_iou": config.DEDUP_IOU},
        "bytetrack_default": {
            "params": bt_cfg,
            "active_unique_ids": len(bt_active_ids),
            "active_observations": sum(len(v) for v in bt_track_frames.values()),
            "unconfirmed_dropped_boxes": total_boxes_fed - sum(len(v) for v in bt_track_frames.values()),
        },
        "sticky_tracker_config": {
            "params": {
                "match_iou": config.LIVE_MATCH_IOU,
                "center_thresh": config.LIVE_CENTER_THRESH,
                "confirm_streak": config.LIVE_CONFIRM_STREAK,
                "max_missed": config.LIVE_MAX_MISSED,
            },
            "confirmed_unique_count": sticky.confirmed_count,
            "unique_ids_created": len(st_all_ids),
            "observations": sum(len(v) for v in st_track_frames.values()),
        },
        "ground_truth_status": "PENDING_AUTHOR_LABELLING (see tracker_ground_truth_TODO.csv and tracker_id_mapping_TODO.csv)",
    }
    (OUT_DIR / "tracker_check_summary.json").write_text(json.dumps(summary, indent=2))
    print("  Tracker summary:", json.dumps({
        "sampled_frames": sample_idx,
        "total_boxes_fed": total_boxes_fed,
        "bytetrack_active_ids": len(bt_active_ids),
        "bytetrack_dropped_unconfirmed": summary["bytetrack_default"]["unconfirmed_dropped_boxes"],
        "sticky_confirmed_count": sticky.confirmed_count,
    }), flush=True)
    return summary


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_latency_benchmark():
    print("2. Measuring standalone GPU latency & FastAPI HTTP round-trip latency...", flush=True)
    # A. Standalone GPU latency on clean2_test (imgsz=640, batch=1 vs batch=16)
    model = YOLO(str(MODEL_PATH))
    test_imgs = [l.strip() for l in (ROOT / "data" / "clean2_test.txt").read_text().splitlines() if l.strip()]
    # Warm up 10 frames
    blank = np.full((480, 640, 3), 114, np.uint8)
    for _ in range(5):
        model.predict(blank, imgsz=640, conf=0.40, verbose=False)

    gpu_single_ms = []
    for p in test_imgs[:100]:
        im = cv2.imread(p)
        if im is None:
            continue
        t0 = time.perf_counter()
        model.predict(im, imgsz=640, conf=0.40, verbose=False)
        gpu_single_ms.append(1000.0 * (time.perf_counter() - t0))

    # B. FastAPI HTTP round-trip latency on temporary DB/storage (never touches real DB/storage)
    port = free_port()
    tmp_dir = Path(tempfile.mkdtemp(prefix="roadsight_bench_"))
    env = os.environ.copy()
    env["ROADSIGHT_STORAGE"] = str(tmp_dir / "storage")
    env["ROADSIGHT_DB"] = str(tmp_dir / "bench.db")
    env["ROADSIGHT_AUTH"] = "off"

    t_boot0 = time.perf_counter()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    server_url = f"http://127.0.0.1:{port}"
    startup_s = None
    try:
        for _ in range(180):
            if proc.poll() is not None:
                raise RuntimeError("uvicorn exited early")
            try:
                r = requests.get(f"{server_url}/health", timeout=2)
                if r.status_code == 200:
                    startup_s = time.perf_counter() - t_boot0
                    break
            except Exception:
                time.sleep(0.5)
        if startup_s is None:
            raise RuntimeError("uvicorn startup timed out")

        # HTTP /predict on 30 clean2_test images (save=false and save=true)
        predict_nosave_ms, predict_save_ms = [], []
        for p in test_imgs[:30]:
            raw = Path(p).read_bytes()
            t0 = time.perf_counter()
            resp = requests.post(f"{server_url}/predict", files={"file": ("img.jpg", raw, "image/jpeg")}, data={"save": "false"}, timeout=30)
            resp.raise_for_status()
            predict_nosave_ms.append(1000.0 * (time.perf_counter() - t0))

        for p in test_imgs[:20]:
            raw = Path(p).read_bytes()
            t0 = time.perf_counter()
            resp = requests.post(f"{server_url}/predict", files={"file": ("img.jpg", raw, "image/jpeg")}, data={"save": "true"}, timeout=30)
            resp.raise_for_status()
            predict_save_ms.append(1000.0 * (time.perf_counter() - t0))

        # HTTP /live/frame replaying sample_video.mp4 at ~3 fps (save=false and save=true)
        live_nosave_ms, live_nosave_srv_ms = [], []
        live_save_ms, live_save_srv_ms = [], []
        for mode_save, rt_list, srv_list in ((False, live_nosave_ms, live_nosave_srv_ms), (True, live_save_ms, live_save_srv_ms)):
            sess = f"bench_{'save' if mode_save else 'nosave'}"
            requests.post(f"{server_url}/live/reset", params={"session": sess}, timeout=10)
            cap = cv2.VideoCapture(str(VIDEO_PATH))
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            step = max(1, round(fps / TARGET_FPS))
            idx = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if idx % step == 0:
                    fh, fw = frame.shape[:2]
                    small = cv2.resize(frame, (640, round(fh * 640 / fw)))
                    _, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
                    t0 = time.perf_counter()
                    resp = requests.post(
                        f"{server_url}/live/frame",
                        files={"file": ("f.jpg", buf.tobytes(), "image/jpeg")},
                        data={"session": sess, "save": "true" if mode_save else "false"},
                        timeout=30,
                    )
                    resp.raise_for_status()
                    rt_list.append(1000.0 * (time.perf_counter() - t0))
                    srv_list.append(float(resp.json()["ms"]))
                idx += 1
            cap.release()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)

    # Also read existing obs/dx_sample_video_clean.csv server ms & demo/summary.txt
    obs_rows = list(csv.DictReader((ROOT / "backend" / "storage" / "obs" / "dx_sample_video_clean.csv").open()))
    obs_ms_by_frame = {}
    for r in obs_rows:
        obs_ms_by_frame[int(r["frame_idx"])] = float(r["ms"])
    obs_vals = list(obs_ms_by_frame.values())

    def stats_dict(vals):
        return {
            "n": len(vals),
            "mean_ms": round(statistics.mean(vals), 2),
            "std_ms": round(statistics.stdev(vals), 2) if len(vals) > 1 else 0.0,
            "median_ms": round(statistics.median(vals), 2),
            "min_ms": round(min(vals), 2),
            "max_ms": round(max(vals), 2),
        }

    lat = {
        "server_startup_warmup_s": round(startup_s, 2),
        "gpu_single_image_predict_ms": stats_dict(gpu_single_ms),
        "http_predict_no_save_ms": stats_dict(predict_nosave_ms),
        "http_predict_with_save_ms": stats_dict(predict_save_ms),
        "http_live_frame_3fps_no_save_rt_ms": stats_dict(live_nosave_ms),
        "http_live_frame_3fps_no_save_server_ms": stats_dict(live_nosave_srv_ms),
        "http_live_frame_3fps_with_save_rt_ms": stats_dict(live_save_ms),
        "http_live_frame_3fps_with_save_server_ms": stats_dict(live_save_srv_ms),
        "existing_obs_dx_sample_video_clean_server_ms": {
            "first_frame_ms": obs_vals[0],
            "steady_state": stats_dict(obs_vals[1:]),
        },
        "existing_demo_summary_sample_video_ms_per_frame_e2e": 37.7,
    }
    (RES / "latency_summary.json").write_text(json.dumps(lat, indent=2))
    with open(RES / "latency_summary.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["metric", "n", "mean_ms", "std_ms", "median_ms", "min_ms", "max_ms"])
        for k in (
            "gpu_single_image_predict_ms",
            "http_predict_no_save_ms",
            "http_predict_with_save_ms",
            "http_live_frame_3fps_no_save_rt_ms",
            "http_live_frame_3fps_no_save_server_ms",
            "http_live_frame_3fps_with_save_rt_ms",
            "http_live_frame_3fps_with_save_server_ms",
        ):
            d = lat[k]
            wr.writerow([k, d["n"], d["mean_ms"], d["std_ms"], d["median_ms"], d["min_ms"], d["max_ms"]])
    print("  Latency summary:", json.dumps({
        "startup_s": lat["server_startup_warmup_s"],
        "gpu_single_ms": lat["gpu_single_image_predict_ms"]["mean_ms"],
        "http_live_nosave_rt_ms": lat["http_live_frame_3fps_no_save_rt_ms"]["mean_ms"],
        "http_live_save_rt_ms": lat["http_live_frame_3fps_with_save_rt_ms"]["mean_ms"],
    }), flush=True)
    return lat


if __name__ == "__main__":
    run_tracker_comparison()
    run_latency_benchmark()
    print("DONE Phase 3b + latency.", flush=True)
