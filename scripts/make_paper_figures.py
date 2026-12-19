"""Generate publication-grade 300-dpi, Times New Roman 8 pt, B&W-readable figures for the IEEE paper.
Outputs saved to results/figures/ in exact order of first citation:
  - fig1_dataset_pipeline.png      (Section III-A)
  - fig2_system_overview.png       (Section III-D)
  - fig3_training_and_pr.png       (Section IV-B)
  - fig4_tracking_example.png      (Section IV-D)
  - fig5_qualitative_errors.png    (Section IV-E)
"""
import argparse
import csv
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch
import numpy as np

ROOT = Path(r"C:\dev\roadsight-ai")
RES = ROOT / "results"
FIG_DIR = RES / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Times New Roman",
    "font.serif": ["Times New Roman"],
    "font.size": 8,
    "axes.titlesize": 8,
    "axes.labelsize": 8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "axes.linewidth": 0.7,
})


def draw_box(ax, x, y, w, h, lines, fill="#F5F7FA", edge="#1F2937", lw=0.9, title_bold=True):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.012,rounding_size=0.018",
        facecolor=fill, edgecolor=edge, linewidth=lw,
    )
    ax.add_patch(patch)
    cx = x + w / 2.0
    n = len(lines)
    if n == 1:
        ax.text(cx, y + h / 2.0, lines[0], ha="center", va="center", fontsize=8,
                fontweight="bold" if title_bold else "normal", color="#111827")
    else:
        ys = np.linspace(y + h * 0.72, y + h * 0.25, n)
        for idx, (yy, txt) in enumerate(zip(ys, lines)):
            ax.text(cx, yy, txt, ha="center", va="center", fontsize=7.5 if idx > 0 else 8,
                    fontweight="bold" if (idx == 0 and title_bold) else "normal",
                    color="#111827" if idx == 0 else "#374151")


def draw_arrow(ax, x1, y1, x2, y2, ls="-"):
    ax.annotate(
        "", xy=(x2, y2), xytext=(x1, y1),
        arrowprops=dict(arrowstyle="-|>", color="#111827", lw=0.9, linestyle=ls,
                        shrinkA=0, shrinkB=0, mutation_scale=8),
    )


def draw_simple_box(ax, x, y, w, h, lines, lw=0.9, bold_first=True, fill="#FFFFFF"):
    rect = patches.Rectangle((x, y), w, h, facecolor=fill, edgecolor="#000000", linewidth=lw)
    ax.add_patch(rect)
    cx = x + w / 2.0
    n = len(lines)
    if n == 1:
        ax.text(cx, y + h / 2.0, lines[0], ha="center", va="center", fontsize=8,
                fontweight="bold" if bold_first else "normal", color="#000000")
    elif n == 2:
        for idx, (yy, txt) in enumerate(zip((y + h * 0.66, y + h * 0.31), lines)):
            ax.text(cx, yy, txt, ha="center", va="center", fontsize=7.4 if idx > 0 else 8,
                    fontweight="bold" if (idx == 0 and bold_first) else "normal", color="#000000")
    else:
        ys = np.linspace(y + h * 0.74, y + h * 0.23, n)
        for idx, (yy, txt) in enumerate(zip(ys, lines)):
            ax.text(cx, yy, txt, ha="center", va="center", fontsize=7.2 if idx > 0 else 8,
                    fontweight="bold" if (idx == 0 and bold_first) else "normal", color="#000000")


def make_fig1():
    fig, ax = plt.subplots(figsize=(3.49, 1.95))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # Simple student-drawn linear + side-input flowchart (plain rectangles, black outlines)
    draw_simple_box(ax, 0.04, 0.76, 0.44, 0.20, [
        "7 Public Pothole Sets",
        "7,873 images (7,831 valid)"
    ])
    draw_simple_box(ax, 0.54, 0.76, 0.43, 0.20, [
        "64-bit dHash Filter",
        "9x8 + flip, Hamming <= 8",
        "2,988 duplicate groups"
    ])
    draw_simple_box(ax, 0.54, 0.43, 0.43, 0.22, [
        "Group Split (80:10:10)",
        "Drop 2 google_test matches",
        "Keep 1/group -> 2,986 web"
    ])
    draw_simple_box(ax, 0.04, 0.43, 0.44, 0.22, [
        "RDD2022 Empty Roads",
        "1,250 negative frames",
        "(1,000 train / 150 val / 100 test)"
    ])
    draw_simple_box(ax, 0.06, 0.06, 0.89, 0.24, [
        "Final clean2_web Dataset (4,236 images)",
        "Train: 3,388 (2,388 web + 1,000 empty)  |  Val: 449 (299 + 150)",
        "Test: 399 listed (299 + 100 empty; 396 evaluated)"
    ], lw=1.2)

    draw_arrow(ax, 0.48, 0.86, 0.54, 0.86)
    draw_arrow(ax, 0.755, 0.76, 0.755, 0.65)
    draw_arrow(ax, 0.755, 0.43, 0.755, 0.30)
    draw_arrow(ax, 0.26, 0.43, 0.26, 0.30)

    out = FIG_DIR / "fig1_dataset_pipeline.png"
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved {out}")


