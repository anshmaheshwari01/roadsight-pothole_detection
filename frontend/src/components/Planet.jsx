import { useEffect, useRef } from "react";

// The survey globe behind the public pages. Plain canvas and real 3D maths, no WebGL library, so it
// adds nothing to download and works under the site's CSP. It never takes pointer or scroll input.
//
// The choreography follows the scroll: the globe starts huge and low behind the hero, zooms out and
// swings left, then right, then settles behind the last section, turning as it goes.

const CFG = {
  planetRadius: 1.95, // world units
  tilt: 0.37,
  initRotation: 2.07,
  spin: 0.03,
  cameraZ: 8,
  fov: 40,
  bg: [4, 10, 30],
  glow: "58,108,255",
  rim: "193,250,255",
  grid: "150,175,230",
  dots: "159,196,255",
  ping: "255,210,122",
  accent: "93,240,168",
  starCount: 420,
  dotCount: 1600,
  pingCount: 34,
};

const STOPS_X = [{ p: 0, v: 0 }, { p: 0.32, v: -3.1 }, { p: 0.64, v: 3.2 }, { p: 1, v: 0 }];
const STOPS_Y = [{ p: 0, v: -4.5 }, { p: 0.32, v: 0.55 }, { p: 0.64, v: 0.45 }, { p: 1, v: 0.15 }];
const STOPS_S = [{ p: 0, v: 2.15 }, { p: 0.32, v: 1.0 }, { p: 0.64, v: 0.92 }, { p: 1, v: 1.12 }];
const ENTRY_DUR = 1.9;
const ENTRY_START_Y = -6.5;

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const lerp = (a, b, t) => a + (b - a) * t;
function sample(stops, p) {
  if (p <= stops[0].p) return stops[0].v;
  for (let i = 0; i < stops.length - 1; i++) {
    const a = stops[i];
    const b = stops[i + 1];
    if (p <= b.p) {
      let t = (p - a.p) / (b.p - a.p);
      t = t * t * (3 - 2 * t);
      return lerp(a.v, b.v, t);
    }
  }
  return stops[stops.length - 1].v;
}

// unit vector for a latitude and longitude, in degrees
function fromLatLon(lat, lon) {
  const la = (lat * Math.PI) / 180;
  const lo = (lon * Math.PI) / 180;
  return [Math.cos(la) * Math.sin(lo), Math.sin(la), Math.cos(la) * Math.cos(lo)];
}

// fixed pseudo random numbers, so the stars and pings sit in the same place on every visit
function rng(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

function buildData() {
  const r = rng(20261130);
  const stars = Array.from({ length: CFG.starCount }, () => ({
    x: r(), y: r(), size: 0.4 + r() * 1.2, bright: 0.35 + r() * 0.65, seed: r() * 100,
  }));
  // evenly spread survey dots over the whole sphere
  const dots = [];
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < CFG.dotCount; i++) {
    const y = 1 - (i / (CFG.dotCount - 1)) * 2;
    const rad = Math.sqrt(1 - y * y);
    const th = golden * i;
    dots.push([Math.cos(th) * rad, y, Math.sin(th) * rad]);
  }
  // pings sit over India, where the project collects its reports. They are decoration, not data.
  const pings = Array.from({ length: CFG.pingCount }, () => ({
    v: fromLatLon(9 + r() * 21, 72 + r() * 16),
    seed: r(),
  }));
  // latitude and longitude lines, every 20 degrees
  const lines = [];
  for (let lat = -60; lat <= 60; lat += 20) {
    const pts = [];
    for (let lon = 0; lon <= 360; lon += 6) pts.push(fromLatLon(lat, lon));
    lines.push({ pts, equator: lat === 0 });
  }
  for (let lon = 0; lon < 360; lon += 20) {
    const pts = [];
    for (let lat = -90; lat <= 90; lat += 6) pts.push(fromLatLon(lat, lon));
    lines.push({ pts, equator: false });
  }
  return { stars, dots, pings, lines };
}

