# ─────────────────────────────────────────────────────────────────────────────
#  builder/flow_renderer.py  — RECURSIVE renderer
#
#  Renders a FlowNode tree into Word at ANY depth:
#    Main → Sub → Sub-Sub → Sub-Sub-Sub ...
#  Each level is visually indented with a coloured left border.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
from typing import List, TYPE_CHECKING
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from builder.flow_graph import FlowNode
from builder.styles import hex_to_rgb, FONT_NAME

PAGE_WIDTH_DXA  = int(6.5 * 1440)   # usable page width
INDENT_DXA      = int(0.25 * 1440)  # indent per nesting level
ARROW_COLOR     = "888888"
MISSING_BG      = "E67E22"          # orange  — sub XML not provided
FWK_BG          = "1A7A8C"          # teal    — [FWK]_ framework shapes

SHAPE_COLORS = {
    "start":              ("1B3A6B", "FFFFFF"),
    "stop":               ("1B3A6B", "FFFFFF"),
    "connectoraction":    ("1F5C99", "FFFFFF"),
    "documentproperties": ("2C7BB6", "FFFFFF"),
    "message":            ("2C7BB6", "FFFFFF"),
    "catcherrors":        ("8B0000", "FFFFFF"),
    "branch":             ("6A1A8C", "FFFFFF"),
    "businessrules":      ("1A7A4A", "FFFFFF"),
    "decision":           ("1A7A4A", "FFFFFF"),
    "processcall":        ("D35400", "FFFFFF"),
    "dataprocess":        ("2980B9", "FFFFFF"),
    "flowcontrol":        ("2980B9", "FFFFFF"),
    "map":                ("16A085", "FFFFFF"),
    "route":              ("7F8C8D", "FFFFFF"),
    "notify":             ("2C7BB6", "FFFFFF"),
    "default":            ("4472C4", "FFFFFF"),
}


