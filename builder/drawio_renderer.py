# builder/drawio_renderer.py
# ─────────────────────────────────────────────────────────────────────────────
#  Generates a native .drawio XML file from FlowNodes.
#  Opens directly in https://app.diagrams.net with no errors.
#  Every shape is a real draw.io cell — fully editable.
#  Pure Python, zero dependencies beyond stdlib.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
import xml.etree.ElementTree as ET
from copy import copy
from typing import List, Optional, Tuple

# ── Layout constants (draw.io units ≈ pixels) ─────────────────────────────────
NW      = 160   # node width
NH      = 50    # node height
DIA_W   = 180   # diamond width
DIA_H   = 80    # diamond height
GAP_V   = 40    # vertical gap between nodes
GAP_H   = 60    # horizontal gap between branch columns
MARGIN  = 40    # canvas margin

# ── Shape types to skip (minor internal steps) ────────────────────────────────
SKIP_MINOR = {
    "documentproperties", "message", "notify",
    "returndocuments", "exception", "flowcontrol",
    "start", "stop",
}

# ── draw.io styles per shape type ────────────────────────────────────────────
STYLES = {
    "start":           "rounded=1;whiteSpace=wrap;html=1;arcSize=50;",
    "stop":            "rounded=1;whiteSpace=wrap;html=1;arcSize=50;",
    "connectoraction": "rounded=0;whiteSpace=wrap;html=1;",
    "processcall":     "shape=process;whiteSpace=wrap;html=1;backgroundOutline=1;",
    "decision":        "rhombus;whiteSpace=wrap;html=1;",
    "businessrules":   "rhombus;whiteSpace=wrap;html=1;",
    "catcherrors":     "shape=parallelogram;perimeter=parallelogramPerimeter;whiteSpace=wrap;html=1;",
    "branch":          "rounded=0;whiteSpace=wrap;html=1;",
    "map":             "rounded=0;whiteSpace=wrap;html=1;",
    "default":         "rounded=0;whiteSpace=wrap;html=1;",
}

EDGE_STYLE = "edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;exitX=0.5;exitY=1;exitDx=0;exitDy=0;entryX=0.5;entryY=0;entryDx=0;entryDy=0;"
BRANCH_EDGE_STYLE = "edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;dashed=1;"


