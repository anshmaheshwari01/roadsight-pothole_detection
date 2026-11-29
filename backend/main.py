"""RoadSight AI backend. Run from the project root:
    uvicorn backend.main:app --port 8000
Then open http://127.0.0.1:8000/docs   (phone page: /phone   coordinator page: /viewer)

The model is loaded and warmed up once, when the server starts (see the startup event near the
bottom of the imports section) - not on the first picture from a phone. That first-picture delay is
what was costing 2-3 minutes mid-demo before; now it happens once, quietly, while the server starts.
"""
import json
import math
import os
import re
import sqlite3
import sys
import threading
import time
import types
import uuid
from contextlib import closing
from datetime import datetime, timezone
from typing import Optional

import cv2
import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend import config
from backend.auth import (AUTH_ON, PRODUCTION, admin_router, admin_user, current_user, extra_origins, init_auth_tables,
                          report_dict, router as auth_router, staff_user, verify_media)
from backend.contrib import build_router as build_upload_router
from backend.heat import MODES as HEAT_MODES, SCHEMES as HEAT_SCHEMES, render_heatmap
from backend.obs_log import clean_label, log_observations
from backend.sticky_tracker import StickyTracker

# ---------- folders, app, model ----------
for sub in ("original", "annotated"):
    (config.STORAGE / sub).mkdir(parents=True, exist_ok=True)

app = FastAPI(title="RoadSight AI", docs_url=None if PRODUCTION else "/docs", redoc_url=None,
              openapi_url=None if PRODUCTION else "/openapi.json")

HEAVY_PER_MINUTE = 900           # picture or live frames per address per minute (live camera sends several per second)
_heavy_hits = {}
_heavy_lock = threading.Lock()


