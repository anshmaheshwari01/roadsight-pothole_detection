"""Phase 2: Descriptive low-frame-rate vs full-frame-rate tracker behavior check.

Runs Run-D (models/registry/runD-clean2_best.pt) on data/Kaggle_potholes/sample_video.mp4
(1280x720, 25 fps, 375 frames = 15.0 s) at conf=0.40, IoU=0.50 on:
  1) every 8th frame (3.125 fps, 47 frames)
  2) all frames (25 fps, 375 frames)

Feeds the exact same kept detections per frame-rate pass to:
  1) Ultralytics ByteTrack default (bytetrack.yaml)
  2) Ultralytics ByteTrack live config (backend/tracker_live.yaml)
  3) StickyTracker with backend/config.py values (confirm_streak=1)
  4) StickyTracker sensitivity configuration (confirm_streak=2)

Reports strictly descriptive tracker behavior without any ground-truth physical
pothole counts, accuracy, fragmentation, or merge metrics. Saves outputs to
results/counting/. Does not modify backend/ or frontend/ files.
"""
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import cv2
from ultralytics import YOLO
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import IterableSimpleNamespace, YAML
from ultralytics.utils.checks import check_yaml

ROOT = Path(r"C:\dev\roadsight-ai")
sys.path.insert(0, str(ROOT))
from backend import config  # noqa: E402
from backend.sticky_tracker import StickyTracker  # noqa: E402

OUT_DIR = ROOT / "results" / "counting"
OUT_DIR.mkdir(parents=True, exist_ok=True)

VIDEO_PATH = ROOT / "data" / "Kaggle_potholes" / "sample_video.mp4"
MODEL_PATH = ROOT / "models" / "registry" / "runD-clean2_best.pt"
CONF = 0.40
NMS_IOU = 0.50
IMGSZ = 640

CAVEAT_NOTE = (
    "No physical pothole count was made for this clip, so the numbers describe "
    "tracker behaviour and are not a measure of counting accuracy. A higher number "
    "of IDs does not mean better counting; it may include over-counting."
)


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


def extract_detections(model, step):
    """Run Run-D once at conf=0.40 and IoU=0.50 dedup for all frames with raw_idx % step == 0."""
    cap = cv2.VideoCapture(str(VIDEO_PATH))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open {VIDEO_PATH}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_video_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    frames_data = []
    raw_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if raw_idx % step == 0:
            r = model.predict(frame, imgsz=IMGSZ, conf=CONF, verbose=False)[0]
            xyxy_all = r.boxes.xyxy.tolist()
            conf_all = r.boxes.conf.tolist()
            keep = drop_overlaps_idx(xyxy_all, conf_all, NMS_IOU)
            kept_boxes = [xyxy_all[i] for i in keep]
            kept_confs = [conf_all[i] for i in keep]
            boxes_np = r.boxes[keep].cpu().numpy() if keep else r.boxes.cpu().numpy()
            frames_data.append({
                "step_idx": len(frames_data),
                "video_frame": raw_idx,
                "frame": frame,
                "kept_boxes": kept_boxes,
                "kept_confs": kept_confs,
                "boxes_np": boxes_np,
            })
        raw_idx += 1
    cap.release()
    meta = {
        "width": width,
        "height": height,
        "source_fps": fps,
        "total_video_frames": total_video_frames,
        "duration_s": round(total_video_frames / fps, 2),
        "subsample_step": step,
        "effective_fps": round(fps / step, 4),
        "sampled_frames": len(frames_data),
        "total_detections_fed": sum(len(fd["kept_boxes"]) for fd in frames_data),
    }
    return meta, frames_data


def summarize_tracks(track_frames, total_steps, total_boxes_fed, extra=None):
    lengths = [len(fr) for fr in track_frames.values()]
    kept = sum(lengths)
    dropped = total_boxes_fed - kept
    n_ids = len(lengths)
    single_n = sum(1 for L in lengths if L == 1)
    start_after_0 = sum(1 for fr in track_frames.values() if min(fr) > 0)
    end_before_last = sum(1 for fr in track_frames.values() if max(fr) < total_steps - 1)
    start_and_end_within = sum(
        1 for fr in track_frames.values() if min(fr) > 0 and max(fr) < total_steps - 1
    )
    out = {
        "unique_ids": n_ids,
        "detections_kept": kept,
        "detections_dropped": dropped,
        "mean_obs_per_track": round(statistics.mean(lengths), 2) if lengths else 0.0,
        "median_obs_per_track": round(float(statistics.median(lengths)), 2) if lengths else 0.0,
        "min_obs_per_track": min(lengths) if lengths else 0,
        "max_obs_per_track": max(lengths) if lengths else 0,
        "single_frame_tracks": single_n,
        "single_frame_share_pct": round(100.0 * single_n / n_ids, 2) if n_ids else 0.0,
        "ids_started_after_first_frame": start_after_0,
        "ids_ended_before_last_frame": end_before_last,
        "ids_started_and_ended_during_clip": start_and_end_within,
    }
    if extra:
        out.update(extra)
    return out


