# builder/svg_flow_renderer.py
# ─────────────────────────────────────────────────────────────────────────────
#  Simplified logical flow diagram renderer — B&W, BFS layout.
#  Shows only: Connectors, Maps, Process Calls, Branches/Decisions, Process Routes.
#  Skips: Try/Catch, Set Properties, Messages, Flow Control, etc.
#  Works for ANY Boomi process — main + sub-processes + FWK.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
from copy import copy
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

# ═══════════════════════════════════════════════════════
#  SHAPE FILTER — only logical shapes shown in diagram
# ═══════════════════════════════════════════════════════
LOGICAL_SHAPES = {
    "start", "stop",
    "connectoraction",
    "processcall",
    "map",
    "branch", "decision", "businessrules",
    "processroute",
}

# ═══════════════════════════════════════════════════════
#  B&W COLOUR PALETTE
# ═══════════════════════════════════════════════════════
C = {
    "fill":       "#FFFFFF",
    "stroke":     "#000000",
    "stroke_sub": "#444444",
    "stroke_fwk": "#666666",
    "arrow":      "#000000",
    "title_bar":  "#000000",
    "bg":         "#FAFAFA",
    "text":       "#000000",
    "text_light": "#555555",
}


def _esc(text: str) -> str:
    """XML-escape a string for safe SVG text content."""
    return (text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


# ═══════════════════════════════════════════════════════
#  SVG PRIMITIVES
# ═══════════════════════════════════════════════════════

def arrow(x1, y1, x2, y2, color=C["arrow"], dash="") -> str:
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
            f'stroke="{color}" stroke-width="1.5" marker-end="url(#ah)"{da}/>')


def path_arrow(d: str, color=C["arrow"], dash="") -> str:
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<path d="{d}" fill="none" stroke="{color}" '
            f'stroke-width="1.5" marker-end="url(#ah)"{da}/>')


def edge_label(x, y, text, fill=C["text_light"]) -> str:
    return f'<text x="{x}" y="{y}" text-anchor="middle" class="ts" fill="{fill}">{_esc(text)}</text>'


def proc_box(x, y, w, h, lines: list, stroke=C["stroke"], note="", fill=C["fill"]) -> str:
    cx = x + w // 2
    cy = y + h // 2
    n = len(lines)
    lh = 15
    sy = cy - (n - 1) * lh / 2
    out = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" '
           f'fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')
    for i, line in enumerate(lines):
        out += (f'<text x="{cx}" y="{sy + i * lh}" text-anchor="middle" '
                f'dominant-baseline="central" class="th" fill="{C["text"]}">'
                f'{_esc(line)}</text>')
    if note:
        out += (f'<text x="{cx}" y="{y + h - 8}" text-anchor="middle" '
                f'class="ts" fill="{C["text_light"]}" opacity="0.7">{_esc(note)}</text>')
    return out


def pill(x, y, w, h, text, stroke=C["stroke"], fill=C["fill"]) -> str:
    cx, cy = x + w // 2, y + h // 2
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h // 2}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1"/>'
            f'<text x="{cx}" y="{cy}" text-anchor="middle" '
            f'dominant-baseline="central" class="th" fill="{C["text"]}">{_esc(text)}</text>')


def diamond(cx, cy, hw, hh, stroke=C["stroke"], label_text="", label_above=True, fill=C["fill"]) -> str:
    pts = f"{cx},{cy - hh} {cx + hw},{cy} {cx},{cy + hh} {cx - hw},{cy}"
    out = f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>'
    if label_text:
        ly = cy - hh - 8 if label_above else cy + hh + 14
        out += (f'<text x="{cx}" y="{ly}" text-anchor="middle" '
                f'class="ts" fill="{C["text_light"]}">{_esc(label_text)}</text>')
    return out


def section_box(x, y, w, h, stroke, label_text) -> str:
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" '
            f'fill="none" stroke="{stroke}" stroke-width="1.5" stroke-dasharray="7 4"/>'
            f'<text x="{x + 16}" y="{y + 18}" class="section-label" '
            f'fill="{stroke}">{_esc(label_text)}</text>')


# ═══════════════════════════════════════════════════════
#  PROCESS CLASSIFICATION
# ═══════════════════════════════════════════════════════

