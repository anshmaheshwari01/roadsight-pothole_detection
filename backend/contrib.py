"""Photo and video checks for users, and the dataset that grows from photos users choose to share.

For users (login needed when ROADSIGHT_AUTH=on):
  POST /analyze/image          upload a photo, get the potholes back at once (nothing is stored unless the
                               user ticks "share this photo")
  POST /analyze/video          upload a video, a background job checks it (one video at a time on the GPU)
  GET  /analyze/video/{job}    progress and, when done, the result; the uploaded video is deleted right after

Privacy rules built in:
  * a photo is stored ONLY if the user ticked the share box; the video itself is never stored
  * stored photos are re-encoded, so GPS and camera data in the photo file are gone
  * stored photos are shown only to admins, through signed links that expire

For admins (always need an admin login):
  GET  /admin/submissions?status=pending       shared photos waiting for a decision
  POST /admin/submissions/{id}/accept          adds the photo and its (corrected) boxes to the dataset
  POST /admin/submissions/{id}/reject          deletes the photo
  GET  /admin/dataset/summary                  counts by condition and split
  GET  /admin/dataset/export                   YOLO-format zip of the accepted photos

The dataset lives in data/user_contrib/ (images/<split>, labels/<split>, manifest.csv). Keep that folder out of
git: it holds photos taken by other people.
"""
import base64
import csv
import json
import queue
import tempfile
import threading
import time
import uuid
import zipfile
from contextlib import closing
from pathlib import Path
from typing import List, Optional

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from backend import config
from backend.heat import SCHEMES as HEAT_SCHEMES, render_heatmap
from backend.auth import AUTH_ON, admin_user, audit, current_user, db, media_url, now_iso
from backend.sticky_tracker import StickyTracker

MAX_IMAGE_MB = 15
MAX_VIDEO_MB = 150
MAX_VIDEO_SECONDS = 120
MAX_IMAGE_SIDE = 1600
VIDEO_SAMPLES_PER_SECOND = 4
CONDITIONS = ("unknown", "day", "dusk", "night", "rain", "fog")
SPLITS = ("test", "train")
CONTRIB_DIR = config.STORAGE / "contrib"
JOB_DIR = config.STORAGE / "tmp"
DATASET_DIR = config.ROOT / "data" / "user_contrib"
LIMITS = {"image": 60, "video": 8}                    # per user per hour

JOBS, JOBS_LOCK, JOB_QUEUE = {}, threading.Lock(), queue.Queue()
_USES, _USES_LOCK, _MANIFEST_LOCK = {}, threading.Lock(), threading.Lock()
_worker = {"started": False}


