"""Rebuilds the three images in figures/.

Run: python scripts/make_plots.py
"""

import shutil
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, Polygon, Rectangle

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import loop

BLUE, ORANGE, DARK, INK, GRID = "#257de0", "#f47230", "#0e3d7e", "#22262a", "#e3e6e9"
RED, GREEN, COPPER = "#dc3c3d", "#00a083", "#d98e2b"

# LaTeX sets the text if it is installed. If not, Matplotlib's own copy of the
# same font (Computer Modern) is used.
USETEX = bool(shutil.which("latex") and shutil.which("dvipng"))
plt.rcParams.update({
    "text.usetex": USETEX, "font.family": "serif",
    "font.serif": ["Computer Modern Roman"] if USETEX else ["cmr10"],
    "mathtext.fontset": "cm", "axes.formatter.use_mathtext": True,
    "font.size": 12, "axes.unicode_minus": False,
})


def tex(s):
    """Write the degree and percent signs in a form both text engines accept."""
    return s.replace("°", r"$^\circ$").replace("%", r"$\%$")


def bold(s):
    return rf"\textbf{{{tex(s)}}}" if USETEX else tex(s)


def chart(ax, title, x, y):
    ax.set_title(bold(title), loc="left", fontsize=13, color=INK)
    ax.set_xlabel(tex(x), color=INK)
    ax.set_ylabel(tex(y), color=INK)
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)


def save(fig, name):
    fig.savefig(ROOT / "figures" / name, dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def validation():
    fig, (a, b) = plt.subplots(1, 2, figsize=(11.5, 4.2), gridspec_kw=dict(wspace=0.24))

    chart(a, "Cold plate", "Flow through the plate (L/min)", "Thermal resistance (K/kW)")
    q = np.linspace(0.9, 4, 60)
    a.plot(q, [loop.plate(x, loop.WATER, loop.K)[0] for x in q], color=DARK, lw=2, label="model")
    a.errorbar(*zip(*loop.PLATE_TEST), yerr=0.2, fmt="o", ms=7, color=ORANGE, capsize=3, label="test")
    a.set_ylim(0, 20)
    a.legend(frameon=False)

    chart(b, "Rack manifold", "Total flow (L/min)", "Pressure drop (psi)")
    q = np.linspace(14, 52, 60)
    test = np.array(loop.MANIFOLD_TEST)
    b.plot(q, loop.manifold(q) / loop.PSI_TO_KPA, color=DARK, lw=2, label="model")
    b.plot(*test[[0, -1]].T, "o", ms=8, color=BLUE, label="test, used for the fit")
    b.plot(*test[1:-1].T, "o", ms=8, mfc="white", mec=ORANGE, mew=2, label="test, predicted")
    b.set_ylim(0, 12)
    b.legend(frameon=False)
    save(fig, "validation.png")


def pump_speed():
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6), gridspec_kw=dict(wspace=0.2))
    speeds = np.linspace(0.36, 1, 33)
    x, y = "Pump speed (% of full speed)", "Temperature (°C)"
    chart(axes[0], f"Hottest GPU (dotted: limit {loop.GPU_LIMIT} °C)", x, y)
    chart(axes[1], f"Return coolant (dotted: limit {loop.RETURN_LIMIT} °C)", x, y)

    for name, (xi, T_b) in loop.CASES.items():
        color = BLUE if xi is loop.CLEAN else ORANGE
        style = "-" if T_b == 40 else "--"
        states = [loop.run(s, xi, T_b) for s in speeds]
        s, limit = loop.lowest_safe_speed(xi, T_b)
        for ax, key, sets_it in ((axes[0], "gpu", "GPU"), (axes[1], "ret", "return")):
            ax.plot(100 * speeds, [r[key] for r in states], style, color=color, lw=2, label=tex(name))
            if limit == sets_it:
                T = loop.run(s, xi, T_b)[key]
                ax.plot(100 * s, T, "o", ms=9, color=color, mec="white", mew=1.5, zorder=5)
                ax.annotate(bold(f"{100 * s:.0f}%"), (100 * s, T), xytext=(7, 7),
                            textcoords="offset points", color=INK)

    for ax, limit in zip(axes, (loop.GPU_LIMIT, loop.RETURN_LIMIT)):
        ax.axhline(limit, color=INK, lw=1, ls=":")
    axes[0].legend(frameon=False, fontsize=11)
    save(fig, "pump_speed.png")


def rack():
    fig, ax = plt.subplots(figsize=(11.5, 6.6))

    def text(x, y, s, ha="center", size=13, color=INK, **kw):
        ax.text(x, y, tex(s), ha=ha, va="center", fontsize=size, color=color, **kw)

    def box(x, y, w, h, c, lw=0.8):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=c, edgecolor=INK, linewidth=lw))

    def pipe(points, c, lw=3.2, arrow=True):
        ax.plot(*zip(*points), color=c, lw=lw, solid_capstyle="round", solid_joinstyle="round", zorder=1)
        if arrow:
            ax.annotate("", points[-1], points[-2], arrowprops=dict(
                arrowstyle="-|>", color=c, lw=lw * 0.6, mutation_scale=17, shrinkA=0, shrinkB=0))

    pipe([(112, 2), (112, 62), (10, 62), (10, 52)], RED)
    pipe([(10, 12), (10, 2), (27, 2)], BLUE)
    pipe([(33, 2), (52, 2), (52, 51)], BLUE, arrow=False)
    pipe([(-18, 18), (2.6, 18)], GREEN)
    pipe([(3, 46), (-17, 46)], GREEN)

    for i in range(loop.SERVERS):
        y = 47.5 - 8.5 * i
        pipe([(52, y + 3), (59, y + 3)], BLUE, 1.8)
        pipe([(101, y + 3), (111.5, y + 3)], RED, 1.8)
        box(59, y, 42, 6, "#fdeceb" if i == 0 else "#f3f5f7")
        text(61, y + 3, f"Server {i + 1}", "left", 12)
        for k in range(loop.GPUS):
            box(74 + 6.6 * k, y + 1, 5.4, 4, COPPER)
            text(76.7 + 6.6 * k, y + 3, "1 kW", size=9)

    box(3, 12, 14, 40, "white", 1.2)
    text(10, 32, "Heat\nexchanger")
    ax.add_patch(Circle((30, 2), 3.4, facecolor="white", edgecolor=INK, lw=1.2, zorder=3))
    ax.add_patch(Polygon([(28.4, 0), (28.4, 4), (32.4, 2)], color=INK, zorder=4))
    text(30, -4, "Pump")
    text(1.5, 23.5, "Building water in\n40 or 45 °C, 65 L/min", "right", color=GREEN)
    text(1.5, 50, "Building water out", "right", color=GREEN)
    text(21, 8, "Supply coolant", "left", color=BLUE)
    text(60, 65, "Return coolant (60 °C or less)", color=RED)
    text(49.5, 28, "Supply manifold", rotation=90, color=BLUE)
    text(115, 32, "Return manifold", rotation=90, color=RED)
    text(82, 1.2, "Copper squares are cold plates, one on each GPU", size=11)
    ax.annotate("partly blocked\nin half the cases", (59, 52.5), xytext=(47, 57), fontsize=13, ha="right",
                va="center", color=INK, arrowprops=dict(arrowstyle="-", color=INK, lw=0.7, shrinkB=0))

    ax.set_xlim(-22, 118)
    ax.set_ylim(-7, 68)
    ax.set_aspect("equal")
    ax.axis("off")
    save(fig, "rack.png")


if __name__ == "__main__":
    validation()
    pump_speed()
    rack()
