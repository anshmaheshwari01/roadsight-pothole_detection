import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import HeatPicture from "../../components/HeatPicture.jsx";
import { Notice, PageHead, TierTag } from "../../components/ui.jsx";
import { api } from "../../lib/api.js";
import { HEAT_SCHEMES } from "../../lib/heatStops.js";
import { fmtNum, tierOf } from "../../lib/severity.js";
import { usePageTitle } from "../../lib/usePageTitle.js";

const IMAGE_MAX_MB = 15;
const VIDEO_MAX_MB = 150;
const CONDITIONS = [
  ["unknown", "Not sure"],
  ["day", "Daylight"],
  ["dusk", "Dusk or dawn"],
  ["night", "Night"],
  ["rain", "Rain"],
  ["fog", "Fog or haze"],
];

function HeatControls({ scheme, setScheme, mode, setMode, opacity, setOpacity }) {
  return (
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
        Strength <input type="range" min="0.2" max="0.9" step="0.05" value={opacity} onChange={(e) => setOpacity(Number(e.target.value))} />
      </label>
    </div>
  );
}

function PhotoResult({ photo, previewUrl }) {
  const [scheme, setScheme] = useState("turbo");
  const [mode, setMode] = useState("confidence");
  const [opacity, setOpacity] = useState(0.55);
  return (
    <section className="panel" aria-labelledby="photo-result">
      <h2 id="photo-result">Result</h2>
      {photo.count > 0 ? (
        <p>
          {photo.count} pothole{photo.count === 1 ? "" : "s"} found. The highest severity score is {fmtNum(photo.max_severity)}.
        </p>
      ) : (
        <Notice>No potholes were found at this sensitivity. If you can see one, run the check again with &quot;More sensitive&quot;.</Notice>
      )}
      {photo.shared ? <Notice kind="ok">This photo was shared for review. Thank you.</Notice> : null}
      <div className="pictures">
        <figure>
          <img src={previewUrl} alt="Your photo" />
          <figcaption>Your photo</figcaption>
        </figure>
        <figure>
          <img src={photo.annotated} alt="Your photo with boxes around the potholes" />
          <figcaption>With boxes</figcaption>
        </figure>
        <figure>
          <HeatPicture src={previewUrl} dets={photo.detections} refW={photo.width} refH={photo.height} scheme={scheme} mode={mode} opacity={opacity} />
          <figcaption>Heatmap ({mode})</figcaption>
        </figure>
      </div>
      <HeatControls {...{ scheme, setScheme, mode, setMode, opacity, setOpacity }} />
      {photo.detections.length ? (
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Pothole</th>
                <th>Confidence</th>
                <th>Severity</th>
              </tr>
            </thead>
            <tbody>
              {photo.detections.map((d, i) => (
                <tr key={i}>
                  <td>{i + 1}</td>
                  <td>{fmtNum(d.confidence)}</td>
                  <td>
                    {fmtNum(d.severity)} <TierTag severity={d.severity} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <p className="hint">{photo.note}</p>
    </section>
  );
}

function VideoResult({ result, previewUrl, shared }) {
  const vref = useRef(null);
  const cref = useRef(null);
  const [cannotPlay, setCannotPlay] = useState(false);

  // draw the boxes of the latest checked picture on top of the video while it plays
  useEffect(() => {
    let alive = true;
    let raf = 0;
    const frame = () => {
      if (!alive) return;
      const v = vref.current;
      const c = cref.current;
      if (v && c && v.videoWidth) {
        const cw = v.clientWidth, ch = v.clientHeight;
        if (c.width !== cw || c.height !== ch) {
          c.width = cw;
          c.height = ch;
        }
        const ctx = c.getContext && c.getContext("2d");
        if (ctx) {
          ctx.clearRect(0, 0, cw, ch);
          const k = Math.min(cw / v.videoWidth, ch / v.videoHeight);
          const dw = v.videoWidth * k, dh = v.videoHeight * k;
          const ox = (cw - dw) / 2, oy = (ch - dh) / 2;
          const t = v.currentTime;
          let s = null;
          for (let i = result.samples.length - 1; i >= 0; i--) {
            if (result.samples[i].t <= t) {
              s = result.samples[i];
              break;
            }
          }
          if (s && t - s.t < 0.6) {
            ctx.lineWidth = 2;
            ctx.font = "13px sans-serif";
            for (const b of s.boxes) {
              ctx.strokeStyle = "#f0a030";
              ctx.fillStyle = "#f0a030";
              ctx.strokeRect(ox + b.x1 * dw, oy + b.y1 * dh, (b.x2 - b.x1) * dw, (b.y2 - b.y1) * dh);
              ctx.fillText(`#${b.id} ${b.confidence.toFixed(2)}`, ox + b.x1 * dw + 3, Math.max(14, oy + b.y1 * dh - 4));
            }
          }
        }
      }
      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return () => {
      alive = false;
      cancelAnimationFrame(raf);
    };
  }, [result]);

  function seek(t) {
    if (vref.current) {
      vref.current.currentTime = t;
      vref.current.pause();
    }
  }

  return (
    <section className="panel" aria-labelledby="video-result">
      <h2 id="video-result">Result</h2>
      <p>
        {result.unique_potholes} pothole{result.unique_potholes === 1 ? "" : "s"} counted in {result.duration_seconds} seconds of video (
        {result.samples_analyzed} pictures checked).
      </p>
      {shared && result.shared_frames ? <Notice kind="ok">{result.shared_frames} frame(s) were shared for review. Thank you.</Notice> : null}
      <div className="videobox">
        <video ref={vref} src={previewUrl} controls playsInline onError={() => setCannotPlay(true)} />
        <canvas ref={cref} aria-hidden="true" />
      </div>
      {cannotPlay ? (
        <Notice kind="warn">
          This browser cannot play the video here, for example because of its format. The check still ran, and the pictures below show
          what it found.
        </Notice>
      ) : null}
      {result.tracks.length ? (
        <>
          <h3 style={{ marginTop: 18 }}>Potholes found</h3>
          <div className="tracks">
            {result.tracks.map((t) => (
              <button type="button" key={t.id} className="track" onClick={() => seek(t.first_t)}>
                <img src={t.thumb} alt={`Pothole ${t.id}, best picture`} />
                <div>
                  <strong>#{t.id}</strong> <TierTag severity={t.severity} /> {fmtNum(t.severity)}
                </div>
                <div className="muted small">
                  Seen from {t.first_t}s to {t.last_t}s. Best confidence {fmtNum(t.best_confidence)}.
                </div>
              </button>
            ))}
          </div>
        </>
      ) : null}
      <p className="hint">{result.note}</p>
    </section>
  );
}

export default function Check() {
  usePageTitle("Check a photo or video");
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [sensitive, setSensitive] = useState(false);
  const [condition, setCondition] = useState("unknown");
  const [share, setShare] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [photo, setPhoto] = useState(null);
  const [job, setJob] = useState(null);
  const [over, setOver] = useState(false);
  const input = useRef(null);

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return undefined;
    }
    const u = URL.createObjectURL(file);
    setPreviewUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);

  function pick(f) {
    setError("");
    setPhoto(null);
    setJob(null);
    if (!f) return setFile(null);
    const img = f.type.startsWith("image/");
    const vid = f.type.startsWith("video/");
    if (!img && !vid) {
      setFile(null);
      return setError("Choose a photo (JPG or PNG) or a video (MP4).");
    }
    const limit = img ? IMAGE_MAX_MB : VIDEO_MAX_MB;
    if (f.size > limit * 1e6) {
      setFile(null);
      return setError(`This file is larger than ${limit} MB. Choose a smaller one.`);
    }
    setFile(f);
  }

  async function run() {
    if (!file) return;
    setBusy(true);
    setError("");
    setPhoto(null);
    setJob(null);
    const form = new FormData();
    form.append("file", file);
    form.append("share", share ? "true" : "false");
    form.append("condition", condition);
    if (sensitive) form.append("conf", "0.25");
    try {
      if (file.type.startsWith("image/")) {
        setPhoto(await api("/analyze/image", { method: "POST", form }));
      } else {
        const r = await api("/analyze/video", { method: "POST", form });
        setJob({ id: r.job, status: "queued", progress: 0 });
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const jobId = job && job.id;
  const jobStatus = job && job.status;
  useEffect(() => {
    if (!jobId || jobStatus === "done" || jobStatus === "error") return undefined;
    const t = setInterval(async () => {
      try {
        const s = await api(`/analyze/video/${jobId}`);
        setJob((j) => (j && j.id === jobId ? { ...j, ...s, id: jobId } : j));
      } catch (e) {
        setError(e.message);
        setJob((j) => (j && j.id === jobId ? { ...j, status: "error", error: e.message } : j));
      }
    }, 1000);
    return () => clearInterval(t);
  }, [jobId, jobStatus]);

  const isVideo = file && file.type.startsWith("video/");
  return (
    <>
      <PageHead title="Check a photo or video">Upload a picture or a clip. You get the boxes, a severity score and a heatmap.</PageHead>
      {error ? <Notice kind="error">{error}</Notice> : null}
      <div
        className={"drop" + (over ? " over" : "")}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          pick(e.dataTransfer.files && e.dataTransfer.files[0]);
        }}
      >
        <p>
          <strong>{file ? file.name : "Drop a photo or a video here"}</strong>
        </p>
        <p className="muted small">Photos up to {IMAGE_MAX_MB} MB, videos up to {VIDEO_MAX_MB} MB and 2 minutes.</p>
        <input ref={input} type="file" accept="image/*,video/*" className="visually-hidden" id="file" onChange={(e) => pick(e.target.files && e.target.files[0])} />
        <label htmlFor="file" className="btn btn-secondary" style={{ cursor: "pointer" }}>
          {file ? "Choose another file" : "Choose a file"}
        </label>
      </div>

      {file ? (
        <section className="panel" style={{ marginTop: 20 }} aria-labelledby="options">
          <h2 id="options">Options</h2>
          <div className="inline-fields">
            <div className="field">
              <span className="label">Sensitivity</span>
              <label className="check">
                <input type="radio" name="sens" checked={!sensitive} onChange={() => setSensitive(false)} />
                <span>Normal</span>
              </label>
              <label className="check">
                <input type="radio" name="sens" checked={sensitive} onChange={() => setSensitive(true)} />
                <span>More sensitive (finds more, with more false alarms)</span>
              </label>
            </div>
            <div className="field">
              <label htmlFor="cond">Conditions in the {isVideo ? "video" : "photo"}</label>
              <select id="cond" value={condition} onChange={(e) => setCondition(e.target.value)}>
                {CONDITIONS.map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <label className="check">
            <input type="checkbox" checked={share} onChange={(e) => setShare(e.target.checked)} />
            <span>
              Share {isVideo ? "frames of this video" : "this photo"} to help improve RoadSight Pothole Detection. Administrators will review it and may add it to a
              dataset used to test and train the detector. Nothing is shared unless you tick this box. See the <Link to="/privacy">privacy policy</Link>.
            </span>
          </label>
          <div className="btn-row" style={{ marginTop: 16 }}>
            <button type="button" className="btn" onClick={run} disabled={busy || (job && (job.status === "queued" || job.status === "running"))}>
              {busy ? "Sending" : "Check for potholes"}
            </button>
          </div>
        </section>
      ) : null}

      {job && (job.status === "queued" || job.status === "running") ? (
        <section className="panel" role="status" aria-live="polite">
          <p>{job.status === "queued" ? "Waiting for its turn" : "Checking the video"}: {Math.round((job.progress || 0) * 100)} percent</p>
          <div className="progress">
            <div style={{ width: `${Math.round((job.progress || 0) * 100)}%` }} />
          </div>
        </section>
      ) : null}
      {job && job.status === "error" ? <Notice kind="error">{job.error || "The video could not be checked."}</Notice> : null}
      {photo ? <PhotoResult photo={photo} previewUrl={previewUrl} /> : null}
      {job && job.status === "done" && job.result ? <VideoResult result={job.result} previewUrl={previewUrl} shared={share} /> : null}
    </>
  );
}
