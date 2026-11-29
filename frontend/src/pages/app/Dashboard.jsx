import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BarList } from "../../components/charts.jsx";
import ReportDetail from "../../components/ReportDetail.jsx";
import SecureImage from "../../components/SecureImage.jsx";
import { Empty, Loading, Notice, PageHead, Stat, StatusTag, TierTag } from "../../components/ui.jsx";
import { absolute, api } from "../../lib/api.js";
import { useAuth } from "../../lib/auth.jsx";
import { STATUSES, STATUS_LABEL, fmtNum, fmtTime, hasGps, tierOf } from "../../lib/severity.js";
import { usePageTitle } from "../../lib/usePageTitle.js";

export default function Dashboard() {
  usePageTitle("Dashboard");
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const [reports, setReports] = useState(null);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(null);

  const load = useCallback(async () => {
    try {
      const [r, s] = await Promise.all([api("/reports?limit=500"), api("/stats")]);
      setReports(r);
      setStats(s);
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, []);
  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  const actions = (
    <>
      <Link className="btn" to="/app/check">
        Check a photo or video
      </Link>
      <Link className="btn btn-secondary" to="/app/live">
        Start the live camera
      </Link>
    </>
  );

  if (!stats || !reports) {
    return (
      <>
        <PageHead title="Dashboard" actions={actions} />
        {error ? <Notice kind="error">{error}</Notice> : <Loading />}
      </>
    );
  }

  const tiers = { low: 0, medium: 0, high: 0 };
  reports.forEach((r) => (tiers[tierOf(r.severity)] += 1));
  const waiting = (stats.by_status.detected || 0) + (stats.by_status["pending-review"] || 0);

  return (
    <>
      <PageHead title="Dashboard" actions={actions}>
        {isAdmin ? "All reports from all users." : "Your reports."}
      </PageHead>
      {error ? <Notice kind="error">{error}</Notice> : null}
      <div className="stats">
        <Stat label="Reports" value={stats.total} />
        <Stat label="Waiting for review" value={waiting} note="detected or pending review" />
        <Stat label="Average severity" value={fmtNum(stats.average_severity)} />
        <Stat label="With a GPS position" value={reports.filter(hasGps).length} note={`of the latest ${reports.length}`} />
      </div>

      {stats.total === 0 ? (
        <Empty title="No reports yet">
          <p>
            A report is saved when you turn on &quot;Save reports&quot; in the live camera and it finds a pothole. A photo or video
            check shows you the result but does not save a report.
          </p>
          <div className="btn-row" style={{ justifyContent: "center" }}>
            <Link className="btn" to="/app/live">
              Open the live camera
            </Link>
            <Link className="btn btn-secondary" to="/app/check">
              Check a photo or video
            </Link>
          </div>
        </Empty>
      ) : (
        <>
          <div className="two">
            <div className="panel">
              <h2>By severity tier</h2>
              <BarList items={[{ label: "Low", value: tiers.low }, { label: "Medium", value: tiers.medium }, { label: "High", value: tiers.high }]} />
              <p className="hint">Tier cut-offs are provisional. Based on the latest {reports.length} reports.</p>
            </div>
            <div className="panel">
              <h2>By status</h2>
              <BarList items={STATUSES.map((s) => ({ label: STATUS_LABEL[s], value: stats.by_status[s] || 0 }))} />
            </div>
          </div>
          <h2>Latest reports</h2>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Picture</th>
                  <th>Report</th>
                  <th>Time</th>
                  <th>Severity</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {reports.slice(0, 6).map((r) => (
                  <tr key={r.id} className="clickable" onClick={() => setOpen(r)}>
                    <td>
                      <SecureImage className="thumb" path={r.annotated_url} alt={`Report ${r.id}`} loading="lazy" />
                    </td>
                    <td>#{r.id}</td>
                    <td>{fmtTime(r.created_at)}</td>
                    <td>
                      {fmtNum(r.severity)} <TierTag severity={r.severity} />
                    </td>
                    <td>
                      <StatusTag status={r.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            <Link to="/app/reports">See all reports</Link> or <Link to="/app/map">open the map</Link>.
          </p>
        </>
      )}
      {open ? <ReportDetail report={open} canEdit={isAdmin} onClose={() => setOpen(null)} onChanged={load} /> : null}
    </>
  );
}
