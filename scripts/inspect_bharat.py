import random
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import cv2

base = Path("data/BharatPotHole")
yaml_path = next(base.rglob("data.yaml"))
root = yaml_path.parent
print("Dataset root:", root)
print("\n--- data.yaml ---")
print(yaml_path.read_text(errors="replace"))

readme = root / "README.roboflow.txt"
if readme.exists():
    print("--- README.roboflow.txt ---")
    print(readme.read_text(errors="replace")[:2500])

img_ext = {".jpg", ".jpeg", ".png"}
splits = ["train", "valid", "test"]


def video_id(name):
    m = re.match(r"(.+?)_frame_(\d+)", name)
    return m.group(1) if m else name.split(".rf.")[0]


def base_name(name):
    return name.split(".rf.")[0]


files = {s: sorted(p for p in (root / s / "images").glob("*")
                   if p.suffix.lower() in img_ext) for s in splits}
for s in splits:
    print(f"{s}: {len(files[s])} images")

print("\n--- Possible augmented copies (same base name, different hash) ---")
all_base = defaultdict(set)
for s in splits:
    names = [base_name(p.name) for p in files[s]]
    c = Counter(names)
    dup = sum(v for v in c.values() if v > 1)
    print(f"{s}: {len(names)} files, {len(c)} unique base names, "
          f"{dup} files share a base name with another file")
    for n in names:
        all_base[n].add(s)
cross = sum(1 for v in all_base.values() if len(v) > 1)
print("Base names that appear in more than one split:", cross)

print("\n--- Video clips per split (clip id taken from file names) ---")
vids = {s: Counter(video_id(p.name) for p in files[s]) for s in splits}
for s in splits:
    print(f"{s}: {len(vids[s])} clips, median {statistics.median(vids[s].values()):.0f} frames per clip")
for a, b in (("train", "valid"), ("train", "test"), ("valid", "test")):
    shared = set(vids[a]) & set(vids[b])
    frames_b = sum(v for k, v in vids[b].items() if k in shared)
    total_b = sum(vids[b].values())
    print(f"clips in both {a} and {b}: {len(shared)} "
          f"({frames_b} of {total_b} {b} images = {100 * frames_b / total_b:.1f}% "
          f"come from clips that also appear in {a})")


def read_boxes(label_path):
    out = []
    if label_path.exists():
        for line in label_path.read_text().splitlines():
            p = line.split()
            if len(p) == 5:
                c, xc, yc, w, h = p
                out.append((int(c), float(xc), float(yc), float(w), float(h)))
    return out


areas = []
pos_items, neg_items = [], []
for s in splits:
    for p in files[s]:
        bx = read_boxes(root / s / "labels" / (p.stem + ".txt"))
        areas += [w * h for _, _, _, w, h in bx]
        (pos_items if bx else neg_items).append((p, bx))

areas.sort()


def q(f):
    return areas[int(f * (len(areas) - 1))]


print("\n--- Box sizes (fraction of image area, all splits) ---")
print(f"boxes: {len(areas)} | median {q(0.5):.4f} | 10th percentile {q(0.1):.4f} "
      f"| 90th percentile {q(0.9):.4f}")
print(f"boxes smaller than 0.5% of the image: "
      f"{100 * sum(a < 0.005 for a in areas) / len(areas):.1f}%")
print(f"images with potholes: {len(pos_items)} | empty-label images: {len(neg_items)}")

out = Path("outputs/samples_bharat")
(out / "positive").mkdir(parents=True, exist_ok=True)
(out / "negative").mkdir(parents=True, exist_ok=True)
random.seed(42)
first = True
for p, bx in random.sample(pos_items, 16):
    img = cv2.imread(str(p))
    h, w = img.shape[:2]
    if first:
        print(f"\nImage size example: {w}x{h}")
        first = False
    for _, xc, yc, bw, bh in bx:
        cv2.rectangle(img, (int((xc - bw / 2) * w), int((yc - bh / 2) * h)),
                      (int((xc + bw / 2) * w), int((yc + bh / 2) * h)), (0, 0, 255), 1)
    cv2.imwrite(str(out / "positive" / (p.stem[:40] + ".jpg")), img)
for p, _ in random.sample(neg_items, 8):
    cv2.imwrite(str(out / "negative" / (p.stem[:40] + ".jpg")), cv2.imread(str(p)))
print("Saved 16 positive and 8 negative samples to outputs/samples_bharat")