# ---------- small helpers ----------
def init_tables():
    with closing(db()) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, created_at TEXT NOT NULL,
            image_path TEXT, width INTEGER, height INTEGER,
            predicted_boxes TEXT NOT NULL, condition TEXT, source TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            final_boxes TEXT, is_empty INTEGER, split TEXT, dataset_name TEXT,
            reviewed_by INTEGER, reviewed_at TEXT)""")
        con.commit()


def uid_of(user):
    return None if user is None else user["id"]


def check_rate(user, request_ip, kind):
    key = (uid_of(user) or request_ip, kind)
    now = time.time()
    with _USES_LOCK:
        recent = [t for t in _USES.get(key, []) if t > now - 3600]
        if len(recent) >= LIMITS[kind]:
            raise HTTPException(429, f"Hourly limit reached ({LIMITS[kind]} {kind}s). Try again later.")
        recent.append(now)
        _USES[key] = recent


def clean_condition(raw):
    c = (raw or "unknown").strip().lower()
    return c if c in CONDITIONS else "unknown"


def clean_conf(raw):
    if raw is None:
        return config.CONF_THRESHOLD
    return float(min(max(raw, 0.15), 0.8))


def read_capped(file: UploadFile, max_mb, dest: Optional[Path] = None):
    """Reads an upload in pieces and stops when it is too big. Returns bytes, or writes to dest and returns None."""
    limit, n, parts = int(max_mb * 1e6), 0, []
    out = open(dest, "wb") if dest else None
    try:
        while True:
            chunk = file.file.read(1 << 20)
            if not chunk:
                break
            n += len(chunk)
            if n > limit:
                raise HTTPException(413, f"File too large (limit {max_mb} MB).")
            (out.write(chunk) if out else parts.append(chunk))
    except HTTPException:
        if out:
            out.close()
            dest.unlink(missing_ok=True)
        raise
    if out:
        out.close()
        return None
    return b"".join(parts)


def shrink(img):
    h, w = img.shape[:2]
    s = max(h, w)
    if s > MAX_IMAGE_SIDE:
        k = MAX_IMAGE_SIDE / s
        img = cv2.resize(img, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
    return img


def b64_jpg(img, quality=85):
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


def save_submission(user, img, boxes, condition, source):
    """Stores the photo (re-encoded, so no GPS/EXIF) and a pending row. boxes = the model's predictions."""
    CONTRIB_DIR.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex + ".jpg"
    cv2.imwrite(str(CONTRIB_DIR / name), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    h, w = img.shape[:2]
    with closing(db()) as con:
        cur = con.execute(
            "INSERT INTO submissions (user_id, created_at, image_path, width, height, predicted_boxes, condition, source) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (uid_of(user), now_iso(), f"contrib/{name}", w, h, json.dumps(boxes), condition, source))
        con.commit()
    return cur.lastrowid


def build_router(ctx):
    """ctx brings in what main.py owns: get_model, model_lock, drop_overlaps, severity_score, draw_boxes."""
    init_tables()
    router = APIRouter(tags=["upload"])

    def detect(img, conf):
        with ctx.model_lock:
            r = ctx.get_model().predict(img, imgsz=config.IMGSZ, conf=conf, verbose=False)[0]
        boxes, confs = ctx.drop_overlaps(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), config.DEDUP_IOU)
        return boxes, confs

    def describe(boxes, confs, w, h):
        out = []
        for b, c in zip(boxes, confs):
            area = max(0.0, (b[2] - b[0]) * (b[3] - b[1])) / float(w * h)
            out.append({"x1": round(b[0], 1), "y1": round(b[1], 1), "x2": round(b[2], 1), "y2": round(b[3], 1),
                        "confidence": round(float(c), 3), "severity": ctx.severity_score(float(c), area, 0)})
        return out

    # ---------- photos ----------
    @router.post("/analyze/image")
    def analyze_image(file: UploadFile = File(...), share: bool = Form(False), condition: str = Form("unknown"),
                      conf: Optional[float] = Form(None), scheme: str = Form("turbo"), user=Depends(current_user)):
        check_rate(user, "anon", "image")
        data = read_capped(file, MAX_IMAGE_MB)
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise HTTPException(400, "Could not read this file as a picture (use JPG or PNG).")
        img = shrink(img)
        h, w = img.shape[:2]
        boxes, confs = detect(img, clean_conf(conf))
        dets = describe(boxes, confs, w, h)
        annotated = ctx.draw_boxes(img, dets)
        heat = render_heatmap(img, dets, scheme if scheme in HEAT_SCHEMES else "turbo", "confidence", 0.55, ctx.severity_score)
        sub_id = None
        if share:
            sub_id = save_submission(user, img, dets, clean_condition(condition), "photo")
        return {"width": w, "height": h, "count": len(dets), "detections": dets,
                "max_severity": max((d["severity"] for d in dets), default=None),
                "annotated": b64_jpg(annotated), "heatmap": b64_jpg(heat), "shared": bool(sub_id), "submission_id": sub_id,
                "note": "Severity from a single photo is approximate: the camera distance is unknown."}

    # ---------- videos ----------
    def purge_old_jobs():
        cut = time.time() - 3600
        with JOBS_LOCK:
            for k in [k for k, j in JOBS.items() if j["created"] < cut and j["status"] in ("done", "error")]:
                JOBS.pop(k, None)

    def process(job_id):
        job = JOBS[job_id]
        path = Path(job["path"])
        cap = None
        try:
            job["status"] = "running"
            cap = cv2.VideoCapture(str(path))
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
            step = max(1, round(fps / VIDEO_SAMPLES_PER_SECOND))
            tracker = StickyTracker(config.LIVE_MATCH_IOU, config.LIVE_CENTER_THRESH, 2, config.LIVE_MAX_MISSED)
            tracks, samples, idx = {}, [], 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                idx += 1
                if (idx - 1) % step:
                    continue
                H, W = frame.shape[:2]
                small = cv2.resize(frame, (640, round(H * 640 / W))) if W != 640 else frame
                sh, sw = small.shape[:2]
                boxes, confs = detect(small, job["conf"])
                matched = tracker.update(boxes)
                frame_boxes = []
                for (tid, b, _), c in zip(matched, confs):
                    area = max(0.0, (b[2] - b[0]) * (b[3] - b[1])) / float(sw * sh)
                    sev = ctx.severity_score(float(c), area, 0)
                    frame_boxes.append({"id": tid, "x1": round(b[0] / sw, 4), "y1": round(b[1] / sh, 4),
                                        "x2": round(b[2] / sw, 4), "y2": round(b[3] / sh, 4),
                                        "confidence": round(float(c), 3), "severity": sev})
                    t = tracks.setdefault(tid, {"n": 0, "best": -1.0, "first": idx / fps, "last": 0.0})
                    t["n"] += 1
                    t["last"] = idx / fps
                    if c > t["best"]:
                        t.update(best=float(c), sev=sev, frame=small.copy(), box=list(b),
                                 dets=describe(boxes, confs, sw, sh))
                samples.append({"t": round(idx / fps, 2), "boxes": frame_boxes})
                if total:
                    job["progress"] = min(0.99, idx / total)
            confirmed = {k: v for k, v in tracks.items() if v["n"] >= 2}
            ranked = sorted(confirmed.items(), key=lambda kv: -kv[1]["best"])[:12]
            thumbs = []
            for tid, t in ranked:
                fr = t["frame"].copy()
                b = [int(v) for v in t["box"]]
                cv2.rectangle(fr, (b[0], b[1]), (b[2], b[3]), (60, 160, 255), 3)
                thumbs.append({"id": tid, "first_t": round(t["first"], 2), "last_t": round(t["last"], 2),
                               "best_confidence": round(t["best"], 3), "severity": t["sev"], "seen_in_samples": t["n"],
                               "thumb": b64_jpg(fr, 80)})
            shared = 0
            if job["share"]:
                for tid, t in ranked[:10]:
                    save_submission(job["user"], t["frame"], t["dets"], job["condition"], "video")
                    shared += 1
            job["result"] = {"duration_seconds": round(idx / fps, 1), "fps": round(fps, 1), "step": step,
                             "samples_analyzed": len(samples), "unique_potholes": len(confirmed),
                             "tracks": thumbs, "samples": samples, "shared_frames": shared,
                             "note": "A pothole counts once it is seen in 2 or more sampled pictures; one pothole can "
                                     "occasionally get a second number if it is hidden for a moment."}
            job["progress"], job["status"] = 1.0, "done"
        except Exception as e:                       # shown to the user in plain words, details only in the log
            print("video job failed:", repr(e), flush=True)
            job["status"], job["error"] = "error", "Could not analyse this video."
        finally:
            if cap is not None:
                cap.release()
            path.unlink(missing_ok=True)             # the video is never kept
            job["path"] = None

    def worker():
        while True:
            process(JOB_QUEUE.get())

    @router.post("/analyze/video")
    def analyze_video(file: UploadFile = File(...), share: bool = Form(False), condition: str = Form("unknown"),
                      conf: Optional[float] = Form(None), user=Depends(current_user)):
        check_rate(user, "anon", "video")
        purge_old_jobs()
        JOB_DIR.mkdir(parents=True, exist_ok=True)
        job_id = uuid.uuid4().hex[:16]
        dest = JOB_DIR / f"{job_id}.bin"
        read_capped(file, MAX_VIDEO_MB, dest)
        cap = cv2.VideoCapture(str(dest))
        fps = cap.get(cv2.CAP_PROP_FPS) or 0
        frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        ok = cap.isOpened()
        cap.release()
        if not ok:
            dest.unlink(missing_ok=True)
            raise HTTPException(400, "Could not open this video (try an MP4).")
        if fps and frames / fps > MAX_VIDEO_SECONDS:
            dest.unlink(missing_ok=True)
            raise HTTPException(400, f"Video too long ({int(frames / fps)} s). The limit is {MAX_VIDEO_SECONDS} s.")
        JOBS[job_id] = {"id": job_id, "owner": uid_of(user), "user": user, "status": "queued", "progress": 0.0,
                        "result": None, "error": None, "created": time.time(), "path": str(dest),
                        "share": bool(share), "condition": clean_condition(condition), "conf": clean_conf(conf)}
        if not _worker["started"]:
            _worker["started"] = True
            threading.Thread(target=worker, daemon=True).start()
        JOB_QUEUE.put(job_id)
        return {"job": job_id, "status": "queued"}

    @router.get("/analyze/video/{job_id}")
    def video_status(job_id: str, user=Depends(current_user)):
        job = JOBS.get(job_id)
        if job is None or (AUTH_ON and user is not None and user["role"] != "admin" and job["owner"] != user["id"]):
            raise HTTPException(404, "No such job (it may have expired).")
        out = {"job": job_id, "status": job["status"], "progress": round(job["progress"], 3), "error": job["error"]}
        if job["status"] == "done":
            out["result"] = job["result"]
        return out

    # ---------- admin: review shared photos and grow the dataset ----------
    def sub_dict(r):
        d = dict(r)
        d["predicted_boxes"] = json.loads(d["predicted_boxes"])
        d["final_boxes"] = json.loads(d["final_boxes"]) if d.get("final_boxes") else None
        d["image_url"] = media_url(d["image_path"]) if d.get("image_path") and (config.STORAGE / d["image_path"]).exists() else None
        d.pop("image_path", None)
        return d

    @router.get("/admin/submissions")
    def list_submissions(status: str = "pending", condition: Optional[str] = None, limit: int = 60,
                         admin=Depends(admin_user)):
        if status not in ("pending", "accepted", "rejected"):
            raise HTTPException(400, "status must be pending, accepted or rejected")
        q, args = ("SELECT s.*, u.email AS user_email FROM submissions s LEFT JOIN users u ON u.id = s.user_id "
                   "WHERE s.status = ?"), [status]
        if condition:
            q += " AND s.condition = ?"
            args.append(clean_condition(condition))
        q += " ORDER BY s.id DESC LIMIT ?"
        args.append(max(1, min(limit, 200)))
        with closing(db()) as con:
            return [sub_dict(r) for r in con.execute(q, args).fetchall()]

    class AcceptBody(BaseModel):
        boxes: Optional[List[dict]] = None            # corrected boxes in pixels; None = keep the model's boxes
        empty: bool = False                           # True = "there is NO pothole here" (a clean-road example)
        split: str = "test"

    def get_pending(con, sid):
        row = con.execute("SELECT * FROM submissions WHERE id = ?", (sid,)).fetchone()
        if row is None:
            raise HTTPException(404, "Submission not found.")
        if row["status"] != "pending":
            raise HTTPException(409, f"Already {row['status']}.")
        return row

    @router.post("/admin/submissions/{sid}/accept")
    def accept(sid: int, body: AcceptBody, admin=Depends(admin_user)):
        if body.split not in SPLITS:
            raise HTTPException(400, "split must be 'test' or 'train'")
        with closing(db()) as con:
            row = get_pending(con, sid)
            w, h = row["width"], row["height"]
            raw = [] if body.empty else (body.boxes if body.boxes is not None else json.loads(row["predicted_boxes"]))
            boxes = []
            for b in raw:
                try:
                    x1, y1, x2, y2 = (float(b[k]) for k in ("x1", "y1", "x2", "y2"))
                except (KeyError, TypeError, ValueError):
                    raise HTTPException(400, "each box needs x1, y1, x2, y2")
                x1, x2 = max(0.0, min(x1, x2)), min(float(w), max(x1, x2))
                y1, y2 = max(0.0, min(y1, y2)), min(float(h), max(y1, y2))
                if x2 - x1 >= 4 and y2 - y1 >= 4:
                    boxes.append({"x1": round(x1, 1), "y1": round(y1, 1), "x2": round(x2, 1), "y2": round(y2, 1)})
            if not boxes and not body.empty:
                raise HTTPException(400, "Add at least one box, or choose 'no pothole in this picture'.")
            src = config.STORAGE / row["image_path"]
            if not src.exists():
                raise HTTPException(410, "The picture file is gone.")
            name = f"u{sid:06d}"
            img_dir, lbl_dir = DATASET_DIR / "images" / body.split, DATASET_DIR / "labels" / body.split
            img_dir.mkdir(parents=True, exist_ok=True)
            lbl_dir.mkdir(parents=True, exist_ok=True)
            (img_dir / f"{name}.jpg").write_bytes(src.read_bytes())
            lines = [f"0 {(b['x1'] + b['x2']) / 2 / w:.6f} {(b['y1'] + b['y2']) / 2 / h:.6f} "
                     f"{(b['x2'] - b['x1']) / w:.6f} {(b['y2'] - b['y1']) / h:.6f}" for b in boxes]
            (lbl_dir / f"{name}.txt").write_text("\n".join(lines) + ("\n" if lines else ""))
            with _MANIFEST_LOCK:
                m = DATASET_DIR / "manifest.csv"
                new = not m.exists()
                with open(m, "a", newline="") as f:
                    wr = csv.writer(f)
                    if new:
                        wr.writerow(["name", "split", "condition", "source", "n_boxes", "n_model_boxes", "accepted_at"])
                    wr.writerow([name, body.split, row["condition"], row["source"], len(boxes),
                                 len(json.loads(row["predicted_boxes"])), now_iso()])
            con.execute("UPDATE submissions SET status='accepted', final_boxes=?, is_empty=?, split=?, dataset_name=?, "
                        "reviewed_by=?, reviewed_at=? WHERE id=?",
                        (json.dumps(boxes), int(body.empty), body.split, name, admin["id"], now_iso(), sid))
            con.commit()
        audit(admin["id"], "dataset_accept", f"submission {sid} -> {body.split}/{name}")
        return {"id": sid, "dataset_name": name, "split": body.split, "boxes": len(boxes)}

    @router.post("/admin/submissions/{sid}/reject")
    def reject(sid: int, admin=Depends(admin_user)):
        with closing(db()) as con:
            row = get_pending(con, sid)
            (config.STORAGE / row["image_path"]).unlink(missing_ok=True)       # rejected photos are deleted
            con.execute("UPDATE submissions SET status='rejected', image_path=NULL, reviewed_by=?, reviewed_at=? WHERE id=?",
                        (admin["id"], now_iso(), sid))
            con.commit()
        audit(admin["id"], "dataset_reject", f"submission {sid}")
        return {"id": sid, "status": "rejected"}

    @router.get("/admin/dataset/summary")
    def dataset_summary(admin=Depends(admin_user)):
        with closing(db()) as con:
            by_status = {r["status"]: r["n"] for r in con.execute("SELECT status, COUNT(*) n FROM submissions GROUP BY status")}
            acc = [dict(r) for r in con.execute(
                "SELECT split, condition, COUNT(*) images, SUM(is_empty) empty, "
                "SUM(json_array_length(final_boxes)) boxes FROM submissions WHERE status='accepted' "
                "GROUP BY split, condition ORDER BY split, condition")]
            pend = [dict(r) for r in con.execute(
                "SELECT condition, COUNT(*) n FROM submissions WHERE status='pending' GROUP BY condition")]
        return {"by_status": {k: by_status.get(k, 0) for k in ("pending", "accepted", "rejected")},
                "accepted_by_split_and_condition": acc, "pending_by_condition": pend,
                "folder": str(DATASET_DIR)}

    @router.get("/admin/dataset/export")
    def dataset_export(split: str = "all", admin=Depends(admin_user)):
        if split not in ("all",) + SPLITS:
            raise HTTPException(400, "split must be all, test or train")
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
        tmp.close()
        n = 0
        with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as z:
            for sp in (SPLITS if split == "all" else (split,)):
                for img in sorted((DATASET_DIR / "images" / sp).glob("*.jpg")) if (DATASET_DIR / "images" / sp).exists() else []:
                    z.write(img, f"images/{sp}/{img.name}")
                    lbl = DATASET_DIR / "labels" / sp / (img.stem + ".txt")
                    z.write(lbl, f"labels/{sp}/{lbl.name}")
                    n += 1
            if (DATASET_DIR / "manifest.csv").exists():
                z.write(DATASET_DIR / "manifest.csv", "manifest.csv")
            z.writestr("data.yaml", "path: .\ntrain: images/train\nval: images/test\ntest: images/test\n"
                                    "names:\n  0: pothole\n# val points at the test pictures only so the file loads.\n"
                                    "# Merge these into your own lists; do not train on pictures you keep for testing.\n")
        audit(admin["id"], "dataset_export", f"{split}: {n} pictures")
        return FileResponse(tmp.name, media_type="application/zip", filename=f"roadsight_user_data_{split}.zip",
                            background=BackgroundTask(lambda: Path(tmp.name).unlink(missing_ok=True)))

    return router