class DrawioRenderer:

    def __init__(self, drawio_path: str):
        self.drawio_path = drawio_path
        self._cell_id     = 2   # draw.io reserves 0 and 1
        self._cells: List[ET.Element] = []
        self._pending_edges: List[Tuple[str, str, str]] = []  # (src, tgt, label)
        self._col_first_ids: List[str] = []  # track first cell ID of each branch column

    # ── Public entry point ────────────────────────────────────────────────────
    def render(self, nodes) -> bool:
        self._cell_id = 2
        self._cells   = []
        self._pending_edges = []
        self._col_first_ids = []

        filtered = self._filter(nodes)
        if not filtered:
            return False

        self._place(filtered, cx=MARGIN + NW // 2, y=MARGIN)

        # Add pending edges
        for src, tgt, label in self._pending_edges:
            self._add_edge_by_id(src, tgt, label)

        self._write()
        print(f"    Editable draw.io file saved: {self.drawio_path}")
        return True

    # ── Filter ────────────────────────────────────────────────────────────────
    def _filter(self, nodes) -> list:
        out = []
        for node in nodes:
            if node.shape_type in SKIP_MINOR:
                continue
            if node.is_branch and node.branches:
                n2 = copy(node)
                n2.branches = [self._filter(p) for p in node.branches]
                out.append(n2)
            elif node.shape_type == "processcall" and node.sub_available and node.children:
                n2 = copy(node)
                n2.children = self._filter(node.children)
                out.append(n2)
            else:
                if node.shape_type not in STYLES and node.shape_type not in SKIP_MINOR:
                    n2 = copy(node)
                    n2.label = f"[?] {node.label or node.shape_type}"
                    out.append(n2)
                else:
                    out.append(node)
        return out

    # ── Layout + cell creation ────────────────────────────────────────────────
    def _place(self, nodes, cx: float, y: float) -> Tuple[float, List[str]]:
        """
        Place nodes top-to-bottom, create draw.io cells.
        Returns (y_after, list_of_last_cell_ids).
        Uses self._col_first_ids to track first cell ID of each branch column
        for connecting branch to path starts.
        """
        prev_id: Optional[str] = None
        last_ids: List[str] = []

        for node in nodes:
            is_dia = node.shape_type in ("decision", "businessrules")
            w = DIA_W if is_dia else NW
            h = DIA_H if is_dia else NH
            x = cx - w // 2

            nid = self._next_id()
            label = self._clean(node.label or node.shape_type.upper())
            style = STYLES.get(node.shape_type, STYLES["default"])
            self._add_vertex(nid, label, x, y, w, h, style)

            if prev_id:
                self._add_edge(self._next_id(), prev_id, nid)

            prev_id = nid
            y += h + GAP_V

            # ── Branch / Decision / Try-Catch / ProcessRoute ─────────────────
            if node.is_branch and node.branches:
                valid = [(p, pid) for p, pid in zip(node.branches, node.branch_ids) if p]
                if not valid:
                    last_ids = [nid]
                    continue

                n_cols  = len(valid)
                total_w = n_cols * NW + (n_cols - 1) * GAP_H
                xs      = [cx - total_w // 2 + i * (NW + GAP_H) + NW // 2
                           for i in range(n_cols)]

                # Track first cell ID of each path column before placing them
                col_first_ids: List[str] = []
                col_ends   = []
                max_y      = y

                for col_idx, (path, pid) in enumerate(valid):
                    col_cx   = xs[col_idx]
                    y_col    = y

                    # Track how many cells exist before this path
                    cells_before = len(self._cells)

                    y_after, ends = self._place(path, col_cx, y_col)
                    max_y    = max(max_y, y_after)

                    # Find first vertex cell in this column
                    first_col_id = str(cells_before + 2)
                    col_first_ids.append(first_col_id)

                    col_ends.extend(ends if ends else [])

                # Connect branch node to first cell of each path column
                for first_col_id in col_first_ids:
                    self._pending_edges.append((nid, first_col_id, ""))

                y = max_y
                prev_id  = None
                last_ids = col_ends
                continue

            # ── Expand subprocess children inline ─────────────────────────────
            if node.shape_type == "processcall" and node.sub_available and node.children:
                inner = [c for c in node.children if c.shape_type not in ("start", "stop")]
                inner = self._filter(inner)
                if inner:
                    y, ends = self._place(inner, cx, y)
                    if ends:
                        prev_id = ends[-1]
                        last_ids = ends
                    continue

            last_ids = [nid]

        return y, last_ids if last_ids else ([prev_id] if prev_id else [])

    # ── Cell helpers ──────────────────────────────────────────────────────────
    def _add_vertex(self, cell_id, label, x, y, w, h, style):
        cell = ET.Element("mxCell", {
            "id":     str(cell_id),
            "value":  label,
            "style":  style,
            "vertex": "1",
            "parent": "1",
        })
        ET.SubElement(cell, "mxGeometry", {
            "x": str(int(x)), "y": str(int(y)),
            "width": str(w), "height": str(h),
            "as": "geometry",
        })
        self._cells.append(cell)

    def _add_edge(self, edge_id, src_id, tgt_id, label=""):
        cell = ET.Element("mxCell", {
            "id":     str(edge_id),
            "value":  label,
            "style":  EDGE_STYLE,
            "edge":   "1",
            "source": str(src_id),
            "target": str(tgt_id),
            "parent": "1",
        })
        ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})
        self._cells.append(cell)

    def _add_edge_by_id(self, src_id: str, tgt_id: str, label=""):
        """Add edge to cells list using string IDs (for pending edges)."""
        edge_id = self._next_id()
        # Check if these IDs exist in our cells
        valid_src = any(c.get("id") == src_id for c in self._cells)
        valid_tgt = any(c.get("id") == tgt_id for c in self._cells)

        if valid_src and valid_tgt:
            cell = ET.Element("mxCell", {
                "id":     str(edge_id),
                "value":  label,
                "style":  EDGE_STYLE,
                "edge":   "1",
                "source": str(src_id),
                "target": str(tgt_id),
                "parent": "1",
            })
            ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})
            self._cells.append(cell)

    def _next_id(self) -> str:
        cid = str(self._cell_id)
        self._cell_id += 1
        return cid

    # ── XML writer ────────────────────────────────────────────────────────────
    def _write(self):
        mxfile  = ET.Element("mxfile", {"host": "app.diagrams.net", "version": "21.0.0"})
        diagram = ET.SubElement(mxfile, "diagram", {"name": "Flow", "id": "flow-1"})
        graph   = ET.SubElement(diagram, "mxGraphModel", {
            "dx": "1422", "dy": "762", "grid": "1", "gridSize": "10",
            "guides": "1", "tooltips": "1", "connect": "1", "arrows": "1",
            "fold": "1", "page": "1", "pageScale": "1",
            "pageWidth": "1169", "pageHeight": "827",
            "math": "0", "shadow": "0",
        })
        parent  = ET.SubElement(graph, "root")

        ET.SubElement(parent, "mxCell", {"id": "0"})
        ET.SubElement(parent, "mxCell", {"id": "1", "parent": "0"})

        for cell in self._cells:
            parent.append(cell)

        tree = ET.ElementTree(mxfile)
        ET.indent(tree, space="  ")
        with open(self.drawio_path, "wb") as f:
            tree.write(f, encoding="utf-8", xml_declaration=True)

    @staticmethod
    def _clean(text: str) -> str:
        if not text:
            return "?"
        text = text.replace("_", " ").replace(">", " > ").strip()
        return text[:60]