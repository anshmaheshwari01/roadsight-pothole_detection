"""Builds ONE clean pothole training set from the downloaded datasets.
Run from C:\\dev\\roadsight-ai:   python scripts/make_clean_mix.py

What it does, in plain words:
 1. Gives every picture a short fingerprint and groups copies and near-copies together
    (flipped, brighter, re-exported, or the same picture in two datasets). One group = one real picture.
 2. Drops any group that contains one of your Google test pictures, so those stay a fair test.
 3. Keeps ONE picture per group (the one from the most trustworthy dataset) and its label.
 4. Splits whole groups into train / val / test (80/10/10), so copies never sit on both sides.
 5. Adds some clean-road pictures (no potholes) from RDD2022 as negatives.
It only writes text lists (data/clean_*.txt) and data/clean_web.yaml. It never changes a picture."""
import pickle
import random
from pathlib import Path

import cv2
import numpy as np

ROOT = Path.cwd()
# earlier in the list = preferred when the same picture exists in several datasets
DATASETS = [("pothole665", "data/Pothole665"), ("bba", "data/Rf_bba"), ("yeeun", "data/Rf_yeeun"),
            ("kartik", "data/Rf_kartik"), ("kaggle", "data/Kaggle_potholes")]
GOOGLE = "data/google_test"
RDD = "data/RDD2022Pothole"
NEG_TRAIN, NEG_VAL, NEG_TEST = 1000, 150, 100
THR = 8                      # max different bits (of 64) for two pictures to count as copies
EXTS = (".jpg", ".jpeg", ".png")
POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
rng = random.Random(0)
CACHE = ROOT / "data" / "hash_cache.pkl"
cache = pickle.loads(CACHE.read_bytes()) if CACHE.exists() else {}


def fingerprint(img):
    g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
    return np.packbits((g[:, 1:] > g[:, :-1]).flatten())


def hashes(path):
    st = path.stat()
    key = (str(path), st.st_size, int(st.st_mtime))
    if key not in cache:
        img = cv2.imread(str(path))
        cache[key] = None if img is None else (fingerprint(img), fingerprint(cv2.flip(img, 1)))
    return cache[key]


def label_file(img):
    parts = list(img.parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i].lower() == "images":
            parts[i] = "labels"
            break
    return Path(*parts).with_suffix(".txt")


def read_label(img):
    """Returns (status, number_of_boxes). status: ok / empty / missing / bad."""
    lp = label_file(img)
    if not lp.exists():
        return "missing", 0
    lines = [l.split() for l in lp.read_text().splitlines() if l.strip()]
    if not lines:
        return "empty", 0
    if any(len(l) != 5 or l[0] != "0" for l in lines):
        return "bad", 0                      # polygons or another class: leave out
    return "ok", len(lines)


def pictures(folder):
    folder = Path(folder)
    roots = [folder / s for s in ("train", "valid", "test") if (folder / s).is_dir()] or [folder]
    for r in roots:
        for p in sorted(r.rglob("*")):
            if p.suffix.lower() in EXTS:
                yield p, (r.name if r != folder else "other")


# ---- 1. read everything ----
items = []          # dict per picture
problems = {}
for prio, (name, folder) in enumerate(DATASETS):
    if not (ROOT / folder).exists():
        raise SystemExit(f"Missing folder {folder}. Run from C:\\dev\\roadsight-ai.")
    print(f"Reading {name} ...", flush=True)
    for p, split in pictures(ROOT / folder):
        status, n = read_label(p)
        h = hashes(p)
        if h is None or status in ("missing", "bad"):
            problems[(name, status if h else "unreadable")] = problems.get((name, status if h else "unreadable"), 0) + 1
            continue
        items.append({"ds": name, "prio": prio, "split": split, "path": p, "h": h[0], "hf": h[1],
                      "boxes": n, "empty": status == "empty"})
CACHE.write_bytes(pickle.dumps(cache))

google = [hashes(p) for p, _ in pictures(ROOT / GOOGLE)] if (ROOT / GOOGLE).exists() else []
google = [g for g in google if g is not None]
H = np.array([it["h"] for it in items], np.uint8).reshape(-1, 8)
HF = np.array([it["hf"] for it in items], np.uint8).reshape(-1, 8)
N = len(items)

