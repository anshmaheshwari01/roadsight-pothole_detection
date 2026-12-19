"""CPU-only verification and summary script for Phase 3 extras:
1. StickyTracker vs ByteTrack track-length and duration statistics from tracker_frame_log.csv
2. Clean JSON summary of google_test_recount.csv (17 images and 16 unique images)
3. Exact check of the 1/790 overlap reported in phase3d_leakage.log (group_level split)
4. Check available qualitative error images and clean TP candidates from clean2_test
"""
import csv
import json
import pickle
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(r"C:\dev\roadsight-ai")
RES = ROOT / "results"


def analyze_tracker_durations():
    log_csv = RES / "tracker_check" / "tracker_frame_log.csv"
    rows = list(csv.DictReader(log_csv.open(encoding="utf-8")))

    bt_frames = defaultdict(list)
    st_frames = defaultdict(list)
    st_confs = defaultdict(list)
    bt_confs = defaultdict(list)

    for r in rows:
        fidx = int(r["sample_idx"])
        conf = float(r["conf"])
        if r["bytetrack_id"] != "unconfirmed":
            tid = int(r["bytetrack_id"])
            bt_frames[tid].append(fidx)
            bt_confs[tid].append(conf)
        sid = int(r["sticky_id"])
        st_frames[sid].append(fidx)
        st_confs[sid].append(conf)

    def summarize(frames_dict):
        lengths = [len(v) for v in frames_dict.values()]
        spans = [max(v) - min(v) + 1 for v in frames_dict.values()]
        return {
            "unique_ids": len(frames_dict),
            "total_observations": sum(lengths),
            "single_frame_tracks": sum(1 for x in lengths if x == 1),
            "multi_frame_tracks": sum(1 for x in lengths if x >= 2),
            "tracks_ge_3_frames": sum(1 for x in lengths if x >= 3),
            "obs_per_track_mean": round(statistics.mean(lengths), 2) if lengths else 0.0,
            "obs_per_track_median": round(statistics.median(lengths), 2) if lengths else 0.0,
            "obs_per_track_max": max(lengths) if lengths else 0,
            "span_samples_mean": round(statistics.mean(spans), 2) if spans else 0.0,
            "span_samples_max": max(spans) if spans else 0,
            "per_track": {
                str(tid): {
                    "obs_count": len(v),
                    "first_sample": min(v),
                    "last_sample": max(v),
                    "span_samples": max(v) - min(v) + 1,
                    "sample_indices": v,
                }
                for tid, v in sorted(frames_dict.items())
            },
        }

    out = {
        "total_boxes_after_conf040_iou050": len(rows),
        "sample_rate_fps": 3.125,
        "sampled_frames": 47,
        "bytetrack": summarize(bt_frames),
        "sticky_tracker": summarize(st_frames),
    }
    out_path = RES / "tracker_check" / "tracker_duration_stats.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Tracker summary written to {out_path}")
    print(f"  ByteTrack: {out['bytetrack']['unique_ids']} IDs, {out['bytetrack']['total_observations']} obs, "
          f"mean {out['bytetrack']['obs_per_track_mean']} obs/track, max {out['bytetrack']['obs_per_track_max']}")
    print(f"  StickyTracker: {out['sticky_tracker']['unique_ids']} IDs, {out['sticky_tracker']['total_observations']} obs, "
          f"single={out['sticky_tracker']['single_frame_tracks']}, multi={out['sticky_tracker']['multi_frame_tracks']}, "
          f"mean {out['sticky_tracker']['obs_per_track_mean']}, median {out['sticky_tracker']['obs_per_track_median']}, "
          f"max {out['sticky_tracker']['obs_per_track_max']}")


