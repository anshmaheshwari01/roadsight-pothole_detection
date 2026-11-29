"""Per-observation logging for the severity-drift experiment.

One CSV file per live session, in backend/storage/obs/<session>.csv. One row per detected box
per picture. Nothing here changes detection, tracking or reports: main.py calls
log_observations() only when the caller asks for it (obs_log=true), so normal phone use is
unaffected.

The numbers logged are exactly the inputs of the severity formula in main.py, so the formula
can be recomputed later with different weights or a corrected area term.
"""
import csv
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

from backend import config

OBS_DIR = config.STORAGE / "obs"
_LOCK = threading.Lock()

COLUMNS = [
    "ts", "session", "clip", "condition", "frame_idx", "track_id", "just_confirmed",
    "conf", "x1", "y1", "x2", "y2", "img_w", "img_h",
    "box_area", "box_bottom", "box_w", "nearby", "road_importance", "severity",
    "pothole_label", "dist_m", "pitch_deg", "cam_h_m", "ms",
]

_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


def clean_label(value, limit=40):
    """Labels go into a CSV file name or cell: keep letters, digits and _ . - only."""
    return _SAFE.sub("", (value or ""))[:limit]


def log_observations(session, frame_idx, matched, confs, width, height, severity_fn,
                     road_importance, meta, ms):
    """matched: StickyTracker.update() output, (track_id, box, just_confirmed) per box.
    confs: confidence per box, same order. severity_fn: main.severity_score.
    meta: dict with clip, condition, pothole_label, dist_m, pitch_deg, cam_h_m (any may be None)."""
    if not matched:
        return 0
    OBS_DIR.mkdir(parents=True, exist_ok=True)
    path = OBS_DIR / f"{clean_label(session, 30) or 'demo'}.csv"
    ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    rows = []
    for (cid, b, jc), conf in zip(matched, confs):
        x1, y1, x2, y2 = (float(v) for v in b)
        area = max(0.0, (x2 - x1) * (y2 - y1)) / float(width * height)
        sev = severity_fn(float(conf), area, 0)          # nearby reports unknown per frame: 0
        rows.append([
            ts, session, meta.get("clip", ""), meta.get("condition", ""), frame_idx, cid, int(jc),
            round(float(conf), 4), round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1), width, height,
            round(area, 6), round(y2 / height, 4), round((x2 - x1) / width, 4), 0, road_importance, sev,
            meta.get("pothole_label", ""),
            "" if meta.get("dist_m") is None else meta["dist_m"],
            "" if meta.get("pitch_deg") is None else meta["pitch_deg"],
            "" if meta.get("cam_h_m") is None else meta["cam_h_m"],
            ms,
        ])
    with _LOCK:
        new_file = not path.exists()
        with open(path, "a", newline="") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(COLUMNS)
            w.writerows(rows)
    return len(rows)


def reset_session_log(session):
    """Delete the log of one session (called when an experiment run starts clean)."""
    path = OBS_DIR / f"{clean_label(session, 30) or 'demo'}.csv"
    with _LOCK:
        if path.exists():
            path.unlink()
