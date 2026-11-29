"""
decompose_drift.py - WHICH part of the severity formula causes the drift?

Reads obs_paired.csv made by run_drift_experiment.py. The severity formula in main.py is
  0.4*confidence + 0.3*min(box_area/0.10, 1) + 0.2*min(nearby/5, 1) + 0.1*road_importance
so every severity change can be split into a confidence part and a box-size part.

Part A  distance (clean video only): nearest bin vs farthest bin.
Part B  condition (dark/fog vs clean, same pothole, same distance bin).
Part C  a tier-free size of the drift: the typical swing of one pothole's score across
        distance, compared with the spread of all clean scores.

Usage (from the project root):
  python scripts/decompose_drift.py --csv outputs/drift/kaggle_sample/obs_paired.csv
"""
import argparse

import numpy as np
import pandas as pd

W_CONF, W_AREA, W_NEAR, W_ROAD = 0.4, 0.3, 0.2, 0.1
AREA_SAT = 0.10          # main.py: area_score = min(area_fraction / 0.10, 1)


def add_terms(df):
    df = df.copy()
    df["conf_term"] = W_CONF * df["conf"]
    df["area_term"] = W_AREA * np.minimum(df["box_area"] / AREA_SAT, 1.0)
    df["other_term"] = W_NEAR * np.minimum(df["nearby"] / 5.0, 1.0) + W_ROAD * df["road_importance"]
    df["formula"] = df["conf_term"] + df["area_term"] + df["other_term"]
    return df


def part_a(clean):
    g = clean.groupby("dist_bin")[["conf", "box_area", "conf_term", "area_term", "severity"]].mean()
    g["n_boxes"] = clean.groupby("dist_bin").size()
    print("\nA. Clean video, one row per distance bin (0 = nearest, larger = farther)")
    print(g.round(4).to_string())
    near, far = g.index.min(), g.index.max()
    d_sev = g.loc[far, "severity"] - g.loc[near, "severity"]
    d_conf = g.loc[far, "conf_term"] - g.loc[near, "conf_term"]
    d_area = g.loc[far, "area_term"] - g.loc[near, "area_term"]
    print(f"\n   nearest -> farthest bin: severity {d_sev:+.3f}")
    print(f"     from confidence term: {d_conf:+.3f}   from box-size term: {d_area:+.3f}")
    tot = abs(d_conf) + abs(d_area)
    if tot > 0:
        print(f"     share of the change: confidence {100 * abs(d_conf) / tot:.0f}%, box size {100 * abs(d_area) / tot:.0f}%")


def part_b(df):
    key = ["pothole_id", "dist_bin"]
    cells = df.groupby(["condition"] + key, as_index=False)[["conf_term", "area_term", "severity"]].mean()
    base = cells[cells.condition == "clean"].drop(columns="condition")
    base = base.rename(columns={c: c + "_clean" for c in ["conf_term", "area_term", "severity"]})
    rows = []
    for cond, g in cells[cells.condition != "clean"].groupby("condition"):
        m = g.merge(base, on=key)
        if m.empty:
            continue
        dc = (m.conf_term - m.conf_term_clean)
        da = (m.area_term - m.area_term_clean)
        tot = dc.abs().mean() + da.abs().mean()
        rows.append({"condition": cond, "cells": len(m),
                     "mean_|d_conf_term|": dc.abs().mean(), "mean_|d_area_term|": da.abs().mean(),
                     "confidence_share_%": 100 * dc.abs().mean() / tot if tot else np.nan})
    print("\nB. Condition vs clean (same pothole, same distance bin)")
    print(pd.DataFrame(rows).round(4).to_string(index=False))
    print("   confidence_share_% near 100 = the score moves because confidence moves;"
          " near 0 = because the box size moves.")


def part_c(clean):
    cell = clean.groupby(["pothole_id", "dist_bin"])["severity"].mean().reset_index()
    rng = cell.groupby("pothole_id")["severity"].agg(lambda s: s.max() - s.min())
    cnt = cell.groupby("pothole_id").size()
    rng = rng[cnt >= 3]
    q1, q3 = clean["severity"].quantile([0.25, 0.75])
    iqr = q3 - q1
    print("\nC. Size of the drift without using tiers (clean video)")
    print(f"   potholes with 3+ distance bins: {len(rng)}")
    print(f"   typical swing of one pothole's score across distance (median max-min): {rng.median():.3f}")
    print(f"   spread of all clean scores (middle 50%, IQR): {iqr:.3f}")
    if iqr > 0:
        print(f"   swing / spread = {rng.median() / iqr:.2f}  (1.0 means the same pothole moves across as much as"
              " the whole middle half of all potholes)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", required=True)
    a = ap.parse_args()
    df = pd.read_csv(a.csv)
    need = {"pothole_id", "condition", "dist_bin", "conf", "box_area", "nearby", "road_importance", "severity"}
    if need - set(df.columns):
        raise SystemExit(f"CSV is missing columns: {sorted(need - set(df.columns))}")
    df = add_terms(df)
    err = (df["formula"] - df["severity"]).abs().max()
    print(f"check: formula recomputed from the logged inputs matches the app's severity (max diff {err:.4f})")
    clean = df[df.condition == "clean"]
    part_a(clean)
    part_b(df)
    part_c(clean)


if __name__ == "__main__":
    main()