def summarize_google_test():
    rows = list(csv.DictReader((RES / "google_test_recount.csv").open(encoding="utf-8")))
    parsed = []
    for r in rows:
        idx = int(r["index"])
        boxes = int(r["runD_boxes_conf040"])
        max_c = float(r["runD_max_conf"])
        true_cnt = int(r["author_true_pothole_count"])
        raw = r["author_detected_of_true_raw"]
        if idx == 1:
            det_cnt = 0
        elif idx == 11:
            det_cnt = 6  # explicitly "same like 10"
        elif "/" in raw:
            a_str, b_str = raw.split()[0].split("/")
            a, b = int(a_str), int(b_str)
            # Note on index 2: user wrote "6/4 but guesses najor ones", where 4 boxes drawn and author meant 4 of 6
            det_cnt = min(a, b) if idx == 2 else a
        else:
            raise ValueError(f"Unparsed raw field at idx={idx}: {raw}")
        parsed.append({
            "index": idx,
            "filename": r["filename"],
            "is_duplicate_of_10": idx == 11,
            "runD_boxes_conf040": boxes,
            "runD_max_conf": max_c,
            "author_detected_potholes": det_cnt,
            "author_true_potholes": true_cnt,
            "author_notes": r["author_notes"],
        })

    unique_rows = [p for p in parsed if not p["is_duplicate_of_10"]]
    summary = {
        "total_images": len(parsed),
        "unique_images": len(unique_rows),
        "duplicate_images_in_folder": ["#11 is identical to #10"],
        "all_17": {
            "images_with_runD_box": sum(1 for p in parsed if p["runD_boxes_conf040"] > 0),
            "images_with_gt_pothole": len(parsed),
            "sum_runD_boxes": sum(p["runD_boxes_conf040"] for p in parsed),
            "sum_author_detected_potholes": sum(p["author_detected_potholes"] for p in parsed),
            "sum_author_true_potholes": sum(p["author_true_potholes"] for p in parsed),
        },
        "unique_16": {
            "images_with_runD_box": sum(1 for p in unique_rows if p["runD_boxes_conf040"] > 0),
            "images_with_gt_pothole": len(unique_rows),
            "sum_runD_boxes": sum(p["runD_boxes_conf040"] for p in unique_rows),
            "sum_author_detected_potholes": sum(p["author_detected_potholes"] for p in unique_rows),
            "sum_author_true_potholes": sum(p["author_true_potholes"] for p in unique_rows),
            "images_all_potholes_found": sum(1 for p in unique_rows if p["author_detected_potholes"] == p["author_true_potholes"]),
            "images_missed_any": sum(1 for p in unique_rows if p["author_detected_potholes"] < p["author_true_potholes"]),
        },
        "rows": parsed,
    }
    out_path = RES / "google_test_summary.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Google test summary -> {out_path}")
    print(f"  All 17: {summary['all_17']}")
    print(f"  Unique 16: {summary['unique_16']}")


def check_group_level_one_overlap():
    # Reproduce the exact test_leakage_rate check on leakage_experiment/group_level_*.txt
    cfg_dir = RES / "leakage_experiment"
    if not (cfg_dir / "group_level_train.txt").exists() or not (cfg_dir / "group_level_test.txt").exists():
        print("group_level split txt not found yet.")
        return
    tr_paths = [Path(l.strip()) for l in (cfg_dir / "group_level_train.txt").read_text().splitlines() if "RDD2022Pothole" not in l and l.strip()]
    te_paths = [Path(l.strip()) for l in (cfg_dir / "group_level_test.txt").read_text().splitlines() if "RDD2022Pothole" not in l and l.strip()]

    POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
    cache = pickle.loads((ROOT / "data" / "hash_cache.pkl").read_bytes())

    def h(p):
        st = p.stat()
        k = (str(p), st.st_size, int(st.st_mtime))
        if k in cache:
            return cache[k]
        img = cv2.imread(str(p))
        g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
        f = np.packbits((g[:, 1:] > g[:, :-1]).flatten())
        gf = cv2.flip(img, 1)
        g2 = cv2.resize(cv2.cvtColor(gf, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
        ff = np.packbits((g2[:, 1:] > g2[:, :-1]).flatten())
        return f, ff

    H_tr = np.array([h(p)[0] for p in tr_paths], np.uint8).reshape(-1, 8)
    HF_tr = np.array([h(p)[1] for p in tr_paths], np.uint8).reshape(-1, 8)
    H_te = np.array([h(p)[0] for p in te_paths], np.uint8).reshape(-1, 8)
    HF_te = np.array([h(p)[1] for p in te_paths], np.uint8).reshape(-1, 8)

    d_orig = POP[np.bitwise_xor(H_te[:, None, :], H_tr[None, :, :])].sum(axis=2, dtype=np.int16)
    d_flip = POP[np.bitwise_xor(H_te[:, None, :], HF_tr[None, :, :])].sum(axis=2, dtype=np.int16)
    d_rev = POP[np.bitwise_xor(HF_te[:, None, :], H_tr[None, :, :])].sum(axis=2, dtype=np.int16)
    d_min = np.minimum(d_orig, d_flip)
    ii, jj = np.nonzero(d_min <= 8)
    matches = []
    for i, j in zip(ii, jj):
        matches.append({
            "test_path": str(te_paths[i]),
            "train_path": str(tr_paths[j]),
            "dist_te_vs_tr": int(d_orig[i, j]),
            "dist_te_vs_flip_tr": int(d_flip[i, j]),
            "dist_flip_te_vs_tr": int(d_rev[i, j]),
        })
    out_path = RES / "leakage_experiment" / "group_level_overlap_detail.json"
    out_path.write_text(json.dumps({"count": len(matches), "matches": matches}, indent=2), encoding="utf-8")
    print(f"Group-level overlap detail ({len(matches)} pairs) -> {out_path}")
    for m in matches:
        print(" ", m)


if __name__ == "__main__":
    analyze_tracker_durations()
    summarize_google_test()
    check_group_level_one_overlap()
