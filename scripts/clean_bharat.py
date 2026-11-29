import hashlib
import os
import random
import re
import shutil
from pathlib import Path

SRC = next(Path("data/BharatPotHole").rglob("data.yaml")).parent
DST = Path("data/BharatClean")
SPLITS = ["train", "valid", "test"]
IMG_EXT = {".jpg", ".jpeg", ".png"}
FRACTIONS = {"train": 0.75, "valid": 0.125, "test": 0.125}
random.seed(42)


def base_name(name):
    return name.split(".rf.")[0]


def clip_id(name):
    m = re.match(r"(.+?)_frame_(\d+)", name)
    return m.group(1) if m else base_name(name)


def convert_label(path):
    """Return (list of (0, xc, yc, w, h), number of polygon lines converted)."""
    boxes, polys = [], 0
    if not path.exists():
        return boxes, polys
    for line in path.read_text().splitlines():
        t = line.split()
        if len(t) < 5:
            continue
        try:
            vals = [float(x) for x in t[1:]]
        except ValueError:
            continue
        if len(t) == 5:
            xc, yc, w, h = vals
        else:
            if len(vals) % 2:
                continue
            xs, ys = vals[0::2], vals[1::2]
            if len(xs) < 3:
                continue
            x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
            xc, yc, w, h = (x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1
            polys += 1
        x1, x2 = max(0.0, xc - w / 2), min(1.0, xc + w / 2)
        y1, y2 = max(0.0, yc - h / 2), min(1.0, yc + h / 2)
        w, h = x2 - x1, y2 - y1
        if w <= 0 or h <= 0:
            continue
        boxes.append((0, (x1 + x2) / 2, (y1 + y2) / 2, w, h))
    return boxes, polys


# ---- 1. read everything and convert labels ----
items = []
n_polys = 0
for s in SPLITS:
    for p in sorted((SRC / s / "images").glob("*")):
        if p.suffix.lower() not in IMG_EXT:
            continue
        boxes, polys = convert_label(SRC / s / "labels" / (p.stem + ".txt"))
        n_polys += polys
        items.append((p, boxes))
print(f"Original files: {len(items)}")
print(f"Polygon lines converted to boxes: {n_polys}", flush=True)

# ---- 2. remove exact duplicates (identical bytes) ----
by_hash = {}
for i, (p, boxes) in enumerate(items, 1):
    d = hashlib.md5(p.read_bytes()).hexdigest()
    if d not in by_hash or len(boxes) > len(by_hash[d][1]):
        by_hash[d] = (p, boxes)
    if i % 2000 == 0:
        print(f"  ... {i} images hashed", flush=True)
items2 = list(by_hash.values())
print(f"After removing exact duplicates: {len(items2)} "
      f"({len(items) - len(items2)} removed)")

# ---- 3. keep one file per base name (the one with most boxes) ----
by_base = {}
for p, boxes in sorted(items2, key=lambda x: x[0].name):
    k = base_name(p.name)
    if k not in by_base or len(boxes) > len(by_base[k][1]):
        by_base[k] = (p, boxes)
items3 = list(by_base.values())
print(f"After keeping one file per base name: {len(items3)} "
      f"({len(items2) - len(items3)} removed)")

# ---- 4. split by clip ----
clips = {}
for p, boxes in items3:
    clips.setdefault(clip_id(p.name), []).append((p, boxes))
ids = sorted(clips)
random.shuffle(ids)
n_valid = max(1, round(len(ids) * FRACTIONS["valid"]))
n_test = max(1, round(len(ids) * FRACTIONS["test"]))
assign = {}
for i, c in enumerate(ids):
    assign[c] = "valid" if i < n_valid else ("test" if i < n_valid + n_test else "train")
print(f"\nClips: {len(ids)} (train {sum(v == 'train' for v in assign.values())}, "
      f"valid {n_valid}, test {n_test})")

# ---- 5. write the new dataset ----
if DST.exists():
    shutil.rmtree(DST)
for s in SPLITS:
    (DST / s / "images").mkdir(parents=True)
    (DST / s / "labels").mkdir(parents=True)

stats = {s: {"images": 0, "pos": 0, "boxes": 0} for s in SPLITS}
for c, lst in clips.items():
    s = assign[c]
    for p, boxes in lst:
        stem = "Bharat_" + re.sub(r"_(jpg|jpeg|png)$", "", base_name(p.name))
        dst_img = DST / s / "images" / (stem + p.suffix.lower())
        try:
            os.link(p, dst_img)
        except OSError:
            shutil.copy2(p, dst_img)
        lines = [f"{c0} {xc:.6f} {yc:.6f} {w:.6f} {h:.6f}" for c0, xc, yc, w, h in boxes]
        (DST / s / "labels" / (stem + ".txt")).write_text("\n".join(lines) + ("\n" if lines else ""))
        stats[s]["images"] += 1
        stats[s]["pos"] += 1 if boxes else 0
        stats[s]["boxes"] += len(boxes)

(DST / "bharat_clean.yaml").write_text(
    f"path: {DST.resolve().as_posix()}\n"
    "train: train/images\nval: valid/images\ntest: test/images\n\n"
    "names:\n  0: pothole\n")

print("\n--- BharatClean ---")
for s in SPLITS:
    st = stats[s]
    print(f"{s}: {st['images']} images, {st['pos']} with potholes, "
          f"{st['images'] - st['pos']} empty, {st['boxes']} boxes")

# ---- 6. check the label files we wrote ----
bad = 0
for lf in DST.rglob("*.txt"):
    for line in lf.read_text().splitlines():
        if len(line.split()) != 5:
            bad += 1
print(f"\nLabel lines that do not have exactly 5 numbers: {bad}")
print("Wrote", DST / "bharat_clean.yaml")