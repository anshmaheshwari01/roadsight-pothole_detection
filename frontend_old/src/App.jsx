import { useCallback, useEffect, useState } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { API, getReports, getStats, updateReport } from "./api.js";
import "./styles.css";

const STATUSES = ["detected", "pending-review", "verified", "assigned", "repaired", "rejected"];
const COLORS = {
  detected: "#f0ad4e", "pending-review": "#31b0d5", verified: "#5cb85c",
  assigned: "#8e5ea2", repaired: "#2e9e5b", rejected: "#d9534f",
};
const DELHI = [28.6139, 77.209];
// colour schemes the backend can paint the heatmap in (GET /heatmap/options lists the same names)
const HEAT_SCHEMES = ["turbo", "jet", "hot", "inferno", "magma", "plasma", "viridis", "rainbow", "ocean", "traffic"];
const withParams = (url, params) => url + (url.includes("?") ? "&" : "?") + params;

const when = (iso) => new Date(iso).toLocaleString();
const hasGps = (r) => r.lat !== null && r.lat !== undefined && r.lon !== null && r.lon !== undefined;

function StatusPill({ status }) {
  return <span className="pill" style={{ background: COLORS[status] }}>{status}</span>;
}

function StatusSelect({ value, onChange }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
    </select>
  );
}

function Dashboard({ stats, onOpenList }) {
  if (!stats) return <p className="muted">Loading ...</p>;
  const max = Math.max(1, ...Object.values(stats.by_status));
  return (
    <div>
      <div className="cards">
        <div className="card"><div className="label">Reports</div><div className="value">{stats.total}</div></div>
        <div className="card"><div className="label">Duplicates</div><div className="value">{stats.duplicates}</div></div>
        <div className="card"><div className="label">Average severity</div>
          <div className="value">{stats.average_severity ?? "-"}</div></div>
        <div className="card"><div className="label">Waiting for review</div>
          <div className="value">{stats.by_status.detected + stats.by_status["pending-review"]}</div></div>
      </div>
      <h3>Reports by status</h3>
      <div className="bars">
        {STATUSES.map((s) => (
          <div className="barrow" key={s} onClick={() => onOpenList(s)} title="Show these reports">
            <div className="barlabel">{s}</div>
            <div className="bartrack">
              <div className="barfill" style={{ width: `${(100 * stats.by_status[s]) / max}%`, background: COLORS[s] }} />
            </div>
            <div className="barcount">{stats.by_status[s]}</div>
          </div>
        ))}
      </div>
      <h3>Live pages</h3>
      <p>
        <a href={`${API}/viewer`} target="_blank" rel="noreferrer">Coordinator live view</a>{" | "}
        <a href={`${API}/phone`} target="_blank" rel="noreferrer">Phone camera page</a>{" | "}
        <a href={`${API}/docs`} target="_blank" rel="noreferrer">API documentation</a>
      </p>
      <p className="muted">Severity is a starting formula (confidence, box size, nearby reports, road importance) and is not validated yet.</p>
    </div>
  );
}