# ---- 2. group near-copies (union-find) ----
parent = list(range(N))


def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


print(f"Comparing {N} pictures ...", flush=True)
for s in range(0, N, 256):
    a = H[s:s + 256]
    d = np.minimum(POP[np.bitwise_xor(a[:, None, :], H[None, :, :])].sum(axis=2, dtype=np.int16),
                   POP[np.bitwise_xor(a[:, None, :], HF[None, :, :])].sum(axis=2, dtype=np.int16))
    ii, jj = np.nonzero(d <= THR)
    for i, j in zip(ii + s, jj):
        if i < j:
            ri, rj = find(i), find(int(j))
            if ri != rj:
                parent[rj] = ri

groups = {}
for i in range(N):
    groups.setdefault(find(i), []).append(i)

# ---- 3. drop groups that touch a Google test picture ----
blocked = set()
if google:
    G = np.array([g[0] for g in google], np.uint8).reshape(-1, 8)
    for s in range(0, N, 256):
        a = H[s:s + 256]
        d = np.minimum(POP[np.bitwise_xor(a[:, None, :], G[None, :, :])].sum(axis=2, dtype=np.int16),
                       POP[np.bitwise_xor(a[:, None, :], np.array([g[1] for g in google], np.uint8)[None, :, :])]
                       .sum(axis=2, dtype=np.int16))
        for i in np.nonzero((d <= THR).any(axis=1))[0] + s:
            blocked.add(find(int(i)))

# ---- 4. one representative per group, then split whole groups ----
reps = []
for root, members in sorted(groups.items()):
    if root in blocked:
        continue
    best = min(members, key=lambda i: (items[i]["prio"], 0 if items[i]["split"] in ("valid", "test") else 1,
                                       str(items[i]["path"])))
    reps.append(items[best])
rng.shuffle(reps)
cut1, cut2 = int(0.8 * len(reps)), int(0.9 * len(reps))
parts = {"train": reps[:cut1], "val": reps[cut1:cut2], "test": reps[cut2:]}

# ---- 5. clean-road negatives from RDD2022 ----
def negatives(split, n):
    pool = [p for p, _ in pictures(ROOT / RDD / "images" / split)]
    rng.shuffle(pool)
    out = []
    for p in pool:
        if read_label(p)[0] == "empty":
            out.append(p)
            if len(out) >= n:
                break
    return out


neg_valid = negatives("valid", NEG_VAL + NEG_TEST)
neg = {"train": negatives("train", NEG_TRAIN), "val": neg_valid[:NEG_VAL], "test": neg_valid[NEG_VAL:]}

data = ROOT / "data"
for k in ("train", "val", "test"):
    lines = [it["path"].as_posix() for it in parts[k]] + [p.as_posix() for p in neg[k]]
    rng.shuffle(lines)
    (data / f"clean_{k}.txt").write_text("\n".join(lines) + "\n")
(data / "clean_web.yaml").write_text(
    f"train: {(data / 'clean_train.txt').as_posix()}\nval: {(data / 'clean_val.txt').as_posix()}\n"
    f"test: {(data / 'clean_test.txt').as_posix()}\nnames:\n  0: pothole\n")

# ---- report ----
print(f"\nPictures read: {N}.  Left out: " + (", ".join(f"{a}: {c} {b}" for (a, b), c in sorted(problems.items())) or "none"))
print(f"Groups of copies: {len(groups)}  ->  real different pictures (after removing {len(blocked)} groups that match your Google test pictures): {len(reps)}")
print("Real different pictures contributed by each dataset:")
for name, _ in DATASETS:
    print(f"   {name}: {sum(1 for it in reps if it['ds'] == name)}")
for k in ("train", "val", "test"):
    pos = [it for it in parts[k] if not it["empty"]]
    print(f"{k}: {len(parts[k])} web pictures ({len(pos)} with potholes, {sum(it['boxes'] for it in pos)} boxes) + {len(neg[k])} clean-road negatives")
print("Wrote: data/clean_train.txt, data/clean_val.txt, data/clean_test.txt, data/clean_web.yaml")
