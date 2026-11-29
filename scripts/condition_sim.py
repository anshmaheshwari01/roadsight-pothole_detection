"""
condition_sim.py - make SIMULATED lighting/weather variants of a video or image folder.

Everything this script produces is synthetic. In the paper call it "simulated
low-light / fog", never "real".

Usage:
  python scripts/condition_sim.py --src data/clips/P1.mp4 --out outputs/sim
  python scripts/condition_sim.py --src data/google_test --out outputs/sim --conds dark_heavy fog_med_clahe

Condition names:
  clean
  dark_light, dark_heavy          gamma + brightness drop (+ sensor noise)
  fog_light, fog_med, fog_dense   atmospheric scattering, depth proxy = image row
  <any of the above>_clahe        same, then CLAHE on the L channel (clip 2.0, tile 8x8)
"""
import argparse
import os
import sys

import cv2
import numpy as np

SEED = 42

# name -> (kind, parameter)
BASE = {
    "clean": ("clean", 0.0),
    "dark_light": ("dark", 0.4),
    "dark_heavy": ("dark", 0.8),
    "fog_light": ("fog", 0.03),
    "fog_med": ("fog", 0.08),
    "fog_dense": ("fog", 0.20),
}


def all_condition_names():
    names = list(BASE)
    names += [n + "_clahe" for n in BASE if n != "clean"]
    return names


def apply_dark(img, level, rng):
    """level 0..1. Gamma darkening, brightness scale-down, then sensor-like noise."""
    x = img.astype(np.float32) / 255.0
    x = np.power(x, 1.0 + 2.0 * level) * (1.0 - 0.6 * level)
    sigma = 0.01 + 0.03 * level  # darker -> noisier
    x = x + rng.normal(0.0, sigma, x.shape).astype(np.float32)
    return (np.clip(x, 0, 1) * 255).astype(np.uint8)


def apply_fog(img, beta, horizon=0.4, airlight=235.0):
    """
    Koschmieder model: I = J*t + A*(1-t), t = exp(-beta*d).
    Depth proxy d from the image row on a flat road: bottom row d=1 (near),
    rows toward the horizon get large d. Rows above the horizon get d=50.
    """
    h = img.shape[0]
    y = np.arange(h, dtype=np.float32)
    hy = horizon * h
    frac = np.maximum((y - hy) / (h - hy), 0.02)
    d = np.where(y > hy, 1.0 / frac, 50.0)
    t = np.exp(-beta * d)[:, None, None]
    out = img.astype(np.float32) * t + airlight * (1.0 - t)
    return np.clip(out, 0, 255).astype(np.uint8)


def apply_clahe(img, clip=2.0, tile=8):
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=clip, tileGridSize=(tile, tile)).apply(l)
    return cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)


def make_fn(name):
    if name not in all_condition_names():
        raise SystemExit(f"unknown condition '{name}'. choices: {', '.join(all_condition_names())}")
    use_clahe = name.endswith("_clahe")
    base = name[:-6] if use_clahe else name
    kind, p = BASE[base]
    rng = np.random.default_rng(SEED)

    def fn(img):
        if kind == "dark":
            out = apply_dark(img, p, rng)
        elif kind == "fog":
            out = apply_fog(img, p)
        else:
            out = img.copy()
        return apply_clahe(out) if use_clahe else out

    return fn


def run_video(src, out_dir, conds):
    stem = os.path.splitext(os.path.basename(src))[0]
    for name in conds:
        cap = cv2.VideoCapture(src)
        if not cap.isOpened():
            raise SystemExit(f"cannot open {src}")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        path = os.path.join(out_dir, f"{stem}__{name}.mp4")
        vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
        fn = make_fn(name)
        n = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            vw.write(fn(frame))
            n += 1
        cap.release()
        vw.release()
        print(f"{path}  ({n} frames)")


def run_images(src, out_dir, conds):
    exts = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
    files = sorted(f for f in os.listdir(src) if f.lower().endswith(exts))
    if not files:
        raise SystemExit(f"no images in {src}")
    for name in conds:
        d = os.path.join(out_dir, name)
        os.makedirs(d, exist_ok=True)
        fn = make_fn(name)
        for f in files:
            img = cv2.imread(os.path.join(src, f))
            if img is None:
                continue
            cv2.imwrite(os.path.join(d, f), fn(img))
        print(f"{d}  ({len(files)} images)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True, help="video file or image folder")
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--conds", nargs="+", default=["clean", "dark_light", "dark_heavy", "fog_light",
                                                   "fog_med", "fog_dense", "dark_heavy_clahe",
                                                   "fog_dense_clahe"])
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if os.path.isdir(a.src):
        run_images(a.src, a.out, a.conds)
    elif os.path.isfile(a.src):
        run_video(a.src, a.out, a.conds)
    else:
        sys.exit(f"{a.src} not found")


if __name__ == "__main__":
    main()
