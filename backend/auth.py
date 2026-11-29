"""Accounts, login, tokens, signed picture links and the audit log.

Two modes, chosen by the environment variable ROADSIGHT_AUTH:
  off (default)  the app works exactly as before; a valid login token, if sent, is still used to
                 mark who made a report, and /admin/* always needs an admin login.
  on             every data endpoint needs a login; normal users see only their own reports and
                 sessions; only admins can change report status or open /admin/*.

Settings (environment variables):
  ROADSIGHT_ENV=dev|production                  production = login always on, API docs hidden, strict headers
  ROADSIGHT_AUTH=on|off
  ROADSIGHT_SECRET=<32+ random characters>      required when AUTH is on (signs login tokens and picture links)
  ROADSIGHT_OPEN_REGISTRATION=1|0               1 = anyone can create a normal user account (default 1)
  ROADSIGHT_TOKEN_HOURS=12                      how long a login lasts
  ROADSIGHT_ORIGINS=https://a.example,https://b.example   extra browser addresses allowed to call the API

  ROADSIGHT_ADMIN_EMAILS=a@x.com,b@y.com        the ONLY addresses that can ever be admins (put it in backend/.env)

Admin accounts are never created through the website: use scripts/create_admins.py. They log in on their
own page (POST /auth/admin/login); the normal login refuses them and public sign-up refuses their e-mail
addresses. An admin token only works while the e-mail is still on the ROADSIGHT_ADMIN_EMAILS list.
"""
import base64
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import date, datetime, timezone
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from backend import config

PRODUCTION = os.environ.get("ROADSIGHT_ENV", "dev").strip().lower() == "production"
AUTH_ON = PRODUCTION or os.environ.get("ROADSIGHT_AUTH", "off").strip().lower() in ("on", "1", "true", "yes")
OPEN_REGISTRATION = os.environ.get("ROADSIGHT_OPEN_REGISTRATION", "1").strip().lower() in ("1", "true", "on", "yes")
TOKEN_HOURS = int(os.environ.get("ROADSIGHT_TOKEN_HOURS", "12"))
_env_secret = os.environ.get("ROADSIGHT_SECRET", "")
if AUTH_ON and len(_env_secret) < 32:
    raise RuntimeError("ROADSIGHT_AUTH is on but ROADSIGHT_SECRET is missing or shorter than 32 characters. "
                       "Make one with:  python -c \"import secrets; print(secrets.token_hex(32))\"")
SECRET = _env_secret or secrets.token_hex(32)     # off mode: a random secret per start (tokens die on restart)
ADMIN_EMAILS = [e.strip().lower() for e in os.environ.get("ROADSIGHT_ADMIN_EMAILS", "").split(",") if e.strip()]
ADMIN_TOKEN_HOURS = 4                              # admins have to log in again sooner
MEDIA_BUCKET = 3600                                # picture links last 1 to 2 hours

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")


def extra_origins():
    return [o.strip() for o in os.environ.get("ROADSIGHT_ORIGINS", "").split(",") if o.strip()]


