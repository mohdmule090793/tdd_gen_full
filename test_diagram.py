import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from parser.xml_parser import BoomiXMLParser
from parser.process_linker import ProcessLinker
import glob, io
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from builder.styles import add_heading, add_paragraph, setup_document, hex_to_rgb, FONT_NAME, COLORS
from builder.tables import build_revision_table, build_references_table
from datetime import date
import os

# ── Simple Flow Node for diagram ──────────────────────────────────────────
class DiagramNode:
    def __init__(self, label, shape_type, depth=0, branch_label='', children=None, branches=None):
        self.label = label
        self.shape_type = shape_type
        self.depth = depth
        self.branch_label = branch_label
        self.children = children or []
        self.branches = branches or []  # list of (label, [nodes])
        self.is_branch = shape_type in ('branch', 'catcherrors', 'decision', 'businessrules', 'processroute')

# ── Build diagram tree from hierarchy ──────────────────────────────────────
def build_diagram(hierarchy, max_depth=2):
    """Walk hierarchy and build a clean diagram node tree."""
    main = hierarchy.main_process

    def walk_shape(shape_name, shape_map, depth, visited, out, shared_visited=None):
        """Walk a shape and build diagram nodes."""
        if shared_visited is None:
            shared_visited = set()
        if shape_name in shared_visited or shape_name == 'unset' or not shape_name:
            return
        if shape_name in visited and depth > 0:
            return

        # Use shared visited for sub-process and branch paths
        if depth > 0:
            if shape_name in shared_visited:
                return
            shared_visited.add(shape_name)

        visited.add(shape_name)
        shape = shape_map.get(shape_name)
        if not shape:
            return

        stype = shape.shape_type

        # Skip minor steps
        if stype in ('documentproperties', 'message', 'notify', 'returndocuments', 'exception', 'flowcontrol', 'stop'):
            for nxt in shape.to_shapes:
                walk_shape(nxt['toShape'], shape_map, depth, visited, out, shared_visited)
            return

        # Branch
        if stype == 'branch':
            paths = []
            path_labels = []
            for path in shape.to_shapes:
                path_nodes = []
                path_visited = set(visited)
                walk_shape(path['toShape'], shape_map, depth + 1, path_visited, path_nodes, shared_visited)
                paths.append(path_nodes)
                path_labels.append(path.get('identifier', '') or str(len(paths)))
            node = DiagramNode(label=shape.label or 'Branch', shape_type='branch', depth=depth, branches=list(zip(path_labels, paths)))
            out.append(node)
            return

        # Try/Catch
        if stype == 'catcherrors':
            success_nodes = []
            error_nodes = []
            for path in shape.to_shapes:
                path_nodes = []
                path_visited = set(visited)
                walk_shape(path['toShape'], shape_map, depth + 1, path_visited, path_nodes, shared_visited)
                ident = path.get('identifier', '')
                if ident == 'error':
                    error_nodes = path_nodes
                else:
                    success_nodes = path_nodes
            success_summary = _summarize_nodes(success_nodes)
            error_summary = _summarize_nodes(error_nodes)
            node = DiagramNode(label='Error Handling', shape_type='catcherrors', depth=depth, branches=[('success', success_summary), ('error', error_summary)])
            out.append(node)
            return

        # Process Route
        if stype == 'processroute':
            paths = []
            path_labels = []
            for path in shape.to_shapes:
                path_nodes = []
                path_visited = set(visited)
                walk_shape(path['toShape'], shape_map, depth + 1, path_visited, path_nodes, shared_visited)
                paths.append(path_nodes)
                path_labels.append(path.get('identifier', '') or str(len(paths)))
            node = DiagramNode(label='Process Route', shape_type='processroute', depth=depth, branches=list(zip(path_labels, paths)))
            out.append(node)
            return

        # Decision
        if stype in ('decision', 'businessrules'):
            paths = []
            path_labels = []
            for path in shape.to_shapes:
                path_nodes = []
                path_visited = set(visited)
                walk_shape(path['toShape'], shape_map, depth + 1, path_visited, path_nodes, shared_visited)
                paths.append(path_nodes)
                path_labels.append(path.get('identifier', '') or str(len(paths)))
            node = DiagramNode(label=shape.label or 'Decision', shape_type=stype, depth=depth, branches=list(zip(path_labels, paths)))
            out.append(node)
            return

        # Sub-process call
        if stype == 'processcall':
            sub_id = shape.config.get('sub_process_id', '')
            sub_proc = hierarchy.sub_by_id.get(sub_id) if hasattr(hierarchy, 'sub_by_id') else None
            known = getattr(hierarchy, 'known_sub_names', {})
            sub_name = known.get(sub_id, sub_id[:16]) if sub_id else 'Sub-process'
            if len(sub_name) > 45:
                sub_name = sub_name[:43] + '..'

            node = DiagramNode(label=sub_name, shape_type='processcall', depth=depth)

            if sub_proc:
                sub_map = {s.name: s for s in sub_proc.shapes}
                sub_start = next((s for s in sub_proc.shapes if s.shape_type == 'start'), None)
                if sub_start:
                    inner = []
                    inner_visited = set()
                    walk_shape(sub_start.name, sub_map, depth + 1, inner_visited, inner, shared_visited)
                    node.children = inner

            out.append(node)
            for nxt in shape.to_shapes:
                walk_shape(nxt['toShape'], shape_map, depth, visited, out, shared_visited)
            return

        # Connector
        if stype == 'connectoraction':
            if shape.connector:
                ct = shape.connector.connector_type.upper()
                act = shape.connector.action_type
                lbl = ct + ' -- ' + act
            else:
                lbl = shape.label or 'Connector'
            node = DiagramNode(label=lbl, shape_type='connectoraction', depth=depth)
            out.append(node)
            for nxt in shape.to_shapes:
                walk_shape(nxt['toShape'], shape_map, depth, visited, out, shared_visited)
            return

        # Map
        if stype == 'map':
            node = DiagramNode(label='Map', shape_type='map', depth=depth)
            out.append(node)
            for nxt in shape.to_shapes:
                walk_shape(nxt['toShape'], shape_map, depth, visited, out, shared_visited)
            return

        # Trading Partner
        if stype == 'tradingpartneraction':
            node = DiagramNode(label='Trading Partner', shape_type='tradingpartneraction', depth=depth)
            out.append(node)
            for nxt in shape.to_shapes:
                walk_shape(nxt['toShape'], shape_map, depth, visited, out, shared_visited)
            return

        # Everything else
        label = shape.label or stype.title()
        node = DiagramNode(label=label, shape_type=stype, depth=depth)
        out.append(node)
        for nxt in shape.to_shapes:
            walk_shape(nxt['toShape'], shape_map, depth, visited, out, shared_visited)

    def _summarize_nodes(nodes):
        """Summarize a list of nodes into a short text for collapsed display."""
        if not nodes:
            return []
        summaries = []
        for n in nodes:
            lbl = n.label or n.shape_type
            if len(lbl) > 35:
                lbl = lbl[:33] + '..'
            summaries.append(DiagramNode(label=lbl, shape_type=n.shape_type, depth=n.depth + 1))
            # Collapse nested
            if n.children:
                inner = _summarize_nodes(n.children)
                summaries[-1].children = inner
            if n.branches:
                new_brs = []
                for bl, bn in n.branches:
                    new_brs.append((bl, _summarize_nodes(bn)))
                summaries[-1].branches = new_brs
        return summaries

    shape_map = {s.name: s for s in main.shapes}
    start = next((s for s in main.shapes if s.shape_type == 'start'), None)
    nodes = []
    if start:
        shared_vis = set()
        walk_shape(start.name, shape_map, 0, set(), nodes, shared_vis)
    return nodes