class FlowRenderer:

    def __init__(self, doc: Document):
        self.doc = doc

    def render(self, nodes: List[FlowNode], depth: int = 0):
        """
        Recursively render a list of FlowNodes at the given nesting depth.
        depth=0 → main process, depth=1 → sub-process, depth=2 → sub-sub etc.
        """
        for i, node in enumerate(nodes):
            self._render_node(node, depth)
            if i < len(nodes) - 1:
                self._render_arrow(depth)

    # ── Node dispatcher ───────────────────────────────────────────────────────
    def _render_node(self, node: FlowNode, depth: int):
        if node.shape_type in ("start", "stop"):
            self._render_box(node, depth)

        elif node.is_subprocess:
            self._render_subprocess(node, depth)

        elif node.is_branch and node.branches:
            self._render_branch(node, depth)

        else:
            self._render_box(node, depth)

    # ── Plain coloured box ────────────────────────────────────────────────────
    def _render_box(self, node: FlowNode, depth: int):
        bg, fg = self._colors(node)
        label  = node.label
        width  = max(PAGE_WIDTH_DXA - depth * INDENT_DXA, int(2 * 1440))

        tbl  = self.doc.add_table(rows=1, cols=1)
        tbl.style = "Table Grid"
        cell = tbl.rows[0].cells[0]
        self._shade(cell, bg)
        self._width(cell, width)
        self._margins(cell)

        p   = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        # Small type label above main label
        type_label = self._type_label(node)
        if type_label:
            run = p.add_run(type_label + "\n")
            run.font.size      = Pt(7)
            run.font.name      = FONT_NAME
            run.font.color.rgb = RGBColor(*hex_to_rgb(self._lighten(fg)))
        run = p.add_run(label)
        run.bold           = True
        run.font.size      = Pt(9)
        run.font.name      = FONT_NAME
        run.font.color.rgb = RGBColor(*hex_to_rgb(fg))
        self.doc.add_paragraph()

    # ── Sub-process box + recursive expansion ────────────────────────────────
    def _render_subprocess(self, node: FlowNode, depth: int):
        # Determine colour
        label = node.label
        is_fwk = label.startswith("[FWK]") or label.startswith("[FWK_")
        if is_fwk:
            bg, fg = FWK_BG, "FFFFFF"
            prefix = "▶  "
        elif not node.sub_available:
            bg, fg = MISSING_BG, "FFFFFF"
            prefix = "⚠  "
        else:
            bg, fg = SHAPE_COLORS["processcall"]
            prefix = "▶  "

        width = max(PAGE_WIDTH_DXA - depth * INDENT_DXA, int(2 * 1440))

        # Header box
        tbl  = self.doc.add_table(rows=1, cols=1)
        tbl.style = "Table Grid"
        cell = tbl.rows[0].cells[0]
        self._shade(cell, bg)
        self._width(cell, width)
        self._margins(cell)

        p   = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run("SUB-PROCESS\n")
        run.font.size      = Pt(7)
        run.font.name      = FONT_NAME
        run.font.color.rgb = RGBColor(*hex_to_rgb(self._lighten(fg)))
        run2 = p.add_run(prefix + label)
        run2.bold           = True
        run2.font.size      = Pt(9)
        run2.font.name      = FONT_NAME
        run2.font.color.rgb = RGBColor(*hex_to_rgb(fg))

        if not node.sub_available and not label.startswith("[FWK]") and not label.startswith("[FWK_"):
            run3 = p.add_run("\n(XML not provided — add to inputs/xmls/ to expand)")
            run3.font.size      = Pt(7)
            run3.font.name      = FONT_NAME
            run3.font.color.rgb = RGBColor(*hex_to_rgb("FFFFFF"))

        self.doc.add_paragraph()

        # ── Recursively render children at depth+1 ────────────────────────
        if node.sub_available and node.children:
            # Filter start/stop from sub display for cleanliness
            inner = [c for c in node.children if c.shape_type not in ("start","stop")]
            if inner:
                self.render(inner, depth + 1)

    # ── Branch / Try-Catch / Decision ────────────────────────────────────────
    def _render_branch(self, node: FlowNode, depth: int):
        bg, fg = self._colors(node)
        width  = max(PAGE_WIDTH_DXA - depth * INDENT_DXA, int(2 * 1440))

        # Branch header box
        tbl  = self.doc.add_table(rows=1, cols=1)
        tbl.style = "Table Grid"
        cell = tbl.rows[0].cells[0]
        self._shade(cell, bg)
        self._width(cell, width)
        self._margins(cell)
        p   = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(self._type_label(node) + "\n")
        run.font.size      = Pt(7)
        run.font.name      = FONT_NAME
        run.font.color.rgb = RGBColor(*hex_to_rgb(self._lighten(fg)))
        run2 = p.add_run(node.label)
        run2.bold           = True
        run2.font.size      = Pt(9)
        run2.font.name      = FONT_NAME
        run2.font.color.rgb = RGBColor(*hex_to_rgb(fg))
        self.doc.add_paragraph()

        # Each branch path rendered fully recursively
        for path_nodes, path_id in zip(node.branches, node.branch_ids):
            if not path_nodes:
                continue

            # Path label
            pl = self.doc.add_paragraph()
            pl.paragraph_format.left_indent = (depth + 1) * INDENT_DXA
            run = pl.add_run(f"  ── {path_id} ──" if path_id else f"  ── Path ──")
            run.bold           = True
            run.font.size      = Pt(8)
            run.font.name      = FONT_NAME
            run.font.color.rgb = RGBColor(*hex_to_rgb(bg))

            # Recurse into this path at depth+1
            self.render(path_nodes, depth + 1)

    # ── Arrow ─────────────────────────────────────────────────────────────────
    def _render_arrow(self, depth: int = 0):
        p   = self.doc.add_paragraph("↓")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.left_indent = depth * INDENT_DXA
        if p.runs:
            p.runs[0].font.size      = Pt(11)
            p.runs[0].font.color.rgb = RGBColor(*hex_to_rgb(ARROW_COLOR))

    # ── Colour helpers ────────────────────────────────────────────────────────
    def _colors(self, node: FlowNode):
        return SHAPE_COLORS.get(node.shape_type, SHAPE_COLORS["default"])

    def _lighten(self, hex_fg: str) -> str:
        """Return a slightly transparent version of fg for the type label."""
        return "CCCCCC" if hex_fg == "FFFFFF" else "777777"

    def _type_label(self, node: FlowNode) -> str:
        labels = {
            "start":              "TRIGGER / START",
            "stop":               "STOP",
            "connectoraction":    "CONNECTOR",
            "documentproperties": "SET PROPERTIES",
            "message":            "MESSAGE",
            "catcherrors":        "TRY / CATCH",
            "branch":             "BRANCH",
            "businessrules":      "BUSINESS RULES",
            "decision":           "DECISION",
            "processcall":        "SUB-PROCESS",
            "dataprocess":        "DATA PROCESS",
            "flowcontrol":        "FLOW CONTROL",
            "map":                "MAP",
        }
        return labels.get(node.shape_type, node.shape_type.upper())

    # ── Cell XML helpers ──────────────────────────────────────────────────────
    def _shade(self, cell, hex_color: str):
        tc   = cell._tc
        tcPr = tc.get_or_add_tcPr()
        shd  = OxmlElement("w:shd")
        shd.set(qn("w:val"),   "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"),  hex_color.upper())
        # Remove existing shd if any
        for old in tcPr.findall(qn("w:shd")):
            tcPr.remove(old)
        tcPr.append(shd)

    def _width(self, cell, width_dxa: int):
        tc   = cell._tc
        tcPr = tc.get_or_add_tcPr()
        tcW  = OxmlElement("w:tcW")
        tcW.set(qn("w:w"),    str(width_dxa))
        tcW.set(qn("w:type"), "dxa")
        for old in tcPr.findall(qn("w:tcW")):
            tcPr.remove(old)
        tcPr.append(tcW)

    def _margins(self, cell, pts: int = 4):
        tc    = cell._tc
        tcPr  = tc.get_or_add_tcPr()
        tcMar = OxmlElement("w:tcMar")
        dxa   = str(int(pts * 20))
        for side in ("top", "left", "bottom", "right"):
            m = OxmlElement(f"w:{side}")
            m.set(qn("w:w"),    dxa)
            m.set(qn("w:type"), "dxa")
            tcMar.append(m)
        for old in tcPr.findall(qn("w:tcMar")):
            tcPr.remove(old)
        tcPr.append(tcMar)
