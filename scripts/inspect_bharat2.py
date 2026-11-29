import hashlib
import random
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

base = Path("data/BharatPotHole")
root = next(base.rglob("data.yaml")).parent
splits = ["train", "valid", "test"]
img_ext = {".jpg", ".jpeg", ".png"}
files = {s: sorted(p for p in (root / s / "images").glob("*")
                   if p.suffix.lower() in img_ext) for s in splits}

# 1. what do the label lines look like?
tok = Counter()
examples = []
for s in splits:
    for lf in (root / s / "labels").glob("*.txt"):
        for line in lf.read_text().splitlines():
            parts = line.split()
            if not parts:
                continue
            tok[len(parts)] += 1
            if len(parts) != 5 and len(examples) < 3:
                examples.append((lf.name[:45], len(parts), line[:100]))
print("Numbers per label line (5 = class + box):")
for k, v in sorted(tok.items()):
    print(f"  {k} numbers: {v} lines")
for ex in examples:
    print("  example of a non-box line:", ex)

# 2. exact duplicate images (identical file bytes)
h = {}
by_hash = defaultdict(list)
n = 0
for s in splits:
    for p in files[s]:
        d = hashlib.md5(p.read_bytes()).hexdigest()
        h[p] = d
        by_hash[d].append((s, p))
        n += 1
        if n % 2000 == 0:
            print(f"  ... {n} images hashed", flush=True)
print("\n--- Exact duplicates (identical file bytes) ---")
for s in splits:
    hs = [h[p] for p in files[s]]
    print(f"{s}: {len(hs)} files, {len(set(hs))} unique images")
cross = sum(1 for v in by_hash.values() if len({s for s, _ in v}) > 1)
print("Identical images that appear in more than one split:", cross)

# 3. files that share a base name
groups = defaultdict(list)
for s in splits:
    for p in files[s]:
        groups[p.name.split(".rf.")[0]].append((s, p))
multi = {k: v for k, v in groups.items() if len(v) > 1}
same = sum(1 for v in multi.values() if len({h[p] for _, p in v}) == 1)
print("\n--- Base-name groups ---")
print(f"groups sharing a base name: {len(multi)}")
print(f"  all copies byte-identical: {same}")
print(f"  copies differ: {len(multi) - same}")

out = Path("outputs/samples_bharat/pairs")
out.mkdir(parents=True, exist_ok=True)
diff = [v for v in multi.values() if len({h[p] for _, p in v}) > 1]
random.seed(1)
for k, v in enumerate(random.sample(diff, min(4, len(diff)))):
    a = cv2.imread(str(v[0][1]))
    b = cv2.imread(str(v[1][1]))
    b = cv2.resize(b, (a.shape[1], a.shape[0]))
    cv2.imwrite(str(out / f"pair_{k}.jpg"), np.hstack([a, b]))
    print(f"pair_{k}: {v[0][0]} vs {v[1][0]}")
print("Saved pairs to outputs/samples_bharat/pairs")