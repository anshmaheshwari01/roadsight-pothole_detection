import { useEffect, useMemo, useRef, useState } from "react";
import L from "../../lib/leaflet.js";
import "leaflet/dist/leaflet.css";
import "leaflet.markercluster/dist/MarkerCluster.css";
import ReportDetail from "../../components/ReportDetail.jsx";
import { Notice, PageHead } from "../../components/ui.jsx";
import { api } from "../../lib/api.js";
import { useAuth } from "../../lib/auth.jsx";
import { STATUSES, STATUS_LABEL, TIER_COLOR, TIER_LABEL, hasGps, tierOf } from "../../lib/severity.js";
import { usePageTitle } from "../../lib/usePageTitle.js";

export default function MapPage() {
  usePageTitle("Map");
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const [reports, setReports] = useState(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [tier, setTier] = useState("");
  const [density, setDensity] = useState(false);
  const [open, setOpen] = useState(null);
  const box = useRef(null);
  const map = useRef(null);

  const load = () =>
    api("/reports?limit=500")
      .then((r) => {
        setReports(r);
        setError("");
      })
      .catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, []);

  const shown = useMemo(
    () => (reports || []).filter(hasGps).filter((r) => (!status || r.status === status) && (!tier || tierOf(r.severity) === tier)),
    [reports, status, tier]
  );

  // the map itself, created once
  useEffect(() => {
    const m = L.map(box.current, { center: [20.6, 78.9], zoom: 5 });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(m);
    map.current = m;
    return () => {
      m.remove();
      map.current = null;
    };
  }, []);

  // markers: grouped into numbered circles when close together, single dots when zoomed in
  useEffect(() => {
    const m = map.current;
    if (!m) return undefined;
    const cluster = L.markerClusterGroup({
      animate: false,
      animateAddingMarkers: false,
      showCoverageOnHover: false,
      maxClusterRadius: 50,
      iconCreateFunction: (c) => L.divIcon({ html: `<span>${c.getChildCount()}</span>`, className: "cluster", iconSize: [36, 36] }),
    });
    shown.forEach((r) => {
      const t = tierOf(r.severity);
      const marker = L.marker([r.lat, r.lon], {
        icon: L.divIcon({ className: "pin pin-" + t, iconSize: [16, 16] }),
        title: `Report ${r.id}, ${TIER_LABEL[t]} severity`,
        keyboard: true,
      });
      marker.on("click", () => setOpen(r));
      cluster.addLayer(marker);
    });
    m.addLayer(cluster);
    return () => {
      m.removeLayer(cluster);
    };
  }, [shown]);

  // optional density layer: warmer where more severe reports are concentrated
  useEffect(() => {
    const m = map.current;
    // the density layer draws on a canvas: skip it, and keep the markers, in a browser that cannot
    const probe = document.createElement("canvas");
    const canDraw = Boolean(probe.getContext && probe.getContext("2d"));
    if (!m || !density || shown.length === 0 || !canDraw) return undefined;
    const heat = L.heatLayer(
      shown.map((r) => [r.lat, r.lon, Math.min(1, r.severity / 0.6)]),
      { radius: 28, blur: 22, maxZoom: 17, gradient: { 0.25: "#2f7d4f", 0.55: "#d9a21b", 0.85: "#b3261e" } }
    );
    try {
      m.addLayer(heat);
    } catch {
      return undefined; // a browser that blocks canvas drawing: the markers still work
    }
    return () => {
      try {
        m.removeLayer(heat);
      } catch {
        /* nothing to remove */
      }
    };
  }, [shown, density]);

  // fit the view when the set of reports changes
  useEffect(() => {
    const m = map.current;
    if (m && shown.length) m.fitBounds(L.latLngBounds(shown.map((r) => [r.lat, r.lon])), { padding: [30, 30], maxZoom: 16 });
  }, [shown]);

  const total = reports ? reports.length : 0;
  return (
    <>
      <PageHead title="Map">Reports with a GPS position. Nearby reports are grouped into numbered circles; zoom in to see single reports.</PageHead>
      {error ? <Notice kind="error">{error}</Notice> : null}
      <div className="toolbar">
        <label>
          Status{" "}
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Severity tier{" "}
          <select value={tier} onChange={(e) => setTier(e.target.value)}>
            <option value="">All</option>
            {["low", "medium", "high"].map((t) => (
              <option key={t} value={t}>
                {TIER_LABEL[t]}
              </option>
            ))}
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={density} onChange={(e) => setDensity(e.target.checked)} />
          <span>Show where reports are concentrated</span>
        </label>
        <button type="button" className="btn btn-quiet btn-small" onClick={load}>
          Refresh
        </button>
      </div>
      <p className="muted small" role="status">
        {reports ? `${shown.length} report(s) on the map. ${total - reports.filter(hasGps).length} of ${total} have no GPS position and cannot be shown.` : "Loading the reports..."}
      </p>
      <div ref={box} className="map" role="region" aria-label="Map of reports" />
      <div className="legend">
        {["low", "medium", "high"].map((t) => (
          <span key={t}>
            <span className="dot" style={{ background: TIER_COLOR[t] }} />
            {TIER_LABEL[t]} severity
          </span>
        ))}
        <span>Map data from OpenStreetMap contributors. Tier cut-offs are provisional.</span>
      </div>
      {open ? <ReportDetail report={open} canEdit={isAdmin} onClose={() => setOpen(null)} onChanged={load} /> : null}
    </>
  );
}