function ReportTable({ reports, filter, setFilter, onChange, onOpen }) {
  return (
    <div>
      <div className="toolbar">
        <label>Show: <select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">all statuses</option>
          {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select></label>
        <span className="muted">{reports.length} report(s)</span>
      </div>
      <div className="tablewrap">
        <table>
          <thead>
            <tr><th>Picture</th><th>#</th><th>Time</th><th>Confidence</th><th>Severity</th><th>Boxes</th><th>GPS</th><th>Status</th></tr>
          </thead>
          <tbody>
            {reports.map((r) => (
              <tr key={r.id}>
                <td><img className="thumb" src={API + r.annotated_url} alt="" onClick={() => onOpen(r)} /></td>
                <td>{r.id}{r.duplicate_of ? <div className="muted">copy of #{r.duplicate_of}</div> : null}</td>
                <td>{when(r.created_at)}</td>
                <td>{r.confidence.toFixed(2)}</td>
                <td>{r.severity.toFixed(2)}</td>
                <td>{r.boxes.length}</td>
                <td>{hasGps(r) ? `${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}` : "-"}</td>
                <td><StatusSelect value={r.status} onChange={(s) => onChange(r, s, r.notes)} /></td>
              </tr>
            ))}
            {reports.length === 0 && <tr><td colSpan="8" className="muted">No reports yet. Run the phone page or replay_video.py with "Save reports" on.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function MapView({ reports, onOpen }) {
  const withGps = reports.filter(hasGps);
  const center = withGps.length ? [withGps[0].lat, withGps[0].lon] : DELHI;
  return (
    <div>
      <p className="muted">
        {withGps.length} of {reports.length} report(s) have a GPS position. The map needs internet to load its tiles.
      </p>
      <MapContainer center={center} zoom={withGps.length ? 14 : 11} className="map" key={withGps.length ? "pts" : "none"}>
        <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
        {withGps.map((r) => (
          <CircleMarker key={r.id} center={[r.lat, r.lon]} radius={9}
            pathOptions={{ color: "#222", weight: 1, fillColor: COLORS[r.status], fillOpacity: 0.9 }}>
            <Popup>
              <b>Report #{r.id}</b> <StatusPill status={r.status} /><br />
              severity {r.severity.toFixed(2)}, confidence {r.confidence.toFixed(2)}<br />
              <img src={API + r.annotated_url} alt="" style={{ width: 220, marginTop: 6, cursor: "pointer" }} onClick={() => onOpen(r)} />
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}

function Detail({ report, onClose, onSave }) {
  const [status, setStatus] = useState(report.status);
  const [notes, setNotes] = useState(report.notes || "");
  const [scheme, setScheme] = useState("turbo");
  const [heatMode, setHeatMode] = useState("confidence");
  const [opacity, setOpacity] = useState(0.55);
  return (
    <div className="overlay" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modalhead">
          <h3>Report #{report.id} <StatusPill status={report.status} /></h3>
          <button onClick={onClose}>Close</button>
        </div>
        <div className="pictures">
          <figure><img src={API + report.original_url} alt="original" /><figcaption>Original</figcaption></figure>
          <figure><img src={API + report.annotated_url} alt="annotated" /><figcaption>With boxes</figcaption></figure>
          {report.heatmap_url && (
            <figure>
              <img alt="heatmap" src={API + withParams(report.heatmap_url, `scheme=${scheme}&mode=${heatMode}&opacity=${opacity}`)} />
              <figcaption>Heatmap ({heatMode})</figcaption>
            </figure>
          )}
        </div>
        {report.heatmap_url && (
          <div className="heatbar">
            <label>Colours: <select value={scheme} onChange={(e) => setScheme(e.target.value)}>
              {HEAT_SCHEMES.map((x) => <option key={x} value={x}>{x}</option>)}
            </select></label>
            <label>Heat shows: <select value={heatMode} onChange={(e) => setHeatMode(e.target.value)}>
              <option value="confidence">detector confidence</option>
              <option value="severity">severity score</option>
            </select></label>
            <label>Strength: <input type="range" min="0.2" max="0.9" step="0.05" value={opacity}
              onChange={(e) => setOpacity(Number(e.target.value))} /></label>
          </div>
        )}
        <p className="muted">
          {when(report.created_at)} | model {report.model_name} | confidence {report.confidence.toFixed(2)} |
          severity {report.severity.toFixed(2)} | {report.boxes.length} box(es) |
          GPS {hasGps(report) ? `${report.lat.toFixed(5)}, ${report.lon.toFixed(5)}` : "none"}
          {report.duplicate_of ? ` | copy of #${report.duplicate_of}` : ""}
        </p>
        <label>Status: <StatusSelect value={status} onChange={setStatus} /></label>
        <label className="block">Admin notes
          <textarea rows="3" value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
        <button className="primary" onClick={() => onSave(report, status, notes)}>Save</button>
      </div>
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState("dashboard");
  const [reports, setReports] = useState([]);
  const [stats, setStats] = useState(null);
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState(null);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [r, s] = await Promise.all([getReports(filter), getStats()]);
      setReports(r); setStats(s); setError("");
    } catch (e) {
      setError(`Cannot reach the backend at ${API}. Start it with: uvicorn backend.main:app --port 8000`);
    }
  }, [filter]);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  const change = async (r, status, notes) => {
    try { await updateReport(r.id, status, notes); await refresh(); setOpen(null); }
    catch (e) { setError("Could not save: " + e.message); }
  };

  const tabs = [["dashboard", "Dashboard"], ["reports", "Reports"], ["map", "Map"]];
  return (
    <div className="app">
      <header>
        <h1>RoadSight AI <span className="muted">reports</span></h1>
        <nav>{tabs.map(([k, label]) => (
          <button key={k} className={tab === k ? "tab on" : "tab"} onClick={() => setTab(k)}>{label}</button>
        ))}</nav>
      </header>
      {error && <div className="error">{error}</div>}
      <main>
        {tab === "dashboard" && <Dashboard stats={stats} onOpenList={(s) => { setFilter(s); setTab("reports"); }} />}
        {tab === "reports" && <ReportTable reports={reports} filter={filter} setFilter={setFilter} onChange={change} onOpen={setOpen} />}
        {tab === "map" && <MapView reports={reports} onOpen={setOpen} />}
      </main>
      {open && <Detail report={open} onClose={() => setOpen(null)} onSave={change} />}
    </div>
  );
}
