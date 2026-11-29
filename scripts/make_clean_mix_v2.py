"""Builds the clean pothole set again, now with the Kent and anantawijaya datasets added.
Run from C:\\dev\\roadsight-ai:   python scripts/make_clean_mix_v2.py

Same idea as before: group near-copies, keep one picture per group, drop groups that match your Google test
pictures, split whole groups, and add RDD2022 pictures with no potholes as clean-road examples.
New in this version:
 * Pictures that were already in data/clean_train.txt, clean_val.txt or clean_test.txt KEEP their split, so the
   old test pictures stay test pictures and Run C and Run D can be compared fairly.
 * Only brand-new groups are split 80/10/10.
 * The Kent dataset (folders IMG and TXT) is first copied into data/Kent_yolo/images and labels, because
   YOLO needs folders called images and labels. Every Kent label is turned into class 0 (pothole).
It writes data/clean2_train.txt, clean2_val.txt, clean2_test.txt and clean2_web.yaml. It never changes the old
lists or the original pictures."""
import pickle
import random
import shutil
from pathlib import Path

import cv2
import numpy as np

ROOT = Path.cwd()
DATASETS = [("pothole665", "data/Pothole665"), ("bba", "data/Rf_bba"), ("yeeun", "data/Rf_yeeun"),
            ("kent", "data/Kent_yolo"), ("kartik", "data/Rf_kartik"),
            ("anantawijaya", "data/Rf_anantawijaya"), ("kaggle", "data/Kaggle_potholes")]
GOOGLE = "data/google_test"
RDD = "data/RDD2022Pothole"
NEG_TRAIN, NEG_VAL, NEG_TEST = 1000, 150, 100
THR = 8
EXTS = (".jpg", ".jpeg", ".png")
POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
rng = random.Random(0)
CACHE = ROOT / "data" / "hash_cache.pkl"
cache = pickle.loads(CACHE.read_bytes()) if CACHE.exists() else {}


# ---------- Kent: copy into an images/labels layout ----------
def prepare_kent():
    dest = ROOT / "data" / "Kent_yolo"
    src_root = ROOT / "data" / "Kent_potholes"
    if (dest / "images").exists() or not src_root.exists():
        return
    img_dir = next((p for p in src_root.rglob("IMG") if p.is_dir() and (p.parent / "TXT").is_dir()), None)
    if img_dir is None:
        print("Kent: could not find the IMG and TXT folders, skipping Kent.")
        return
    txt_dir = img_dir.parent / "TXT"
    (dest / "images").mkdir(parents=True)
    (dest / "labels").mkdir(parents=True)
    copied = no_label = bad_lines = 0
    for p in sorted(img_dir.iterdir()):
        if p.suffix.lower() not in EXTS:
            continue
        shutil.copy2(p, dest / "images" / p.name)
        lines_out = []
        lp = txt_dir / (p.stem + ".txt")
        if lp.exists():
            for line in lp.read_text().splitlines():
                t = line.split()
                if len(t) == 5:
                    lines_out.append("0 " + " ".join(t[1:]))
                elif t:
                    bad_lines += 1
        else:
            no_label += 1
        (dest / "labels" / (p.stem + ".txt")).write_text("\n".join(lines_out) + ("\n" if lines_out else ""))
        copied += 1
    print(f"Kent: copied {copied} pictures to data/Kent_yolo ({no_label} without a label file, {bad_lines} unusable label lines)")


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
    lp = label_file(img)
    if not lp.exists():
        return "missing", 0
    lines = [l.split() for l in lp.read_text().splitlines() if l.strip()]
    if not lines:
        return "empty", 0
    if any(len(l) != 5 or l[0] != "0" for l in lines):
        return "bad", 0
    return "ok", len(lines)


def pictures(folder):
    folder = Path(folder)
    roots = [folder / s for s in ("train", "valid", "test") if (folder / s).is_dir()] or [folder]
    for r in roots:
        for p in sorted(r.rglob("*")):
            if p.suffix.lower() in EXTS:
                yield p, (r.name if r != folder else "other")


def read_list(name):
    f = ROOT / "data" / name
    return [l.strip() for l in f.read_text().splitlines() if l.strip()] if f.exists() else []


# ---------- 0. old split, so old test pictures stay test pictures ----------
old = {"train": read_list("clean_train.txt"), "val": read_list("clean_val.txt"), "test": read_list("clean_test.txt")}
old_split = {}
for k in ("train", "val", "test"):
    for line in old[k]:
        old_split[line] = k
print(f"Old lists found: train {len(old['train'])}, val {len(old['val'])}, test {len(old['test'])}")

prepare_kent()

# ---------- 1. read everything ----------
items, problems = [], {}
for prio, (name, folder) in enumerate(DATASETS):
    if not (ROOT / folder).exists():
        print(f"Skipping {name}: folder {folder} not found")
        continue
    print(f"Reading {name} ...", flush=True)
    for p, split in pictures(ROOT / folder):
        status, n = read_label(p)
        h = hashes(p)
        if h is None or status in ("missing", "bad"):
            k = (name, status if h else "unreadable")
            problems[k] = problems.get(k, 0) + 1
            continue
        items.append({"ds": name, "prio": prio, "split": split, "path": p, "h": h[0], "hf": h[1],
                      "boxes": n, "empty": status == "empty"})
