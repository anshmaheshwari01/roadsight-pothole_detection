import { useEffect, useState } from "react";
import { Loading, Notice, PageHead } from "../../components/ui.jsx";
import { api, fetchBlobUrl } from "../../lib/api.js";
import { usePageTitle } from "../../lib/usePageTitle.js";

function SessionView({ session, onClose }) {
  const [url, setUrl] = useState(null);
  const [msg, setMsg] = useState("Loading");
  useEffect(() => {
    let alive = true;
    let current = null;
    let timer = 0;
    const tick = async () => {
      try {
        const u = await fetchBlobUrl(`/live/latest.jpg?session=${encodeURIComponent(session)}`);
        if (!alive) return URL.revokeObjectURL(u);
        if (current) URL.revokeObjectURL(current);
        current = u;
        setUrl(u);
        setMsg("");
      } catch (e) {
        if (alive) setMsg(e.message);
      }
      if (alive) timer = setTimeout(tick, 1500);
    };
    tick();
    return () => {
      alive = false;
      clearTimeout(timer);
      if (current) URL.revokeObjectURL(current);
    };
  }, [session]);
  return (
    <section className="panel" aria-label={`Live picture of session ${session}`}>
      <div className="modal-head">
        <h2>Live picture, session {session}</h2>
        <button type="button" className="btn btn-quiet btn-small" onClick={onClose}>
          Close
        </button>
      </div>
      {url ? <img src={url} alt="Latest picture from the live camera, with boxes" style={{ maxHeight: 480 }} /> : null}
      {msg ? <p className="muted">{msg}</p> : null}
    </section>
  );
}

const fmtUptime = (s) => `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;

export default function System() {
  usePageTitle("System");
  const [h, setH] = useState(null);
  const [error, setError] = useState("");
  const [view, setView] = useState(null);

  useEffect(() => {
    let alive = true;
    const load = () =>
      api("/admin/health")
        .then((x) => {
          if (alive) {
            setH(x);
            setError("");
          }
        })
        .catch((e) => alive && setError(e.message));
    load();
    const t = setInterval(load, 5000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  return (
    <>
      <PageHead title="System">Whether the server and the model are working. Refreshes every 5 seconds.</PageHead>
      {error ? <Notice kind="error">{error}</Notice> : null}
      {!h ? (
        !error && <Loading />
      ) : (
        <>
          {!h.model_loaded ? (
            <Notice kind="warn">The model is not loaded. Photo checks and the live camera will load it on first use, which can take a while.</Notice>
          ) : null}
          {!h.login_required ? <Notice kind="warn">Login is switched off on the server. Anyone who can reach it can use the data pages.</Notice> : null}
          <div className="panel">
            <h2>Server</h2>
            <dl className="facts">
              <dt>Status</dt>
              <dd>{h.status}</dd>
              <dt>Uptime</dt>
              <dd>{fmtUptime(h.uptime_seconds)}</dd>
              <dt>Model</dt>
              <dd>
                {h.model} ({h.model_loaded ? "loaded" : "not loaded"}), confidence threshold {h.conf_threshold}, picture size {h.imgsz}
              </dd>
              <dt>Graphics card</dt>
              <dd>{h.gpu || "none in use (or the model is not loaded yet)"}</dd>
              <dt>Reports</dt>
              <dd>{h.reports}</dd>
              <dt>Users</dt>
              <dd>{h.users}</dd>
              <dt>Database size</dt>
              <dd>{h.database_mb} MB</dd>
              <dt>Stored pictures</dt>
              <dd>{h.storage_mb} MB</dd>
            </dl>
          </div>
          <div className="panel">
            <h2>Live camera sessions</h2>
            {h.live_sessions.length ? (
              <div className="tablewrap">
                <table>
                  <thead>
                    <tr>
                      <th>Session</th>
                      <th>Owner (user id)</th>
                      <th>Pictures</th>
                      <th>Per second</th>
                      <th>Last picture</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {h.live_sessions.map((s) => (
                      <tr key={s.session}>
                        <td>{s.session}</td>
                        <td>{s.owner === null || s.owner === undefined ? "none" : s.owner}</td>
                        <td>{s.frames}</td>
                        <td>{s.fps}</td>
                        <td>{s.seconds_since_last_frame === null ? "never" : `${s.seconds_since_last_frame} s ago`}</td>
                        <td>
                          <button type="button" className="btn btn-quiet btn-small" onClick={() => setView(s.session)}>
                            Watch
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="muted">No live camera has sent pictures since the server started.</p>
            )}
          </div>
          {view ? <SessionView session={view} onClose={() => setView(null)} /> : null}
        </>
      )}
    </>
  );
}
