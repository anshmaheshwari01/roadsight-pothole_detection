import random
from pathlib import Path
import cv2

root = Path("data/RDD2022/data")
out_dir = Path("outputs/samples_thin")
out_dir.mkdir(parents=True, exist_ok=True)

names = {0: "longitudinal", 1: "transverse", 2: "alligator", 3: "pothole"}
colors = {0: (255, 128, 0), 1: (0, 200, 0), 2: (0, 200, 255), 3: (0, 0, 255)}

pothole_labels = []
for lf in (root / "labels" / "train").rglob("*.txt"):
    if any(l.split()[0] == "3" for l in lf.read_text().splitlines() if l.strip()):
        pothole_labels.append(lf)

print("Train images containing potholes:", len(pothole_labels), flush=True)
random.seed(42)

for lf in random.sample(pothole_labels, 16):
    rel = lf.relative_to(root / "labels").with_suffix(".jpg")
    img_path = root / "images" / rel
    img = cv2.imread(str(img_path))
    if img is None:
        print("Could not read", img_path)
        continue
    h, w = img.shape[:2]
    for line in lf.read_text().splitlines():
        if not line.strip():
            continue
        c, xc, yc, bw, bh = line.split()
        c = int(c)
        x1 = int((float(xc) - float(bw) / 2) * w)
        y1 = int((float(yc) - float(bh) / 2) * h)
        x2 = int((float(xc) + float(bw) / 2) * w)
        y2 = int((float(yc) + float(bh) / 2) * h)
        cv2.rectangle(img, (x1, y1), (x2, y2), colors[c], 1)
        cv2.putText(img, names[c], (x1, max(y1 - 5, 12)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, colors[c], 1)
    cv2.imwrite(str(out_dir / f"{img_path.stem}.jpg"), img)
    print("Saved", img_path.name, f"({w}x{h})", flush=True)