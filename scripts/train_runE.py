"""
train_runE.py - train Run E: the SAME recipe as Run D, but on the training list that also holds dark/fog copies.

Run D's settings were read from its weights file (train_args): started from runA-pothole_best.pt,
data clean2_web.yaml, 40 epochs, patience 15, batch 16, imgsz 640, workers 4, AdamW, lr0 0.0005,
lrf 0.1, warmup 1, seed 0, default Ultralytics augmentation. The defaults below repeat all of that,
so the ONLY difference between Run D and Run E is the data (data/clean2_aug.yaml). That is what makes
the comparison fair for the paper.

  python scripts/train_runE.py --epochs 2 --name runE-smoke     # quick check, nothing is registered
  python scripts/train_runE.py                                  # the real run (40 epochs)

Faster but less clean alternative: continue from Run D instead
  python scripts/train_runE.py --init models/registry/runD-clean2_best.pt --epochs 25 --name runE-cont
That run also gets extra training epochs, so a gain could come from the extra epochs and not from the data;
say so in the paper if you use it.

Stop the backend first so the GPU is free. The best weights are copied to models/registry/<name>_best.pt
(never overwrites an existing file). Validation uses clean pictures (data/clean2_val.txt), so judge Run E
with scripts/eval_robustness.py, not with the validation numbers printed here.
"""
import argparse
import shutil
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--init", default="models/registry/runA-pothole_best.pt", help="starting weights (Run D started from Run A)")
    ap.add_argument("--data", default="data/clean2_aug.yaml")
    ap.add_argument("--name", default="runE-degraded")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--patience", type=int, default=15)
    ap.add_argument("--batch", type=int, default=16, help="lower to 8 if you see an out-of-memory error")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--lr0", type=float, default=0.0005)
    a = ap.parse_args()

    for p in (a.init, a.data):
        if not Path(p).exists():
            raise SystemExit(f"not found: {p}")
    smoke = "smoke" in a.name
    registry = Path("models/registry") / f"{a.name}_best.pt"
    if not smoke and registry.exists():
        raise SystemExit(f"{registry} already exists and the registry is never overwritten. Use another --name")

    from ultralytics import YOLO
    model = YOLO(a.init)
    model.train(
        data=str(Path(a.data).resolve()),
        epochs=a.epochs, patience=a.patience, imgsz=a.imgsz, batch=a.batch, workers=a.workers,
        optimizer="AdamW", lr0=a.lr0, lrf=0.1, warmup_epochs=1,
        project=str(Path("outputs/training").resolve()), name=a.name, exist_ok=False,
        seed=0, plots=True,
    )
    best = Path(getattr(model.trainer, "best", "") or Path(model.trainer.save_dir) / "weights" / "best.pt")
    if not best.exists():
        raise SystemExit(f"training finished but {best} was not found; look in outputs/training/{a.name}/weights")
    if smoke:
        print(f"\nSmoke test finished OK. Weights stay in {best.parent} (not registered).")
        return
    registry.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(best, registry)
    print(f"\nCopied {best} -> {registry}")
    print("Next: python scripts\\eval_robustness.py --model " + str(registry).replace('/', '\\') +
          " --out outputs\\robust_E --settings \"conf=0.40,imgsz=640\" \"conf=0.25,imgsz=640\"")


if __name__ == "__main__":
    main()
