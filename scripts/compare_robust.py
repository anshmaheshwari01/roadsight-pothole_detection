"""
compare_robust.py - Run D against the new models, side by side, from the eval_robustness.py result files.

  python scripts/compare_robust.py --d outputs/robust --e outputs/robust_E --cont outputs/robust_Econt

For each condition (clean, dark, fog) and each setting it prints recall, precision and false-alarm
pictures for every model and the change against Run D. Recall = labelled potholes found.
Dark and fog are simulated. A good Run E: recall up in dark and fog, clean recall not down.
"""
import argparse
from pathlib import Path

import pandas as pd

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--d", required=True, help="folder with Run D's robustness.csv")
ap.add_argument("--e", help="folder with Run E (from Run A) robustness.csv")
ap.add_argument("--cont", help="folder with Run E-cont (continued from Run D) robustness.csv")
ap.add_argument("--settings", nargs="+", default=["conf=0.40,imgsz=640", "conf=0.25,imgsz=640"])
a = ap.parse_args()

models = {"D": a.d}
if a.e:
    models["E"] = a.e
if a.cont:
    models["E-cont"] = a.cont
tables = {}
for name, folder in models.items():
    f = Path(folder) / "robustness.csv"
    if not f.exists():
        raise SystemExit(f"not found: {f}")
    tables[name] = pd.read_csv(f).set_index(["condition", "setting"])

conds = [c for c in ["clean", "dark_light", "dark_heavy", "fog_med", "fog_dense"] if (c, a.settings[0]) in tables["D"].index]
for setting in a.settings:
    print(f"\n=== setting {setting} ===")
    head = f"{'condition':<12}" + "".join(f"{n + ' recall':>14}{'change':>9}" for n in models) + "   " + \
           "".join(f"{n + ' prec':>12}" for n in models) + "   " + "".join(f"{n + ' FA%':>10}" for n in models)
    print(head)
    for c in conds:
        key = (c, setting)
        if any(key not in t.index for t in tables.values()):
            continue
        base = tables["D"].loc[key, "recall"]
        row = f"{c:<12}"
        for n, t in tables.items():
            r = t.loc[key, "recall"]
            row += f"{r:>14.3f}" + (f"{r - base:>+9.3f}" if n != "D" else f"{'':>9}")
        row += "   " + "".join(f"{t.loc[key, 'precision']:>12.3f}" for t in tables.values())
        row += "   " + "".join(f"{t.loc[key, 'false_alarm_pictures_%']:>10.1f}" for t in tables.values())
        print(row)
print("\nchange = recall of that model minus Run D's. FA% = share of empty-road pictures that got a box.")
