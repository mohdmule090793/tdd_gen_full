# builder/logical_flow_renderer.py
# Single logical flow diagram — all processes expanded inline.
# B&W, no colors, only important shapes.
# Supports process route expansion.
from __future__ import annotations
import re
import zlib
import base64
import urllib.request
from typing import Dict, List, Optional, Set, Tuple

# Shapes we keep in the diagram
LOGICAL_TYPES = {
    "start", "stop", "connectoraction", "map",
    "branch", "decision", "businessrules", "processroute",
    "processcall", "tradingpartneraction",
}

# Shapes to skip entirely — pass through to children
SKIP_TYPES = {
    "documentproperties", "catcherrors", "message",
    "dataprocess", "flowcontrol", "returndocuments",
    "exception", "doccacheretrieve", "doccacheload",
    "notify", "setproperties",
}

# Shapes that render as diamonds in Mermaid
DIAMOND_TYPES = {"branch", "decision", "businessrules", "processroute"}

# Business-friendly labels
BUSINESS_LABELS = {
    "start":               "Start",
    "stop":                "End",
    "connectoraction":     "Connector",
    "map":                 "Transform Data",
    "branch":              "Branch",
    "decision":            "Decision",
    "businessrules":       "Business Rules",
    "processroute":        "Process Route",
    "processcall":         "Sub-process",
    "tradingpartneraction": "Trading Partner",
}


def _clean_name(name: str) -> str:
    name = re.sub(r'\[FWK\]\s*', '', name)
    name = re.sub(r'\(MAIN\)\s*', '', name)
    name = re.sub(r'\[VERSION2\]\s*', '', name)
    name = re.sub(r'\[SUB\]\s*', '', name)
    name = re.sub(r'\[ProcessRoute\]\s*', '', name)
    name = name.lstrip(':')
    name = name.replace('_', ' ')
    name = re.sub(r'\s+', ' ', name).strip()
    return name


def _node_label(stype: str, shape, sub_by_id: dict) -> str:
    if stype == "processcall":
        sub_id = shape.config.get("sub_process_id", "")
        if sub_id and sub_id in sub_by_id:
            return _clean_name(sub_by_id[sub_id].name)
        return "Sub-process"
    if stype == "connectoraction" and shape.connector:
        ct = shape.connector.connector_type.replace("solacetpp-", "Solace ").replace("-", " ").title()
        act = shape.connector.action_type.title()
        return f"{ct} — {act}"
    if shape.label and shape.label.strip():
        label = shape.label.strip()
        if not re.match(r'^shape\d+$', label, re.IGNORECASE):
            return label
    return BUSINESS_LABELS.get(stype, stype.replace('_', ' ').title())