@app.middleware("http")
async def security_headers(request, call_next):
    # Simple per-address limit on the heavy endpoints (picture analysis and the live feed).
    if request.method == "POST" and request.url.path in ("/predict", "/live/frame"):
        ip = (request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")) or ""
        now = time.time()
        with _heavy_lock:
            hits = [t for t in _heavy_hits.get(ip, []) if now - t < 60]
            if len(hits) >= HEAVY_PER_MINUTE:
                from fastapi.responses import JSONResponse
                return JSONResponse({"detail": "Too many requests. Please wait a minute."}, status_code=429,
                                    headers={"Retry-After": "60"})
            hits.append(now)
            _heavy_hits[ip] = hits
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Permissions-Policy", "camera=(self), geolocation=(self), microphone=()")
    if PRODUCTION:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return resp

app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS + extra_origins(),
                   allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type", "ngrok-skip-browser-warning"])
app.include_router(auth_router)        # /auth/register, /auth/login, /auth/admin/login, /auth/me
app.include_router(admin_router)       # /admin/overview, /admin/users, /admin/audit (admins only)
START_TIME = time.time()


@app.get("/heatmap/options")
def heatmap_options():
    return {"schemes": HEAT_SCHEMES, "modes": list(HEAT_MODES)}


@app.get("/files/{kind}/{name}")
def get_file(kind: str, name: str, e: Optional[int] = None, s: Optional[str] = None,
             scheme: str = "turbo", mode: str = "confidence", opacity: float = 0.55):
    """Pictures. Replaces the old open /files folder: only the two picture folders, only our own file names,
    and with login on the link must carry a valid, unexpired signature (made by the API when it lists reports)."""
    if kind == "heat":      # /files/heat/<report id>.jpg?scheme=turbo&mode=confidence|severity&opacity=0.55
        if not re.fullmatch(r"\d{1,9}\.jpg", name):
            raise HTTPException(404, "Not found.")
        if AUTH_ON and not verify_media(f"heat/{name}", e, s):
            raise HTTPException(403, "This picture link has expired or is not valid. Reload the page.")
        with closing(db()) as con:
            row = con.execute("SELECT original_path, boxes FROM reports WHERE id = ?", (int(name[:-4]),)).fetchone()
        src = config.STORAGE / row["original_path"] if row else None
        img = cv2.imread(str(src)) if src is not None and src.exists() else None
        if img is None:
            raise HTTPException(404, "Not found.")
        out = render_heatmap(img, json.loads(row["boxes"]), scheme, mode, opacity, severity_score)
        ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 88])
        return Response(content=buf.tobytes(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})
    if kind not in ("original", "annotated", "contrib") or not re.fullmatch(r"[0-9a-f]{32}\.jpg", name):
        raise HTTPException(404, "Not found.")
    if AUTH_ON and not verify_media(f"{kind}/{name}", e, s):
        raise HTTPException(403, "This picture link has expired or is not valid. Reload the page.")
    f = config.STORAGE / kind / name
    if not f.exists():
        raise HTTPException(404, "Not found.")
    return FileResponse(f, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


_model = None
MODEL_LOCK = threading.Lock()      # one picture at a time through the model (live feed, uploads, video jobs)


def get_model():
    """The one shared, already-loaded model. Loaded and warmed up at startup (see below)."""
    global _model
    if _model is None:
        from ultralytics import YOLO
        _model = YOLO(str(config.MODEL_PATH))
    return _model


@app.on_event("startup")
def warm_up():
    """Loads the model and runs one throwaway picture through it right now, while the server is
    starting, so the GPU and the model are already warm before anyone's phone sends the first
    real picture. This is what removes the long "stuck waiting" delay at the start of a demo."""
    if os.environ.get("ROADSIGHT_NO_MODEL") == "1":
        print("ROADSIGHT_NO_MODEL=1: starting WITHOUT the model (login/admin pages only).", flush=True)
        return
    print("Loading and warming up the model ...", flush=True)
    t0 = time.perf_counter()
    model = get_model()
    blank = np.full((480, 640, 3), 114, np.uint8)
    model.predict(blank, imgsz=config.IMGSZ, conf=config.CONF_THRESHOLD, verbose=False)
    print(f"Model ready in {time.perf_counter() - t0:.1f} s.", flush=True)


# ---------- database (plain SQLite) ----------
def db():
    con = sqlite3.connect(config.DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with closing(db()) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                original_path TEXT NOT NULL,
                annotated_path TEXT NOT NULL,
                confidence REAL NOT NULL,
                boxes TEXT NOT NULL,
                lat REAL,
                lon REAL,
                severity REAL NOT NULL,
                status TEXT NOT NULL,
                notes TEXT,
                duplicate_of INTEGER,
                model_name TEXT NOT NULL,
                conf_threshold REAL NOT NULL
            )""")
        con.commit()


init_db()
init_auth_tables()          # users, audit_log, and reports.user_id
with closing(db()) as _con:
    _con.execute("""CREATE TABLE IF NOT EXISTS contact_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL, name TEXT, email TEXT NOT NULL, message TEXT NOT NULL, ip TEXT)""")
    # Indexes from backend/migrations/0001_indexes.sql (safe to run again).
    _migration = (config.ROOT / "backend" / "migrations" / "0001_indexes.sql").read_text(encoding="utf-8")
    _con.executescript(_migration)
    _con.commit()


row_to_dict = report_dict        # same job as before, but picture links are signed when login is on


def sees_all(user):
    """No login (dev) or an admin sees every report; a normal user sees only their own."""
    return user is None or user["role"] == "admin"


def uid_of(user):
    return None if user is None else user["id"]


# ---------- helpers ----------
def distance_m(lat1, lon1, lat2, lon2):
    """Great-circle distance in metres (haversine formula)."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def box_iou(a, b):
    """Overlap of two boxes [x1, y1, x2, y2]: 0 = none, 1 = identical."""
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def drop_overlaps(boxes, confs, iou_limit):
    """Keep the most confident box and drop any box that overlaps a kept one by more than iou_limit."""
    order = sorted(range(len(boxes)), key=lambda i: -confs[i])
    kept = []
    for i in order:
        if all(box_iou(boxes[i], boxes[j]) <= iou_limit for j in kept):
            kept.append(i)
    return [boxes[i] for i in kept], [confs[i] for i in kept]