CACHE.write_bytes(pickle.dumps(cache))

google = [hashes(p) for p, _ in pictures(ROOT / GOOGLE)] if (ROOT / GOOGLE).exists() else []
google = [g for g in google if g is not None]
H = np.array([it["h"] for it in items], np.uint8).reshape(-1, 8)
HF = np.array([it["hf"] for it in items], np.uint8).reshape(-1, 8)
N = len(items)

# ---------- 2. group near-copies ----------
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

# ---------- 3. groups that touch a Google test picture ----------
blocked = set()
if google:
    G = np.array([g[0] for g in google], np.uint8).reshape(-1, 8)
    GF = np.array([g[1] for g in google], np.uint8).reshape(-1, 8)
    for s in range(0, N, 256):
        a = H[s:s + 256]
        d = np.minimum(POP[np.bitwise_xor(a[:, None, :], G[None, :, :])].sum(axis=2, dtype=np.int16),
                       POP[np.bitwise_xor(a[:, None, :], GF[None, :, :])].sum(axis=2, dtype=np.int16))
        for i in np.nonzero((d <= THR).any(axis=1))[0] + s:
            blocked.add(find(int(i)))

# ---------- 4. representatives, keeping old splits ----------
kept = {"train": [], "val": [], "test": []}
fresh, conflicts = [], 0
for root, members in sorted(groups.items()):
    if root in blocked:
        continue
    old_members = [i for i in members if items[i]["path"].as_posix() in old_split]
    if old_members:
        splits = {old_split[items[i]["path"].as_posix()] for i in old_members}
        if len(splits) > 1:
            conflicts += 1
        target = "test" if "test" in splits else ("val" if "val" in splits else "train")
        best = min(old_members, key=lambda i: str(items[i]["path"]))
        kept[target].append(items[best])
    else:
        best = min(members, key=lambda i: (items[i]["prio"], 0 if items[i]["split"] in ("valid", "test") else 1,
                                           str(items[i]["path"])))
        fresh.append(items[best])
rng.shuffle(fresh)
c1, c2 = int(0.8 * len(fresh)), int(0.9 * len(fresh))
new = {"train": fresh[:c1], "val": fresh[c1:c2], "test": fresh[c2:]}
parts = {k: kept[k] + new[k] for k in kept}

# ---------- 5. clean-road negatives: reuse the old ones ----------
def old_negs(k):
    return [Path(l) for l in old[k] if "RDD2022Pothole" in l]


def sample_negs(split, n):
    pool = [p for p, _ in pictures(ROOT / RDD / "images" / split)]
    rng.shuffle(pool)
    out = []
    for p in pool:
        if read_label(p)[0] == "empty":
            out.append(p)
            if len(out) >= n:
                break
    return out


neg = {k: old_negs(k) for k in ("train", "val", "test")}
if not neg["train"]:
    neg["train"] = sample_negs("train", NEG_TRAIN)
if not neg["val"] and not neg["test"]:
    nv = sample_negs("valid", NEG_VAL + NEG_TEST)
    neg["val"], neg["test"] = nv[:NEG_VAL], nv[NEG_VAL:]

data = ROOT / "data"
for k in ("train", "val", "test"):
    lines = [it["path"].as_posix() for it in parts[k]] + [p.as_posix() for p in neg[k]]
    rng.shuffle(lines)
    (data / f"clean2_{k}.txt").write_text("\n".join(lines) + "\n")
(data / "clean2_web.yaml").write_text(
    f"train: {(data / 'clean2_train.txt').as_posix()}\nval: {(data / 'clean2_val.txt').as_posix()}\n"
    f"test: {(data / 'clean2_test.txt').as_posix()}\nnames:\n  0: pothole\n")

# ---------- report ----------
print(f"\nPictures read: {N}.  Left out: " + (", ".join(f"{a}: {c} {b}" for (a, b), c in sorted(problems.items())) or "none"))
total_reps = sum(len(v) for v in parts.values())
print(f"Groups of copies: {len(groups)}  ->  real different pictures: {total_reps} "
      f"({len(blocked)} groups matching your Google pictures removed, {conflicts} groups touched two old splits)")
print(f"Of these, {sum(len(v) for v in kept.values())} were already in the old lists and keep their split; "
      f"{len(fresh)} are new.")
print("Real different pictures contributed by each dataset (all groups):")
allreps = [it for k in parts for it in parts[k]]
for name, _ in DATASETS:
    print(f"   {name}: {sum(1 for it in allreps if it['ds'] == name)}   (new ones: {sum(1 for it in fresh if it['ds'] == name)})")
for k in ("train", "val", "test"):
    pos = [it for it in parts[k] if not it["empty"]]
    print(f"{k}: {len(parts[k])} web pictures ({len(pos)} with potholes, {sum(it['boxes'] for it in pos)} boxes) "
          f"+ {len(neg[k])} clean-road negatives   [old: {len(old[k])} lines]")
print("Wrote: data/clean2_train.txt, data/clean2_val.txt, data/clean2_test.txt, data/clean2_web.yaml")