class LogicalFlowRenderer:
    """Builds one unified flow diagram from all processes, expanded inline."""

    def __init__(self, doc=None, svg_path=None):
        self.doc = doc
        self.svg_path = svg_path
        self._mermaid_code = None
        self._nodes = None
        self._edges = None

    def get_graph_data(self, hierarchy):
        """Returns (nodes, edges) for external renderers like draw.io."""
        sub_by_id = {p.component_id: p for p in hierarchy.all_processes}
        routes_by_id = {r.component_id: r for r in hierarchy.process_routes}
        return self._build_graph(hierarchy, sub_by_id, routes_by_id)

    def render(self, hierarchy) -> bool:
        if not hierarchy or not hierarchy.main_process:
            return False

        sub_by_id = {p.component_id: p for p in hierarchy.all_processes}
        routes_by_id = {r.component_id: r for r in hierarchy.process_routes}
        nodes, edges = self._build_graph(hierarchy, sub_by_id, routes_by_id)

        if not nodes:
            return False

        self._nodes = nodes
        self._edges = edges
        mermaid = self._build_mermaid(nodes, edges)
        self._mermaid_code = mermaid

        if self.doc:
            png_bytes = _render_png(mermaid)
            if png_bytes:
                _embed_in_docx(self.doc, png_bytes)
                # Also save SVG if path provided
                if self.svg_path:
                    _render_svg(mermaid, self.svg_path)
                return True

        if self.svg_path:
            if _render_svg(mermaid, self.svg_path):
                return True
            md_path = self.svg_path.replace('.svg', '_mermaid.md')
            with open(md_path, 'w', encoding='utf-8') as f:
                f.write(mermaid)
            print(f"    Mermaid code saved: {md_path}")
        return False

    def _build_graph(self, hierarchy, sub_by_id, routes_by_id):
        nodes: List[dict] = []
        edges: List[Tuple[str, str, str]] = []
        node_id_map: Dict[str, str] = {}
        counter = [0]

        def _make_id(raw: str) -> str:
            nid = f"N{counter[0]}"
            counter[0] += 1
            node_id_map[raw] = nid
            return nid

        def _add_node(raw_id: str, stype: str, label: str) -> str:
            if raw_id in node_id_map:
                return node_id_map[raw_id]
            nid = _make_id(raw_id)
            nodes.append({"id": nid, "type": stype, "label": label})
            return nid

        def _walk(shape_name: str, proc, visited_shapes: Set[str], visited_subs: Set[str], from_node: Optional[str] = None) -> Optional[str]:
            shape_map = {s.name: s for s in proc.shapes}
            shape = shape_map.get(shape_name)
            if not shape:
                return from_node

            if shape_name in visited_shapes:
                return from_node
            visited_shapes.add(shape_name)

            stype = shape.shape_type

            # Skip technical shapes — pass through, preserving from_node
            if stype in SKIP_TYPES:
                last = from_node
                for dp in shape.to_shapes:
                    result = _walk(dp["toShape"], proc, visited_shapes, visited_subs, last)
                    if result:
                        last = result
                return last

            # Start shape
            if stype == "start":
                nid = _add_node(f"{proc.component_id}__{shape_name}", stype, "Start")
                if from_node:
                    edges.append((from_node, nid, ""))
                last = nid
                for dp in shape.to_shapes:
                    result = _walk(dp["toShape"], proc, visited_shapes, visited_subs, last)
                    if result:
                        last = result
                return last

            # Stop shape
            if stype == "stop":
                nid = _add_node(f"{proc.component_id}__{shape_name}", stype, "End")
                if from_node:
                    edges.append((from_node, nid, ""))
                return nid

            # Process call — inline the sub-process
            if stype == "processcall":
                sub_id = shape.config.get("sub_process_id", "")
                sub_proc = sub_by_id.get(sub_id)

                if sub_proc and sub_id not in visited_subs:
                    visited_subs.add(sub_id)
                    label = _node_label(stype, shape, sub_by_id)
                    call_nid = _add_node(f"{proc.component_id}__{shape_name}", stype, label)
                    if from_node:
                        edges.append((from_node, call_nid, ""))

                    sub_start = next((s for s in sub_proc.shapes if s.shape_type == "start"), None)
                    if sub_start:
                        sub_visited = set()
                        _walk(sub_start.name, sub_proc, sub_visited, visited_subs, call_nid)

                    for dp in shape.to_shapes:
                        target = dp.get("toShape", "")
                        if target and target != "unset":
                            _walk(target, proc, visited_shapes, visited_subs, call_nid)
                else:
                    label = _node_label(stype, shape, sub_by_id)
                    nid = _add_node(f"{proc.component_id}__{shape_name}", stype, label)
                    if from_node:
                        edges.append((from_node, nid, ""))
                    last = nid
                    for dp in shape.to_shapes:
                        result = _walk(dp["toShape"], proc, visited_shapes, visited_subs, last)
                        if result:
                            last = result
                return None

            # Process Route — expand via process route resource
            if stype == "processroute":
                route_id = shape.config.get("process_route_id", "")
                route = routes_by_id.get(route_id)

                # Build route display name
                route_name = "Process Route"
                if route:
                    route_name = _clean_name(route.name)

                route_nid = _add_node(f"{proc.component_id}__{shape_name}", stype, route_name)
                if from_node:
                    edges.append((from_node, route_nid, ""))

                if route and route.entries:
                    # Expand each process entry inline
                    for entry in route.entries:
                        entry_proc = sub_by_id.get(entry.process_id)
                        if entry_proc and entry.process_id not in visited_subs:
                            visited_subs.add(entry.process_id)
                            entry_label = _clean_name(entry_proc.name)
                            # Single box for the entry target
                            entry_nid = _add_node(f"route__{entry.process_id}", "processcall", entry_label)
                            edges.append((route_nid, entry_nid, entry.key if entry.key != entry.key_label else ""))

                            # Inline the sub-process
                            sub_start = next((s for s in entry_proc.shapes if s.shape_type == "start"), None)
                            if sub_start:
                                sub_visited = set()
                                _walk(sub_start.name, entry_proc, sub_visited, visited_subs, entry_nid)
                else:
                    # No route XML available — just show the diamond
                    pass

                # Follow the processroute's own dragpoints (return paths)
                for dp in shape.to_shapes:
                    target = dp.get("toShape", "")
                    if target and target != "unset":
                        _walk(target, proc, visited_shapes, visited_subs, route_nid)
                return None

            # Branch / Decision / Business Rules
            if stype in DIAMOND_TYPES:
                label = _node_label(stype, shape, sub_by_id)
                nid = _add_node(f"{proc.component_id}__{shape_name}", stype, label)
                if from_node:
                    edges.append((from_node, nid, ""))
                for dp in shape.to_shapes:
                    edge_label = dp.get("identifier", "") or dp.get("text", "")
                    if re.match(r'^shape\d+$', edge_label, re.IGNORECASE):
                        edge_label = ""
                    _walk(dp["toShape"], proc, visited_shapes, visited_subs, nid)
                return None

            # Connector action, Map, Trading Partner, and other visible shapes
            label = _node_label(stype, shape, sub_by_id)
            nid = _add_node(f"{proc.component_id}__{shape_name}", stype, label)
            if from_node:
                edges.append((from_node, nid, ""))
            last = nid
            for dp in shape.to_shapes:
                result = _walk(dp["toShape"], proc, visited_shapes, visited_subs, last)
                if result:
                    last = result
            return last

        # Start walking from main process
        main = hierarchy.main_process
        start_shape = next((s for s in main.shapes if s.shape_type == "start"), None)
        if start_shape:
            _walk(start_shape.name, main, set(), set())

        return nodes, edges

    def _build_mermaid(self, nodes: List[dict], edges: List[Tuple[str, str, str]]) -> str:
        lines = ["```mermaid", "graph TD"]
        lines.append("    classDef default fill:#fff,stroke:#333,stroke-width:1.5px")
        lines.append("    classDef diamond fill:#fff,stroke:#333,stroke-width:2px")
        lines.append("    classDef term fill:#fff,stroke:#333,stroke-width:2px")

        for node in nodes:
            nid = node["id"]
            label = node["label"]
            stype = node["type"]

            if stype in ("start", "stop"):
                lines.append(f'    {nid}(["{label}"])')
                lines.append(f'    class {nid} term')
            elif stype in DIAMOND_TYPES:
                lines.append(f'    {nid}{{"{label}"}}')
                lines.append(f'    class {nid} diamond')
            else:
                lines.append(f'    {nid}["{label}"]')

        for from_id, to_id, edge_label in edges:
            if edge_label:
                lines.append(f'    {from_id} -- "{edge_label}" --> {to_id}')
            else:
                lines.append(f'    {from_id} --> {to_id}')

        lines.append("```")
        return "\n".join(lines)