def run_pass(model, step, pass_name):
    meta, frames_data = extract_detections(model, step)
    T = meta["sampled_frames"]
    B = meta["total_detections_fed"]

    # 1) Default ByteTrack
    bt_def_cfg = YAML.load(check_yaml("bytetrack.yaml"))
    bt_def = BYTETracker(IterableSimpleNamespace(**bt_def_cfg))
    bt_def.reset()

    # 2) Live-tuned ByteTrack (backend/tracker_live.yaml)
    bt_live_cfg = YAML.load(str(ROOT / "backend" / "tracker_live.yaml"))
    bt_live = BYTETracker(IterableSimpleNamespace(**bt_live_cfg))
    bt_live.reset()

    # 3) StickyTracker (config.py values: confirm_streak=1)
    st_s1 = StickyTracker(
        match_iou=config.LIVE_MATCH_IOU,
        center_thresh=config.LIVE_CENTER_THRESH,
        confirm_streak=config.LIVE_CONFIRM_STREAK,
        max_missed=config.LIVE_MAX_MISSED,
    )

    # 4) StickyTracker sensitivity (confirm_streak=2)
    st_s2 = StickyTracker(
        match_iou=config.LIVE_MATCH_IOU,
        center_thresh=config.LIVE_CENTER_THRESH,
        confirm_streak=2,
        max_missed=config.LIVE_MAX_MISSED,
    )

    bt_def_tracks = defaultdict(list)
    bt_live_tracks = defaultdict(list)
    st1_tracks = defaultdict(list)
    st2_all_candidate_tracks = defaultdict(list)
    st2_confirmed_ids = set()

    frame_logs = []

    for fd in frames_data:
        t = fd["step_idx"]
        frame = fd["frame"]
        kept_boxes = fd["kept_boxes"]
        kept_confs = fd["kept_confs"]
        boxes_np = fd["boxes_np"]

        # Update both ByteTrack instances
        out_def = bt_def.update(boxes_np, frame)
        def_map = {}
        for row in out_def:
            tid = int(row[4])
            det_i = int(row[7])
            def_map[det_i] = tid
            bt_def_tracks[tid].append(t)

        out_live = bt_live.update(boxes_np, frame)
        live_map = {}
        for row in out_live:
            tid = int(row[4])
            det_i = int(row[7])
            live_map[det_i] = tid
            bt_live_tracks[tid].append(t)

        # Update both StickyTracker instances
        res_s1 = st_s1.update(kept_boxes)
        res_s2 = st_s2.update(kept_boxes)

        for bi, (box, conf) in enumerate(zip(kept_boxes, kept_confs)):
            cid1, _, jc1 = res_s1[bi]
            st1_tracks[cid1].append(t)
            cid2, _, jc2 = res_s2[bi]
            st2_all_candidate_tracks[cid2].append(t)
            if jc2:
                st2_confirmed_ids.add(cid2)

            frame_logs.append({
                "pass": pass_name,
                "effective_fps": meta["effective_fps"],
                "step_idx": t,
                "video_frame": fd["video_frame"],
                "box_idx": bi,
                "conf": round(conf, 4),
                "bt_default_id": def_map.get(bi, "unconfirmed"),
                "bt_live_id": live_map.get(bi, "unconfirmed"),
                "sticky_s1_id": cid1,
                "sticky_s2_candidate_id": cid2,
                "sticky_s2_confirmed_now": int(jc2),
            })

    st2_confirmed_tracks = {
        cid: fr for cid, fr in st2_all_candidate_tracks.items() if cid in st2_confirmed_ids
    }
    st2_unconfirmed_cids = [cid for cid in st2_all_candidate_tracks if cid not in st2_confirmed_ids]

    assert st_s1.confirmed_count == len(st1_tracks), "Mismatch in StickyTracker s1 count"
    assert st_s2.confirmed_count == len(st2_confirmed_tracks), "Mismatch in StickyTracker s2 count"

    trackers = {
        "bytetrack_default": summarize_tracks(
            bt_def_tracks, T, B, extra={"config": bt_def_cfg}
        ),
        "bytetrack_live_yaml": summarize_tracks(
            bt_live_tracks, T, B, extra={"config": bt_live_cfg}
        ),
        "sticky_tracker_s1_config": summarize_tracks(
            st1_tracks, T, B,
            extra={
                "config": {
                    "match_iou": config.LIVE_MATCH_IOU,
                    "center_thresh": config.LIVE_CENTER_THRESH,
                    "confirm_streak": config.LIVE_CONFIRM_STREAK,
                    "max_missed": config.LIVE_MAX_MISSED,
                }
            },
        ),
        "sticky_tracker_s2_sensitivity": summarize_tracks(
            st2_confirmed_tracks, T, B,
            extra={
                "note": "Primary metrics count confirmed tracks (streak>=2); dropped boxes are 1-frame unconfirmed candidates.",
                "raw_candidate_ids": len(st2_all_candidate_tracks),
                "unconfirmed_1frame_candidates_dropped": len(st2_unconfirmed_cids),
                "config": {
                    "match_iou": config.LIVE_MATCH_IOU,
                    "center_thresh": config.LIVE_CENTER_THRESH,
                    "confirm_streak": 2,
                    "max_missed": config.LIVE_MAX_MISSED,
                },
            },
        ),
    }
    return meta, trackers, frame_logs


