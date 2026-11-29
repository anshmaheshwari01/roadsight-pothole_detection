// Draws a detection heatmap on a canvas. Same idea and same colours as backend/heat.py:
// every box becomes a soft blob as wide as the box, as hot as the confidence (or severity).
// It shows where the detector found potholes. It is not an attention map of the neural network.
import { HEAT_STOPS } from "./heatStops.js";

export function buildLut(stops) {
  const lut = new Uint8ClampedArray(256 * 3);
  const n = stops.length - 1;
  for (let i = 0; i < 256; i++) {
    const p = (i / 255) * n;
    const k = Math.min(Math.floor(p), n - 1);
    const f = p - k;
    for (let c = 0; c < 3; c++) lut[i * 3 + c] = stops[k][c] * (1 - f) + stops[k + 1][c] * f;
  }
  return lut;
}

const lutCache = {};
export function lutFor(scheme) {
  const name = HEAT_STOPS[scheme] ? scheme : "turbo";
  if (!lutCache[name]) lutCache[name] = buildLut(HEAT_STOPS[name]);
  return lutCache[name];
}

// 0..1 field, one Gaussian blob per box, overlapping blobs keep the hotter value.
export function heatField(w, h, blobs) {
  const field = new Float32Array(w * h);
  for (const { x1, y1, x2, y2, weight } of blobs) {
    const cx = (x1 + x2) / 2, cy = (y1 + y2) / 2;
    const sx = Math.max((x2 - x1) / 2.5, 6), sy = Math.max((y2 - y1) / 2.5, 6);
    const xa = Math.max(0, Math.floor(cx - 3 * sx)), xb = Math.min(w, Math.floor(cx + 3 * sx) + 1);
    const ya = Math.max(0, Math.floor(cy - 3 * sy)), yb = Math.min(h, Math.floor(cy + 3 * sy) + 1);
    for (let y = ya; y < yb; y++) {
      const gy = ((y - cy) * (y - cy)) / (2 * sy * sy);
      for (let x = xa; x < xb; x++) {
        const v = Math.exp(-(((x - cx) * (x - cx)) / (2 * sx * sx) + gy)) * weight;
        const i = y * w + x;
        if (v > field[i]) field[i] = v;
      }
    }
  }
  return field;
}

export function blobsFrom(dets, kx, ky, mode) {
  const out = [];
  for (const d of dets || []) {
    if (!d || typeof d !== "object") continue;
    const x1 = Number(d.x1), y1 = Number(d.y1), x2 = Number(d.x2), y2 = Number(d.y2);
    if (![x1, y1, x2, y2].every(Number.isFinite)) continue;
    const raw = mode === "severity" ? Number(d.severity) / 0.6 : Number(d.confidence);
    out.push({ x1: x1 * kx, y1: y1 * ky, x2: x2 * kx, y2: y2 * ky, weight: Math.max(0, Math.min(1, Number.isFinite(raw) ? raw : 0)) });
  }
  return out;
}

// img: a loaded image. dets use the coordinates of refW x refH. The canvas is at most maxSide pixels wide or tall.
export function drawHeat(canvas, img, dets, refW, refH, { scheme = "turbo", mode = "confidence", opacity = 0.55, maxSide = 1400 } = {}) {
  const ctx = canvas.getContext && canvas.getContext("2d");
  if (!ctx) return false;
  const nw = img.naturalWidth || img.width, nh = img.naturalHeight || img.height;
  if (!nw || !nh) return false;
  const k = Math.min(1, maxSide / Math.max(nw, nh));
  const w = Math.round(nw * k), h = Math.round(nh * k);
  canvas.width = w;
  canvas.height = h;
  ctx.drawImage(img, 0, 0, w, h);
  const op = Math.min(0.9, Math.max(0.2, opacity));
  const field = heatField(w, h, blobsFrom(dets, w / refW, h / refH, mode));
  const lut = lutFor(scheme);
  const data = ctx.getImageData(0, 0, w, h);
  const px = data.data;
  for (let i = 0; i < field.length; i++) {
    const f = field[i];
    if (f <= 0.002) continue;
    const a = op * Math.min(1, f / 0.25);
    const li = Math.min(255, Math.floor(f * 255)) * 3;
    const o = i * 4;
    px[o] = px[o] * (1 - a) + lut[li] * a;
    px[o + 1] = px[o + 1] * (1 - a) + lut[li + 1] * a;
    px[o + 2] = px[o + 2] * (1 - a) + lut[li + 2] * a;
  }
  ctx.putImageData(data, 0, 0);
  // colour bar so the colours can be read
  const sc = Math.max(0.6, w / 900);
  const bw = Math.round(150 * sc), bh = Math.round(12 * sc), pad = Math.round(10 * sc);
  const x0 = w - bw - pad, y0 = h - bh - pad - Math.round(14 * sc);
  ctx.fillStyle = "rgba(25,25,25,0.85)";
  ctx.fillRect(x0 - 4, y0 - Math.round(16 * sc), bw + 8, bh + Math.round(34 * sc));
  for (let x = 0; x < bw; x++) {
    const li = Math.floor((x / (bw - 1)) * 255) * 3;
    ctx.fillStyle = `rgb(${lut[li]},${lut[li + 1]},${lut[li + 2]})`;
    ctx.fillRect(x0 + x, y0, 1, bh);
  }
  ctx.fillStyle = "#ebebeb";
  ctx.font = `${Math.round(11 * sc)}px sans-serif`;
  ctx.fillText(mode === "severity" ? "severity" : "confidence", x0, y0 - 4);
  ctx.fillStyle = "#c8c8c8";
  ctx.fillText("low", x0, y0 + bh + Math.round(13 * sc));
  ctx.fillText("high", x0 + bw - Math.round(24 * sc), y0 + bh + Math.round(13 * sc));
  return true;
}