def _render_svg(mermaid_code: str, svg_path: str) -> bool:
    try:
        code = mermaid_code.replace("```mermaid", "").replace("```", "").strip()
        compressed = zlib.compress(code.encode('utf-8'))
        encoded = base64.urlsafe_b64encode(compressed).decode().rstrip('=')
        url = f"https://kroki.io/mermaid/svg/{encoded}"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as response:
            svg_content = response.read().decode('utf-8')
        with open(svg_path, 'w', encoding='utf-8') as f:
            f.write(svg_content)
        print(f"    Logical flow SVG saved: {svg_path}")
        return True
    except Exception as e:
        print(f"    Kroki API error: {e}")
        return False


def _render_png(mermaid_code: str) -> Optional[bytes]:
    try:
        code = mermaid_code.replace("```mermaid", "").replace("```", "").strip()
        compressed = zlib.compress(code.encode('utf-8'))
        encoded = base64.urlsafe_b64encode(compressed).decode().rstrip('=')
        url = f"https://kroki.io/mermaid/png/{encoded}"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as response:
            png_bytes = response.read()
        print(f"    Flow diagram PNG rendered via Kroki")
        return png_bytes
    except Exception as e:
        print(f"    Kroki PNG error: {e}")
        return None


def _embed_in_docx(doc, png_bytes: bytes) -> None:
    from docx.shared import Inches
    import io, tempfile, os

    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    try:
        tmp.write(png_bytes)
        tmp.flush()
        tmp.close()
        doc.add_picture(tmp.name, width=Inches(6.5))
        doc.add_paragraph()
    finally:
        try:
            os.unlink(tmp.name)
        except Exception:
            pass