# ── Render diagram with matplotlib ─────────────────────────────────────────
def render_diagram(nodes, doc, svg_path=None):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        import matplotlib.patches as mpatches
        import textwrap
    except ImportError:
        print('matplotlib not available')
        return False

    # Layout constants
    NW = 2.6
    NH = 0.55
    GAP_V = 0.28
    GAP_H = 0.6
    DIA_H = 0.7
    FSIZE = 6.5
    WRAP = 40
    MAX_LEN = 50

    items = []
    arrows = []

def place(node_list, cx, y, depth):
    nonlocal items, arrows, prev_bottom, NH, DIA_H, GAP_V, NW
        for node in node_list:
            is_dia = node.shape_type in ('decision', 'businessrules')
            half_h = DIA_H if is_dia else NH / 2

            item = type('I', (), {'cx': cx, 'cy': y + half_h, 'node': node})()
            items.append(item)

            if prev_bottom:
                arrows.append(type('A', (), {'x1': prev_bottom[0], 'y1': prev_bottom[1], 'x2': cx, 'y2': y})())
            prev_bottom = (cx, y + half_h * 2)
            y += half_h * 2 + GAP_V

            if depth == 0 and node.shape_type == 'processcall' and node.children:
                inner = [c for c in node.children if c.shape_type not in ('start',)]
                if inner:
                    arrows.append(type('A', (), {'x1': cx, 'y1': item.cy + half_h, 'x2': cx, 'y2': y})())
                    y = place(inner, cx, y, depth + 1)
                    if items:
                        last = items[-1]
                        lh = DIA_H if last.node.shape_type in ('decision', 'businessrules') else NH / 2
                        prev_bottom = (cx, last.cy + lh)
                    continue

            if node.branches:
                n_cols = len(node.branches)
                total_w = n_cols * NW + (n_cols - 1) * GAP_H
                xs = [cx - total_w / 2 + i * (NW + GAP_H) + NW / 2 for i in range(n_cols)]

                path_heights = []
                for col_idx, (bl, path) in enumerate(node.branches):
                    col_cx = xs[col_idx]
                    arrows.append(type('A', (), {'x1': cx, 'y1': item.cy + half_h, 'x2': col_cx, 'y2': y, 'label': str(bl)})())
                    y_before = y
                    y_after = place(path, col_cx, y, depth + 1)
                    path_heights.append(y_after - y_before)

                max_h = max(path_heights) if path_heights else 0
                y += max_h
                if max_h > 0:
                    col_heights = list(zip(xs, path_heights))
                    last_col = sorted([(h, x) for x, h in col_heights if h == max_h])[0][1] if any(h == max_h for h in path_heights) else cx
                    matching = [it for it in items if abs(it.cx - last_col) < 0.01]
                    if matching:
                        last = matching[-1]
                        lh = DIA_H if last.node.shape_type in ('decision', 'businessrules') else NH / 2
                        prev_bottom = (cx, last.cy + lh)
                    else:
                        prev_bottom = (cx, y)
                else:
                    prev_bottom = (cx, y)
                continue

        return y

    def wrap(text):
        if not text:
            return ''
        text = str(text).replace('_', ' ').replace('-', ' ').strip()
        if len(text) > MAX_LEN:
            text = text[:MAX_LEN - 1] + '..'
        lines = textwrap.wrap(text, width=WRAP)
        return '\n'.join(lines[:2])

    y_end = place(nodes, 0.0, 0.0, 0)

    # Calculate extents
    xs = [it.cx for it in items]
    ys = [it.cy for it in items]
    x_min = min(xs) - NW / 2 - 0.5
    x_max = max(xs) + NW / 2 + 0.5
    y_min = min(ys) - DIA_H - 0.5
    y_max = max(ys) + DIA_H + 0.5

    fig_w = 6.5
    fig_h = min(max(4.0, y_max - y_min), 9.5)

    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=110)
    ax.set_xlim(x_min, x_max)
    ax.set_ylim(y_max, y_min)
    ax.axis('off')

    # Draw arrows
    for arr in arrows:
        if abs(arr.x1 - arr.x2) < 0.01 and abs(arr.y1 - arr.y2) < 0.01:
            continue
        ax.annotate('', xy=(arr.x2, arr.y2), xytext=(arr.x1, arr.y1),
                    arrowprops=dict(arrowstyle='-|>', color='black', lw=1.0, mutation_scale=12), zorder=1)
        if hasattr(arr, 'label') and arr.label:
            mx = (arr.x1 + arr.x2) / 2
            my = (arr.y1 + arr.y2) / 2
            ax.text(mx + 0.08, my, str(arr.label), fontsize=FSIZE - 1, color='#333333', ha='left', va='center', style='italic')

    # Draw nodes
    for item in items:
        node = item.node
        cx, cy = item.cx, item.cy
        stype = node.shape_type
        label = wrap(node.label or stype.upper())

        is_dia = stype in ('decision', 'businessrules')

        if is_dia:
            hw = NW / 2 * 1.05
            hh = DIA_H
            poly = plt.Polygon([[cx, cy - hh], [cx + hw, cy], [cx, cy + hh], [cx - hw, cy]],
                               closed=True, linewidth=1.2, edgecolor='black', facecolor='white', zorder=2)
            ax.add_patch(poly)
            ax.text(cx, cy, label, ha='center', va='center', fontsize=FSIZE - 0.5, zorder=3, multialignment='center')
        elif stype in ('start',):
            patch = mpatches.FancyBboxPatch((cx - NW / 2, cy - NH / 2), NW, NH, boxstyle='round,pad=0.12',
                                             linewidth=1.2, edgecolor='black', facecolor='white', zorder=2)
            ax.add_patch(patch)
            ax.text(cx, cy, label, ha='center', va='center', fontsize=FSIZE, fontweight='bold', zorder=3, multialignment='center')
        elif stype == 'processcall':
            outer = mpatches.FancyBboxPatch((cx - NW / 2, cy - NH / 2), NW, NH, boxstyle='square,pad=0',
                                            linewidth=1.2, edgecolor='black', facecolor='white', zorder=2)
            ax.add_patch(outer)
            pad = 0.08
            inner = mpatches.FancyBboxPatch((cx - NW / 2 + pad, cy - NH / 2 + pad), NW - 2 * pad, NH - 2 * pad,
                                            boxstyle='square,pad=0', linewidth=0.7, edgecolor='black', facecolor='white', zorder=2)
            ax.add_patch(inner)
            ax.text(cx, cy, label, ha='center', va='center', fontsize=FSIZE, zorder=3, multialignment='center')
        elif stype == 'catcherrors':
            skew = 0.15
            trap = plt.Polygon([[cx - NW / 2 + skew, cy - NH / 2], [cx + NW / 2 + skew, cy - NH / 2],
                                [cx + NW / 2 - skew, cy + NH / 2], [cx - NW / 2 - skew, cy + NH / 2]],
                               closed=True, linewidth=1.2, edgecolor='black', facecolor='white', zorder=2)
            ax.add_patch(trap)
            ax.text(cx, cy, label, ha='center', va='center', fontsize=FSIZE, zorder=3, multialignment='center')
        else:
            patch = mpatches.FancyBboxPatch((cx - NW / 2, cy - NH / 2), NW, NH, boxstyle='square,pad=0',
                                             linewidth=1.2, edgecolor='black', facecolor='white', zorder=2)
            ax.add_patch(patch)
            ax.text(cx, cy, label, ha='center', va='center', fontsize=FSIZE, zorder=3, multialignment='center')

    fig.tight_layout(pad=0.2)

    # Embed in doc
    buf = io.BytesIO()
    fig.savefig(buf, format='png', bbox_inches='tight', dpi=120, facecolor='white')
    buf.seek(0)
    doc.add_picture(buf, width=In2(6.4))
    doc.add_paragraph()
    buf.close()

    # Save SVG
    if svg_path:
        orig = matplotlib.rcParams.get('svg.fonttype', 'path')
        matplotlib.rcParams['svg.fonttype'] = 'none'
        fig.savefig(svg_path, format='svg', bbox_inches='tight', facecolor='white')
        matplotlib.rcParams['svg.fonttype'] = orig

    plt.close(fig)
    print(f'    Diagram: {len(items)} nodes, {len(arrows)} arrows, {fig_h:.1f}" tall')
    return True


