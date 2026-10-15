"""Charts for the report, drawn from numbers recorded in EXPERIMENTS.md.

Run from the server workspace (it pins matplotlib):
    cd server && uv run python ../report/scripts/plots.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "figures" / "plots"
BLUE, ORANGE, GREEN, GREY = "#2f6db3", "#d9822b", "#3a9a5b", "#8a8a8a"

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})


def g2() -> None:
    """E-06-04: outcomes of 270 returned fixes, inliers per outcome, drift."""
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.4))
    labels = ["right place", "wrong place,\nright floor", "wrong floor"]
    counts = [158, 87, 25]
    shares = [100 * c / 270 for c in counts]
    ax[0].bar(labels, shares, color=[GREEN, ORANGE, "#c0392b"])
    for i, s in enumerate(shares):
        ax[0].text(i, s + 1.5, f"{s:.1f}%", ha="center")
    ax[0].set_ylabel("share of returned fixes (%)")
    ax[0].set_ylim(0, 70)
    ax[0].set_title("Outcome of 270 fixes")

    inliers = [562, 66, 116]
    ax[1].bar(labels, inliers, color=[GREEN, ORANGE, "#c0392b"])
    for i, v in enumerate(inliers):
        ax[1].text(i, v + 12, str(v), ha="center")
    ax[1].set_ylabel("median PnP inliers")
    ax[1].set_ylim(0, 650)
    ax[1].set_title("Inliers by outcome")

    dist = [25, 50, 100]
    drift = [1.3, 1.4, 3.0]
    ax[2].plot(dist, drift, marker="o", color=BLUE)
    for d, v in zip(dist, drift):
        ax[2].text(d, v + 0.15, f"{v} m", ha="center")
    ax[2].set_xlabel("path walked (m)")
    ax[2].set_ylabel("median ARCore drift (m)")
    ax[2].set_ylim(0, 3.8)
    ax[2].set_xticks(dist)
    ax[2].set_title("ARCore drift (S2 sessions)")
    fig.tight_layout()
    fig.savefig(OUT / "g2_outcomes.pdf")
    plt.close(fig)


def t3() -> None:
    """E-04-06: reads of the plate CR 502 out of 10, per distance and image path."""
    dist = [0.5, 1, 2, 3, 4]
    high = [10, 10, 10, 10, 10]
    vga = [10, 10, 10, 10, 3]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    w = 0.18
    ax.bar([d - w / 2 for d in dist], high, width=w, color=BLUE, label="high resolution (1600x900)")
    ax.bar([d + w / 2 for d in dist], vga, width=w, color=ORANGE, label="routine (VGA)")
    ax.set_xticks(dist)
    ax.set_xlabel("distance to the door plate (m)")
    ax.set_ylabel("correct reads out of 10")
    ax.set_ylim(0, 12)
    ax.legend(loc="lower left", frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "t3_ocr.pdf")
    plt.close(fig)


def vlm() -> None:
    """E-05-03 (raw AUROC per checkpoint) and E-05-08 (calibrator before and after the fix)."""
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.3))
    names = ["Qwen3-VL-8B\nFP8", "Qwen3-VL-8B\nAWQ 4-bit", "Qwen3-8B\nFP8 (text)"]
    auroc = [0.966, 0.957, 0.963]
    ax[0].bar(names, auroc, color=[BLUE, GREY, GREY])
    for i, v in enumerate(auroc):
        ax[0].text(i, v + 0.002, f"{v:.3f}", ha="center")
    ax[0].set_ylim(0.93, 0.975)
    ax[0].set_ylabel("AUROC of raw P(Yes)")
    ax[0].set_title("Need scoring, 9,600 test pairs")

    groups = ["exchangeable\nsplit", "phrasing\nsplit"]
    before = [0.041, 0.075]
    after = [0.014, 0.058]
    x = range(len(groups))
    w = 0.35
    ax[1].bar([i - w / 2 for i in x], before, width=w, color=GREY, label="before the fix")
    ax[1].bar([i + w / 2 for i in x], after, width=w, color=BLUE, label="after the fix")
    for i in x:
        ax[1].text(i - w / 2, before[i] + 0.002, f"{before[i]:.3f}", ha="center")
        ax[1].text(i + w / 2, after[i] + 0.002, f"{after[i]:.3f}", ha="center")
    ax[1].set_xticks(list(x))
    ax[1].set_xticklabels(groups)
    ax[1].set_ylabel("expected calibration error")
    ax[1].set_ylim(0, 0.09)
    ax[1].legend(frameon=False)
    ax[1].set_title("Calibrated need scores on the server")
    fig.tight_layout()
    fig.savefig(OUT / "vlm.pdf")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    g2()
    t3()
    vlm()
    print(f"wrote charts to {OUT}")
