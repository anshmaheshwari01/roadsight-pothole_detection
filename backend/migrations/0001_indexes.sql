-- Migration 0001: indexes for the queries the app runs most often.
-- SQLite: CREATE INDEX IF NOT EXISTS is safe to run more than once and does not change any data.
-- (CREATE INDEX CONCURRENTLY is a Postgres feature; this project uses SQLite, so it is not needed here.)
-- Undo: DROP INDEX IF EXISTS idx_reports_status_created;  DROP INDEX IF EXISTS idx_reports_created;
--       DROP INDEX IF EXISTS idx_reports_gps;   DROP INDEX IF EXISTS idx_users_role_active;

-- Reports list for a user or admin, filtered by status and sorted by newest first.
CREATE INDEX IF NOT EXISTS idx_reports_status_created ON reports(status, id);

-- Admin overview: reports per day (substr(created_at,1,10) >= ?) and the 7-day counts.
CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at);

-- Duplicate check on every new report: open reports that have a GPS position.
CREATE INDEX IF NOT EXISTS idx_reports_gps ON reports(lat, lon);

-- Admin users list and counts filtered by role and active flag.
CREATE INDEX IF NOT EXISTS idx_users_role_active ON users(role, is_active);
