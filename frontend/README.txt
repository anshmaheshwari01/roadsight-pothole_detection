RoadSight AI website (React + Vite)

One-time setup
  1. Rename your old frontend folder to frontend_old, then unzip this folder as frontend.
  2. cd frontend
  3. npm install

Everyday use
  npm run dev        the site on http://localhost:5173 (the backend must be running on port 8000)
  npm run build      builds the site into frontend/dist, which the backend serves at http://127.0.0.1:8000/
  npm test           runs the automatic tests (42 of them)
  npm run prelaunch  checks the launch gate and the design rules (see below)

Before launch, edit src/config.js
  operator, contactEmail and domain must be real. legalReviewed stays false until a qualified
  person has read src/pages/Legal.jsx (privacy policy and terms). npm run prelaunch fails until then.

What npm run prelaunch checks
  em dashes, emoji, gradients, large rounded corners, purple colours, animation and cursor effects,
  "made with" tags, placeholder text, the favicon files, the privacy and terms routes, and config.js.
  It also prints a checklist for what a program cannot judge (copy, photos, real devices, the domain).

Keep these out of git (add them to .gitignore)
  backend/.env
  backend/.jwt_secret
  backend/storage/
  backend/roadsight.db
  data/user_contrib/
  frontend/node_modules/
  frontend/dist/
