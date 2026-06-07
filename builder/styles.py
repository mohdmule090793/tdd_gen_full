# ─────────────────────────────────────────────────────────────────────────────
#  builder/styles.py  —  Shared style helpers for python-docx document building
# ─────────────────────────────────────────────────────────────────────────────
from docx import Document
from docx.shared import Pt, RGBColor, Inches, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import re
from config.settings import COLORS, FONT_NAME


def hex_to_rgb(hex_str: str):
    h = hex_str.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def set_cell_shading(cell, fill_hex: str):
    """Apply background shading to a table cell."""
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd  = OxmlElement("w:shd")
    shd.set(qn("w:val"),   "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"),  fill_hex)
    tcPr.append(shd)


def set_cell_border(cell, **kwargs):
    """Set borders on a table cell."""
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for edge, style in kwargs.items():
        border = OxmlElement(f"w:{edge}")
        border.set(qn("w:val"),   style.get("val",   "single"))
        border.set(qn("w:sz"),    str(style.get("sz", 4)))
        border.set(qn("w:space"), "0")
        border.set(qn("w:color"), style.get("color", "9DC3E6"))
        tcBorders.append(border)
    tcPr.append(tcBorders)


def add_all_borders(cell, color: str = "9DC3E6", sz: int = 4):
    """Add thin border to all sides of a cell."""
    style = {"val": "single", "sz": sz, "color": color}
    set_cell_border(cell, top=style, bottom=style, left=style, right=style)


def set_cell_margins(cell, top=80, bottom=80, left=120, right=120):
    """Set cell internal margins (in twentieths of a point)."""
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    mar  = OxmlElement("w:tcMar")
    for side, val in [("top",top),("bottom",bottom),("left",left),("right",right)]:
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"),    str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tcPr.append(mar)


def set_col_width(cell, width_dxa: int):
    """Set column width on a cell."""
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcW  = OxmlElement("w:tcW")
    tcW.set(qn("w:w"),    str(width_dxa))
    tcW.set(qn("w:type"), "dxa")
    tcPr.append(tcW)


def set_vertical_align(cell, align: str = "center"):
    """Set vertical alignment: top, center, bottom."""
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    vAlign = OxmlElement("w:vAlign")
    vAlign.set(qn("w:val"), align)
    tcPr.append(vAlign)


def header_cell(cell, text: str, bg: str = None, font_size: int = 10,
                color: str = "FFFFFF", bold: bool = True, width_dxa: int = None):
    """Style a cell as a table header."""
    bg = bg or COLORS["blue_dark"]
    set_cell_shading(cell, bg)
    add_all_borders(cell)
    set_cell_margins(cell)
    if width_dxa:
        set_col_width(cell, width_dxa)
    set_vertical_align(cell, "center")
    para = cell.paragraphs[0]
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.clear()
    run = para.add_run(text)
    run.bold      = bold
    run.font.name = FONT_NAME
    run.font.size = Pt(font_size)
    run.font.color.rgb = RGBColor(*hex_to_rgb(color))


def data_cell(cell, text: str, bg: str = None, font_size: int = 10,
              color: str = "1A1A1A", bold: bool = False,
              align: str = "left", width_dxa: int = None):
    """Style a cell as a data cell."""
    bg = bg or COLORS["white"]
    set_cell_shading(cell, bg)
    add_all_borders(cell)
    set_cell_margins(cell)
    if width_dxa:
        set_col_width(cell, width_dxa)
    set_vertical_align(cell, "center")
    para = cell.paragraphs[0]
    if align == "center":
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align == "right":
        para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    else:
        para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    para.clear()
    run = para.add_run(str(text))
    run.bold      = bold
    run.font.name = FONT_NAME
    run.font.size = Pt(font_size)
    run.font.color.rgb = RGBColor(*hex_to_rgb(color))


def set_paragraph_style(para, heading_level: int = 0, color: str = None,
                         font_size: int = 12, bold: bool = False):
    """Apply style to an existing paragraph run."""
    if not para.runs:
        return
    c = color or COLORS["blue_dark"]
    for run in para.runs:
        run.font.name  = FONT_NAME
        run.font.size  = Pt(font_size)
        run.bold       = bold
        run.font.color.rgb = RGBColor(*hex_to_rgb(c))


def add_paragraph(doc_or_parent, text: str, style: str = "Normal",
                  bold: bool = False, font_size: int = 10,
                  color: str = "1A1A1A", space_after: int = 6) -> object:
    """Add a paragraph with consistent styling."""
    para = doc_or_parent.add_paragraph(style=style)
    para.paragraph_format.space_after = Pt(space_after)
    run  = para.add_run(text)
    run.bold       = bold
    run.font.name  = FONT_NAME
    run.font.size  = Pt(font_size)
    run.font.color.rgb = RGBColor(*hex_to_rgb(color))
    return para


def add_heading(doc, text: str, level: int = 1) -> object:
    """Add a heading with branded color."""
    para = doc.add_heading(text, level=level)
    color_map = {
        1: COLORS["blue_dark"],
        2: COLORS["blue_med"],
        3: COLORS["teal_header"],
    }
    c = color_map.get(level, COLORS["blue_dark"])
    for run in para.runs:
        run.font.name  = FONT_NAME
        run.font.color.rgb = RGBColor(*hex_to_rgb(c))
    return para


def add_bullet(doc, text: str, level: int = 0) -> object:
    """Add a bullet list item."""
    style = "List Bullet" if level == 0 else f"List Bullet {level+1}"
    try:
        para = doc.add_paragraph(text, style=style)
    except:
        para = doc.add_paragraph(style="Normal")
        para.paragraph_format.left_indent = Inches(0.5 * (level + 1))
        run = para.add_run(f"\u2022  {text}")
        run.font.name = FONT_NAME
        run.font.size = Pt(10)
    para.paragraph_format.space_after = Pt(4)
    return para


def add_numbered(doc, text: str, level: int = 0) -> object:
    """Add a numbered list item."""
    try:
        para = doc.add_paragraph(text, style="List Number")
    except:
        para = add_paragraph(doc, text)
    para.paragraph_format.space_after = Pt(4)
    return para


def add_code_block(doc, text: str) -> object:
    """Add a code/monospace block."""
    para = doc.add_paragraph()
    para.paragraph_format.left_indent  = Inches(0.3)
    para.paragraph_format.space_after  = Pt(4)
    # Light grey background via shading
    pPr = para._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"),   "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"),  "F5F5F5")
    pPr.append(shd)
    run = para.add_run(text)
    run.font.name = "Courier New"
    run.font.size = Pt(8.5)
    return para


def add_page_break(doc):
    """Insert a page break."""
    doc.add_page_break()


def setup_document(doc: Document) -> Document:
    """Configure page layout and default styles."""
    from docx.oxml import OxmlElement
    section = doc.sections[0]
    section.page_width  = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin    = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    section.left_margin   = Inches(1.0)
    section.right_margin  = Inches(0.7)

    # Default font
    style = doc.styles["Normal"]
    style.font.name = FONT_NAME
    style.font.size = Pt(10)

    return doc