export default function Planet() {
  const ref = useRef(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas && canvas.getContext ? canvas.getContext("2d") : null;
    if (!ctx || typeof window.requestAnimationFrame !== "function") return undefined;

    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const data = buildData();
    let w = 0;
    let h = 0;
    let dpr = 1;

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    const progress = () => {
      const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      return clamp(window.scrollY / max, 0, 1);
    };

    let curP = reduced ? progress() : 0;
    let curX = sample(STOPS_X, curP);
    let curY = sample(STOPS_Y, curP);
    let curS = sample(STOPS_S, curP);
    let spin = 0;
    let time = 0;
    const start = performance.now() / 1000;
    let last = performance.now();
    let raf = 0;

    function draw(now) {
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;
      time += dt;

      const pTarget = progress();
      curP += (pTarget - curP) * Math.min(1, dt * 4.5);
      const side = clamp(w / 1200, 0.5, 1);
      const k = Math.min(1, dt * 3.2);
      curX += (sample(STOPS_X, curP) * side - curX) * k;
      curY += (sample(STOPS_Y, curP) - curY) * k;
      curS += (sample(STOPS_S, curP) - curS) * k;
      if (reduced) {
        curP = pTarget;
        curX = sample(STOPS_X, curP) * side;
        curY = sample(STOPS_Y, curP);
        curS = sample(STOPS_S, curP);
      }
      let entryY = 0;
      if (!reduced) {
        const t = clamp((now / 1000 - start) / ENTRY_DUR, 0, 1);
        entryY = ENTRY_START_Y * Math.pow(1 - t, 3);
      }
      spin += dt * CFG.spin;

      // world units to pixels, as seen by a 40 degree camera at z = 8
      const unit = h / 2 / (CFG.cameraZ * Math.tan((CFG.fov * Math.PI) / 360));
      const cx = w / 2 + curX * unit;
      const cy = h / 2 - (curY + entryY) * unit;
      const R = CFG.planetRadius * curS * unit;
      const rotY = CFG.initRotation + spin + curP * Math.PI * 1.6;
      const cyR = Math.cos(rotY);
      const syR = Math.sin(rotY);
      const czT = Math.cos(CFG.tilt);
      const szT = Math.sin(CFG.tilt);

      // turn a point on the unit sphere into screen space; z > 0 faces the viewer
      const project = (v) => {
        const x1 = v[0] * cyR + v[2] * syR;
        const z1 = -v[0] * syR + v[2] * cyR;
        const x2 = x1 * czT - v[1] * szT;
        const y2 = x1 * szT + v[1] * czT;
        return [cx + x2 * R, cy - y2 * R, z1];
      };

      // background with a soft vignette; in daylight mode the page background shows through instead
      const light = document.documentElement.dataset.theme === "light";
      ctx.globalCompositeOperation = "source-over";
      if (light) {
        ctx.clearRect(0, 0, w, h);
      } else {
        const vg = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.hypot(w, h) / 2);
        vg.addColorStop(0, `rgb(${CFG.bg.join(",")})`);
        vg.addColorStop(1, `rgb(${CFG.bg.map((c) => Math.round(c * 0.45)).join(",")})`);
        ctx.fillStyle = vg;
        ctx.fillRect(0, 0, w, h);

        // twinkling stars
        for (const s of data.stars) {
          const a = s.bright * (0.6 + 0.4 * Math.sin(time + s.seed));
          ctx.fillStyle = `rgba(207,224,255,${a.toFixed(3)})`;
          ctx.fillRect(s.x * w, s.y * h, s.size, s.size);
        }
      }

      // atmosphere halo
      ctx.globalCompositeOperation = light ? "source-over" : "lighter";
      const halo = ctx.createRadialGradient(cx, cy, R * 0.85, cx, cy, R * 1.35);
      halo.addColorStop(0, `rgba(${CFG.glow},${light ? 0.22 : 0.42})`);
      halo.addColorStop(0.35, `rgba(${CFG.glow},${light ? 0.08 : 0.16})`);
      halo.addColorStop(1, `rgba(${CFG.glow},0)`);
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, R * 1.35, 0, Math.PI * 2);
      ctx.fill();

      // the globe body, lit from the upper left
      ctx.globalCompositeOperation = "source-over";
      const body = ctx.createRadialGradient(cx - R * 0.45, cy - R * 0.35, R * 0.1, cx, cy, R);
      if (light) {
        body.addColorStop(0, "rgb(246,249,255)");
        body.addColorStop(0.55, "rgb(222,231,247)");
        body.addColorStop(1, "rgb(196,210,236)");
      } else {
        body.addColorStop(0, "rgb(22,40,86)");
        body.addColorStop(0.55, "rgb(9,18,44)");
        body.addColorStop(1, "rgb(4,8,22)");
      }
      ctx.fillStyle = body;
      ctx.beginPath();
      ctx.arc(cx, cy, R, 0, Math.PI * 2);
      ctx.fill();

      // grid lines, front half only, fading toward the edge
      ctx.lineWidth = 1;
      for (const line of data.lines) {
        let prev = null;
        for (const v of line.pts) {
          const p = project(v);
          if (prev && prev[2] > 0 && p[2] > 0) {
            const a = (line.equator ? 0.32 : 0.14) * Math.min(prev[2], p[2]) ** 0.6;
            ctx.strokeStyle = line.equator ? `rgba(${light ? "11,122,82" : CFG.accent},${(light ? a * 1.6 : a).toFixed(3)})` : `rgba(${light ? "40,60,110" : CFG.grid},${(light ? a * 1.4 : a).toFixed(3)})`;
            ctx.beginPath();
            ctx.moveTo(prev[0], prev[1]);
            ctx.lineTo(p[0], p[1]);
            ctx.stroke();
          }
          prev = p;
        }
      }

      // survey dots, brighter on the lit side
      const dotSize = Math.max(0.8, R / 260);
      for (const v of data.dots) {
        const p = project(v);
        if (p[2] <= 0.02) continue;
        const lit = clamp(0.35 + 0.65 * (-(p[0] - cx) / R * 0.6 - (p[1] - cy) / R * 0.4 + 0.4), 0.15, 1);
        ctx.fillStyle = `rgba(${light ? "40,60,110" : CFG.dots},${(0.5 * p[2] * lit).toFixed(3)})`;
        ctx.fillRect(p[0] - dotSize / 2, p[1] - dotSize / 2, dotSize, dotSize);
      }

      // rim light
      ctx.globalCompositeOperation = light ? "source-over" : "lighter";
      const rim = ctx.createRadialGradient(cx, cy, R * 0.82, cx, cy, R * 1.01);
      rim.addColorStop(0, `rgba(${CFG.rim},0)`);
      rim.addColorStop(1, `rgba(${CFG.rim},0.28)`);
      ctx.fillStyle = rim;
      ctx.beginPath();
      ctx.arc(cx, cy, R * 1.01, 0, Math.PI * 2);
      ctx.fill();

      // golden radar pings
      const pr = Math.max(2, R / 120);
      for (const g of data.pings) {
        const p = project(g.v);
        if (p[2] <= 0.15) continue;
        const fade = clamp((p[2] - 0.15) / 0.35, 0, 1);
        const ph = (time * 0.5 + g.seed) % 1;
        const ping = light ? "196,128,16" : CFG.ping;
        ctx.fillStyle = `rgba(${ping},${(0.95 * fade).toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(p[0], p[1], pr, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = `rgba(${ping},${((1 - ph) * 0.8 * fade).toFixed(3)})`;
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.arc(p[0], p[1], pr + ph * pr * 5, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.globalCompositeOperation = "source-over";

      if (!reduced) raf = window.requestAnimationFrame(draw);
    }

    const kick = () => {
      if (reduced) {
        last = performance.now();
        draw(last);
      }
    };
    const onVisible = () => {
      if (reduced) return;
      if (document.hidden) {
        window.cancelAnimationFrame(raf);
      } else {
        last = performance.now();
        raf = window.requestAnimationFrame(draw);
      }
    };

    if (reduced) {
      kick();
      window.addEventListener("scroll", kick, { passive: true });
      window.addEventListener("resize", kick);
    } else {
      raf = window.requestAnimationFrame(draw);
      document.addEventListener("visibilitychange", onVisible);
    }

    return () => {
      window.cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      window.removeEventListener("scroll", kick);
      window.removeEventListener("resize", kick);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, []);

  return <canvas ref={ref} className="planet-canvas" aria-hidden="true" />;
}
