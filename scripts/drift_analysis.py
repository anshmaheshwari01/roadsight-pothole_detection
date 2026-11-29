"""
drift_analysis.py - quantify how the severity SCORE changes with viewing conditions.

Input: one CSV of per-observation rows (one row per pothole x condition x distance
bin is enough; averaging within a bin is done here). Required columns:

  pothole_id   ground-truth identity of the physical pothole (your own labelling)
  condition    e.g. clean, dark_heavy, fog_med, dark_heavy_clahe   (must include 'clean')
  dist_bin     numeric distance (metres) or ordered distance index; larger = farther
  severity     the score the app computed, 0..1

Optional (needed only for the weight-sensitivity part):
  conf, box_area, nearby, road_importance   - the four components of the formula,
                                              logged exactly as main.py used them

Usage:
  python scripts/drift_analysis.py --csv outputs/drift/obs.csv --out outputs/drift \
      --t1 0.33 --t2 0.66

--t1/--t2 are the tier cut-offs (low|medium|high). They must match the thresholds the
app uses for its alert / colour tiers.
"""
import argparse
import itertools
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

REF_W = np.array([0.4, 0.3, 0.2, 0.1])  # conf, box_area, nearby, road_importance


def tier(s, t1, t2):
    return np.where(s < t1, 0, np.where(s < t2, 1, 2))


def load(path):
    df = pd.read_csv(path)
    need = {"pothole_id", "condition", "dist_bin", "severity"}
    miss = need - set(df.columns)
    if miss:
        raise SystemExit(f"CSV is missing columns: {sorted(miss)}")
    df["dist_bin"] = pd.to_numeric(df["dist_bin"], errors="raise")
    return df


def cells(df, t1, t2):
    """Mean severity per (pothole, condition, dist_bin) cell, plus its tier."""
    c = (df.groupby(["pothole_id", "condition", "dist_bin"], as_index=False)
           .agg(severity=("severity", "mean"), n_obs=("severity", "size")))
    c["tier"] = tier(c["severity"].values, t1, t2)
    return c


def distance_drift(c, t1, t2, cond="clean"):
    """Same pothole, clean condition, different distances."""
    rows = []
    sub = c[c["condition"] == cond]
    for pid, g in sub.groupby("pothole_id"):
        if g["dist_bin"].nunique() < 3:
            continue
        rho, _ = spearmanr(g["dist_bin"], g["severity"])
        mode_tier = g["tier"].mode().iloc[0]
        rows.append({
            "pothole_id": pid,
            "n_bins": g["dist_bin"].nunique(),
            "sev_mean": g["severity"].mean(),
            "sev_cv": g["severity"].std(ddof=0) / max(g["severity"].mean(), 1e-9),
            "sev_range": g["severity"].max() - g["severity"].min(),
            "spearman_sev_vs_dist": rho,
            "tier_flip_rate": float((g["tier"] != mode_tier).mean()),
        })
    return pd.DataFrame(rows)


def condition_effect(c, t1, t2, base="clean"):
    """Same pothole, same distance bin, condition vs clean."""
    b = c[c["condition"] == base][["pothole_id", "dist_bin", "severity", "tier"]]
    b = b.rename(columns={"severity": "sev_clean", "tier": "tier_clean"})
    o = c[c["condition"] != base].merge(b, on=["pothole_id", "dist_bin"], how="inner")
    if o.empty:
        return pd.DataFrame()
    o["delta"] = o["severity"] - o["sev_clean"]
    o["tier_changed"] = (o["tier"] != o["tier_clean"]).astype(float)
    return (o.groupby("condition")
             .agg(n_cells=("delta", "size"),
                  mean_delta=("delta", "mean"),
                  mean_abs_delta=("delta", lambda x: float(np.abs(x).mean())),
                  tier_change_rate=("tier_changed", "mean"))
             .reset_index())


def overall_flip_rate(c):
    """Share of all cells whose tier differs from their pothole's modal tier."""
    flips, total = 0, 0
    for _, g in c.groupby("pothole_id"):
        m = g["tier"].mode().iloc[0]
        flips += int((g["tier"] != m).sum())
        total += len(g)
    return flips / max(total, 1)


def perturbed_weights(step=0.1):
    out = []
    for i in range(4):
        for sgn in (+1, -1):
            w = REF_W.copy()
            w[i] = max(w[i] + sgn * step, 0.0)
            out.append((i, sgn, w / w.sum()))
    return out


def weight_sensitivity(df, t1, t2):
    cols = ["conf", "box_area", "nearby", "road_importance"]
    if not all(k in df.columns for k in cols):
        return None
    X = df[cols].values.astype(float)
    ref = X @ REF_W
    ref_t = tier(ref, t1, t2)
    names = ["conf", "box_area", "nearby", "road_importance"]
    rows = []
    for i, sgn, w in perturbed_weights():
        s = X @ w
        rho, _ = spearmanr(ref, s)
        rows.append({
            "perturbation": f"{names[i]} {'+' if sgn > 0 else '-'}0.1 (renormalised)",
            "spearman_vs_ref": rho,
            "tier_change_rate": float((tier(s, t1, t2) != ref_t).mean()),
        })
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--t1", type=float, default=0.33)
    ap.add_argument("--t2", type=float, default=0.66)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    df = load(a.csv)
    c = cells(df, a.t1, a.t2)
    summary = {"n_potholes": int(c["pothole_id"].nunique()),
               "conditions": sorted(c["condition"].unique().tolist()),
               "overall_tier_flip_rate": overall_flip_rate(c)}

    dd = distance_drift(c, a.t1, a.t2)
    if not dd.empty:
        dd.to_csv(os.path.join(a.out, "distance_drift.csv"), index=False)
        summary["distance"] = {
            "potholes_with_>=3_bins": int(len(dd)),
            "median_sev_cv": float(dd["sev_cv"].median()),
            "median_spearman_sev_vs_dist": float(dd["spearman_sev_vs_dist"].median()),
            "mean_tier_flip_rate": float(dd["tier_flip_rate"].mean()),
        }
    ce = condition_effect(c, a.t1, a.t2)
    if not ce.empty:
        ce.to_csv(os.path.join(a.out, "condition_effect.csv"), index=False)
        summary["condition_effect"] = ce.round(4).to_dict(orient="records")
    ws = weight_sensitivity(df, a.t1, a.t2)
    if ws is not None:
        ws.to_csv(os.path.join(a.out, "weight_sensitivity.csv"), index=False)
        summary["weight_sensitivity_min_spearman"] = float(ws["spearman_vs_ref"].min())
        summary["weight_sensitivity_max_tier_change"] = float(ws["tier_change_rate"].max())

    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
