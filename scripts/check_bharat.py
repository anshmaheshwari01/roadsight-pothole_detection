from collections import Counter
from pathlib import Path

root = Path("data/BharatPotHole")
img_ext = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

images = [p for p in root.rglob("*") if p.suffix.lower() in img_ext]
txts = [p for p in root.rglob("*.txt")]
labels = [p for p in txts
          if any(part.lower() == "labels" for part in p.parts)]
if not labels:
    labels = [p for p in txts if p.name.lower() not in ("classes.txt", "readme.txt")]

print(f"Images found: {len(images)}")
print(f"Label files found: {len(labels)}")

print("\nImages per folder:")
for k, v in sorted(Counter(str(p.parent.relative_to(root)) for p in images).items()):
    print(f"  {k}: {v}")

per_folder = {}
total_boxes = Counter()
for i, lf in enumerate(labels, 1):
    key = str(lf.parent.relative_to(root))
    d = per_folder.setdefault(key, {"files": 0, "with_box": 0, "empty": 0, "boxes": 0})
    d["files"] += 1
    try:
        lines = [l.split() for l in lf.read_text().splitlines() if l.strip()]
    except Exception:
        continue
    lines = [x for x in lines if x and x[0].isdigit()]
    if lines:
        d["with_box"] += 1
    else:
        d["empty"] += 1
    d["boxes"] += len(lines)
    for x in lines:
        total_boxes[int(x[0])] += 1
    if i % 5000 == 0:
        print(f"  ... {i}/{len(labels)} read", flush=True)

print("\nLabel files per folder:")
for k, d in sorted(per_folder.items()):
    print(f"  {k}: files {d['files']}, with boxes {d['with_box']}, "
          f"empty {d['empty']}, boxes {d['boxes']}")

print("\nBoxes per class id:", dict(total_boxes))
print("\nExample image paths:")
for p in images[:3]:
    print("  ", p)