def classify_process(name: str) -> str:
    """Return 'main', 'fwk', or 'sub' based on the process name."""
    n = name.upper()
    if "(MAIN)" in n or "_MAIN_" in n:
        return "main"
    if "[FWK]" in n or "_FWK_" in n or n.startswith("FWK"):
        return "fwk"
    return "sub"


# ═══════════════════════════════════════════════════════
#  SHAPE FILTER — skip internal shapes, reconnect logical flow
# ═══════════════════════════════════════════════════════

def _filter_logical_shapes(shapes):
    """
    Filter shapes to only LOGICAL_SHAPES.
    Rebuild connections so arrows skip internal shapes and connect
    logical shapes directly.
    Returns list of filtered shape copies with updated to_shapes.
    """
    logical_names = {s.name for s in shapes if s.shape_type in LOGICAL_SHAPES}
    if not logical_names:
        return []

    shape_map = {s.name: s for s in shapes}

    # For each logical shape, find its next logical shape(s)
    new_connections = {}
    for s in shapes:
        if s.name not in logical_names:
            continue
        next_logical = _find_next_logical(s, shape_map, logical_names)
        if next_logical:
            new_connections[s.name] = next_logical

    # Build filtered shape list with updated to_shapes
    filtered = []
    for s in shapes:
        if s.name in logical_names:
            new_shape = copy(s)
            # Store original branch count before filtering
            if s.shape_type == "branch":
                new_shape._orig_branch_count = len(s.to_shapes)
            new_shape.to_shapes = new_connections.get(s.name, [])
            # Preserve branch display even if targets are filtered
            if s.shape_type == "branch" and not new_shape.to_shapes:
                new_shape.to_shapes = [{"toShape": "", "identifier": "", "text": ""}]
            filtered.append(new_shape)
    return filtered


def _find_next_logical(shape, shape_map, logical_names):
    """
    Follow the chain from shape until we hit another logical shape.
    Returns list of (toShape, label) tuples for next logical shapes.
    Labels are only kept if they are meaningful (not internal shape names).
    """
    visited = {shape.name}
    queue = [(shape, None)]  # (current_shape, label_so_far)
    results = []

    while queue:
        cur, cur_label = queue.pop(0)
        for dp in cur.to_shapes:
            target = dp["toShape"]
            if not target or target == "unset":
                continue
            if target in logical_names and target != shape.name:
                # Only keep label if it's meaningful (not an internal shape name)
                raw_label = dp.get("identifier", "") or dp.get("text", "")
                label = ""
                if raw_label and not raw_label.startswith("shape") and raw_label.lower() not in ("unset", ""):
                    label = raw_label
                results.append({"toShape": target, "identifier": label, "text": label})
            elif target not in visited and target in shape_map:
                visited.add(target)
                queue.append((shape_map[target], None))

    return results


# ═══════════════════════════════════════════════════════
#  BFS LAYOUT
# ═══════════════════════════════════════════════════════

def _bfs_layout(shapes, canvas_w, y0, max_cols):
    """
    BFS layout from start shape.
    Returns (pos: {name: (cx, cy)}, SH: section_height).
    """
    if not shapes:
        return {}, 80

    shape_by_name = {s.name: s for s in shapes}

    # Build connection map
    connections = {}
    for s in shapes:
        for dp in s.to_shapes:
            if dp["toShape"]:
                connections.setdefault(s.name, []).append(
                    (dp["toShape"], dp.get("identifier", "") or dp.get("text", "")))

    # BFS from start
    start = next((s for s in shapes if s.shape_type == "start"), shapes[0])
    col = {start.name: 0}
    queue = [start.name]
    while queue:
        cur = queue.pop(0)
        for to_name, _ in connections.get(cur, []):
            if to_name not in col and to_name in shape_by_name:
                col[to_name] = col[cur] + 1
                queue.append(to_name)

    # Assign unreached shapes to last column + 1
    max_col = max(col.values()) if col else 0
    for s in shapes:
        if s.name not in col:
            col[s.name] = max_col + 1

    # Column wrapping
    NODE_W = 140
    NODE_H = 42
    H_GAP = 25
    V_GAP = 55
    MARGIN = 40
    ROW_H = NODE_H + V_GAP

    cols = defaultdict(list)
    for name, c in col.items():
        row = c // max_cols
        col_in_row = c % max_cols
        cols[(row, col_in_row)].append(name)

    pos = {}
    for (row_idx, col_idx), names in sorted(cols.items()):
        for r_idx, name in enumerate(names):
            cx = MARGIN + col_idx * (NODE_W + H_GAP) + NODE_W // 2
            cy = y0 + 50 + row_idx * (ROW_H + 30) + r_idx * ROW_H + NODE_H // 2
            pos[name] = (cx, cy)

    if pos:
        max_cy = max(cy for _, cy in pos.values())
        SH = max(120, int(max_cy - y0 + 60))
    else:
        SH = 120

    return pos, SH, NODE_W, NODE_H


