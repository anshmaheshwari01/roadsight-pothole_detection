"""All settings in one place. Change the model here and nowhere else."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # C:\dev\roadsight-ai

# Model used by the app. Swap this file name when a better model is trained.
MODEL_NAME = "runD-clean2"
MODEL_PATH = ROOT / "models" / "registry" / "runD-clean2_best.pt"

CONF_THRESHOLD = 0.4         # boxes below this confidence are dropped (0.4 is the demo setting; we measured 0.25 to 0.5)
IMGSZ = 640                  # size the model looks at (1280 helps with small, far potholes but is slower)
DEDUP_IOU = 0.5              # two boxes overlapping more than this count as one pothole (1.0 = never merge)
DUPLICATE_RADIUS_M = 25      # a new report this close to an open report counts as a duplicate
ROAD_IMPORTANCE = 0.5        # placeholder until we have real road data (0 to 1)

# Live feed counting (StickyTracker, backend/sticky_tracker.py). We don't use Ultralytics' built-in
# tracker for this: it assumes 25-30 pictures/second with tiny motion between them, but a phone over
# the internet gives us about 2-4 pictures/second, so boxes shift more than it expects. Our own
# frame-to-frame box matching handles that directly, and we can see and tune exactly what it is doing.
LIVE_MATCH_IOU = 0.2         # how much two boxes in consecutive pictures must overlap to count as the same pothole
LIVE_CENTER_THRESH = 1.0     # OR: how close their centres must be, relative to box size (fixes small/far potholes,
                             # whose boxes only need to drift a few pixels before overlap alone calls them "new")
LIVE_CONFIRM_STREAK = 1     # a pothole is counted once matched this many pictures in a row (gaps allowed, see below)
LIVE_MAX_MISSED = 4          # a pothole can go unseen for this many pictures in a row before we forget it
LIVE_JPEG_QUALITY = 80       # quality of the annotated live picture shown on the viewer page

STATUSES = ["detected", "pending-review", "verified", "assigned", "repaired", "rejected"]
CLOSED_STATUSES = ("repaired", "rejected")   # closed reports are ignored when checking duplicates

STORAGE = ROOT / "backend" / "storage"
DB_PATH = ROOT / "backend" / "roadsight.db"

# React dev server addresses that may call this API
ALLOWED_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


# ---------- settings file (added for login) ----------
# backend/.env holds secrets and switches, one KEY=VALUE per line (see backend/.env.example).
# Real environment variables win over the file. Never put backend/.env in git.
def _load_env_file():
    f = Path(__file__).resolve().parent / ".env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()
