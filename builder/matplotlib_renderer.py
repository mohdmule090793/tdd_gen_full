# builder/matplotlib_renderer.py
# ─────────────────────────────────────────────────────────────────────────────
#  Pure Python flowchart renderer using matplotlib.
#  No external services. No internet required. Works fully offline.
#
#  Style: clean black-and-white like a professional Visio flowchart.
#  Shapes: rounded boxes (start/stop), rectangles (process), diamonds (decision),
#          double-border rectangles (sub-process).
#
#  Filtering: skips minor steps (Set Properties, messages, notifications).
#  Shows only: Start/Stop, Connectors, Sub-processes, Decisions, Try/Catch,
#              Branch paths, Maps.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
import io, textwrap
from copy import copy
from typing import List, Tuple, Optional
from dataclasses import dataclass, field

# ── Which shape types to show in the diagram ─────────────────────────────────
# Everything NOT in this set is silently skipped (Set Properties, messages, etc.)
SHOW_TYPES = {
    "start", "stop",
    "connectoraction",   # connector steps (Listen, Send, Query, etc.)
    "processcall",       # sub-process calls
    "decision",          # decision diamonds
    "businessrules",     # business rule checks
    "catcherrors",       # try/catch blocks
    "branch",            # parallel branch splits
    "map",               # data maps / transforms
    "processroute",      # process route splits
    "tradingpartneraction",  # trading partner send/get
    "doccacheretrieve",  # document cache retrieve
    "doccacheload",      # document cache load
}

# ── Layout constants (matplotlib data units ≈ inches at figure dpi) ──────────
NW     = 2.6    # node box width
NH     = 0.55   # node box height
GAP_V  = 0.25   # vertical gap between consecutive nodes
GAP_H  = 0.55   # horizontal gap between branch columns
DIA_H  = 0.75   # diamond half-height (taller than rectangle)
MARGIN = 0.5    # canvas margin around all content
FSIZE  = 6.5    # label font size
WRAP   = 45     # characters before wrapping label text
MAX_LEN = 60    # max characters before truncation with ellipsis


@dataclass
class _Item:
    """A positioned node ready to draw."""
    node:    object   # FlowNode
    cx:      float    # centre x
    cy:      float    # centre y  (y increases downward)
    is_dia:  bool = False   # draw as diamond?


@dataclass
class _Arrow:
    """A directed arrow between two positions."""
    x1: float; y1: float   # tail (bottom of source)
    x2: float; y2: float   # head (top of target)
    label: str = ""