def draw_boxes(img, detections):
    """Draw our final boxes (after merging overlaps) on a copy of the image."""
    out = img.copy()
    scale = max(0.5, img.shape[1] / 1000)
    for d in detections:
        p1, p2 = (int(d["x1"]), int(d["y1"])), (int(d["x2"]), int(d["y2"]))
        cv2.rectangle(out, p1, p2, (60, 160, 255), max(2, int(2 * scale)))
        tag = f"#{d['id']} " if d.get("id") is not None else ""
        cv2.putText(out, f"{tag}{d['confidence']:.2f}", (p1[0], max(15, p1[1] - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5 * scale, (60, 200, 255), 1, cv2.LINE_AA)
    return out


def severity_score(best_conf, area_fraction, nearby_reports):
    """Starting formula: 0.4 confidence + 0.3 box area + 0.2 nearby reports + 0.1 road importance.
    The scaling of area and nearby reports is a placeholder, not validated."""
    area_score = min(area_fraction / 0.10, 1.0)
    nearby_score = min(nearby_reports / 5, 1.0)
    score = (0.4 * best_conf + 0.3 * area_score + 0.2 * nearby_score + 0.1 * config.ROAD_IMPORTANCE)
    return round(score, 3)


def clean_gps(lat, lon):
    if lat == 0 and lon == 0:
        lat = lon = None
    if (lat is None) != (lon is None):
        raise HTTPException(400, "Send both lat and lon, or neither.")
    if lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise HTTPException(400, "lat must be -90..90 and lon must be -180..180.")
    return lat, lon


def read_image(upload):
    img = cv2.imdecode(np.frombuffer(upload.file.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Could not read the uploaded file as an image.")
    return img


def save_report(img, detections, lat, lon, user_id=None):
    """Saves the pictures and one report row. Used by /predict and by the live feed."""
    height, width = img.shape[:2]
    duplicate_of, nearby = None, 0
    if lat is not None:
        with closing(db()) as con:
            rows = con.execute(
                "SELECT id, lat, lon FROM reports WHERE lat IS NOT NULL AND status NOT IN (?, ?)",
                config.CLOSED_STATUSES).fetchall()
        best = None
        for row in rows:
            d = distance_m(lat, lon, row["lat"], row["lon"])
            if d <= config.DUPLICATE_RADIUS_M:
                nearby += 1
                if best is None or d < best:
                    best, duplicate_of = d, row["id"]

    best_conf = max(d["confidence"] for d in detections)
    biggest = max((d["x2"] - d["x1"]) * (d["y2"] - d["y1"]) for d in detections) / (width * height)
    severity = severity_score(best_conf, biggest, nearby)

    name = uuid.uuid4().hex + ".jpg"
    original_path, annotated_path = f"original/{name}", f"annotated/{name}"
    cv2.imwrite(str(config.STORAGE / original_path), img)
    cv2.imwrite(str(config.STORAGE / annotated_path), draw_boxes(img, detections))
    with closing(db()) as con:
        cur = con.execute(
            """INSERT INTO reports (created_at, original_path, annotated_path, confidence, boxes,
                                    lat, lon, severity, status, notes, duplicate_of,
                                    model_name, conf_threshold, user_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), original_path,
             annotated_path, round(best_conf, 3), json.dumps(detections), lat, lon, severity,
             "detected", None, duplicate_of, config.MODEL_NAME, config.CONF_THRESHOLD, user_id))
        con.commit()
        row = con.execute("SELECT * FROM reports WHERE id = ?", (cur.lastrowid,)).fetchone()
    return row_to_dict(row)


def page(name):
    f = config.ROOT / "backend" / name
    if not f.exists():
        raise HTTPException(404, f"backend/{name} is missing.")
    return FileResponse(f, media_type="text/html")


# ---------- pages and health ----------
@app.get("/health")
def health():
    return {"status": "ok", "model": config.MODEL_NAME, "conf_threshold": config.CONF_THRESHOLD}


@app.get("/phone")
def phone_page():
    return page("phone.html")


@app.get("/viewer")
def viewer_page():
    """Open this as http://127.0.0.1:8000/viewer on the SAME laptop that runs the server - not
    through the phone's tunnel - or the live picture has to travel out to the internet and back
    for no reason, which is most of what made it feel laggy."""
    return page("viewer.html")


# ---------- single picture ----------
@app.post("/predict")
def predict(file: UploadFile = File(...),
            lat: Optional[float] = Form(None),
            lon: Optional[float] = Form(None),
            save: bool = Form(True),
            user=Depends(current_user)):
    """Upload an image, get the pothole boxes back, and (optionally) save a report."""
    lat, lon = clean_gps(lat, lon)
    img = read_image(file)
    height, width = img.shape[:2]

    with MODEL_LOCK:
        result = get_model().predict(img, imgsz=config.IMGSZ, conf=config.CONF_THRESHOLD, verbose=False)[0]
    boxes, confs = drop_overlaps(result.boxes.xyxy.tolist(), result.boxes.conf.tolist(), config.DEDUP_IOU)
    detections = [{"x1": round(b[0], 1), "y1": round(b[1], 1), "x2": round(b[2], 1),
                   "y2": round(b[3], 1), "confidence": round(c, 3)} for b, c in zip(boxes, confs)]

    response = {"image_width": width, "image_height": height, "model": config.MODEL_NAME,
                "conf_threshold": config.CONF_THRESHOLD, "detections": detections, "report": None}
    if detections and save:
        response["report"] = save_report(img, detections, lat, lon, uid_of(user))
    return response


# ---------- live feed with our own frame-to-frame tracking ----------
LIVE = {}
LIVE_LOCK = threading.Lock()


def session_name(raw):
    name = (raw or "demo").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,30}", name):
        raise HTTPException(400, "session must be 1 to 30 letters, digits, - or _")
    return name


def live_state(name):
    with LIVE_LOCK:
        s = LIVE.get(name)
        if s is None:
            s = {"tracker": StickyTracker(config.LIVE_MATCH_IOU, config.LIVE_CENTER_THRESH, config.LIVE_CONFIRM_STREAK,
                                          config.LIVE_MAX_MISSED),
                 "lock": threading.Lock(), "frames": 0, "saved": 0, "boxes_now": 0, "jpg": None,
                 "events": [], "last_frame": 0.0, "fps": 0.0, "last_ms": 0.0, "owner": None}
            LIVE[name] = s
        return s


def check_session(s, user, claim=False):
    """With login on, a live session belongs to the first user who sends pictures to it; admins may look at any."""
    if not AUTH_ON or user is None or user["role"] == "admin":
        return
    with LIVE_LOCK:
        if s.get("owner") is None:
            if claim:
                s["owner"] = user["id"]
        elif s["owner"] != user["id"]:
            raise HTTPException(403, "This live session belongs to another user. Use a different session name.")


@app.post("/live/frame")
def live_frame(file: UploadFile = File(...),
               session: str = Form("demo"),
               save: bool = Form(False),
               lat: Optional[float] = Form(None),
               lon: Optional[float] = Form(None),
               obs_log: bool = Form(False),            # experiment logging, off for normal phone use
               frame_idx: Optional[int] = Form(None),
               clip: str = Form(""),
               condition: str = Form(""),
               pothole_label: str = Form(""),
               dist_m: Optional[float] = Form(None),
               pitch_deg: Optional[float] = Form(None),
               cam_h_m: Optional[float] = Form(None),
               user=Depends(current_user)):
    """One picture from the phone. Matches boxes to the previous picture's boxes (see
    sticky_tracker.py), counts each pothole once it has been seen in a couple of pictures in a row,
    keeps the latest annotated picture for the viewer, and (optionally) saves a report per new pothole."""
    name = session_name(session)
    lat, lon = clean_gps(lat, lon)
    img = read_image(file)
    height, width = img.shape[:2]
    s = live_state(name)
    check_session(s, user, claim=True)

    t0 = time.perf_counter()
    with s["lock"]:
        with MODEL_LOCK:
            r = get_model().predict(img, imgsz=config.IMGSZ, conf=config.CONF_THRESHOLD, verbose=False)[0]
        boxes, confs = drop_overlaps(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), config.DEDUP_IOU)
        matched = s["tracker"].update(boxes)   # one (candidate_id, box, just_confirmed) per box,
                                                # in the SAME ORDER as boxes, so zipping with confs below is safe

        detections, new = [], []
        for (cid, b, just_confirmed), conf in zip(matched, confs):
            d = {"id": cid, "x1": round(b[0], 1), "y1": round(b[1], 1), "x2": round(b[2], 1),
                 "y2": round(b[3], 1), "confidence": round(conf, 3)}
            detections.append(d)
            if just_confirmed:
                new.append(d)
                s["events"].append({"time": datetime.now().strftime("%H:%M:%S"), "id": cid,
                                    "confidence": d["confidence"]})

        s["frames"] += 1
        s["events"] = s["events"][-30:]
        s["boxes_now"] = len(detections)
        ok, buf = cv2.imencode(".jpg", draw_boxes(img, detections),
                               [cv2.IMWRITE_JPEG_QUALITY, config.LIVE_JPEG_QUALITY])
        if ok:
            s["jpg"] = buf.tobytes()
        now = time.time()
        if s["last_frame"]:
            inst = 1.0 / max(now - s["last_frame"], 1e-3)
            s["fps"] = inst if s["fps"] == 0 else 0.8 * s["fps"] + 0.2 * inst
        s["last_frame"] = now
        s["last_ms"] = round(1000 * (time.perf_counter() - t0), 1)

        if obs_log:      # one CSV row per box, for the severity-drift experiment (see backend/obs_log.py)
            log_observations(name, s["frames"] if frame_idx is None else frame_idx, matched, confs,
                             width, height, severity_score, config.ROAD_IMPORTANCE,
                             {"clip": clean_label(clip), "condition": clean_label(condition),
                              "pothole_label": clean_label(pothole_label), "dist_m": dist_m,
                              "pitch_deg": pitch_deg, "cam_h_m": cam_h_m}, s["last_ms"])

        report_id = None
        if save and new:
            report_id = save_report(img, detections, lat, lon, uid_of(user))["id"]
            s["saved"] += 1

        return {"session": name, "frame": s["frames"], "image_width": width, "image_height": height,
                "detections": detections, "new_potholes": len(new),
                "unique_potholes": s["tracker"].confirmed_count,
                "boxes_now": len(detections), "report_id": report_id, "ms": s["last_ms"]}


@app.get("/live/latest.jpg")
def live_latest(session: str = "demo", user=Depends(current_user)):
    s = LIVE.get(session_name(session))
    if s is not None:
        check_session(s, user)
    if s is None or s["jpg"] is None:
        raise HTTPException(404, "No picture yet.")
    return Response(content=s["jpg"], media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/live/stats")
def live_stats(session: str = "demo", user=Depends(current_user)):
    s = LIVE.get(session_name(session))
    if s is not None:
        check_session(s, user)
    if s is None:
        return {"exists": False, "frames": 0, "unique_potholes": 0, "boxes_now": 0, "saved_reports": 0,
                "fps": 0, "seconds_since_last_frame": None, "model": config.MODEL_NAME, "events": []}
    return {"exists": True, "frames": s["frames"], "unique_potholes": s["tracker"].confirmed_count,
            "boxes_now": s["boxes_now"], "saved_reports": s["saved"], "fps": round(s["fps"], 1),
            "seconds_since_last_frame": round(time.time() - s["last_frame"], 1) if s["last_frame"] else None,
            "model": config.MODEL_NAME, "ms_per_frame": s["last_ms"], "events": s["events"][-12:][::-1]}


@app.post("/live/reset")
def live_reset(session: str = "demo", user=Depends(current_user)):
    name = session_name(session)
    s = LIVE.get(name)
    if s is not None:
        check_session(s, user)
    with LIVE_LOCK:
        LIVE.pop(name, None)
    return {"reset": True}


# ---------- saved reports ----------
@app.get("/reports")
def list_reports(status: Optional[str] = None, limit: int = 100, user=Depends(current_user)):
    if status is not None and status not in config.STATUSES:
        raise HTTPException(400, f"status must be one of {config.STATUSES}")
    where, args = [], []
    if not sees_all(user):
        where.append("user_id = ?")
        args.append(user["id"])
    if status:
        where.append("status = ?")
        args.append(status)
    query = "SELECT * FROM reports" + (" WHERE " + " AND ".join(where) if where else "")
    query += " ORDER BY id DESC LIMIT ?"
    args.append(max(1, min(limit, 500)))
    with closing(db()) as con:
        rows = con.execute(query, args).fetchall()
    return [row_to_dict(r) for r in rows]


@app.get("/reports/{report_id}")
def get_report(report_id: int, user=Depends(current_user)):
    with closing(db()) as con:
        row = con.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    if row is None or (not sees_all(user) and row["user_id"] != user["id"]):
        raise HTTPException(404, "Report not found.")
    return row_to_dict(row)


class StatusUpdate(BaseModel):
    status: str
    notes: Optional[str] = None


@app.patch("/reports/{report_id}/status")
def update_status(report_id: int, body: StatusUpdate, user=Depends(staff_user)):
    if body.status not in config.STATUSES:
        raise HTTPException(400, f"status must be one of {config.STATUSES}")
    with closing(db()) as con:
        row = con.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Report not found.")
        notes = body.notes if body.notes is not None else row["notes"]
        con.execute("UPDATE reports SET status = ?, notes = ? WHERE id = ?",
                    (body.status, notes, report_id))
        con.commit()
        row = con.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    return row_to_dict(row)


@app.get("/stats")
def stats(user=Depends(current_user)):
    w, a = ("", []) if sees_all(user) else (" WHERE user_id = ?", [user["id"]])
    with closing(db()) as con:
        total = con.execute("SELECT COUNT(*) FROM reports" + w, a).fetchone()[0]
        by_status = {s: 0 for s in config.STATUSES}
        for row in con.execute("SELECT status, COUNT(*) AS n FROM reports" + w + " GROUP BY status", a):
            by_status[row["status"]] = row["n"]
        dups = con.execute("SELECT COUNT(*) FROM reports" + (w + " AND" if w else " WHERE") +
                           " duplicate_of IS NOT NULL", a).fetchone()[0]
        avg = con.execute("SELECT AVG(severity) FROM reports" + w, a).fetchone()[0]
    return {"total": total, "by_status": by_status, "duplicates": dups,
            "average_severity": round(avg, 3) if avg is not None else None}


# ---------- admin: is the system healthy? ----------
@app.get("/admin/health")
def admin_health(admin=Depends(admin_user)):
    storage = sum(f.stat().st_size for f in config.STORAGE.rglob("*") if f.is_file())
    torch = sys.modules.get("torch")
    gpu = torch.cuda.get_device_name(0) if torch is not None and torch.cuda.is_available() else None
    with closing(db()) as con:
        n_reports = con.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
        n_users = con.execute("SELECT COUNT(*) FROM users WHERE role = 'user'").fetchone()[0]
    now = time.time()
    with LIVE_LOCK:
        sessions = [{"session": n, "frames": v["frames"], "owner": v.get("owner"), "fps": round(v["fps"], 1),
                     "seconds_since_last_frame": round(now - v["last_frame"], 1) if v["last_frame"] else None}
                    for n, v in LIVE.items()]
    return {"status": "ok", "login_required": AUTH_ON, "model": config.MODEL_NAME, "model_loaded": _model is not None,
            "conf_threshold": config.CONF_THRESHOLD, "imgsz": config.IMGSZ, "gpu": gpu,
            "uptime_seconds": int(now - START_TIME), "database_mb": round(config.DB_PATH.stat().st_size / 1e6, 2),
            "storage_mb": round(storage / 1e6, 1), "reports": n_reports, "users": n_users, "live_sessions": sessions}


# ---------- photos and videos from users, and the shared-photo dataset (backend/contrib.py) ----------
app.include_router(build_upload_router(types.SimpleNamespace(
    get_model=get_model, model_lock=MODEL_LOCK, drop_overlaps=drop_overlaps,
    severity_score=severity_score, draw_boxes=draw_boxes)))


# ---------- contact form (public; spam-protected with a honeypot and a per-address limit) ----------
class ContactBody(BaseModel):
    name: Optional[str] = None
    email: str
    message: str
    website: Optional[str] = ""        # honeypot: real people never fill this in


CONTACT_WINDOW_S, CONTACT_MAX_PER_IP = 3600, 5
_contact_hits = {}
_contact_lock = threading.Lock()


@app.post("/contact")
def contact(body: ContactBody, request: Request):
    if (body.website or "").strip():
        return {"sent": True}                      # pretend success for bots, store nothing
    ip = (request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")) or ""
    now = time.time()
    with _contact_lock:
        hits = [t for t in _contact_hits.get(ip, []) if now - t < CONTACT_WINDOW_S]
        if len(hits) >= CONTACT_MAX_PER_IP:
            raise HTTPException(429, "Too many messages from this address. Please try again later.")
        hits.append(now)
        _contact_hits[ip] = hits
    email = body.email.strip().lower()
    if not re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}", email):
        raise HTTPException(400, "Enter a valid email address.")
    message = body.message.strip()
    if not (10 <= len(message) <= 2000):
        raise HTTPException(400, "The message must be 10 to 2000 characters.")
    name = (body.name or "").strip()[:80] or None
    with closing(db()) as con:
        con.execute("INSERT INTO contact_messages (created_at, name, email, message, ip) VALUES (?, ?, ?, ?, ?)",
                    (datetime.now(timezone.utc).isoformat(timespec="seconds"), name, email, message, ip))
        con.commit()
    return {"sent": True}


# ---------- the website itself: frontend/dist, made with  cd frontend; npm run build ----------
# Serving it from here means one address for the pages and the API: no CORS settings, one tunnel, one domain.
DIST = config.ROOT / "frontend" / "dist"
API_PREFIXES = ("auth", "admin", "files", "live", "analyze", "reports", "stats", "heatmap", "health", "predict",
                "docs", "redoc", "openapi.json")
CSP = ("default-src 'self'; img-src 'self' data: blob: https://tile.openstreetmap.org; "
       "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; media-src 'self' blob:; "
       "font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")

if (DIST / "index.html").exists():
    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def website(full_path: str):
        if full_path.split("/", 1)[0] in API_PREFIXES:
            raise HTTPException(404, "Not found.")
        if full_path:
            f = (DIST / full_path).resolve()
            if f.is_file() and DIST.resolve() in f.parents:             # favicon.svg, robots.txt ...
                return FileResponse(f, headers={"Cache-Control": "public, max-age=3600"})
        # any other address is a page of the single-page app (/, /login, /app/reports ...)
        return FileResponse(DIST / "index.html", headers={"Content-Security-Policy": CSP, "Cache-Control": "no-cache"})
else:
    print("frontend/dist not found, so the website is not served (build it: cd frontend; npm run build). "
          "The API still works.", flush=True)
