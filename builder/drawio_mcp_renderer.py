# builder/drawio_mcp_renderer.py
# Generates native draw.io XML from graph nodes+edges.
# Fully editable shapes and connectors — no static PNG embedding.
from __future__ import annotations
import xml.etree.ElementTree as ET
from collections import deque
from typing import List, Tuple, Dict, Optional

DIAMOND_TYPES = {"branch", "decision", "businessrules", "processroute"}
RECT_WIDTH = 140
RECT_HEIGHT = 60
DIAMOND_WIDTH = 140
DIAMOND_HEIGHT = 80
COL_SPACING = 180
ROW_SPACING = 120
GRID_OFFSET = 40


class DrawioMcpRenderer:
    """Generates native draw.io XML from graph nodes and edges."""

    def __init__(self, drawio_path: str, nodes: List[dict], edges: List[Tuple[str, str, str]]):
        self.drawio_path = drawio_path
        self.nodes = nodes
        self.edges = edges

    def render(self) -> bool:
        if not self.nodes:
            return False
        positions = self._compute_layout()
        self._write_drawio(positions)
        print(f"    Interactive draw.io file saved: {self.drawio_path}")
        return True

    def _compute_layout(self) -> Dict[str, Tuple[int, int]]:
        """BFS layering to assign grid positions."""
        node_ids = {n["id"] for n in self.nodes}
        node_by_id = {n["id"]: n for n in self.nodes}

        # Build adjacency
        adj: Dict[str, List[str]] = {nid: [] for nid in node_ids}
        in_degree: Dict[str, int] = {nid: 0 for nid in node_ids}
        for from_id, to_id, _ in self.edges:
            if from_id in node_ids and to_id in node_ids:
                adj[from_id].append(to_id)
                in_degree[to_id] += 1

        # Find start node (in_degree == 0, or first "start" type)
        start_candidates = [n["id"] for n in self.nodes if n["type"] == "start"]
        if start_candidates:
            root = start_candidates[0]
        else:
            roots = [nid for nid, deg in in_degree.items() if deg == 0]
            root = roots[0] if roots else self.nodes[0]["id"]

        # BFS layering
        layers: List[List[str]] = []
        visited = set()
        queue = deque([root])
        visited.add(root)

        while queue:
            layer_size = len(queue)
            current_layer = []
            for _ in range(layer_size):
                nid = queue.popleft()
                current_layer.append(nid)
                for child in adj[nid]:
                    if child not in visited:
                        visited.add(child)
                        queue.append(child)
            layers.append(current_layer)

        # Add any unvisited nodes (disconnected components)
        for nid in node_ids:
            if nid not in visited:
                if not layers:
                    layers.append([])
                layers[-1].append(nid)

        # Assign positions
        positions: Dict[str, Tuple[int, int]] = {}
        for row_idx, layer in enumerate(layers):
            for col_idx, nid in enumerate(layer):
                x = col_idx * COL_SPACING + GRID_OFFSET
                y = row_idx * ROW_SPACING + GRID_OFFSET
                positions[nid] = (x, y)

        return positions

    def _write_drawio(self, positions: Dict[str, Tuple[int, int]]):
        node_by_id = {n["id"]: n for n in self.nodes}
        edge_id_counter = [1000]

        def _next_edge_id() -> str:
            eid = f"e{edge_id_counter[0]}"
            edge_id_counter[0] += 1
            return eid

        # Calculate canvas size
        max_x = 0
        max_y = 0
        for nid, (x, y) in positions.items():
            node = node_by_id[nid]
            w = DIAMOND_WIDTH if node["type"] in DIAMOND_TYPES else RECT_WIDTH
            h = DIAMOND_HEIGHT if node["type"] in DIAMOND_TYPES else RECT_HEIGHT
            max_x = max(max_x, x + w)
            max_y = max(max_y, y + h)

        page_width = max(max_x + 100, 1169)
        page_height = max(max_y + 100, 827)

        mxfile = ET.Element("mxfile", {"host": "app.diagrams.net", "version": "24.0.0"})
        diagram = ET.SubElement(mxfile, "diagram", {"name": "Boomi Flow", "id": "boomi-flow"})
        graph = ET.SubElement(diagram, "mxGraphModel", {
            "dx": "1422", "dy": "762", "grid": "1", "gridSize": "10",
            "guides": "1", "tooltips": "1", "connect": "1", "arrows": "1",
            "fold": "1", "page": "1", "pageScale": "1",
            "pageWidth": str(page_width), "pageHeight": str(page_height),
            "math": "0", "shadow": "0",
        })
        root_elem = ET.SubElement(graph, "root")
        ET.SubElement(root_elem, "mxCell", {"id": "0"})
        ET.SubElement(root_elem, "mxCell", {"id": "1", "parent": "0"})

        # Vertex cells
        for node in self.nodes:
            nid = node["id"]
            label = node["label"]
            stype = node["type"]
            x, y = positions.get(nid, (0, 0))

            if stype in DIAMOND_TYPES:
                style = "rhombus;whiteSpace=wrap;html=1;"
                w = DIAMOND_WIDTH
                h = DIAMOND_HEIGHT
            elif stype in ("start", "stop"):
                style = "rounded=1;whiteSpace=wrap;html=1;"
                w = RECT_WIDTH
                h = RECT_HEIGHT
            else:
                style = "rounded=1;whiteSpace=wrap;html=1;"
                w = RECT_WIDTH
                h = RECT_HEIGHT

            cell = ET.SubElement(root_elem, "mxCell", {
                "id": nid,
                "value": label,
                "style": style,
                "vertex": "1",
                "parent": "1",
            })
            ET.SubElement(cell, "mxGeometry", {
                "x": str(x), "y": str(y), "width": str(w), "height": str(h), "as": "geometry",
            })

        # Edge cells
        for from_id, to_id, edge_label in self.edges:
            if from_id not in node_by_id or to_id not in node_by_id:
                continue
            eid = _next_edge_id()
            style = "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;"
            cell = ET.SubElement(root_elem, "mxCell", {
                "id": eid,
                "value": edge_label if edge_label else "",
                "style": style,
                "edge": "1",
                "parent": "1",
                "source": from_id,
                "target": to_id,
            })
            ET.SubElement(cell, "mxGeometry", {
                "relative": "1", "as": "geometry",
            })

        tree = ET.ElementTree(mxfile)
        ET.indent(tree, space="  ")
        with open(self.drawio_path, "wb") as f:
            tree.write(f, encoding="utf-8", xml_declaration=True)

    @staticmethod
    def generate_drawio_url(drawio_path: str) -> Optional[str]:
        try:
            import zlib
            import base64
            import urllib.parse
            with open(drawio_path, "r", encoding="utf-8") as f:
                xml_content = f.read()
            compressed = zlib.compress(xml_content.encode("utf-8"))
            if len(compressed) > 500000:
                return None
            encoded = base64.b64encode(compressed).decode("utf-8")
            url_encoded = urllib.parse.quote(encoded, safe="")
            return f"https://app.diagrams.net/?chrome=0&libs=custom;aws4;azure4;gcp4#U{url_encoded}"
        except Exception:
            return None
