import os
import shutil
import time
from pathlib import Path

SRC = Path("data/RDD2022/data")
DST = Path("data/RDD2022Pothole")
BHARAT_TRAIN = Path("data/BharatClean/train/images")
SPLITS = ["train", "valid", "test"]
IMG_EXT = {".jpg", ".jpeg", ".png"}
POTHOLE = "3"

if DST.exists():
    shutil.rmtree(DST)

for s in SPLITS:
    start = time.time()
    imgs = [p for p in (SRC / "images" / s).rglob("*") if p.suffix.lower() in IMG_EXT]
    print(f"\n{s}: {len(imgs)} images", flush=True)
    n_pos = n_boxes = n_nolabel = 0
    for i, p in enumerate(imgs, 1):
        rel = p.relative_to(SRC / "images")
        dst_img = DST / "images" / rel
        dst_lbl = (DST / "labels" / rel).with_suffix(".txt")
        dst_img.parent.mkdir(parents=True, exist_ok=True)
        dst_lbl.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(p, dst_img)
        except OSError:
            shutil.copy2(p, dst_img)

        src_lbl = (SRC / "labels" / rel).with_suffix(".txt")
        keep = []
        if src_lbl.exists():
            for line in src_lbl.read_text().splitlines():
                t = line.split()
                if len(t) == 5 and t[0] == POTHOLE:
                    keep.append("0 " + " ".join(t[1:]))
        else:
            n_nolabel += 1
        dst_lbl.write_text("\n".join(keep) + ("\n" if keep else ""))
        n_boxes += len(keep)
        n_pos += 1 if keep else 0
        if i % 5000 == 0:
            print(f"  ... {i}/{len(imgs)} done", flush=True)
    print(f"{s}: {len(imgs)} images, {n_pos} with potholes, "
          f"{len(imgs) - n_pos} empty, {n_boxes} pothole boxes, "
          f"{n_nolabel} without a label file ({time.time() - start:.0f}s)")

base = DST.resolve().as_posix()
Path("data/rdd_pothole_only.yaml").write_text(
    f"path: {base}\n"
    "train: images/train\nval: images/valid\ntest: images/test\n\n"
    "names:\n  0: pothole\n")
Path("data/rdd_bharat_pothole.yaml").write_text(
    f"path: {base}\n"
    "train:\n"
    "  - images/train\n"
    f"  - {BHARAT_TRAIN.resolve().as_posix()}\n"
    "val: images/valid\ntest: images/test\n\n"
    "names:\n  0: pothole\n")
print("\nWrote data/rdd_pothole_only.yaml and data/rdd_bharat_pothole.yaml")