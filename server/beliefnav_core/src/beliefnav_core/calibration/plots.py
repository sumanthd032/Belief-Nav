"""Reliability diagrams for reports (docs/09 §3.3)."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import Figure

from beliefnav_core.calibration.metrics import ReliabilityCurve


def reliability_diagram(curve: ReliabilityCurve, title: str = "") -> Figure:
    """Observed frequency against mean predicted probability, per bin, with
    bin counts underneath and the ECE in the title."""
    fig, (top, bottom) = plt.subplots(
        2,
        1,
        figsize=(4.5, 5.5),
        sharex=True,
        height_ratios=(3, 1),
        layout="constrained",
    )
    used = curve.count > 0
    centres = (curve.edges[:-1] + curve.edges[1:]) / 2.0
    widths = np.diff(curve.edges)
    top.plot([0.0, 1.0], [0.0, 1.0], color="0.6", linewidth=1.0, label="perfect")
    top.plot(
        curve.confidence[used], curve.frequency[used], marker="o", label="observed"
    )
    top.set_ylabel("observed frequency")
    top.set_xlim(0.0, 1.0)
    top.set_ylim(0.0, 1.0)
    top.legend(loc="upper left")
    top.set_title(f"{title} (ECE {curve.ece:.3f})".strip())
    bottom.bar(centres, curve.count, width=widths, color="0.5")
    bottom.set_xlabel("predicted probability")
    bottom.set_ylabel("count")
    return fig
