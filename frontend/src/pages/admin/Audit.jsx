import { useEffect, useMemo, useState } from "react";
import { Loading, Notice, PageHead } from "../../components/ui.jsx";
import { api } from "../../lib/api.js";
import { fmtTime } from "../../lib/severity.js";
import { usePageTitle } from "../../lib/usePageTitle.js";

export default function Audit() {
  usePageTitle("Audit log");
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [limit, setLimit] = useState(200);
  const [q, setQ] = useState("");

  useEffect(() => {
    let alive = true;
    api(`/admin/audit?limit=${limit}`)
      .then((r) => alive && (setRows(r), setError("")))
      .catch((e) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, [limit]);

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (rows || []).filter((r) => !needle || [r.action, r.email, r.detail, r.ip].some((v) => String(v || "").toLowerCase().includes(needle)));
  }, [rows, q]);

  return (
    <>
      <PageHead title="Audit log">Sign-ins, failed sign-ins, sign-ups and administrator actions, newest first.</PageHead>
      {error ? <Notice kind="error">{error}</Notice> : null}
      <div className="toolbar">
        <label>
          Search{" "}
          <input type="text" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 220 }} />
        </label>
        <label>
          Show{" "}
          <select value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
            {[100, 200, 500].map((n) => (
              <option key={n} value={n}>
                last {n}
              </option>
            ))}
          </select>
        </label>
        <span className="muted">{rows ? `${shown.length} shown` : ""}</span>
      </div>
      {!rows ? (
        !error && <Loading />
      ) : (
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Action</th>
                <th>User</th>
                <th>Detail</th>
                <th>IP address</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id}>
                  <td>{fmtTime(r.ts)}</td>
                  <td>{r.action}</td>
                  <td>{r.email || ""}</td>
                  <td>{r.detail}</td>
                  <td>{r.ip}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