def main():
    print("Loading Run-D checkpoint:", MODEL_PATH, flush=True)
    model = YOLO(str(MODEL_PATH))

    passes = [
        ("3_125fps", 8),
        ("25fps", 1),
    ]
    all_summary = {
        "clip": str(VIDEO_PATH.relative_to(ROOT)),
        "detector": {
            "model": str(MODEL_PATH.relative_to(ROOT)),
            "conf": CONF,
            "dedup_iou": NMS_IOU,
            "imgsz": IMGSZ,
        },
        "caveat": CAVEAT_NOTE,
        "passes": {},
    }
    csv_rows = []
    all_frame_logs = []

    for pname, step in passes:
        print(f"\nRunning pass '{pname}' (step={step})...", flush=True)
        meta, trackers, flogs = run_pass(model, step, pname)
        all_summary["passes"][pname] = {"meta": meta, "trackers": trackers}
        all_frame_logs.extend(flogs)
        for tkey, stats in trackers.items():
            row = {
                "pass": pname,
                "effective_fps": meta["effective_fps"],
                "sampled_frames": meta["sampled_frames"],
                "total_detections_fed": meta["total_detections_fed"],
                "tracker": tkey,
                "unique_ids": stats["unique_ids"],
                "detections_kept": stats["detections_kept"],
                "detections_dropped": stats["detections_dropped"],
                "mean_obs_per_track": stats["mean_obs_per_track"],
                "median_obs_per_track": stats["median_obs_per_track"],
                "single_frame_tracks": stats["single_frame_tracks"],
                "single_frame_share_pct": stats["single_frame_share_pct"],
                "ids_started_after_first_frame": stats["ids_started_after_first_frame"],
                "ids_ended_before_last_frame": stats["ids_ended_before_last_frame"],
                "ids_started_and_ended_during_clip": stats["ids_started_and_ended_during_clip"],
            }
            csv_rows.append(row)
            print(
                f"  {tkey:30s} | IDs={stats['unique_ids']:3d} | "
                f"kept/drop={stats['detections_kept']:4d}/{stats['detections_dropped']:4d} | "
                f"mean/med={stats['mean_obs_per_track']:5.2f}/{stats['median_obs_per_track']:5.2f} | "
                f"1fr={stats['single_frame_tracks']:2d} ({stats['single_frame_share_pct']:5.1f}%) | "
                f"start>0={stats['ids_started_after_first_frame']:2d} end<T-1={stats['ids_ended_before_last_frame']:2d} within={stats['ids_started_and_ended_during_clip']:2d}",
                flush=True,
            )

    (OUT_DIR / "counting_check_summary.json").write_text(
        json.dumps(all_summary, indent=2), encoding="utf-8"
    )
    with open(OUT_DIR / "counting_check_table.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        w.writeheader()
        w.writerows(csv_rows)
    with open(OUT_DIR / "counting_frame_logs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(all_frame_logs[0].keys()))
        w.writeheader()
        w.writerows(all_frame_logs)

    print("\nSaved outputs to", OUT_DIR, flush=True)


if __name__ == "__main__":
    main()
