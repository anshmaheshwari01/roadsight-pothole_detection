import { useCallback, useEffect, useState } from "react";
import BoxEditor from "../../components/BoxEditor.jsx";
import SecureImage from "../../components/SecureImage.jsx";
import { Empty, Loading, Notice, PageHead } from "../../components/ui.jsx";
import { absolute, api, downloadFile, fetchBlobUrl } from "../../lib/api.js";
import { fmtTime } from "../../lib/severity.js";
import { usePageTitle } from "../../lib/usePageTitle.js";

const CONDITIONS = ["unknown", "day", "dusk", "night", "rain", "fog"];
const plain = (bs) => bs.map((b) => ({ x1: b.x1, y1: b.y1, x2: b.x2, y2: b.y2 }));

export default function DataReview() {
  usePageTitle("Data review");
  const [list, setList] = useState(null);
  const [summary, setSummary] = useState(null);
  const [cond, setCond] = useState("");
  const [idx, setIdx] = useState(0);
  const [boxes, setBoxes] = useState([]);
  const [split, setSplit] = useState("test");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [confirmReject, setConfirmReject] = useState(false);

  const load = useCallback(async () => {
    try {
      const [l, s] = await Promise.all([
        api(`/admin/submissions?status=pending&limit=100${cond ? `&condition=${cond}` : ""}`),
        api("/admin/dataset/summary"),
      ]);
      setList(l);
      setSummary(s);
      setIdx(0);
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, [cond]);
  useEffect(() => {
    load();
  }, [load]);

  const current = list && list.length ? list[Math.min(idx, list.length - 1)] : null;
  const currentId = current ? current.id : null;

  // The editor needs a picture it can load, so the picture is fetched with the login token first.
  const [pictureUrl, setPictureUrl] = useState(null);
  useEffect(() => {
    setPictureUrl(null);
    if (!current || !current.image_url) return undefined;
    let alive = true;
    let made = null;
    const ctrl = new AbortController();
    fetchBlobUrl(current.image_url, ctrl.signal)
      .then((u) => {
        made = u;
        if (alive) setPictureUrl(u);
        else URL.revokeObjectURL(u);
      })
      .catch(() => {});
    return () => {
      alive = false;
      ctrl.abort();
      if (made) URL.revokeObjectURL(made);
    };
    // reload only when the picture under review changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentId]);

  useEffect(() => {
    setBoxes(current ? plain(current.predicted_boxes) : []);
    setConfirmReject(false);
    // only when the picture under review changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentId]);

  async function refreshSummary() {
    try {
      setSummary(await api("/admin/dataset/summary"));
    } catch {
      /* the next full load will show the error */
    }
  }
  function drop(id) {
    setList((l) => l.filter((x) => x.id !== id));
    refreshSummary();
  }
  async function accept(empty) {
    setBusy(true);
    setError("");
    setDone("");
    try {
      await api(`/admin/submissions/${current.id}/accept`, { method: "POST", json: empty ? { empty: true, split } : { boxes, split } });
      setDone(empty ? `Added to the ${split} set as a picture with no pothole.` : `Added to the ${split} set with ${boxes.length} box(es).`);
      drop(current.id);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function reject() {
    if (!confirmReject) return setConfirmReject(true);
    setBusy(true);
    setError("");
    setDone("");
    try {
      await api(`/admin/submissions/${current.id}/reject`, { method: "POST" });
      setDone("Rejected. The photo was deleted.");
      drop(current.id);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function exportZip(which) {
    try {
      await downloadFile(`/admin/dataset/export?split=${which}`, `roadsight_user_data_${which}.zip`);
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <>
      <PageHead title="Data review">Photos that users chose to share. Correct the boxes, then add each photo to the dataset or reject it.</PageHead>
      {error ? <Notice kind="error">{error}</Notice> : null}
      {done ? <Notice kind="ok">{done}</Notice> : null}

      {summary ? (
        <div className="panel">
          <h2>Dataset so far</h2>
          <p>
            {summary.by_status.pending} waiting, {summary.by_status.accepted} accepted, {summary.by_status.rejected} rejected.
          </p>
          {summary.accepted_by_split_and_condition.length ? (
            <div className="tablewrap">
              <table>
                <thead>
                  <tr>
                    <th>Set</th>
                    <th>Conditions</th>
                    <th>Pictures</th>
                    <th>Boxes</th>
                    <th>With no pothole</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.accepted_by_split_and_condition.map((r) => (
                    <tr key={r.split + r.condition}>
                      <td>{r.split}</td>
                      <td>{r.condition}</td>
                      <td>{r.images}</td>
                      <td>{r.boxes || 0}</td>
                      <td>{r.empty || 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">No photo has been added yet.</p>
          )}
          <div className="btn-row">
            <button type="button" className="btn btn-secondary btn-small" onClick={() => exportZip("test")}>
              Download the test set
            </button>
            <button type="button" className="btn btn-secondary btn-small" onClick={() => exportZip("train")}>
              Download the training set
            </button>
            <button type="button" className="btn btn-secondary btn-small" onClick={() => exportZip("all")}>
              Download everything
            </button>
          </div>
          <p className="hint">
            Keep the first accepted photos in the test set and never train on photos you keep for testing. Before you merge a download into your
            training data, run the duplicate check against the data you already have. Photos in the zip are stored without a user name.
          </p>
        </div>
      ) : null}

      <div className="toolbar">
        <label>
          Conditions{" "}
          <select value={cond} onChange={(e) => setCond(e.target.value)}>
            <option value="">All</option>
            {CONDITIONS.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <span className="muted">{list ? `${list.length} waiting` : ""}</span>
      </div>

      {!list ? (
        <Loading />
      ) : !current ? (
        <Empty title="Nothing waiting for review">
          <p>When a user shares a photo it appears here.</p>
        </Empty>
      ) : (
        <>
          <div className="strip" role="list" aria-label="Photos waiting for review">
            {list.map((s, i) => (
              <button type="button" role="listitem" key={s.id} className={i === Math.min(idx, list.length - 1) ? "on" : ""} onClick={() => setIdx(i)} aria-label={`Photo ${s.id}`}>
                {s.image_url ? <SecureImage path={s.image_url} alt="" loading="lazy" /> : <span>#{s.id}</span>}
              </button>
            ))}
          </div>
          <div className="review">
            <div>
              {current.image_url ? (
                pictureUrl ? (
                  <BoxEditor src={pictureUrl} width={current.width} height={current.height} boxes={boxes} onChange={setBoxes} original={plain(current.predicted_boxes)} />
                ) : (
                  <Loading what="Loading the picture" />
                )
              ) : (
                <Notice kind="warn">The picture file is missing.</Notice>
              )}
            </div>
            <div className="panel">
              <h2>Photo #{current.id}</h2>
              <dl className="facts">
                <dt>Shared by</dt>
                <dd>{current.user_email || "unknown"}</dd>
                <dt>When</dt>
                <dd>{fmtTime(current.created_at)}</dd>
                <dt>Conditions</dt>
                <dd>{current.condition}</dd>
                <dt>Source</dt>
                <dd>{current.source}</dd>
                <dt>Size</dt>
                <dd>
                  {current.width} by {current.height}
                </dd>
                <dt>Model boxes</dt>
                <dd>{current.predicted_boxes.length}</dd>
              </dl>
              <div className="field">
                <label htmlFor="split">Add it to the</label>
                <select id="split" value={split} onChange={(e) => setSplit(e.target.value)}>
                  <option value="test">test set</option>
                  <option value="train">training set</option>
                </select>
              </div>
              <div className="btn-row" style={{ flexDirection: "column", alignItems: "stretch" }}>
                <button type="button" className="btn" onClick={() => accept(false)} disabled={busy || !boxes.length}>
                  Add to the dataset with these boxes
                </button>
                <button type="button" className="btn btn-secondary" onClick={() => accept(true)} disabled={busy}>
                  There is no pothole in this picture
                </button>
                <button type="button" className="btn btn-danger" onClick={reject} disabled={busy}>
                  {confirmReject ? "Click again to delete the photo" : "Reject and delete"}
                </button>
              </div>
              {!boxes.length ? <p className="hint">Draw at least one box, or choose &quot;no pothole&quot;.</p> : null}
            </div>
          </div>
        </>
      )}
    </>
  );
}
