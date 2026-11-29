"""Heatmap pictures for reports and photo checks.

What the heatmap shows (say this in the paper): a DETECTION heatmap. Every detected box becomes a soft blob
centred on the box, as wide as the box, and as hot as the detector's confidence (mode "confidence") or the
severity score of that box (mode "severity"). It is drawn from the boxes the model produced, so it needs no
extra model run. It is NOT an attention map of the neural network (like Grad-CAM).

Nothing extra is stored: the heatmap is drawn on request from the saved original picture and saved boxes, so
every report, old ones included, can be shown in any colour scheme.
"""
import cv2
import numpy as np

MODES = ("confidence", "severity")
_CV = {"turbo": "COLORMAP_TURBO", "jet": "COLORMAP_JET", "hot": "COLORMAP_HOT", "inferno": "COLORMAP_INFERNO",
       "magma": "COLORMAP_MAGMA", "plasma": "COLORMAP_PLASMA", "viridis": "COLORMAP_VIRIDIS",
       "rainbow": "COLORMAP_RAINBOW", "ocean": "COLORMAP_OCEAN"}
SCHEMES = [k for k, v in _CV.items() if hasattr(cv2, v)] + ["traffic"]
_LUTS = {}


def lut(name):
    """256 colours (BGR) for heat 0..1."""
    if name not in SCHEMES:
        name = "turbo" if "turbo" in SCHEMES else SCHEMES[0]
    if name not in _LUTS:
        if name == "traffic":                              # green -> yellow -> red, like traffic lights
            stops = np.array([0.0, 0.5, 1.0])
            colors = np.array([(80, 190, 60), (40, 210, 240), (50, 50, 230)], dtype=np.float32)       # BGR
            x = np.linspace(0, 1, 256)
            _LUTS[name] = np.stack([np.interp(x, stops, colors[:, c]) for c in range(3)], axis=1).astype(np.uint8)
        else:
            ramp = np.arange(256, dtype=np.uint8).reshape(256, 1)
            _LUTS[name] = cv2.applyColorMap(ramp, getattr(cv2, _CV[name]))[:, 0, :]
    return _LUTS[name]


def heat_field(h, w, boxes, weights):
    """0..1 field: a Gaussian blob per box, overlapping blobs keep the hotter value."""
    field = np.zeros((h, w), np.float32)
    for (x1, y1, x2, y2), wt in zip(boxes, weights):
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        sx, sy = max((x2 - x1) / 2.5, 6.0), max((y2 - y1) / 2.5, 6.0)
        xa, xb = int(max(0, cx - 3 * sx)), int(min(w, cx + 3 * sx + 1))
        ya, yb = int(max(0, cy - 3 * sy)), int(min(h, cy + 3 * sy + 1))
        if xb <= xa or yb <= ya:
            continue
        xs = np.arange(xa, xb, dtype=np.float32)
        ys = np.arange(ya, yb, dtype=np.float32)
        g = np.exp(-(((xs - cx) ** 2) / (2 * sx * sx))[None, :] - (((ys - cy) ** 2) / (2 * sy * sy))[:, None]) * float(wt)
        roi = field[ya:yb, xa:xb]
        np.maximum(roi, g, out=roi)
    return np.clip(field, 0.0, 1.0)


def render_heatmap(img, dets, scheme="turbo", mode="confidence", opacity=0.55, severity_fn=None):
    """img: BGR picture. dets: list of dicts with x1,y1,x2,y2,confidence. Returns a BGR picture with the heat on top."""
    mode = mode if mode in MODES else "confidence"
    opacity = float(min(max(opacity, 0.2), 0.9))
    h, w = img.shape[:2]
    boxes, weights = [], []
    for d in dets or []:
        try:
            b = (float(d["x1"]), float(d["y1"]), float(d["x2"]), float(d["y2"]))
            conf = float(d.get("confidence", d.get("conf", 0.5)))
        except (KeyError, TypeError, ValueError):
            continue
        if mode == "severity" and severity_fn is not None:
            area = max(0.0, (b[2] - b[0]) * (b[3] - b[1])) / float(w * h)
            weight = min(1.0, severity_fn(conf, area, 0) / 0.6)        # 0.6 and above counts as "hottest"
        else:
            weight = conf
        boxes.append(b)
        weights.append(max(0.0, min(1.0, weight)))
    field = heat_field(h, w, boxes, weights)
    colors = lut(scheme)[(field * 255).astype(np.uint8)]
    alpha = (opacity * np.clip(field / 0.25, 0.0, 1.0))[:, :, None]            # cold areas stay the original picture
    out = (img.astype(np.float32) * (1 - alpha) + colors.astype(np.float32) * alpha).astype(np.uint8)
    # colour bar, so the colours can be read
    sc = max(0.5, w / 1000.0)
    bw, bh, pad = int(150 * sc), int(12 * sc), int(10 * sc)
    x0, y0 = w - bw - pad, h - bh - pad - int(14 * sc)
    bar = np.repeat(lut(scheme)[np.linspace(0, 255, bw).astype(int)][None, :, :], bh, axis=0)
    cv2.rectangle(out, (x0 - 4, y0 - int(16 * sc)), (x0 + bw + 4, y0 + bh + int(18 * sc)), (25, 25, 25), -1)
    out[y0:y0 + bh, x0:x0 + bw] = bar
    label = "confidence" if mode == "confidence" else "severity"
    font = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(out, label, (x0, y0 - 4), font, 0.4 * sc, (235, 235, 235), 1, cv2.LINE_AA)
    cv2.putText(out, "low", (x0, y0 + bh + int(13 * sc)), font, 0.38 * sc, (200, 200, 200), 1, cv2.LINE_AA)
    cv2.putText(out, "high", (x0 + bw - int(26 * sc), y0 + bh + int(13 * sc)), font, 0.38 * sc, (200, 200, 200), 1, cv2.LINE_AA)
    if not boxes:
        cv2.putText(out, "no detections", (pad, int(24 * sc)), font, 0.6 * sc, (235, 235, 235), 1, cv2.LINE_AA)
    return out
