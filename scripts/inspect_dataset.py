from pathlib import Path
from collections import Counter
import time

root = Path("data/RDD2022/data")
class_names = {0: "longitudinal_crack", 1: "transverse_crack",
               2: "alligator_crack", 3: "pothole"}

for split in ["train", "valid", "test"]:
    start = time.time()
    print(f"\nScanning {split} ...", flush=True)
    images = [p for p in (root / "images" / split).rglob("*")
              if p.suffix.lower() in (".jpg", ".jpeg", ".png")]
    print(f"  found {len(images)} images", flush=True)

    labels = list((root / "labels" / split).rglob("*.txt"))
    print(f"  found {len(labels)} label files, reading them ...", flush=True)

    counts = Counter()
    empty = 0
    for i, lf in enumerate(labels, 1):
        lines = [l.split() for l in lf.read_text().splitlines() if l.strip()]
        if not lines:
            empty += 1
        for parts in lines:
            counts[int(parts[0])] += 1
        if i % 5000 == 0:
            print(f"  ... {i}/{len(labels)} read", flush=True)

    print(f"{split}: {len(images)} images, {len(labels)} label files, "
          f"{empty} empty labels ({time.time() - start:.0f}s)")
    for cid, name in class_names.items():
        print(f"   class {cid} ({name}): {counts[cid]} boxes", flush=True) 