import { useCallback, useEffect, useState } from "react";
import ReportDetail from "../../components/ReportDetail.jsx";
import SecureImage from "../../components/SecureImage.jsx";
import { Loading, Notice, PageHead, StatusTag, TierTag } from "../../components/ui.jsx";
import { absolute, api } from "../../lib/api.js";
import { fmtNum, fmtTime } from "../../lib/severity.js";
import { usePageTitle } from "../../lib/usePageTitle.js";

export default function Users() {
  usePageTitle("Users");
  const [users, setUsers] = useState(null);
  const [error, setError] = useState("");
  const [confirm, setConfirm] = useState(null);
  const [view, setView] = useState(null);
  const [reports, setReports] = useState(null);
  const [open, setOpen] = useState(null);

  const load = useCallback(async () => {
    try {
      setUsers(await api("/admin/users"));
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function toggle(u) {
    if (confirm !== u.id) return setConfirm(u.id);
    setConfirm(null);
    try {
      await api(`/admin/users/${u.id}`, { method: "PATCH", json: { is_active: !u.is_active } });
      await load();
    } catch (e) {
      setError(e.message);
    }
  }
  async function reloadReports() {
    if (!view) return;
    try {
      setReports(await api(`/admin/users/${view.id}/reports?limit=100`));
    } catch (e) {
      setError(e.message);
    }
  }
  async function show(u) {
    if (view && view.id === u.id) {
      setView(null);
      return setReports(null);
    }
    setView(u);
    setReports(null);
    try {
      setReports(await api(`/admin/users/${u.id}/reports?limit=100`));
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <>
      <PageHead title="Users">Everyone with an account, and what they have reported.</PageHead>
      {error ? <Notice kind="error">{error}</Notice> : null}
      {!users ? (
        <Loading />
      ) : (
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Email</th>
                <th>Name</th>
                <th>Role</th>
                <th>Joined</th>
                <th>Last sign-in</th>
                <th>Reports</th>
                <th>Average severity</th>
                <th>Last report</th>
                <th>Account</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>{u.email}</td>
                  <td>{u.name || ""}</td>
                  <td>{u.role}</td>
                  <td>{fmtTime(u.created_at)}</td>
                  <td>{fmtTime(u.last_login)}</td>
                  <td>
                    {u.reports > 0 ? (
                      <button type="button" className="btn btn-quiet btn-small" onClick={() => show(u)} aria-expanded={Boolean(view && view.id === u.id)}>
                        {u.reports} {view && view.id === u.id ? "(hide)" : "(show)"}
                      </button>
                    ) : (
                      0
                    )}
                  </td>
                  <td>{fmtNum(u.avg_severity)}</td>
                  <td>{u.last_report ? fmtTime(u.last_report) : "none"}</td>
                  <td>
                    {u.role === "admin" ? (
                      <span className="muted">managed by script</span>
                    ) : (
                      <button type="button" className={"btn btn-small " + (u.is_active ? "btn-danger" : "btn-secondary")} onClick={() => toggle(u)}>
                        {confirm === u.id ? "Click again to confirm" : u.is_active ? "Disable" : "Enable"}
                      </button>
                    )}
                    {!u.is_active ? <div className="muted small">disabled</div> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {view ? (
        <section className="panel" aria-label={`Reports of ${view.email}`}>
          <h2>Reports of {view.email}</h2>
          {!reports ? (
            <Loading />
          ) : (
            <div className="tablewrap">
              <table>
                <tbody>
                  {reports.map((r) => (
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
          )}
        </section>
      ) : null}
      {open ? <ReportDetail report={open} canEdit onClose={() => setOpen(null)} onChanged={reloadReports} /> : null}
    </>
  );
}
