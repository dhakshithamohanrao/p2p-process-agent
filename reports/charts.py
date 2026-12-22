"""The three pictures of the bottleneck report."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

BLUE, ORANGE = "#257de0", "#f47230"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK})


def _clean(ax) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0, colors=MUTED)


def _save(fig, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160, facecolor="white", metadata={"Software": None})
    plt.close(fig)


def weekday(days: list[dict], path: Path) -> None:
    shares = {row["weekday"]: 100 * row["share_events"] for row in days}
    values = [shares.get(day, 0) for day in range(1, 8)]
    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
    ax.bar(DAYS, values, color=BLUE, width=0.6)
    for x, value in enumerate(values):
        label = f"{value:.0f}%" if value >= 1 else "<1%"
        ax.annotate(label, (x, value), (0, 4), textcoords="offset points", ha="center")
    ax.set_yticks([])
    ax.set_title("Three of four invoices are cleared on a Thursday", loc="left", weight="bold")
    ax.set_xlabel("Share of clearing events by weekday", color=MUTED, loc="left")
    _clean(ax)
    _save(fig, path)


def gaps(rows: list[tuple[str, dict]], path: Path) -> None:
    """Simple against like-for-like gap, with the 95% interval of the second."""
    fig, ax = plt.subplots(figsize=(8, 3.6), layout="constrained")
    for y, (_, row) in enumerate(rows):
        gap, low, high = row["like_for_like_gap"], row["low"], row["high"]
        ax.plot([low, high], [y + 0.14] * 2, color=ORANGE, lw=2, solid_capstyle="round")
        ax.plot(gap, y + 0.14, "o", color=ORANGE, ms=9, label="Like-for-like" if not y else None)
        ax.plot(
            row["simple_gap"], y - 0.14, "o", color=BLUE, ms=9, label="Simple" if not y else None
        )
        ax.annotate(f"{row['simple_gap']:.1f}", (row["simple_gap"], y - 0.14), (9, -4),
                    textcoords="offset points")  # fmt: skip
        ax.annotate(f"{gap:.1f}  ({low:.1f} to {high:.1f})", (high, y + 0.14), (9, -4),
                    textcoords="offset points")  # fmt: skip
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(range(len(rows)), [name for name, _ in rows], color=INK)
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xlim(-1, max(max(r["simple_gap"], r["high"]) for _, r in rows) + 2)
    ax.set_xlabel("Extra days for invoices that had a payment block", color=MUTED, loc="left")
    ax.set_title("Comparing like with like shrinks the gap", loc="left", weight="bold")
    fig.legend(loc="outside upper right", ncols=2, frameon=False, labelcolor=INK)
    _clean(ax)
    _save(fig, path)


PLACES = {
    "Create Purchase Order Item": (0.0, 0.0, "Create\norder item"),
    "Vendor creates invoice": (1.2, 1.0, "Vendor\ncreates invoice"),
    "Record Goods Receipt": (1.2, -1.0, "Record\ngoods receipt"),
    "Record Invoice Receipt": (2.6, 0.0, "Record\ninvoice receipt"),
    "Remove Payment Block": (3.8, 1.0, "Remove\npayment block"),
    "Clear Invoice": (5.0, 0.0, "Clear\ninvoice"),
}


def process_map(graph, n_items: int, path: Path, min_share: float = 0.1) -> None:
    """The main steps of the largest group. Rare steps are left out, and the caption says so."""
    edges = graph[
        graph["source"].isin(PLACES)
        & graph["target"].isin(PLACES)
        & (graph["source"] != graph["target"])
        & (graph["n"] >= min_share * n_items)
    ]
    fig, ax = plt.subplots(figsize=(11, 5.2), layout="constrained")
    boxes = {}
    for step, (x, y, label) in PLACES.items():
        boxes[step] = ax.add_patch(
            FancyBboxPatch((x - 0.4, y - 0.2), 0.8, 0.4, boxstyle="round,pad=0.03",
                           facecolor="#eaf2fc", edgecolor=BLUE, lw=1.4, zorder=3)
        )  # fmt: skip
        ax.text(x, y, label, ha="center", va="center", fontsize=10, zorder=5)
    for edge in edges.itertuples():
        x0, y0, _ = PLACES[edge.source]
        x1, y1, _ = PLACES[edge.target]
        share = edge.n / n_items
        # Two opposite arrows need a wider curve, so their labels do not touch.
        bend = 0.4 if x0 == x1 else 0.16
        ax.add_patch(
            FancyArrowPatch(
                (x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=16, color="#9c9c9c",
                lw=1 + 4 * share, patchA=boxes[edge.source], patchB=boxes[edge.target],
                shrinkA=3, shrinkB=3, connectionstyle=f"arc3,rad={bend}", zorder=2,
            )
        )  # fmt: skip
        # The middle of the arrow's curve.
        dx, dy = x1 - x0, y1 - y0
        x, y = (x0 + x1) / 2 + bend / 2 * dy, (y0 + y1) / 2 - bend / 2 * dx
        ax.text(
            x, y, f"{share:.0%}, {edge.median_days:.0f} d", ha="center", va="center", fontsize=9,
            color=INK, bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5}, zorder=4,
        )  # fmt: skip
    ax.set_xlim(-0.6, 5.6)
    ax.set_ylim(-1.5, 1.5)
    ax.axis("off")
    ax.set_title("How an order item moves through the process", loc="left", weight="bold")
    fig.supxlabel(
        f"Percent: how often the step happens per item. d: median days. Steps under {min_share:.0%}"
        " are left out.", fontsize=9, color=MUTED,
    )  # fmt: skip
    _save(fig, path)
