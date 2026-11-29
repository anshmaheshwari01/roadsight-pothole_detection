"""
make_degraded_set.py - add dark / fog / noisy copies of TRAINING pictures for a new training run.

What it does, in plain words:
  1. reads your training list (data/clean2_train.txt) and picks a random sample of pictures
  2. makes one degraded copy of each (random darkness, or random fog, or both) with the SAME label
  3. writes the copies to data/clean2_degraded/images and /labels
  4. writes data/clean2_train_aug.txt (original train list + the copies) and data/clean2_aug.yaml
     (same val and test lists as before, so Run E is compared with Run D on the same test pictures)

Safety: pictures are taken ONLY from the training list, and any picture that also appears in the
val or test list is skipped, so nothing from val/test is ever copied into training.
The degradation strengths are random inside a range (not the fixed levels used in eval_robustness.py),
but they come from the same simulator: a result on simulated test pictures is therefore optimistic,
and needs a check on REAL night / fog pictures.

Run from the project root:
  python scripts/make_degraded_set.py --n 2500
"""
import argparse
import random
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import condition_sim as cs  # noqa: E402

EXTS = (".jpg", ".jpeg", ".png")


def label_file(img):
    parts = list(Path(img).parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i].lower() == "images":
            parts[i] = "labels"
            break
    return Path(*parts).with_suffix(".txt")


def read_list(p):
    f = Path(p)
    return [l.strip() for l in f.read_text().splitlines() if l.strip()] if f.exists() else []


def degrade(img, rng, r):
    """Random recipe: dark (+noise), fog, or dark+fog. Strengths drawn from continuous ranges."""
    kind = r.choice(["dark", "dark", "fog", "fog", "both"])
    out = img
    if kind in ("dark", "both"):
        out = cs.apply_dark(out, r.uniform(0.2, 0.9), rng)
    if kind in ("fog", "both"):
        out = cs.apply_fog(out, r.uniform(0.02, 0.25), horizon=r.uniform(0.3, 0.5), airlight=r.uniform(215, 250))
    return out, kind


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--train-list", default="data/clean2_train.txt")
    ap.add_argument("--val-list", default="data/clean2_val.txt")
    ap.add_argument("--test-list", default="data/clean2_test.txt")
    ap.add_argument("--out", default="data/clean2_degraded")
    ap.add_argument("--n", type=int, default=2500, help="how many degraded copies to make")
    ap.add_argument("--neg-frac", type=float, default=0.1, help="share of copies from empty-road pictures")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--aug-list", default="data/clean2_train_aug.txt")
    ap.add_argument("--yaml", default="data/clean2_aug.yaml")
    a = ap.parse_args()

    train = [p for p in read_list(a.train_list) if p.lower().endswith(EXTS)]
    held = set(read_list(a.val_list)) | set(read_list(a.test_list))
    train = [p for p in train if p not in held and Path(p).exists()]
    if not train:
        raise SystemExit(f"no usable pictures from {a.train_list}")
    pos, neg = [], []
    for p in train:
        lp = label_file(p)
        txt = lp.read_text() if lp.exists() else ""
        (pos if any(l.split()[:1] == ["0"] for l in txt.splitlines()) else neg).append(p)
    r = random.Random(a.seed)
    rng = np.random.default_rng(a.seed)
    r.shuffle(pos)
    r.shuffle(neg)
    n_neg = min(len(neg), int(a.n * a.neg_frac))
    chosen = pos[: a.n - n_neg] + neg[:n_neg]
    print(f"training pictures: {len(pos)} with potholes, {len(neg)} empty. Making {len(chosen)} degraded copies.")

    out = Path(a.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "labels").mkdir(parents=True, exist_ok=True)
    made, kinds = [], {"dark": 0, "fog": 0, "both": 0}
    for i, p in enumerate(chosen):
        img = cv2.imread(p)
        if img is None:
            continue
        deg, kind = degrade(img, rng, r)
        name = f"{Path(p).stem}__deg{i:05d}"
        cv2.imwrite(str(out / "images" / f"{name}.jpg"), deg, [cv2.IMWRITE_JPEG_QUALITY, 92])
        lp = label_file(p)
        dst = out / "labels" / f"{name}.txt"
        if lp.exists():
            shutil.copyfile(lp, dst)
        else:
            dst.write_text("")
        made.append((out / "images" / f"{name}.jpg").resolve().as_posix())
        kinds[kind] += 1
        if (i + 1) % 500 == 0:
            print(f"  ... {i + 1}/{len(chosen)}", flush=True)

    lines = read_list(a.train_list) + made
    r.shuffle(lines)
    Path(a.aug_list).write_text("\n".join(lines) + "\n")
    Path(a.yaml).write_text(
        f"train: {Path(a.aug_list).resolve().as_posix()}\n"
        f"val: {Path(a.val_list).resolve().as_posix()}\n"
        f"test: {Path(a.test_list).resolve().as_posix()}\n"
        "names:\n  0: pothole\n")
    print(f"\nMade {len(made)} copies ({kinds}). New train list: {len(lines)} pictures "
          f"({100 * len(made) / len(lines):.0f}% degraded).")
    print(f"Wrote {a.aug_list} and {a.yaml}. The original lists and pictures were not changed.")


if __name__ == "__main__":
    main()
