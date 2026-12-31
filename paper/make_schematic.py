"""Schematic of the measurement geometry (manuscript Figure 1). Bending is exaggerated.

Usage: uv run python paper/make_schematic.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle

OUT = Path(__file__).resolve().parent / "figures" / "setup_schematic.png"
YELLOW = "#f2c200"
GREY = "#555555"


def shape(x, a=362.5, k=6.1e-4):
    """Exaggerated bent shape: parabola between the supports, straight lines outside (mm)."""
    y = np.where(np.abs(x) <= a, -k * x**2 / 2, 0.0)
    out = np.abs(x) > a
    ya = -k * a**2 / 2
    slope = -k * a
    y = np.where(out, ya + slope * (np.abs(x) - a), y)
    return y - ya  # supports at y = 0


def main():
    fig, ax = plt.subplots(figsize=(9.0, 4.2))
    x = np.linspace(-1135, 1135, 800)
    y = shape(x)
    shaft = np.abs(x) <= 655
    ax.plot(x[shaft], y[shaft], color=GREY, lw=4, solid_capstyle="butt", zorder=2)
    ax.plot(x[~shaft & (x > 0)], y[~shaft & (x > 0)], color=GREY, lw=8, zorder=2)
    ax.plot(x[~shaft & (x < 0)], y[~shaft & (x < 0)], color=GREY, lw=8, zorder=2)

    # plates (8 per side), drawn perpendicular-ish as rectangles
    for sgn in (-1, 1):
        for i in range(8):
            xc = sgn * (655 + (i + 0.5) * 27)
            yc = float(shape(np.array([xc]))[0])
            ax.add_patch(Rectangle((xc - 11, yc - 90), 22, 180, color="#c0392b", alpha=0.25, lw=0))
    # hooks (supports)
    for sgn in (-1, 1):
        xs = sgn * 362.5
        ax.add_patch(Polygon([[xs, -6], [xs - 22, -40], [xs + 22, -40]], color="black", zorder=3))
    # markers
    xb = 1100.0
    pts = {
        "ball_l": (-xb, float(shape(np.array([-xb]))[0])),
        "ball_r": (xb, float(shape(np.array([xb]))[0])),
        "ring_l": (-405, float(shape(np.array([-405.0]))[0])),
        "ring_r": (405, float(shape(np.array([405.0]))[0])),
        "centre": (0, float(shape(np.array([0.0]))[0])),
    }
    for k in ("ball_l", "ball_r"):
        ax.plot(*pts[k], "o", ms=11, color=YELLOW, mec="black", mew=0.8, zorder=5)
    for k in ("ring_l", "ring_r", "centre"):
        ax.add_patch(
            Rectangle(
                (pts[k][0] - 9, pts[k][1] - 9), 18, 18, color=YELLOW, ec="black", lw=0.6, zorder=5
            )
        )

    # chords
    bl, br = pts["ball_l"], pts["ball_r"]
    ax.plot([bl[0], br[0]], [bl[1], br[1]], ls="--", color="#1f5fbf", lw=1.2, zorder=4)
    rl, rr = pts["ring_l"], pts["ring_r"]
    ax.plot([rl[0] - 60, rr[0] + 60], [rl[1], rr[1]], ls=":", color="#2e8b57", lw=1.5, zorder=4)
    c = pts["centre"]
    ax.add_artist(
        FancyArrowPatch(
            (60, bl[1]), (60, c[1]), arrowstyle="<->", mutation_scale=10, color="#1f5fbf", lw=1.2
        )
    )
    ax.text(75, (bl[1] + c[1]) / 2 - 25, "D1", color="#1f5fbf", fontsize=10, va="center")
    ax.add_artist(
        FancyArrowPatch(
            (-60, rl[1]), (-60, c[1]), arrowstyle="<->", mutation_scale=10, color="#2e8b57", lw=1.2
        )
    )
    ax.text(
        -75, (rl[1] + c[1]) / 2, "D_ring", color="#2e8b57", fontsize=10, va="center", ha="right"
    )

    # annotations
    ax.annotate(
        "end-cap ball\n(Ø 15 mm)",
        xy=br,
        xytext=(1000, -230),
        fontsize=8,
        ha="center",
        arrowprops=dict(arrowstyle="-", lw=0.6),
    )
    ax.annotate(
        "ring-mark tape\n(±405 mm)",
        xy=rr,
        xytext=(560, 150),
        fontsize=8,
        ha="center",
        arrowprops=dict(arrowstyle="-", lw=0.6),
    )
    ax.annotate(
        "centre tape",
        xy=c,
        xytext=(0, 150),
        fontsize=8,
        ha="center",
        arrowprops=dict(arrowstyle="-", lw=0.6),
    )
    ax.annotate(
        "hook (support,\n±362.5 mm)",
        xy=(362.5, -40),
        xytext=(250, -150),
        fontsize=8,
        ha="center",
        arrowprops=dict(arrowstyle="-", lw=0.6),
    )
    ax.annotate(
        "25 kg plates\n(0–8 per side)",
        xy=(-760, 30),
        xytext=(-760, 120),
        fontsize=8,
        ha="center",
        arrowprops=dict(arrowstyle="-", lw=0.6),
    )
    ax.text(
        -1130,
        -290,
        "camera: ~3 m in front, lens axis at hook height (1.26 m)",
        fontsize=8,
        color="#333333",
    )

    ax.set_xlim(-1180, 1180)
    ax.set_ylim(-310, 200)
    ax.axis("off")
    fig.tight_layout()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=300)
    print(OUT)


if __name__ == "__main__":
    main()