def letterbox_rgb(bgr_img, target_w=640, target_h=480, bg=(242, 242, 242)):
    rgb = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2RGB)
    h, w = rgb.shape[:2]
    scale = min(target_w / w, target_h / h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    resized = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    canvas = np.full((target_h, target_w, 3), bg, dtype=np.uint8)
    x0 = (target_w - nw) // 2
    y0 = (target_h - nh) // 2
    canvas[y0:y0 + nh, x0:x0 + nw] = resized
    return canvas


def make_fig5_qualitative():
    panels = [
        (RES / "google_test_vis" / "06_deep-road-pothole-filled-with-rainwater.jpg",
         "(a) Water-filled pothole TP (conf 0.83)"),
        (RES / "google_test_vis" / "15_rural-road-with-large-potholes-and-water-puddles-free-photo.jpg",
         "(b) Near TP (0.74); distant missed"),
        (RES / "error_analysis" / "selected_4" / "missed_1_img-102.jpg",
         "(c) Missed shallow aggregate (clean2_test)"),
        (RES / "error_analysis" / "selected_4" / "missed_2_Pothole-099.jpg",
         "(d) Missed worn surface patch (clean2_test)"),
        (RES / "error_analysis" / "selected_4" / "fa_1_img-82.jpg",
         "(e) Unannotated damage FA 0.70 (clean2_test)"),
        (RES / "error_analysis" / "selected_4" / "fa_2_Pothole-370.jpg",
         "(f) Nested inner prediction FA 0.47 (clean2_test)"),
    ]

    fig, axes = plt.subplots(2, 3, figsize=(7.24, 2.35))
    for ax, (path, title) in zip(axes.flat, panels):
        img = cv2.imread(str(path))
        if img is None:
            raise FileNotFoundError(path)
        boxed = letterbox_rgb(img, target_w=640, target_h=350, bg=(255, 255, 255))
        ax.imshow(boxed)
        ax.set_title(title, fontsize=8, pad=2)
        ax.axis("off")

    fig.subplots_adjust(left=0.012, right=0.988, top=0.90, bottom=0.015, wspace=0.04, hspace=0.14)
    out = FIG_DIR / "fig5_qualitative_errors.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved {out}")


