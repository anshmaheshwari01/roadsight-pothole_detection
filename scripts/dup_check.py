"""Finds copies and near-copies of pictures inside and between datasets.
Usage (from C:\\dev\\roadsight-ai):
  python scripts/dup_check.py pothole665=data/Pothole665 google=data/google_test --zips "$env:USERPROFILE\\Downloads"
Each argument is name=folder or name=file.zip. --zips adds every Roboflow zip (one that holds a data.yaml)
found in that folder. A picture counts as a near-copy if its tiny fingerprint (a 64-bit hash) differs from
another picture's by at most --thr bits, also when the other picture is flipped left-right."""
import argparse
import zipfile
from pathlib import Path

import cv2
import numpy as np

EXTS = (".jpg", ".jpeg", ".png")
POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)   # bits set in a byte


def fingerprint(img):
    """64-bit 'difference hash': is each pixel brighter than its right neighbour, on a 9x8 grey thumbnail."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (9, 8), interpolation=cv2.INTER_AREA)
    return np.packbits((g[:, 1:] > g[:, :-1]).flatten())          # 8 bytes


def split_of(name):
    parts = [p.lower() for p in Path(name).parts]
    for key, label in (("train", "train"), ("valid", "valid"), ("val", "valid"), ("test", "test")):
        if key in parts:
            return label
    return "other"


def scan_folder(path):
    path = Path(path)
    roots = [path / s for s in ("train", "valid", "test") if (path / s).is_dir()] or [path]   # skips stray copies
    for root in roots:
        for p in sorted(root.rglob("*")):
            if p.suffix.lower() in EXTS:
                img = cv2.imread(str(p))
                if img is not None:
                    yield p.relative_to(path).as_posix(), img


def scan_zip(path):
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.lower().endswith(EXTS):
                img = cv2.imdecode(np.frombuffer(z.read(n), np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    yield n, img


def load(name, path):
    items = scan_zip(path) if str(path).lower().endswith(".zip") else scan_folder(path)
    hashes, flipped, splits = [], [], []
    for n, img in items:
        hashes.append(fingerprint(img))
        flipped.append(fingerprint(cv2.flip(img, 1)))
        splits.append(split_of(n))
    return {"name": name, "h": np.array(hashes, np.uint8).reshape(-1, 8),
            "hf": np.array(flipped, np.uint8).reshape(-1, 8), "splits": splits}


def has_near_copy(a, b, thr, same=False):
    """For every picture in dataset a: is there a picture in dataset b within thr bits (flips included)?"""
    hit = np.zeros(len(a["h"]), bool)
    if len(b["h"]) == 0:
        return hit
    for s in range(0, len(a["h"]), 256):
        chunk = a["h"][s:s + 256]
        d1 = POP[np.bitwise_xor(chunk[:, None, :], b["h"][None, :, :])].sum(axis=2, dtype=np.int16)
        d2 = POP[np.bitwise_xor(chunk[:, None, :], b["hf"][None, :, :])].sum(axis=2, dtype=np.int16)
        d = np.minimum(d1, d2)
        if same:
            for i in range(len(chunk)):
                d[i, s + i] = 99                      # a picture is not its own copy
        hit[s:s + 256] = (d <= thr).any(axis=1)
    return hit


ap = argparse.ArgumentParser()
ap.add_argument("datasets", nargs="*", help="name=folder or name=file.zip")
ap.add_argument("--zips", help="folder to search for Roboflow zip files")
ap.add_argument("--thr", type=int, default=8, help="max different bits (of 64) to call two pictures copies")
args = ap.parse_args()

specs = []
for s in args.datasets:
    name, _, path = s.partition("=")
    specs.append((name, path))
if args.zips:
    for z in sorted(Path(args.zips).glob("*.zip")):
        try:
            with zipfile.ZipFile(z) as zf:
                names = [n.lower() for n in zf.namelist()]
            # a YOLO dataset zip has a data.yaml, or both an images folder and a labels folder
            is_yolo = any(n.endswith("data.yaml") for n in names) or (
                any("/images/" in "/" + n for n in names) and any("/labels/" in "/" + n for n in names))
            if is_yolo:
                specs.append(("zip:" + z.stem[:24], str(z)))
            else:
                print(f"Skipping {z.name} (not a YOLO dataset zip)")
        except zipfile.BadZipFile:
            print(f"Skipping {z.name} (cannot be opened as a zip)")

data = []
for name, path in specs:
    print(f"Reading {name} ...", flush=True)
    data.append(load(name, path))

print("\n== Each dataset ==")
for d in data:
    n = len(d["h"])
    sp = {k: d["splits"].count(k) for k in ("train", "valid", "test", "other")}
    inner = has_near_copy(d, d, args.thr, same=True).sum() if n else 0
    parts = ", ".join(f"{k} {v}" for k, v in sp.items() if v)
    print(f"{d['name']}: {n} pictures ({parts}); {inner} ({100 * inner / max(n, 1):.0f}%) have a near-copy inside the same dataset")
print("   (a high inside-copy share usually means augmented copies: flips, brightness, small rotations)")

print("\n== Between datasets: how many pictures of A have a near-copy in B ==")
for a in data:
    for b in data:
        if a is b or len(a["h"]) == 0:
            continue
        k = int(has_near_copy(a, b, args.thr).sum())
        print(f"{a['name']} -> {b['name']}: {k} of {len(a['h'])} ({100 * k / len(a['h']):.0f}%)")
