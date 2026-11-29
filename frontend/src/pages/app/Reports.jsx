import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import ReportDetail from "../../components/ReportDetail.jsx";
import SecureImage from "../../components/SecureImage.jsx";
import { Empty, Loading, Notice, PageHead, StatusTag, TierTag } from "../../components/ui.jsx";
import { absolute, api } from "../../lib/api.js";
import { useAuth } from "../../lib/auth.jsx";
import { STATUSES, STATUS_LABEL, TIER_LABEL, TIER_LIMITS, fmtNum, fmtTime, hasGps, tierOf } from "../../lib/severity.js";
import { usePageTitle } from "../../lib/usePageTitle.js";

export default function Reports() {
  usePageTitle("Reports");
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const [reports, setReports] = useState(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [tier, setTier] = useState("");
  const [open, setOpen] = useState(null);
  const [query, setQuery] = useState("");

  const load = useCallback(async () => {
    try {
      setReports(await api("/reports?limit=500" + (status ? `&status=${encodeURIComponent(status)}` : "")));
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, [status]);
  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  const shown = useMemo(
    () =>
      (reports || []).filter((r) => {
        if (tier && tierOf(r.severity) !== tier) return false;
        const q = query.trim().toLowerCase();
        if (!q) return true;
        const hay = [String(r.id), r.status, TIER_LABEL[tierOf(r.severity)], r.notes || "", r.model_name || ""].join(" ").toLowerCase();
        return hay.includes(q);
      }),
    [reports, tier, query]
  );

  return (
    <>
      <PageHead title="Reports">{isAdmin ? "Every report from every user." : "The reports saved from your account."}</PageHead>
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
        <label>
          Search{" "}
          <input type="search" placeholder="Report number, status, notes" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <span className="muted">{reports ? `${shown.length} shown (latest 500 at most)` : ""}</span>
      </div>
      {!reports ? (
        <Loading />
      ) : shown.length === 0 ? (
        <Empty title="No reports match">
          <p>
            Reports are saved from the <Link to="/app/live">live camera</Link> when &quot;Save reports&quot; is on.
          </p>
        </Empty>
      ) : (
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Picture</th>
                <th>Report</th>
                <th>Time</th>
                <th>Confidence</th>
                <th>Severity</th>
                <th>Boxes</th>
                <th>GPS</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id} className="clickable" onClick={() => setOpen(r)}>
                  <td>
                    <SecureImage className="thumb" path={r.annotated_url} alt={`Report ${r.id}`} loading="lazy" />
                  </td>
                  <td>
                    #{r.id}
                    {r.duplicate_of ? <div className="muted small">near #{r.duplicate_of}</div> : null}
                  </td>
                  <td>{fmtTime(r.created_at)}</td>
                  <td>{fmtNum(r.confidence)}</td>
                  <td>
                    {fmtNum(r.severity)} <TierTag severity={r.severity} />
                  </td>
                  <td>{r.boxes.length}</td>
                  <td>{hasGps(r) ? `${Number(r.lat).toFixed(4)}, ${Number(r.lon).toFixed(4)}` : "none"}</td>
                  <td>
                    <StatusTag status={r.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="hint">
        Tiers: low below {TIER_LIMITS.mediumFrom}, medium from {TIER_LIMITS.mediumFrom} to below {TIER_LIMITS.highFrom}, high from{" "}
        {TIER_LIMITS.highFrom}. These cut-offs are provisional. Click a row to see the original, the boxes and the heatmap.
      </p>
      {open ? <ReportDetail report={open} canEdit={isAdmin} onClose={() => setOpen(null)} onChanged={load} /> : null}
    </>
  );
}
