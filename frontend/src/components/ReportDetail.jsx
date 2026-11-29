import { useEffect, useRef, useState } from "react";
import { absolute, api, withQuery } from "../lib/api.js";
import { HEAT_SCHEMES } from "../lib/heatStops.js";
import { STATUSES, STATUS_LABEL, fmtNum, fmtTime, hasGps, tierOf, TIER_LABEL } from "../lib/severity.js";
import { Notice, StatusTag, TierTag } from "./ui.jsx";
import SecureImage from "./SecureImage.jsx";

export default function ReportDetail({ report, onClose, onChanged, canEdit }) {
  const [scheme, setScheme] = useState("turbo");
  const [mode, setMode] = useState("confidence");
  const [opacity, setOpacity] = useState(0.55);
  const [status, setStatus] = useState(report.status);
  const [notes, setNotes] = useState(report.notes || "");
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const closeRef = useRef(null);

  useEffect(() => {
    closeRef.current && closeRef.current.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function save() {
    if ((status === "repaired" || status === "rejected") && status !== report.status) {
      const word = status === "repaired" ? "repaired" : "rejected";
      if (!window.confirm(`Mark report #${report.id} as ${word}? Duplicates of it will no longer be counted.`)) return;
    }
    setSaving(true);
    setError("");
    try {
      const updated = await api(`/reports/${report.id}/status`, { method: "PATCH", json: { status, notes } });
      onChanged && onChanged(updated);
      onClose();
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  const tier = tierOf(report.severity);
  return (
    <div className="backdrop" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="report-title" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2 id="report-title">
            Report #{report.id} <StatusTag status={report.status} />
          </h2>
          <button type="button" ref={closeRef} className="btn btn-quiet btn-small" onClick={onClose}>
            Close
          </button>
        </div>
        <div className="pictures">
          <figure>
            <SecureImage path={report.original_url} alt="Original photo" />
            <figcaption>Original</figcaption>
          </figure>
          <figure>
            <SecureImage path={report.annotated_url} alt="Photo with boxes around the potholes" />
            <figcaption>With boxes</figcaption>
          </figure>
          {report.heatmap_url ? (
            <figure>
              <img
                alt="Heatmap of the detections"
                src={absolute(withQuery(report.heatmap_url, `scheme=${scheme}&mode=${mode}&opacity=${opacity}`))}
              />
              <figcaption>Heatmap ({mode === "severity" ? "severity" : "confidence"})</figcaption>
            </figure>
          ) : null}
        </div>
        {report.heatmap_url ? (
          <div className="heatbar">
            <label>
              Colours{" "}
              <select value={scheme} onChange={(e) => setScheme(e.target.value)}>
                {HEAT_SCHEMES.map((x) => (
                  <option key={x} value={x}>
                    {x}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Heat shows{" "}
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="confidence">detector confidence</option>
                <option value="severity">severity score</option>
              </select>
            </label>
            <label>
              Strength{" "}
              <input type="range" min="0.2" max="0.9" step="0.05" value={opacity} onChange={(e) => setOpacity(Number(e.target.value))} />
            </label>
          </div>
        ) : null}
        <dl className="facts">
          <dt>Time</dt>
          <dd>{fmtTime(report.created_at)}</dd>
          <dt>Severity</dt>
          <dd>
            {fmtNum(report.severity)} <TierTag severity={report.severity} /> <span className="muted small">({TIER_LABEL[tier]} tier, cut-offs are provisional)</span>
          </dd>
          <dt>Best confidence</dt>
          <dd>{fmtNum(report.confidence)}</dd>
          <dt>Boxes</dt>
          <dd>{report.boxes.length}</dd>
          <dt>Location</dt>
          <dd>
            {hasGps(report) ? (
              <>
                <a
                  href={`https://www.openstreetmap.org/?mlat=${report.lat}&mlon=${report.lon}#map=18/${report.lat}/${report.lon}`}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {Number(report.lat).toFixed(5)}, {Number(report.lon).toFixed(5)}
                </a>{" "}
                <button
                  type="button"
                  className="btn btn-quiet btn-small"
                  onClick={() => {
                    const text = `Report #${report.id}: ${Number(report.lat).toFixed(5)}, ${Number(report.lon).toFixed(5)}`;
                    navigator.clipboard?.writeText(text).then(() => setCopied(true)).catch(() => setCopied(false));
                  }}
                >
                  {copied ? "Copied" : "Copy coordinates"}
                </button>
              </>
            ) : (
              "No GPS position was sent"
            )}
          </dd>
          <dt>Model</dt>
          <dd>{report.model_name}</dd>
          {report.duplicate_of ? (
            <>
              <dt>Duplicate</dt>
              <dd>Close to report #{report.duplicate_of}</dd>
            </>
          ) : null}
          {!canEdit && report.notes ? (
            <>
              <dt>Notes</dt>
              <dd>{report.notes}</dd>
            </>
          ) : null}
        </dl>
        {canEdit ? (
          <div>
            {error ? <Notice kind="error">{error}</Notice> : null}
            <div className="inline-fields">
              <div className="field">
                <label htmlFor="rd-status">Status</label>
                <select id="rd-status" value={status} onChange={(e) => setStatus(e.target.value)}>
                  {STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {STATUS_LABEL[s]}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="field">
              <label htmlFor="rd-notes">Notes</label>
              <textarea id="rd-notes" rows="3" value={notes} onChange={(e) => setNotes(e.target.value)} />
            </div>
            <button type="button" className="btn" onClick={save} disabled={saving}>
              {saving ? "Saving" : "Save"}
            </button>
          </div>
        ) : null}
      </div>
    </div>
  );
}