def db():
    con = sqlite3.connect(config.DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- tables ----------
def init_auth_tables():
    with closing(db()) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            name TEXT,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            last_login TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL, user_id INTEGER, action TEXT NOT NULL, detail TEXT, ip TEXT)""")
        ucols = [r["name"] for r in con.execute("PRAGMA table_info(users)")]
        if "name" not in ucols:
            con.execute("ALTER TABLE users ADD COLUMN name TEXT")
        for col in ("date_of_birth TEXT", "parent_email TEXT", "parent_consent_at TEXT"):
            if col.split()[0] not in ucols:
                con.execute(f"ALTER TABLE users ADD COLUMN {col}")
        has_reports = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reports'").fetchone()
        if has_reports:
            cols = [r["name"] for r in con.execute("PRAGMA table_info(reports)")]
            if "user_id" not in cols:
                con.execute("ALTER TABLE reports ADD COLUMN user_id INTEGER")
            con.execute("CREATE INDEX IF NOT EXISTS idx_reports_user ON reports(user_id)")
        con.commit()


# ---------- passwords (scrypt from the standard library) ----------
def hash_password(pw):
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()


def verify_password(pw, stored):
    try:
        _, salt, h = stored.split("$")
        got = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(got, base64.b64decode(h))
    except Exception:
        return False


_DUMMY = hash_password("not-a-real-password")      # so an unknown email costs the same time as a wrong password


def check_password_rules(pw, minimum=8):
    if not (minimum <= len(pw) <= 128):
        raise HTTPException(400, f"password must be {minimum} to 128 characters")


def create_user(email, password, role="user", minimum=8, name=None):
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "that does not look like an email address")
    check_password_rules(password, minimum)
    name = (name or "").strip()[:60] or None
    with closing(db()) as con:
        try:
            cur = con.execute("INSERT INTO users (email, name, password_hash, role, is_active, created_at) VALUES (?,?,?,?,1,?)",
                              (email, name, hash_password(password), role, now_iso()))
            con.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "an account with this email already exists")
        return cur.lastrowid


def upsert_user(email, password, role="user", name=None, minimum=10):
    """For scripts/create_admins.py: creates the account, or resets the password of an existing one."""
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise ValueError("that does not look like an email address")
    if not (minimum <= len(password) <= 128):
        raise ValueError(f"password must be {minimum} to 128 characters")
    with closing(db()) as con:
        row = con.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if row:
            con.execute("UPDATE users SET password_hash=?, role=?, is_active=1, name=COALESCE(?, name) WHERE id=?",
                        (hash_password(password), role, name, row["id"]))
            uid = row["id"]
        else:
            uid = con.execute("INSERT INTO users (email, name, password_hash, role, is_active, created_at) VALUES (?,?,?,?,1,?)",
                              (email, name, hash_password(password), role, now_iso())).lastrowid
        con.commit()
    return uid


# ---------- audit ----------
def client_ip(request):
    return (request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")) or ""


def audit(user_id, action, detail="", ip=""):
    with closing(db()) as con:
        con.execute("INSERT INTO audit_log (ts, user_id, action, detail, ip) VALUES (?,?,?,?,?)",
                    (now_iso(), user_id, action, str(detail)[:300], ip))
        con.commit()


# ---------- failed-login limits (in memory; reset when the server restarts) ----------
_FAILS = {}
_FAIL_LOCK = threading.Lock()
WINDOW_S, MAX_PER_EMAIL, MAX_PER_IP = 600, 8, 30


def _recent(key):
    t = time.time()
    lst = [x for x in _FAILS.get(key, []) if t - x < WINDOW_S]
    _FAILS[key] = lst
    return lst


def too_many_failures(email, ip):
    with _FAIL_LOCK:
        return len(_recent(("e", email))) >= MAX_PER_EMAIL or len(_recent(("i", ip))) >= MAX_PER_IP


def note_failure(email, ip):
    with _FAIL_LOCK:
        _FAILS.setdefault(("e", email), []).append(time.time())
        _FAILS.setdefault(("i", ip), []).append(time.time())


def clear_failures(email):
    with _FAIL_LOCK:
        _FAILS.pop(("e", email), None)


# ---------- tokens and who is calling ----------
def make_token(user):
    user = dict(user)                     # accepts a dict or a database row
    now = int(time.time())
    hours = min(TOKEN_HOURS, ADMIN_TOKEN_HOURS) if user.get("role") == "admin" else TOKEN_HOURS
    return jwt.encode({"sub": str(user["id"]), "iat": now, "exp": now + hours * 3600}, SECRET, algorithm="HS256")


def user_from_token(token):
    """Returns the user row (as dict) or None. Role and active flag come from the database, not the token."""
    try:
        data = jwt.decode(token, SECRET, algorithms=["HS256"])
        uid = int(data["sub"])
    except Exception:
        return None
    with closing(db()) as con:
        row = con.execute("SELECT id, email, name, role, is_active FROM users WHERE id = ?", (uid,)).fetchone()
    if row is None or not row["is_active"]:
        return None
    if row["role"] == "admin" and row["email"] not in ADMIN_EMAILS:
        return None                      # being an admin needs the role AND a place on the allow-list
    return dict(row)


_bearer = HTTPBearer(auto_error=False)


def current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer)):
    user = user_from_token(creds.credentials) if creds else None
    if AUTH_ON and user is None:
        raise HTTPException(401, "login required", headers={"WWW-Authenticate": "Bearer"})
    return user


def admin_user(user=Depends(current_user)):
    """Strict: always needs a real admin login, whatever ROADSIGHT_AUTH is."""
    if user is None or user["role"] != "admin":
        raise HTTPException(403, "admin only")
    return user


def staff_user(user=Depends(current_user)):
    """Used for report status changes: open while AUTH is off (as before), admin only when AUTH is on."""
    if AUTH_ON and (user is None or user["role"] != "admin"):
        raise HTTPException(403, "admin only")
    return user


# ---------- signed picture links ----------
def _sig(path, exp):
    return hmac.new(SECRET.encode(), f"{path}|{exp}".encode(), hashlib.sha256).hexdigest()[:32]


def media_url(path):
    """path like 'annotated/<name>.jpg'. With AUTH off: the plain address. With AUTH on: a link that expires
    (the expiry is rounded to the hour so the address stays the same while the page refreshes)."""
    if not AUTH_ON:
        return "/files/" + path
    exp = (int(time.time()) // MEDIA_BUCKET + 2) * MEDIA_BUCKET
    return f"/files/{path}?e={exp}&s={_sig(path, exp)}"


def verify_media(path, exp, sig):
    if exp is None or not sig or exp < time.time():
        return False
    return hmac.compare_digest(_sig(path, exp), sig)


# ---------- report rows with picture links ----------
def report_dict(row):
    """One report row as the website sees it: boxes decoded, picture links (signed when AUTH is on)."""
    import json
    d = dict(row)
    d["boxes"] = json.loads(d["boxes"])
    d["original_url"] = media_url(d["original_path"])
    d["annotated_url"] = media_url(d["annotated_path"])
    d["heatmap_url"] = media_url(f"heat/{d['id']}.jpg")      # add &scheme=turbo&mode=confidence&opacity=0.55
    return d


# ---------- routes ----------
router = APIRouter(prefix="/auth", tags=["auth"])


class Credentials(BaseModel):
    email: str
    password: str


class RegisterBody(Credentials):
    name: Optional[str] = None
    date_of_birth: str                       # YYYY-MM-DD, checked against MIN_AGE below
    parent_email: Optional[str] = None       # required when under ADULT_AGE
    parent_consent: bool = False             # the parent or guardian agrees (required when under ADULT_AGE)


MIN_AGE = 15     # younger than this: no account
ADULT_AGE = 18   # 15 to 17: a parent or guardian must consent


def age_in_years(dob, today=None):
    today = today or datetime.now(timezone.utc).date()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def check_age(date_of_birth, parent_email, parent_consent):
    """Returns (is_minor, parent_email_clean). Raises HTTPException when the rules are not met."""
    try:
        dob = date.fromisoformat(date_of_birth)
    except ValueError:
        raise HTTPException(400, "Enter a valid date of birth.")
    if dob > datetime.now(timezone.utc).date():
        raise HTTPException(400, "Enter a valid date of birth.")
    age = age_in_years(dob)
    if age < MIN_AGE:
        raise HTTPException(403, f"You must be at least {MIN_AGE} years old to create an account.")
    if age >= ADULT_AGE:
        return False, None
    parent = (parent_email or "").strip().lower()
    if not EMAIL_RE.match(parent):
        raise HTTPException(400, "Users aged 15 to 17 need a parent or guardian email address.")
    if not parent_consent:
        raise HTTPException(400, "A parent or guardian must agree before a user aged 15 to 17 can sign up.")
    return True, parent


def _session_reply(row):
    return {"token": make_token(row), "email": row["email"], "name": row["name"] if "name" in row.keys() else None,
            "role": row["role"], "expires_hours": min(TOKEN_HOURS, ADMIN_TOKEN_HOURS) if row["role"] == "admin" else TOKEN_HOURS}


@router.get("/config")
def auth_config():
    return {"auth_required": AUTH_ON, "open_registration": OPEN_REGISTRATION}


@router.post("/register")
def register(body: RegisterBody, request: Request):
    if not OPEN_REGISTRATION:
        raise HTTPException(403, "registration is closed")
    ip = client_ip(request)
    with _FAIL_LOCK:
        if len(_recent(("r", ip))) >= 10:
            raise HTTPException(429, "too many sign-ups from this address, try later")
        _FAILS.setdefault(("r", ip), []).append(time.time())
    email = body.email.strip().lower()
    if email in ADMIN_EMAILS:                       # looks exactly like an address that is already taken
        raise HTTPException(409, "an account with this email already exists")
    is_minor, parent_email = check_age(body.date_of_birth, body.parent_email, body.parent_consent)
    uid = create_user(email, body.password, role="user", name=body.name)      # role is always 'user' here
    with closing(db()) as con:
        con.execute("UPDATE users SET date_of_birth = ?, parent_email = ?, parent_consent_at = ? WHERE id = ?",
                    (body.date_of_birth, parent_email, now_iso() if is_minor else None, uid))
        con.commit()
    audit(uid, "register", email, ip)
    with closing(db()) as con:
        row = con.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return _session_reply(row)                      # signed in straight away


def _do_login(body, request, admin):
    email, ip = body.email.strip().lower()[:254], client_ip(request)
    if too_many_failures(email, ip):
        raise HTTPException(429, "too many failed attempts, wait 10 minutes", headers={"Retry-After": "600"})
    with closing(db()) as con:
        row = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    ok = verify_password(body.password, row["password_hash"] if row else _DUMMY)
    if row:
        role_ok = (row["role"] == "admin" and row["email"] in ADMIN_EMAILS) if admin else row["role"] == "user"
    else:
        role_ok = False
    if not (row and ok and row["is_active"] and role_ok):
        note_failure(email, ip)
        audit(row["id"] if row else None, "admin_login_failed" if admin else "login_failed", email, ip)
        raise HTTPException(401, "wrong email or password")
    clear_failures(email)
    with closing(db()) as con:
        con.execute("UPDATE users SET last_login = ? WHERE id = ?", (now_iso(), row["id"]))
        con.commit()
    audit(row["id"], "admin_login" if admin else "login", "", ip)
    return _session_reply(row)


@router.post("/login")
def login(body: Credentials, request: Request):
    return _do_login(body, request, admin=False)


@router.post("/admin/login")
def admin_login(body: Credentials, request: Request):
    return _do_login(body, request, admin=True)


@router.get("/me")
def me(user=Depends(current_user)):
    if user is None:
        raise HTTPException(401, "not logged in")
    return {"id": user["id"], "email": user["email"], "name": user.get("name"), "role": user["role"]}


# ---------- admin endpoints (always need a real admin login) ----------
admin_router = APIRouter(prefix="/admin", tags=["admin"])


@admin_router.get("/overview")
def admin_overview(admin=Depends(admin_user)):
    from datetime import timedelta
    today = datetime.now(timezone.utc).date()
    since7 = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec="seconds")
    since24 = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
    first_day = (today - timedelta(days=13)).isoformat()
    with closing(db()) as con:
        def one(q, a=()):
            return con.execute(q, a).fetchone()[0]
        by_status = {s: 0 for s in config.STATUSES}
        for r in con.execute("SELECT status, COUNT(*) n FROM reports GROUP BY status"):
            by_status[r["status"]] = r["n"]
        per_day = {r["d"]: r["n"] for r in con.execute(
            "SELECT substr(created_at,1,10) d, COUNT(*) n FROM reports WHERE substr(created_at,1,10) >= ? GROUP BY d", (first_day,))}
        hist = [0] * 10
        for r in con.execute("SELECT severity FROM reports"):
            hist[max(0, min(int(r["severity"] * 10), 9))] += 1
        top = [dict(r) for r in con.execute(
            """SELECT u.id, u.email, u.name, COUNT(r.id) reports FROM users u
               JOIN reports r ON r.user_id = u.id GROUP BY u.id ORDER BY reports DESC LIMIT 5""")]
        avg = one("SELECT AVG(severity) FROM reports")
        return {
            "users_total": one("SELECT COUNT(*) FROM users WHERE role='user'"),
            "users_active": one("SELECT COUNT(*) FROM users WHERE role='user' AND is_active=1"),
            "users_new_7d": one("SELECT COUNT(*) FROM users WHERE role='user' AND created_at >= ?", (since7,)),
            "logins_24h": one("SELECT COUNT(*) FROM audit_log WHERE action='login' AND ts >= ?", (since24,)),
            "reports_total": one("SELECT COUNT(*) FROM reports"),
            "reports_without_owner": one("SELECT COUNT(*) FROM reports WHERE user_id IS NULL"),
            "reports_with_gps": one("SELECT COUNT(*) FROM reports WHERE lat IS NOT NULL"),
            "duplicates": one("SELECT COUNT(*) FROM reports WHERE duplicate_of IS NOT NULL"),
            "average_severity": round(avg, 3) if avg is not None else None,
            "by_status": by_status,
            "reports_per_day": [{"day": (today - timedelta(days=i)).isoformat(),
                                 "count": per_day.get((today - timedelta(days=i)).isoformat(), 0)} for i in range(13, -1, -1)],
            "severity_histogram": [{"from": i / 10, "to": (i + 1) / 10, "count": hist[i]} for i in range(10)],
            "top_users": top,
        }


@admin_router.get("/users")
def admin_users(admin=Depends(admin_user)):
    with closing(db()) as con:
        rows = con.execute(
            """SELECT u.id, u.email, u.name, u.role, u.is_active, u.created_at, u.last_login,
                      COUNT(r.id) AS reports, MAX(r.created_at) AS last_report, AVG(r.severity) AS avg_severity
               FROM users u LEFT JOIN reports r ON r.user_id = u.id GROUP BY u.id ORDER BY u.id""").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["is_active"] = bool(d["is_active"])
        d["avg_severity"] = round(d["avg_severity"], 3) if d["avg_severity"] is not None else None
        out.append(d)
    return out


@admin_router.get("/users/{uid}/reports")
def admin_user_reports(uid: int, limit: int = 100, admin=Depends(admin_user)):
    with closing(db()) as con:
        if con.execute("SELECT 1 FROM users WHERE id = ?", (uid,)).fetchone() is None:
            raise HTTPException(404, "user not found")
        rows = con.execute("SELECT * FROM reports WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                           (uid, max(1, min(limit, 500)))).fetchall()
    return [report_dict(r) for r in rows]


class ActiveBody(BaseModel):
    is_active: bool


@admin_router.patch("/users/{uid}")
def admin_set_active(uid: int, body: ActiveBody, request: Request, admin=Depends(admin_user)):
    with closing(db()) as con:
        row = con.execute("SELECT id, email, role FROM users WHERE id = ?", (uid,)).fetchone()
        if row is None:
            raise HTTPException(404, "user not found")
        if row["role"] == "admin":
            raise HTTPException(400, "admin accounts are managed with scripts/create_admins.py")
        con.execute("UPDATE users SET is_active = ? WHERE id = ?", (int(body.is_active), uid))
        con.commit()
    audit(admin["id"], "user_enabled" if body.is_active else "user_disabled", row["email"], client_ip(request))
    return {"id": uid, "is_active": body.is_active}


@admin_router.get("/audit")
def admin_audit(limit: int = 100, admin=Depends(admin_user)):
    with closing(db()) as con:
        rows = con.execute(
            """SELECT a.id, a.ts, a.user_id, u.email, a.action, a.detail, a.ip
               FROM audit_log a LEFT JOIN users u ON u.id = a.user_id ORDER BY a.id DESC LIMIT ?""",
            (max(1, min(limit, 500)),)).fetchall()
    return [dict(r) for r in rows]
