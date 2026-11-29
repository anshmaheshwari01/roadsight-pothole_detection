import { useEffect, useState } from "react";
import { BarList, Columns } from "../../components/charts.jsx";
import { Loading, Notice, PageHead, Stat } from "../../components/ui.jsx";
import { api } from "../../lib/api.js";
import { STATUSES, STATUS_LABEL, fmtNum } from "../../lib/severity.js";
import { usePageTitle } from "../../lib/usePageTitle.js";

export default function Overview() {
  usePageTitle("Overview");
  const [d, setD] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    const load = () =>
      api("/admin/overview")
        .then((x) => {
          if (alive) {
            setD(x);
            setError("");
          }
        })
        .catch((e) => alive && setError(e.message));
    load();
    const t = setInterval(load, 20000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  if (!d) {
    return (
      <>
        <PageHead title="Overview" />
        {error ? <Notice kind="error">{error}</Notice> : <Loading />}
      </>
    );
  }
  return (
    <>
      <PageHead title="Overview">How the service is being used. Refreshes every 20 seconds.</PageHead>
      {error ? <Notice kind="error">{error}</Notice> : null}
      <div className="stats">
        <Stat label="Users" value={d.users_total} note={`${d.users_active} active`} />
        <Stat label="New users, 7 days" value={d.users_new_7d} />
        <Stat label="Sign-ins, 24 hours" value={d.logins_24h} />
        <Stat label="Reports" value={d.reports_total} note={`${d.reports_with_gps} with GPS`} />
        <Stat label="Average severity" value={fmtNum(d.average_severity)} />
        <Stat label="Duplicates" value={d.duplicates} note="close to an earlier report" />
        <Stat label="Reports without an owner" value={d.reports_without_owner} note="saved before accounts existed" />
      </div>
      <div className="two">
        <div className="panel">
          <h2>Reports per day, last 14 days</h2>
          <Columns items={d.reports_per_day.map((x) => ({ label: x.day.slice(5), title: x.day, value: x.count }))} labelEvery={2} />
        </div>
        <div className="panel">
          <h2>Severity scores</h2>
          <Columns items={d.severity_histogram.map((x) => ({ label: x.from.toFixed(1), title: `${x.from.toFixed(1)} to ${x.to.toFixed(1)}`, value: x.count }))} />
          <p className="hint">Number of reports by score, in steps of 0.1.</p>
        </div>
      </div>
      <div className="two">
        <div className="panel">
          <h2>Reports by status</h2>
          <BarList items={STATUSES.map((s) => ({ label: STATUS_LABEL[s], value: d.by_status[s] || 0 }))} />
        </div>
        <div className="panel">
          <h2>Users with the most reports</h2>
          {d.top_users.length ? (
            <BarList items={d.top_users.map((u) => ({ label: u.name || u.email.split("@")[0], value: u.reports }))} />
          ) : (
            <p className="muted">No report is linked to a user yet.</p>
          )}
        </div>
      </div>
    </>
  );
}
