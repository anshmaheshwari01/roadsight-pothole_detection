import time
from collections import Counter
from pathlib import Path

root = Path("data/RDD2022/data")

for split in ("train", "valid", "test"):
    start = time.time()
    print(f"\nReading {split} labels ...", flush=True)
    files = list((root / "labels" / split).rglob("*.txt"))
    print(f"  found {len(files)} label files", flush=True)

    images = Counter()
    pothole_images = Counter()
    pothole_boxes = Counter()
    for i, lf in enumerate(files, 1):
        src = lf.stem.rsplit("_", 1)[0]
        images[src] += 1
        n = sum(1 for line in lf.read_text().splitlines()
                if line.split() and line.split()[0] == "3")
        pothole_boxes[src] += n
        if n:
            pothole_images[src] += 1
        if i % 5000 == 0:
            print(f"  ... {i}/{len(files)} read", flush=True)

    print(f"{split} ({time.time() - start:.0f}s)")
    print(f"{'source':<18}{'images':>8}{'imgs w/ pothole':>17}{'pothole boxes':>15}")
    for src in sorted(images, key=lambda s: -pothole_boxes[s]):
        print(f"{src:<18}{images[src]:>8}{pothole_images[src]:>17}{pothole_boxes[src]:>15}")
    print(f"{'ALL':<18}{sum(images.values()):>8}"
          f"{sum(pothole_images.values()):>17}{sum(pothole_boxes.values()):>15}")