# ═══════════════════════════════════════════════════════
#  SVG DOCUMENT BUILDER
# ═══════════════════════════════════════════════════════

class SVGBuilder:
    def __init__(self, width: int = 1100):
        self.W = width

    def header(self, total_h: int, main_name: str, subtitle: str) -> str:
        W = self.W
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{total_h}"
     viewBox="0 0 {W} {total_h}" font-family="'Segoe UI', Arial, sans-serif">
<defs>
  <marker id="ah" viewBox="0 0 10 10" refX="8" refY="5"
          markerWidth="6" markerHeight="6" orient="auto-start-reverse">
    <path d="M2 1L8 5L2 9" fill="none" stroke="context-stroke"
          stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  </marker>
  <style>
    .th  {{ font-size:13px; font-weight:600; }}
    .ts  {{ font-size:11px; font-weight:400; }}
    .section-label {{ font-size:11px; font-weight:500; letter-spacing:.05em; }}
    .title    {{ font-size:17px; font-weight:700; }}
    .subtitle {{ font-size:12px; font-weight:400; }}
  </style>
</defs>
<rect width="{W}" height="{total_h}" fill="{C['bg']}"/>
<rect x="0" y="0" width="{W}" height="70" fill="{C['title_bar']}"/>
<text x="30" y="28" class="title" fill="white">{_esc(main_name)}</text>
<text x="30" y="52" class="subtitle" fill="#AAAAAA">{_esc(subtitle)}</text>"""

    def legend(self, y: int) -> str:
        W = self.W
        items = [
            (30,  C["stroke"],     "Main process"),
            (170, C["stroke_sub"], "Business sub-process"),
            (340, C["stroke_fwk"], "FWK framework sub-process"),
            (530, C["stroke"],     "Start / Stop / Gateway"),
        ]
        out = ""
        for lx, stroke, txt in items:
            out += (f'<rect x="{lx}" y="{y}" width="14" height="14" rx="3" '
                    f'fill="{C["fill"]}" stroke="{stroke}" stroke-width="1"/>'
                    f'<text x="{lx + 20}" y="{y + 10}" class="ts" '
                    f'fill="{C["text_light"]}">{txt}</text>')
        ax = W - 380
        out += (f'<line x1="{ax}" y1="{y + 7}" x2="{ax + 40}" y2="{y + 7}" '
                f'stroke="{C["arrow"]}" stroke-width="1.5" marker-end="url(#ah)"/>'
                f'<text x="{ax + 48}" y="{y + 10}" class="ts" fill="{C["text_light"]}">Success path</text>'
                f'<line x1="{ax + 150}" y1="{y + 7}" x2="{ax + 190}" y2="{y + 7}" '
                f'stroke="{C["arrow"]}" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#ah)"/>'
                f'<text x="{ax + 198}" y="{y + 10}" class="ts" fill="{C["text_light"]}">Failure / error path</text>'
                f'<line x1="{ax + 310}" y1="{y + 7}" x2="{ax + 350}" y2="{y + 7}" '
                f'stroke="{C["arrow"]}" stroke-width="1.5" marker-end="url(#ah)"/>'
                f'<text x="{ax + 358}" y="{y + 10}" class="ts" fill="{C["text_light"]}">Normal flow</text>')
        return out

    def footer(self, y: int, file_count: int, main_id: str) -> str:
        W = self.W
        return (f'<rect x="0" y="{y}" width="{W}" height="36" fill="#F0F0F0"/>'
                f'<text x="30" y="{y + 21}" class="ts" fill="{C["text_light"]}">'
                f'Generated from {file_count} Boomi XML export(s)</text>'
                f'<text x="{W - 30}" y="{y + 21}" text-anchor="end" '
                f'class="ts" fill="{C["text_light"]}">'
                f'Main componentId: {_esc(main_id)}</text>')


# ═══════════════════════════════════════════════════════
#  SECTION RENDERERS
# ═══════════════════════════════════════════════════════

def _get_sub_name(shape, sub_by_id: dict) -> str:
    """Get the actual sub-process name for a processcall shape."""
    sub_id = shape.config.get("sub_process_id", "")
    if sub_id and sub_id in sub_by_id:
        return sub_by_id[sub_id].name
    return shape.label or "Sub-process"


def _draw_shapes(shapes, pos, stroke, sub_by_id, parts):
    """Draw logical shapes at their BFS positions."""
    for s in shapes:
        if s.name not in pos:
            continue
        cx, cy = pos[s.name]
        stype = s.shape_type
        label_text = s.label or stype

        if stype == "start":
            parts.append(pill(cx - 40, cy - 21, 80, 42, "Start", stroke))
        elif stype in ("stop", "returndocuments"):
            lbl = s.label or "Stop"
            parts.append(pill(cx - 40, cy - 21, 80, 42, lbl[:20], stroke))
        elif stype in ("decision", "businessrules"):
            parts.append(diamond(cx, cy, 36, 26, stroke, label_text[:20]))
        elif stype == "branch":
            # Show original branch count from XML, not filtered count
            orig_count = getattr(s, '_orig_branch_count', max(1, len(s.to_shapes)))
            parts.append(diamond(cx, cy, 28, 22, stroke))
            parts.append(f'<text x="{cx}" y="{cy}" text-anchor="middle" '
                         f'dominant-baseline="central" class="th" fill="{C["text"]}">'
                         f'×{orig_count}</text>')
        elif stype == "processcall":
            sub_name = _get_sub_name(s, sub_by_id)
            sub_id = s.config.get("sub_process_id", "")
            cid_note = sub_id[:8] if sub_id else ""
            lbl = sub_name[:22] or "Sub-process"
            parts.append(proc_box(cx - 70, cy - 21, 140, 42, [lbl], stroke, cid_note))
        elif stype == "connectoraction":
            if s.connector:
                ct = s.connector.connector_type.upper()
                act = s.connector.action_type
                lbl = f"{ct} — {act}"
            else:
                lbl = label_text or "Connector"
            parts.append(proc_box(cx - 70, cy - 21, 140, 42, [lbl[:25]], stroke))
        elif stype == "map":
            parts.append(proc_box(cx - 70, cy - 21, 140, 42, [label_text[:22] or "Map"], stroke))
        elif stype == "processroute":
            parts.append(proc_box(cx - 70, cy - 21, 140, 42, ["Process Route"], stroke))
        else:
            parts.append(proc_box(cx - 70, cy - 21, 140, 42, [label_text[:22] or stype], stroke))


def _draw_arrows(shapes, pos, parts):
    """Draw arrows between connected logical shapes."""
    for s in shapes:
        if s.name not in pos:
            continue
        sx, sy = pos[s.name]
        for dp in s.to_shapes:
            target = dp["toShape"]
            if target not in pos:
                continue
            tx, ty = pos[target]
            edge_lbl = dp.get("identifier", "") or dp.get("text", "")

            lbl_lo = edge_lbl.lower()
            is_fail = any(k in lbl_lo for k in ("fail", "error", "catch", "exception"))
            dash = "4 3" if is_fail else ""

            if abs(tx - sx) > abs(ty - sy):
                parts.append(arrow(sx + 70, sy, tx - 70, ty, C["arrow"], dash))
            else:
                parts.append(arrow(sx, sy + 21, tx, ty - 21, C["arrow"], dash))

            if edge_lbl:
                mx = int((sx + tx) // 2)
                my = int((sy + ty) // 2 - 8)
                parts.append(edge_label(mx, my, edge_lbl, C["text_light"]))


def render_main(proc, y0: int, W: int, sub_by_id: dict) -> tuple:
    """
    Render the MAIN process section using BFS layout.
    Only shows logical shapes (connectors, maps, process calls, branches).
    Returns (svg_str, section_height).
    """
    filtered = _filter_logical_shapes(proc.shapes)
    if not filtered:
        SH = 80
        parts = [section_box(20, y0, W - 40, SH, C["stroke"], "MAIN PROCESS")]
        parts.append(f'<text x="{W // 2}" y="{y0 + 50}" text-anchor="middle" '
                     f'class="ts" fill="{C["text_light"]}">(No logical shapes)</text>')
        return "\n".join(parts), SH

    # Calculate max columns that fit in canvas
    NODE_W = 140
    H_GAP = 25
    MARGIN = 40
    usable_w = W - 40 - 2 * MARGIN
    max_cols = max(1, usable_w // (NODE_W + H_GAP))

    pos, SH, _, _ = _bfs_layout(filtered, W, y0, max_cols)

    parts = [section_box(20, y0, W - 40, SH, C["stroke"], "MAIN PROCESS")]

    _draw_shapes(filtered, pos, C["stroke"], sub_by_id, parts)
    _draw_arrows(filtered, pos, parts)

    return "\n".join(parts), SH


def render_sub_generic(proc, y0: int, W: int, stroke=C["stroke_sub"], title_prefix="SUB") -> tuple:
    """
    Generic renderer for sub-processes using BFS layout.
    Only shows logical shapes.
    Returns (svg_str, section_height).
    """
    filtered = _filter_logical_shapes(proc.shapes)
    if not filtered:
        SH = 80
        parts = [section_box(20, y0, W - 40, SH, stroke,
                             f"{title_prefix}: {proc.name}  ({proc.component_id[:8]})")]
        parts.append(f'<text x="{W // 2}" y="{y0 + 50}" text-anchor="middle" '
                     f'class="ts" fill="{C["text_light"]}">(No logical shapes)</text>')
        return "\n".join(parts), SH

    NODE_W = 140
    H_GAP = 25
    MARGIN = 40
    usable_w = W - 40 - 2 * MARGIN
    max_cols = max(1, usable_w // (NODE_W + H_GAP))

    pos, SH, _, _ = _bfs_layout(filtered, W, y0, max_cols)

    parts = [section_box(20, y0, W - 40, SH, stroke,
                         f"{title_prefix}: {proc.name}  ({proc.component_id[:8]})")]

    _draw_shapes(filtered, pos, stroke, {}, parts)
    _draw_arrows(filtered, pos, parts)

    return "\n".join(parts), SH


def render_fwk_route(proc, x0: int, y0: int, col_w: int) -> str:
    """
    Compact renderer for simple FWK route-based processes.
    """
    name = proc.name
    cid = proc.component_id[:8]
    parts = []

    NW = col_w - 20
    NH = 36

    parts.append(pill(x0 + 10, y0, 60, 32, "Start", C["stroke_fwk"]))
    parts.append(arrow(x0 + 70, y0 + 16, x0 + 90, y0 + 16, C["arrow"]))
    parts.append(proc_box(x0 + 92, y0, NW - 82, NH,
                          [name.split("]")[-1].strip()[:20]], C["stroke_fwk"], cid))

    route_y = y0 + 80
    parts.append(proc_box(x0 + 10, route_y, 80, 32, ["Process", "Route"], C["stroke_fwk"]))
    parts.append(path_arrow(
        f"M{x0 + 92 + NW - 82} {y0 + 18} L{x0 + col_w - 10} {y0 + 18} "
        f"L{x0 + col_w - 10} {route_y + 16} L{x0 + 90} {route_y + 16}",
        C["arrow"]))

    parts.append(path_arrow(f"M{x0 + 10} {route_y + 16} L{x0 + 10} {route_y + 70}", C["arrow"]))
    parts.append(pill(x0 - 20, route_y + 70, 70, 26, "Stop", C["stroke_fwk"]))
    parts.append(edge_label(x0 + 10, route_y + 50, "Success"))

    parts.append(path_arrow(f"M{x0 + 90} {route_y + 16} L{x0 + 90} {route_y + 70}", C["arrow"]))
    parts.append(pill(x0 + 55, route_y + 70, 70, 26, "Stop", C["stroke_fwk"]))
    parts.append(edge_label(x0 + 90, route_y + 50, "Default"))

    return "\n".join(parts)


# ═══════════════════════════════════════════════════════
#  MAIN BUILD FUNCTION
# ═══════════════════════════════════════════════════════

def build_svg(all_procs: list, width: int = 1100) -> str:
    """
    Build complete SVG from a list of ProcessData objects.
    """
    W = width
    PAD = 20

    # Build sub-process lookup by component_id
    sub_by_id = {p.component_id: p for p in all_procs}

    # Separate by type
    main_procs = [p for p in all_procs if classify_process(p.name) == "main"]
    sub_procs = [p for p in all_procs if classify_process(p.name) == "sub"]
    fwk_procs = [p for p in all_procs if classify_process(p.name) == "fwk"]

    # Sort: processes with more shapes first
    sub_procs.sort(key=lambda p: -len(p.shapes))
    fwk_procs.sort(key=lambda p: -len(p.shapes))

    sections = []
    cur_y = 115  # starts after title + legend

    # ── MAIN processes ──
    for proc in main_procs:
        svg_str, h = render_main(proc, cur_y, W, sub_by_id)
        sections.append(svg_str)
        cur_y += h + PAD

    # ── BUSINESS sub-processes ──
    for proc in sub_procs:
        svg_str, h = render_sub_generic(
            proc, cur_y, W, C["stroke_sub"], "SUB")
        sections.append(svg_str)
        cur_y += h + PAD

    # ── FWK processes: simple route-based in shared row, complex separate ──
    simple_fwk = [p for p in fwk_procs if len(p.shapes) <= 5]
    complex_fwk = [p for p in fwk_procs if len(p.shapes) > 5]

    if simple_fwk:
        col_w = max(200, (W - 40) // max(len(simple_fwk), 1))
        SH_FWK = 200
        parts = [section_box(20, cur_y, W - 40, SH_FWK, C["stroke_fwk"],
                             "FWK ROUTE-BASED SUB-PROCESSES")]
        for i, proc in enumerate(simple_fwk):
            x0 = 22 + i * col_w
            parts.append(render_fwk_route(proc, x0, cur_y + 30, col_w))
        sections.append("\n".join(parts))
        cur_y += SH_FWK + PAD

    for proc in complex_fwk:
        svg_str, h = render_sub_generic(
            proc, cur_y, W, C["stroke_fwk"], "FWK")
        sections.append(svg_str)
        cur_y += h + PAD

    # ── Footer ──
    main_id = main_procs[0].component_id if main_procs else ""
    file_count = len(all_procs)
    bld = SVGBuilder(width)
    footer = bld.footer(cur_y, file_count, main_id)
    sections.append(footer)
    total_h = cur_y + 36

    # ── Assemble ──
    main_name = main_procs[0].name if main_procs else "Boomi Integration Flow"
    folder = main_procs[0].folder_path if main_procs else ""
    subtitle = f"Flow diagram · {file_count} process(es)"
    if folder:
        subtitle = f"Flow diagram · {folder} · {file_count} process(es)"

    header = bld.header(total_h, main_name, subtitle)
    legend = bld.legend(85)

    return header + "\n" + legend + "\n" + "\n".join(sections) + "\n</svg>"


# ═══════════════════════════════════════════════════════
#  RENDERER CLASS (entry point for TDDBuilder)
# ═══════════════════════════════════════════════════════

class SVGFlowRenderer:
    """
    Entry point called by TDDBuilder._build_flow_diagram().
    Takes ProcessData objects directly (already parsed with x/y).
    """

    def __init__(self, doc=None, svg_path=None):
        self.doc = doc
        self.svg_path = svg_path

    def render(self, nodes=None) -> bool:
        """
        Compatibility shim — returns False.
        Use render_from_procs() instead.
        """
        return False

    def render_from_procs(self, all_procs: list) -> bool:
        """
        Render SVG from a list of ProcessData objects.
        Returns True on success.
        """
        if not all_procs:
            return False
        if not self.svg_path:
            return False

        try:
            svg = build_svg(all_procs)
            with open(self.svg_path, "w", encoding="utf-8") as f:
                f.write(svg)
            print(f"    Editable SVG saved: {self.svg_path}")
            return True
        except Exception as e:
            import traceback
            print(f"    SVGFlowRenderer error: {e}")
            traceback.print_exc()
            return False