def make_fig4_tracking():
    log_csv = RES / "tracker_check" / "tracker_frame_log.csv"
    rows = list(csv.DictReader(log_csv.open(encoding="utf-8")))
    by_sample = {}
    for r in rows:
        by_sample.setdefault(int(r["sample_idx"]), []).append(r)

    # Compare consecutive 3.125 fps frames (sample 1 -> t=0.00 s, sample 2 -> t=0.32 s)
    # and sample 7 (t=1.92 s) so reader sees ByteTrack drop-off vs StickyTracker persistence
    target_samples = [
        (1, "S1 (0.00 s)"),
        (2, "S2 (0.32 s)"),
        (7, "S7 (1.92 s)"),
    ]
    cap = cv2.VideoCapture(str(ROOT / "data" / "Kaggle_potholes" / "sample_video.mp4"))
    frames = {}
    for s_idx, _ in target_samples:
        vframe = int(by_sample[s_idx][0]["video_frame"])
        cap.set(cv2.CAP_PROP_POS_FRAMES, vframe - 1)
        ok, frm = cap.read()
        if not ok:
            raise RuntimeError(f"Cannot read video frame {vframe}")
        frames[s_idx] = cv2.cvtColor(frm, cv2.COLOR_BGR2RGB)
    cap.release()

    fig, axes = plt.subplots(3, 2, figsize=(3.49, 2.55))
    axes[0, 0].set_title("ByteTrack (default)", fontsize=8, fontweight="bold", pad=3)
    axes[0, 1].set_title("StickyTracker (config.py)", fontsize=8, fontweight="bold", pad=3)

    for row_i, (s_idx, label) in enumerate(target_samples):
        frm = frames[s_idx]
        srows = by_sample[s_idx]
        for col_i, mode in enumerate(("bytetrack", "sticky")):
            ax = axes[row_i, col_i]
            ax.imshow(frm)
            for r in srows:
                x1, y1, x2, y2 = float(r["x1"]), float(r["y1"]), float(r["x2"]), float(r["y2"])
                w, h = x2 - x1, y2 - y1
                if mode == "bytetrack":
                    bid = r["bytetrack_id"]
                    is_conf = bid != "unconfirmed"
                    col = "#00C853" if is_conf else "#FACC15"
                    ls = "-" if is_conf else "--"
                    txt = f"BT#{bid}" if is_conf else "unconf."
                else:
                    sid = r["sticky_id"]
                    col = "#2563EB"
                    ls = "-"
                    txt = f"ST#{sid}"
                rect = patches.Rectangle((x1, y1), w, h, linewidth=1.1, edgecolor=col, facecolor="none", linestyle=ls)
                ax.add_patch(rect)
                ty = max(24, y1 - 8)
                tx = x1 + 4
                va_pos = "bottom"
                # Avoid overlap between adjacent stacked tracks (e.g. box #3 below #4, or #7 below #4)
                tid_str = r["sticky_id"]
                if s_idx == 7 and tid_str == "3":
                    tx = x1 + 135
                    ty = min(705, y2 + 4)
                    va_pos = "top"
                elif s_idx == 7 and tid_str == "7":
                    tx = max(6, x1)
                    ty = max(24, y1 - 8)
                elif s_idx == 2 and tid_str == "2":
                    tx = x1 + 92
                    ty = max(24, y1 - 6)
                elif tid_str == "3":
                    ty = min(705, y2 + 6)
                    va_pos = "top"
                ax.text(
                    tx, ty, txt, fontsize=5.8, color="#FFFFFF", fontweight="bold",
                    bbox=dict(boxstyle="square,pad=0.12", facecolor="#111827", edgecolor=col, lw=0.6, alpha=0.90),
                    va=va_pos, ha="left",
                )
            ax.set_xticks([])
            ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_edgecolor("#4B5563")
                sp.set_linewidth(0.5)
        axes[row_i, 0].set_ylabel(label, fontsize=7.5, labelpad=3)

    fig.subplots_adjust(left=0.075, right=0.99, top=0.93, bottom=0.015, wspace=0.04, hspace=0.06)
    out = FIG_DIR / "fig4_tracking_example.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved {out}")


def make_fig2_system():
    fig, ax = plt.subplots(figsize=(3.49, 1.35))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    draw_simple_box(ax, 0.03, 0.57, 0.44, 0.35, [
        "Web Browser Input",
        "Photo upload (/predict)",
        "Live camera ~3 fps (/live/frame)"
    ])
    draw_simple_box(ax, 0.53, 0.57, 0.44, 0.35, [
        "FastAPI Backend",
        "Decode frame, CUDA warmup",
        "Run-D YOLO26n (conf >= 0.40)"
    ])
    draw_simple_box(ax, 0.53, 0.08, 0.44, 0.35, [
        "Live Frame Counting",
        "NMS (0.50) + StickyTracker",
        "Assign unique pothole IDs"
    ])
    draw_simple_box(ax, 0.03, 0.08, 0.44, 0.35, [
        "SQLite Storage",
        "Save annotated images,",
        "pothole counts & timestamps"
    ])

    draw_arrow(ax, 0.47, 0.745, 0.53, 0.745)
    draw_arrow(ax, 0.75, 0.57, 0.75, 0.43)
    draw_arrow(ax, 0.53, 0.255, 0.47, 0.255)

    out = FIG_DIR / "fig2_system_overview.png"
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved {out}")