class MatplotlibFlowRenderer:

    def __init__(self, doc, svg_path=None):
        self.doc       = doc
        self.svg_path  = svg_path   # if set, SVG saved here alongside PNG
        self._items:  List[_Item]  = []
        self._arrows: List[_Arrow] = []

    # ── Public entry point ────────────────────────────────────────────────────
    def render(self, nodes) -> bool:
        """
        Layout and draw a flowchart for the given FlowNodes.
        Embeds the result as a PNG in the Word document.
        Returns True on success, False if matplotlib unavailable.
        """
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            import matplotlib.patches as mpatches
        except ImportError:
            print("    matplotlib not installed")
            return False

        self._items  = []
        self._arrows = []

        filtered = self._filter(nodes)
        if not filtered:
            return False

        # Layout: centre column at x=0, start at y=0
        self._place(filtered, cx=0.0, y=0.0)

        if not self._items:
            return False

        fig = self._draw(plt, mpatches)
        self._embed(fig)
        plt.close(fig)
        return True

    # ── Node filter ───────────────────────────────────────────────────────────
    # Only skip truly minor internal steps
    SKIP_MINOR = {"documentproperties", "message", "notify",
                  "returndocuments", "exception", "flowcontrol"}

    def _filter(self, nodes: list, depth: int = 0) -> list:
        """
        Smart depth-aware filtering for layout:
        - depth 0: main process - show all shapes, preserve children for expansion
        - depth 1: sub-process children - show key shapes (maps, connectors, decisions, processcalls), collapse catcherrors
        - depth 2+: collapse everything to single boxes
        """
        out = []
        for node in nodes:
            stype = node.shape_type

            if stype in self.SKIP_MINOR:
                continue

            # At depth 2+: collapse everything to single boxes
            if depth >= 2:
                n2 = copy(node)
                n2.branches = []
                n2.children = []
                n2.return_paths = {}
                out.append(n2)
                continue

            # Try/Catch always collapsed to single "Error Handling" box
            if stype == "catcherrors":
                n2 = copy(node)
                n2.branches = []
                n2.children = []
                n2.return_paths = {}
                n2.label = "Error Handling"
                out.append(n2)
                continue

            # Branches: always keep structure, filter children at next depth
            if node.is_branch and node.branches:
                n2 = copy(node)
                n2.branches = [self._filter(p, depth + 1) for p in node.branches]
                n2.children = []
                n2.return_paths = {}
                out.append(n2)
                continue

            # Sub-process: preserve children for expansion at depth 0, show at depth 1
            if stype == "processcall" and node.sub_available and node.children:
                n2 = copy(node)
                if depth >= 1:
                    # At depth 1 (inside a sub-process), filter children but keep key shapes
                    n2.children = self._filter(node.children, depth + 1)
                # At depth 0, children are preserved as-is for _place to expand
                out.append(n2)
                continue

            # No children or not a sub-process: add as-is
            out.append(node)

        return out

    # ── Layout engine ─────────────────────────────────────────────────────────
    def _place(self, nodes, cx: float, y: float, depth: int = 0) -> float:
        """
        Place each node, record its position and connections.
        Returns the y coordinate after the last node.
        depth 0 = main process level (full expansion)
        depth 1 = sub-process children (collapsable)
        """
        prev_bottom: Optional[Tuple[float, float]] = None  # (cx, cy+half)

        for node in nodes:
            is_dia = node.shape_type in ("decision", "businessrules")
            half_h = DIA_H if is_dia else NH / 2

            item = _Item(node=node, cx=cx, cy=y + half_h, is_dia=is_dia)
            self._items.append(item)

            if prev_bottom:
                self._arrows.append(_Arrow(prev_bottom[0], prev_bottom[1],
                                           cx, y))
            prev_bottom = (cx, y + half_h * 2)
            y += half_h * 2 + GAP_V

            # ── Sub-process: expand children at any depth ─────────────────
            if node.shape_type == "processcall" and node.sub_available and node.children:
                inner = [c for c in node.children
                         if c.shape_type not in ("start", "stop")]
                filtered_inner = self._filter(inner, depth + 1)
                if filtered_inner:
                    self._arrows.append(_Arrow(cx, item.cy + half_h, cx, y))
                    y = self._place(filtered_inner, cx, y, depth + 1)
                    if self._items:
                        last = self._items[-1]
                        lh = DIA_H if last.is_dia else NH / 2
                        prev_bottom = (cx, last.cy + lh)
                    continue

            # ── Branch / Decision / Try-Catch: layout paths side by side ──────────────
            if node.is_branch and node.branches:
                valid = [(p, pid) for p, pid in zip(node.branches, node.branch_ids)
                         if p]
                if not valid:
                    continue

                n_cols  = len(valid)
                total_w = n_cols * NW + (n_cols - 1) * GAP_H
                xs      = [cx - total_w / 2 + i * (NW + GAP_H) + NW / 2
                           for i in range(n_cols)]

                path_heights = []
                path_bottoms = []

                for col_idx, (path, pid) in enumerate(valid):
                    col_cx = xs[col_idx]
                    # Arrow from branch node to first node of this path
                    self._arrows.append(_Arrow(
                        item.cx, item.cy + half_h,
                        col_cx, y,
                        label=str(pid) if pid else ""
                    ))
                    y_before = y
                    y_after  = self._place(path, col_cx, y, depth + 1)
                    path_heights.append(y_after - y_before)
                    # Record where this path ended
                    if self._items:
                        last = self._items[-1]
                        lh   = DIA_H if last.is_dia else NH / 2
                        path_bottoms.append((col_cx, last.cy + lh))
                    else:
                        path_bottoms.append((col_cx, y))

                # Advance y past the tallest path
                y += max(path_heights) if path_heights else 0
                prev_bottom = None   # reset — no single merge point drawn

        return y

    # ── Matplotlib drawing ────────────────────────────────────────────────────
    def _draw(self, plt, mpatches):
        """Render all items and arrows onto a matplotlib figure."""
        if not self._items:
            return plt.figure()

        # Canvas extents
        xs = [it.cx for it in self._items]
        ys = [it.cy for it in self._items]
        x_min = min(xs) - NW / 2  - MARGIN
        x_max = max(xs) + NW / 2  + MARGIN
        y_min = min(ys) - DIA_H   - MARGIN
        y_max = max(ys) + DIA_H   + MARGIN

        fig_w = 6.5  # fixed width for Word page (6.5 inch content area)
        y_span = y_max - y_min
        fig_h = min(max(4.0, y_span), 9.5)

        fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=110)
        ax.set_xlim(x_min, x_max)
        ax.set_ylim(y_max, y_min)
        ax.axis("off")
        # auto aspect - matplotlib stretches to fill figure dimensions

        # ── Draw arrows first (so they go under boxes) ────────────────────────
        for arr in self._arrows:
            # Skip degenerate arrows
            if abs(arr.x1 - arr.x2) < 0.01 and abs(arr.y1 - arr.y2) < 0.01:
                continue
            ax.annotate(
                "",
                xy     = (arr.x2, arr.y2),
                xytext = (arr.x1, arr.y1),
                arrowprops=dict(
                    arrowstyle="-|>",
                    color="black",
                    lw=1.0,
                    mutation_scale=12,
                ),
                zorder=1,
            )
            if arr.label:
                mx = (arr.x1 + arr.x2) / 2
                my = (arr.y1 + arr.y2) / 2
                ax.text(mx + 0.08, my, arr.label,
                        fontsize=FSIZE - 1, color="#333333",
                        ha="left", va="center", style="italic")

        # ── Draw nodes ────────────────────────────────────────────────────────
        for item in self._items:
            self._draw_node(ax, mpatches, item, plt)

        fig.tight_layout(pad=0.2)
        return fig

    def _draw_node(self, ax, mpatches, item, plt):
        """Draw a single node shape + label."""
        node  = item.node
        cx, cy = item.cx, item.cy
        stype = node.shape_type
        label = self._wrap(node.label or stype.upper())

        # ── Diamond (decision / business rules) ───────────────────────────────
        if item.is_dia:
            hw = NW / 2 * 1.05
            hh = DIA_H
            diamond = plt.Polygon(
                [[cx, cy - hh], [cx + hw, cy], [cx, cy + hh], [cx - hw, cy]],
                closed=True, linewidth=1.2,
                edgecolor="black", facecolor="white", zorder=2
            )
            ax.add_patch(diamond)
            ax.text(cx, cy, label, ha="center", va="center",
                    fontsize=FSIZE - 0.5, zorder=3,
                    multialignment="center")
            return

        # ── Rounded box (start / stop) ────────────────────────────────────────
        if stype in ("start", "stop"):
            patch = mpatches.FancyBboxPatch(
                (cx - NW / 2, cy - NH / 2), NW, NH,
                boxstyle="round,pad=0.12",
                linewidth=1.2, edgecolor="black", facecolor="white", zorder=2
            )
            ax.add_patch(patch)
            ax.text(cx, cy, label, ha="center", va="center",
                    fontsize=FSIZE, fontweight="bold", zorder=3,
                    multialignment="center")
            return

        # ── Sub-process (double border) ───────────────────────────────────────
        if stype == "processcall":
            # Outer box
            outer = mpatches.FancyBboxPatch(
                (cx - NW / 2, cy - NH / 2), NW, NH,
                boxstyle="square,pad=0",
                linewidth=1.2, edgecolor="black", facecolor="white", zorder=2
            )
            ax.add_patch(outer)
            # Inner box (inset by 0.08 on each side)
            pad = 0.08
            inner = mpatches.FancyBboxPatch(
                (cx - NW / 2 + pad, cy - NH / 2 + pad),
                NW - 2 * pad, NH - 2 * pad,
                boxstyle="square,pad=0",
                linewidth=0.7, edgecolor="black", facecolor="white", zorder=2
            )
            ax.add_patch(inner)
            ax.text(cx, cy, label, ha="center", va="center",
                    fontsize=FSIZE, zorder=3, multialignment="center")
            return

        # ── Parallelogram (try/catch) ─────────────────────────────────────────
        if stype == "catcherrors":
            skew = 0.15
            trap = plt.Polygon(
                [[cx - NW/2 + skew, cy - NH/2],
                 [cx + NW/2 + skew, cy - NH/2],
                 [cx + NW/2 - skew, cy + NH/2],
                 [cx - NW/2 - skew, cy + NH/2]],
                closed=True, linewidth=1.2,
                edgecolor="black", facecolor="white", zorder=2
            )
            ax.add_patch(trap)
            ax.text(cx, cy, label, ha="center", va="center",
                    fontsize=FSIZE, zorder=3, multialignment="center")
            return

        # ── Default: plain rectangle ─────────────────────────────────────────
        # Handles all known types not matched above AND any unknown/future
        # Boomi shape types — they always render as a labelled rectangle.
        # Unknown types will have a [?] prefix added by _filter().
        patch = mpatches.FancyBboxPatch(
            (cx - NW / 2, cy - NH / 2), NW, NH,
            boxstyle="square,pad=0",
            linewidth=1.2, edgecolor="black", facecolor="white", zorder=2
        )
        ax.add_patch(patch)
        ax.text(cx, cy, label, ha="center", va="center",
                fontsize=FSIZE, zorder=3, multialignment="center")

    # ── Helpers ───────────────────────────────────────────────────────────────
    @staticmethod
    def _wrap(text: str) -> str:
        """Wrap long label text to fit inside a node box, truncate if too long."""
        if not text:
            return ""
        text = str(text).replace("_", " ").replace("-", " ").strip()
        if len(text) > MAX_LEN:
            text = text[:MAX_LEN - 1] + "…"
        lines = textwrap.wrap(text, width=WRAP)
        return "\n".join(lines[:2])

    def _embed(self, fig) -> None:
        """Save figure to PNG (embedded in Word) and optionally SVG (editable file)."""
        from docx.shared import Inches

        # PNG embedded in Word doc
        buf = io.BytesIO()
        fig.savefig(buf, format="png", bbox_inches="tight",
                    dpi=120, facecolor="white")
        buf.seek(0)
        self.doc.add_picture(buf, width=Inches(6.5))
        self.doc.add_paragraph()
        buf.close()

        # SVG saved as separate editable file (if path provided)
        if self.svg_path:
            import matplotlib
            # svg.fonttype='none' keeps text as real SVG <text> elements (not glyph paths)
            # This ensures PowerPoint 'Convert to Shape' preserves all shape labels
            orig = matplotlib.rcParams.get('svg.fonttype', 'path')
            matplotlib.rcParams['svg.fonttype'] = 'none'
            fig.savefig(self.svg_path, format="svg",
                        bbox_inches="tight", facecolor="white")
            matplotlib.rcParams['svg.fonttype'] = orig
            print(f"    Editable SVG saved: {self.svg_path}")
