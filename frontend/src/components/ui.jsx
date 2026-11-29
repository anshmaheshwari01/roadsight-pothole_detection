import { STATUS_LABEL, TIER_LABEL, tierOf } from "../lib/severity.js";

export function Notice({ kind = "info", children }) {
  const cls = { error: "notice notice-error", warn: "notice notice-warn", ok: "notice notice-ok" }[kind] || "notice";
  return (
    <div className={cls} role={kind === "error" ? "alert" : "status"}>
      {children}
    </div>
  );
}

export function Loading({ what = "Loading" }) {
  return (
    <p className="muted" role="status">
      {what}...
    </p>
  );
}

export function Empty({ title, children }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children}
    </div>
  );
}

export function PageHead({ title, children, actions }) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {children ? <p>{children}</p> : null}
      </div>
      {actions ? <div className="btn-row">{actions}</div> : null}
    </div>
  );
}

export function Field({ id, label, hint, children }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children}
      {hint ? <div className="hint">{hint}</div> : null}
    </div>
  );
}

export function TierTag({ severity }) {
  const t = tierOf(severity);
  return <span className={"tag tag-" + t}>{TIER_LABEL[t]}</span>;
}

export function StatusTag({ status }) {
  return <span className="tag tag-status">{STATUS_LABEL[status] || status}</span>;
}

export function Stat({ label, value, note }) {
  return (
    <div className="stat">
      <div className="k">{label}</div>
      <div className="v">{value}</div>
      {note ? <div className="n">{note}</div> : null}
    </div>
  );
}