# ── Build sub_by_id for hierarchy ──────────────────────────────────────────
xml_files = sorted(glob.glob('inputs/xmls/*.xml'))
parser = BoomiXMLParser()
processes = [parser.parse_file(f) for f in xml_files]
hierarchy = ProcessLinker().link(processes)

# Add sub_by_id to hierarchy
hierarchy.sub_by_id = {sp.component_id: sp for sp in hierarchy.sub_processes}

nodes = build_diagram(hierarchy, max_depth=1)
print(f'Diagram tree: {len(nodes)} top-level nodes')

# Render and check
from docx.shared import Inches as In2
class FakeDoc:
    pictures = []
    def add_picture(self, buf, width): self.pictures.append(width)
    def add_paragraph(self): return type('P', (), {})()

doc = FakeDoc()
result = render_diagram(nodes, doc, svg_path='output/diagram_test.svg')
print(f'Render result: {result}')
print(f'Pictures called: {len(doc.pictures)}')

# Print node tree
def print_tree(ns, d=0):
    for n in ns:
        lbl = n.label or n.shape_type
        if len(lbl) > 50: lbl = lbl[:48] + '..'
        br = ' [BR]' if n.is_branch else ''
        ch = ' [ch:' + str(len(n.children)) + ']' if n.children else ''
        print('  ' * d + n.shape_type + br + ': ' + lbl + ch)
        for bl, bn in n.branches:
            print('  ' * (d+1) + '--- Path ' + str(bl) + ' ---')
            print_tree(bn, d+2)
        if n.children:
            print('  ' * (d+1) + '--- children ---')
            print_tree(n.children, d+1)

print()
print('=== SUB_Send_SOLACE children ===')
for n in nodes:
    if 'SUB_Send_SOLACE' in str(n.label or ''):
        for c in n.children:
            lbl = c.label or c.shape_type
            print('  ', c.shape_type, ':', lbl, '| children:', len(c.children))
            if c.branches:
                for bl, bn in c.branches:
                    print('    Path', bl, ':', [b.label for b in bn])
            if c.children:
                for cc in c.children:
                    cc_lbl = cc.label or cc.shape_type
                    print('    ', cc.shape_type, ':', cc_lbl, '| children:', len(cc.children))
        break
print_tree(nodes)