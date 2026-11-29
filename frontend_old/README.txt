RoadSight AI reports page (React + Vite)
1. Start the backend first:   uvicorn backend.main:app --port 8000   (from C:\dev\roadsight-ai)
2. In a second terminal:      cd frontend
                              npm install        (the first time only, takes a few minutes)
                              npm run dev
3. Open http://localhost:5173
The page reads reports from the backend (default http://127.0.0.1:8000, change it in src/api.js).
