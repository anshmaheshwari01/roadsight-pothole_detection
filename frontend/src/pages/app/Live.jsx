import { useCallback, useEffect, useRef, useState } from "react";
import { Notice, PageHead } from "../../components/ui.jsx";
import { api } from "../../lib/api.js";
import { useAuth } from "../../lib/auth.jsx";
import { usePageTitle } from "../../lib/usePageTitle.js";

const SEND_WIDTH = 640;
const MIN_GAP_MS = 150;
const GPS_MAX_AGE_MS = 5000;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export default function Live() {
  usePageTitle("Live camera");
  const { user } = useAuth();
  const session = "u" + user.id;
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const mounted = useRef(true);
  const run = useRef({ on: false, stream: null, watch: null, boxes: [], sentW: SEND_WIDTH, raf: 0, audio: null, wake: null, pos: null, timer: 0 });
  const saveRef = useRef(false);
  const soundRef = useRef(true);
  const [phase, setPhase] = useState("idle");
  const [save, setSave] = useState(false);
  const [sound, setSound] = useState(true);
  const [count, setCount] = useState(0);
  const [status, setStatus] = useState("");
  const [gps, setGps] = useState("off");
  const [banner, setBanner] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    saveRef.current = save;
  }, [save]);
  useEffect(() => {
    soundRef.current = sound;
  }, [sound]);

  // releases the camera, the GPS and the audio. Does not touch React state, so it is safe on unmount.
  const release = useCallback(() => {
    const r = run.current;
    r.on = false;
    cancelAnimationFrame(r.raf);
    clearTimeout(r.timer);
    if (r.stream) r.stream.getTracks().forEach((t) => t.stop());
    r.stream = null;
    if (r.watch !== null && navigator.geolocation) navigator.geolocation.clearWatch(r.watch);
    r.watch = null;
    r.pos = null;
    if (r.wake) {
      r.wake.release().catch(() => {});
      r.wake = null;
    }
    if (r.audio) {
      r.audio.close().catch(() => {});
      r.audio = null;
    }
  }, []);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      release();
    };
  }, [release]);

  const stop = useCallback(() => {
    release();
    setPhase("idle");
    setGps("off");
    setBanner(false);
    setStatus("");
  }, [release]);

  function startGps() {
    if (!navigator.geolocation) return setGps("not supported by this browser");
    setGps("waiting for a position");
    run.current.watch = navigator.geolocation.watchPosition(
      (pos) => {
        run.current.pos = pos;
        setGps(`${pos.coords.latitude.toFixed(5)}, ${pos.coords.longitude.toFixed(5)} (about ${Math.round(pos.coords.accuracy)} m)`);
      },
      (err) => setGps(`not available (${err.message}). Detection still works without it.`),
      { enableHighAccuracy: true, maximumAge: 2000, timeout: 10000 }
    );
  }
  function currentGps() {
    const p = run.current.pos;
    if (!p || Date.now() - p.timestamp > GPS_MAX_AGE_MS) return null;
    return { lat: p.coords.latitude, lon: p.coords.longitude };
  }

  function beep() {
    const ac = run.current.audio;
    if (!ac || !soundRef.current) return;
    const o = ac.createOscillator(), g = ac.createGain();
    o.type = "sine";
    o.frequency.value = 880;
    g.gain.value = 0.0001;
    o.connect(g);
    g.connect(ac.destination);
    const t = ac.currentTime;
    g.gain.exponentialRampToValueAtTime(0.08, t + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.25);
    o.start(t);
    o.stop(t + 0.27);
  }
  function alertUser() {
    setBanner(true);
    clearTimeout(run.current.timer);
    run.current.timer = setTimeout(() => mounted.current && setBanner(false), 1800);
    beep();
    if (navigator.vibrate) navigator.vibrate(120);
  }

  function draw() {
    const r = run.current;
    if (!r.on) return;
    const v = videoRef.current, c = canvasRef.current;
    if (v && c && v.videoWidth) {
      if (c.width !== v.videoWidth) {
        c.width = v.videoWidth;
        c.height = v.videoHeight;
      }
      const ctx = c.getContext && c.getContext("2d");
      if (ctx) {
        ctx.drawImage(v, 0, 0, c.width, c.height);
        const k = c.width / r.sentW;
        ctx.lineWidth = Math.max(2, c.width / 300);
        ctx.font = Math.max(12, Math.round(c.width / 45)) + "px sans-serif";
        ctx.strokeStyle = ctx.fillStyle = "#f0a030";
        for (const b of r.boxes) {
          ctx.strokeRect(b.x1 * k, b.y1 * k, (b.x2 - b.x1) * k, (b.y2 - b.y1) * k);
          ctx.fillText(`#${b.id} ${b.confidence.toFixed(2)}`, b.x1 * k + 3, Math.max(14, b.y1 * k - 4));
        }
      }
    }
    r.raf = requestAnimationFrame(draw);
  }

  function frameBlob(v) {
    const w = SEND_WIDTH, h = Math.round((SEND_WIDTH * v.videoHeight) / v.videoWidth);
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    c.getContext("2d").drawImage(v, 0, 0, w, h);
    return new Promise((res) => c.toBlob(res, "image/jpeg", 0.7));
  }

  async function loop() {
    const r = run.current;
    while (r.on) {
      const t0 = performance.now();
      try {
        const v = videoRef.current;
        if (v && v.videoWidth) {
          const form = new FormData();
          form.append("file", await frameBlob(v), "frame.jpg");
          form.append("session", session);
          form.append("save", saveRef.current ? "true" : "false");
          const g = currentGps();
          if (g) {
            form.append("lat", g.lat);
            form.append("lon", g.lon);
          }
          const data = await api("/live/frame", { method: "POST", form });
          if (!r.on || !mounted.current) break;
          r.boxes = data.detections;
          r.sentW = data.image_width;
          setCount(data.unique_potholes);
          if (data.new_potholes > 0) alertUser();
          setStatus(`${Math.round(performance.now() - t0)} ms per round trip, ${data.boxes_now} box(es)` + (data.report_id ? `, report #${data.report_id} saved` : ""));
        }
      } catch (e) {
        if (!r.on || !mounted.current) break;
        r.boxes = [];
        setStatus("Connection problem: " + e.message);
        await sleep(1000);
      }
      const spent = performance.now() - t0;
      if (spent < MIN_GAP_MS) await sleep(MIN_GAP_MS - spent);
    }
  }

  async function start() {
    setError("");
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      return setError("This browser cannot open the camera. The camera needs a secure (https) address and a recent browser.");
    }
    setPhase("starting");
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
    } catch (e) {
      if (mounted.current) {
        setPhase("idle");
        setError("The camera could not be opened: " + (e && e.message ? e.message : "permission was denied") + ".");
      }
      return;
    }
    if (!mounted.current) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    const r = run.current;
    r.stream = stream;
    r.on = true;
    r.boxes = [];
    const v = videoRef.current;
    v.srcObject = stream;
    try {
      await v.play();
    } catch {
      /* autoplay rules: the tap on Start allows it in practice */
    }
    startGps();
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) r.audio = new AC();
    } catch {
      r.audio = null;
    }
    try {
      if (navigator.wakeLock) r.wake = await navigator.wakeLock.request("screen");
    } catch {
      r.wake = null;
    }
    setPhase("running");
    r.raf = requestAnimationFrame(draw);
    loop();
  }

  async function resetCount() {
    try {
      await api(`/live/reset?session=${session}`, { method: "POST" });
    } catch {
      /* nothing to reset yet */
    }
    run.current.boxes = [];
    setCount(0);
  }

  const running = phase === "running";
  const stageRef = useRef(null);
  const [isFull, setIsFull] = useState(false);

  useEffect(() => {
    const onChange = () => setIsFull(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);

  function toggleFullscreen() {
    if (document.fullscreenElement) {
      document.exitFullscreen?.();
    } else {
      stageRef.current?.requestFullscreen?.();
    }
  }

  return (
    <>
      <PageHead title="Live camera">Mount the phone and open this page on it. Do not hold or handle the phone while driving.</PageHead>
      {error ? <Notice kind="error">{error}</Notice> : null}
      <div className="stage" ref={stageRef}>
        <canvas ref={canvasRef} />
        {!running ? (
          <div className="msg">
            {phase === "starting" ? "Opening the camera" : "Press Start, allow the camera, and point the phone at the road."}
          </div>
        ) : null}
        {running ? (
          <div className="count">
            Potholes counted <b>{count}</b>
          </div>
        ) : null}
        {banner ? <div className="banner">Pothole ahead</div> : null}
        <button type="button" className="btn btn-small btn-quiet fullscreen-btn" onClick={toggleFullscreen}>
          {isFull ? "Exit full screen" : "Full screen"}
        </button>
      </div>
      <video ref={videoRef} playsInline muted style={{ display: "none" }} />
      <div className="btn-row" style={{ margin: "14px 0" }}>
        {running ? (
          <button type="button" className="btn btn-quiet" onClick={stop}>
            Stop
          </button>
        ) : (
          <button type="button" className="btn" onClick={start} disabled={phase === "starting"}>
            Start
          </button>
        )}
        <button type="button" className="btn btn-secondary" onClick={resetCount}>
          Reset the count
        </button>
      </div>
      <div className="panel">
        <label className="check">
          <input type="checkbox" checked={save} onChange={(e) => setSave(e.target.checked)} />
          <span>
            Save reports. Each new pothole is stored as a report with its picture and, if your phone shares it, its GPS position,
            linked to your account.
          </span>
        </label>
        <label className="check" style={{ marginTop: 10 }}>
          <input type="checkbox" checked={sound} onChange={(e) => setSound(e.target.checked)} />
          <span>Play a short sound when a new pothole is found.</span>
        </label>
        <p className="hint" style={{ marginTop: 12 }}>
          Pictures are sent to the server for detection. They are kept only when Save reports is on. GPS: {gps}.
          {status ? ` ${status}.` : ""}
        </p>
      </div>
    </>
  );
}
