# RoadSight AI

RoadSight AI finds potholes in photos, videos and live camera feeds. It draws a box around each pothole, scores how severe it looks, and saves a report with the picture and the GPS position so a road team can review it and arrange repairs.

It is a college project by **Ansh Maheshwari** and **Agraj Pachauri**, built for roads in India.

> RoadSight AI is a student project. It is not a safety system. Do not use it while driving.

## What it does

- **Check a photo or video:** upload a picture or a dash-camera clip and get boxes, a severity score and a heatmap.
- **Live camera:** open the live feed on a mounted phone. It counts each pothole once and can save a report for each new one.
- **Reports and map:** saved reports appear in a list and on a map, with status from *detected* to *repaired*.
- **Admin area:** review shared photos, change report status, manage users, read the audit log.

## Stack

| Part | Technology |
|---|---|
| Frontend | React, Vite, React Router, Leaflet (maps), Vitest (tests) |
| Backend | Python, FastAPI, Ultralytics YOLO model, OpenCV, SQLite |
| Hosting | Frontend on Vercel. Backend runs on a laptop, exposed through a Cloudflare Tunnel. |

## Project layout

```
roadsight-ai/
├── backend/            FastAPI app (main.py), auth, contact form, tracker, settings
│   ├── migrations/     SQL migrations, run at startup
│   └── .env.example    settings template (copy to .env, never commit .env)
├── frontend/           React app
│   ├── public/         robots.txt, sitemap.xml, icons, social preview image
│   ├── src/            pages, components, lib (api, auth, consent)
│   └── vercel.json     Vercel build and routing settings
├── models/             trained model files (not in git; too large)
└── scripts/            helper scripts, such as creating admin accounts
```

## Run it locally

**Backend** (from the project root):

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy backend\.env.example backend\.env
uvicorn backend.main:app --port 8000
```

**Frontend** (in a second terminal):

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The API docs are at `http://127.0.0.1:8000/docs` when `ROADSIGHT_ENV` is not `production`.

## Configuration

Settings live in `backend/.env`. Never commit that file. See `backend/.env.example` for every option. The frontend reads one value, `VITE_API`, which is the public address of the backend (see `frontend/.env.example`).

## Deploy

1. **Backend:** keep it on your laptop, run `uvicorn backend.main:app --port 8000`, and expose it with `cloudflared tunnel --url http://localhost:8000`. Copy the tunnel address.
2. **Backend CORS:** add your Vercel address to `ROADSIGHT_ORIGINS` in `backend/.env`, for example `https://your-app.vercel.app`.
3. **Frontend:** import the GitHub repo into Vercel, set the root directory to `frontend`, and add `VITE_API` with the tunnel address.

## Privacy and age rules

- Users must be at least 15 years old. Users aged 15 to 17 need a parent or guardian to agree when signing up.
- A cookie banner asks before any analytics or session recording is used.
- Photos are kept only when a user chooses to share them.

See the privacy policy and terms pages in the app.

## Team

- Ansh Maheshwari: anshmaheshwari0112@gmail.com
- Agraj Pachauri

## Status

College project in development. Some features, including the full analytics setup and the complete test run, are still in progress.