def make_fig3_curves(pr_json_path=None):
    # Panel A: Run-D training/val curves from outputs/training/runD-clean2/results.csv
    res_csv = ROOT / "outputs" / "training" / "runD-clean2" / "results.csv"
    epochs, tr_loss, val_loss, map50, map5095 = [], [], [], [], []
    for r in csv.DictReader(res_csv.open(encoding="utf-8")):
        epochs.append(int(r["epoch"]))
        tr_loss.append(float(r["train/box_loss"]) + float(r["train/cls_loss"]) + float(r["train/l1_loss"]))
        val_loss.append(float(r["val/box_loss"]) + float(r["val/cls_loss"]) + float(r["val/l1_loss"]))
        map50.append(float(r["metrics/mAP50(B)"]))
        map5095.append(float(r["metrics/mAP50-95(B)"]))

    import json
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.24, 1.75))

    # Left: Validation mAP and total loss over epochs
    l1, = ax1.plot(epochs, map50, color="#1D4ED8", linestyle="-", linewidth=1.3, label="Validation mAP@0.50")
    l2, = ax1.plot(epochs, map5095, color="#111827", linestyle="--", linewidth=1.2, label="Validation mAP@0.50:0.95")
    ax1.set_xlabel("Training Epoch (count)", fontsize=8)
    ax1.set_ylabel("Validation Metric (fraction)", fontsize=8)
    ax1.set_xlim(1, 40)
    ax1.set_ylim(0.0, 0.80)
    ax1.grid(True, linestyle=":", linewidth=0.5, alpha=0.6)

    ax1r = ax1.twinx()
    l3, = ax1r.plot(epochs, tr_loss, color="#6B7280", linestyle="-.", linewidth=1.0, label="Training total loss")
    l4, = ax1r.plot(epochs, val_loss, color="#B91C1C", linestyle=":", linewidth=1.2, label="Validation total loss")
    ax1r.set_ylabel("Total Loss (sum of terms)", fontsize=8)
    ax1r.tick_params(labelsize=8)

    lines = [l1, l2, l3, l4]
    labels = [l.get_label() for l in lines]
    ax1.legend(lines, labels, loc="center right", fontsize=6.8, frameon=True, framealpha=0.92)
    ax1.set_title("(a) Run-D training loss and validation accuracy", fontsize=8, pad=4)

    # Right: Test PR curve
    if pr_json_path and Path(pr_json_path).exists():
        pr_data = json.loads(Path(pr_json_path).read_text(encoding="utf-8"))
        rec = np.array(pr_data["recall"], dtype=float)
        prec = np.array(pr_data["precision"], dtype=float)
        ap50 = float(pr_data["mAP50"])
        ax2.plot(rec, prec, color="#1D4ED8", linewidth=1.5, linestyle="-",
                 label=f"Run-D test PR curve (mAP@0.50 = {ap50:.3f})")
        # Mark operating point at conf=0.40 if recorded
        if "conf040_precision" in pr_data and "conf040_recall" in pr_data:
            ax2.scatter([pr_data["conf040_recall"]], [pr_data["conf040_precision"]],
                        color="#B91C1C", marker="o", s=24, zorder=5,
                        label=f"Operating point conf=0.40 (R={pr_data['conf040_recall']:.2f}, P={pr_data['conf040_precision']:.2f})")
    else:
        ax2.text(0.5, 0.5, "Pending PR extraction", ha="center", va="center")

    ax2.set_xlabel("Recall (fraction)", fontsize=8)
    ax2.set_ylabel("Precision (fraction)", fontsize=8)
    ax2.set_xlim(0.0, 1.0)
    ax2.set_ylim(0.0, 1.02)
    ax2.grid(True, linestyle=":", linewidth=0.5, alpha=0.6)
    ax2.legend(loc="lower left", fontsize=7.0, frameon=True, framealpha=0.92)
    ax2.set_title("(b) Run-D precision-recall curve on clean2_test", fontsize=8, pad=4)

    fig.subplots_adjust(left=0.075, right=0.92, top=0.89, bottom=0.19, wspace=0.33)
    out = FIG_DIR / "fig3_training_and_pr.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-fig3", action="store_true")
    ap.add_argument("--pr-json", default=str(RES / "runD_pr_curve.json"))
    args = ap.parse_args()
    make_fig1()
    make_fig2_system()
    if args.with_fig3 or Path(args.pr_json).exists():
        make_fig3_curves(args.pr_json)
    make_fig4_tracking()
    make_fig5_qualitative()
