# builder/mermaid_business_renderer.py
# ─────────────────────────────────────────────────────────────────────────────
#  Business-friendly Mermaid flow diagram generator.
#  Generates a single diagram showing main + sub-processes inline.
#  Uses business-friendly labels, not technical shape names.
#  Renders SVG via mermaid.ink API, falls back to existing SVG renderer.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
import re
import urllib.request
import urllib.error
from typing import Dict, List, Optional, Tuple

# ═══════════════════════════════════════════════════════
#  BUSINESS LABEL MAP — customize as needed
# ═══════════════════════════════════════════════════════
BUSINESS_MAP = {
    "start": "Start",
    "stop": "End",
    "branch": "Decision",
    "decision": "Decision",
    "processcall": "Sub-process",
    "map": "Transform Data",
    "dataprocess": "Data Process",
    "tradingpartneraction": "Send to Partner",
    "connectoraction": "Connector",
    "catcherrors": "Handle Errors",
    "exception": "Raise Exception",
    "returndocuments": "Return",
    "doccacheload": "Cache Data",
    "doccacheretrieve": "Retrieve Cache",
    "message": "Prepare Message",
    "processroute": "Route",
    "notify": "Notification",
    "flowcontrol": "Batch/Split",
    "businessrules": "Business Rules",
}

# Shapes to ignore (internal/technical steps)
IGNORE_SHAPES = {"documentproperties"}

# Shapes that are decision points (use diamond in Mermaid)
DECISION_SHAPES = {"branch", "decision", "businessrules", "processroute"}


def _clean_label(stype: str, original_label: str) -> str:
    """
    Convert technical shape name to business-friendly label.
    Customized for clarity.
    """
    # Skip generic shape names
    if original_label and re.match(r'^shape\d+$', original_label, re.IGNORECASE):
        original_label = ""

    # Clean up common patterns
    if original_label:
        # Remove "Set Properties" boilerplate
        cleaned = re.sub(r'Set\s+(Audit\s+)?Properties', 'Prepare', original_label, flags=re.IGNORECASE)
        # Remove "Donot Touch" notes
        cleaned = re.sub(r'Donot\s*Touch\s*[:\-]?', '', cleaned, flags=re.IGNORECASE)
        # Remove trailing dashes/colons
        cleaned = cleaned.strip(' -:')
        # Normalize whitespace
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        if cleaned and len(cleaned) < 50:
            return cleaned

    # Fall back to business map
    return BUSINESS_MAP.get(stype, stype.replace('_', ' ').title())


def _get_subprocess_name(shape_config: dict, sub_by_id: dict) -> str:
    """Look up actual subprocess name from hierarchy."""
    sub_id = shape_config.get("sub_process_id", "")
    if sub_id and sub_id in sub_by_id:
        proc = sub_by_id[sub_id]
        # Clean up the name for display
        name = proc.name
        # Remove [FWK] prefix for cleaner display
        name = re.sub(r'\[FWK\]\s*', '', name)
        # Replace underscores with spaces
        name = name.replace('_', ' ')
        return name
    return "Sub-process"


def build_mermaid_code(hierarchy, svg_path: str = None) -> Optional[str]:
    """
    Build Mermaid flowchart code from ProcessHierarchy.
    Returns Mermaid code string, or None if failed.
    """
    # Build subprocess lookup
    sub_by_id = {p.component_id: p for p in hierarchy.all_processes}

    # Collect all shapes and connections from main + subs
    all_shapes = {}  # name -> (stype, label, config)
    all_connections = []  # (from_name, to_name, edge_label)
    process_sections = []  # List of (process_name, shapes, connections)

    # Process main first, then subs
    procs_to_process = []
    if hierarchy.main_process:
        procs_to_process.append(("Main", hierarchy.main_process))
    for sp in hierarchy.sub_processes:
        procs_to_process.append(("Sub", sp))

    for proc_type, proc in procs_to_process:
        shapes = {}
        connections = []

        for s in proc.shapes:
            if s.shape_type in IGNORE_SHAPES:
                continue

            # Build label
            if s.shape_type == "processcall":
                label = _get_subprocess_name(s.config, sub_by_id)
            else:
                label = _clean_label(s.shape_type, s.label or s.name)

            shapes[s.name] = (s.shape_type, label, s.config)

            for dp in s.to_shapes:
                to_name = dp.get("toShape", "")
                if to_name and to_name != "unset":
                    edge_label = dp.get("identifier", "") or dp.get("text", "")
                    # Clean edge labels
                    if edge_label and re.match(r'^shape\d+$', edge_label, re.IGNORECASE):
                        edge_label = ""
                    connections.append((s.name, to_name, edge_label))

        process_sections.append((proc.name, proc_type, shapes, connections))
        all_shapes.update(shapes)
        all_connections.extend(connections)

    # Generate Mermaid code
    lines = ["```mermaid", "graph TD"]

    # Theme: B&W style
    lines.append("    classDef default fill:#fff,stroke:#333,stroke-width:1.5px")
    lines.append("    classDef decision fill:#fff,stroke:#333,stroke-width:2px")
    lines.append("    classDef subprocess fill:#fff,stroke:#555,stroke-width:1.5px")
    lines.append("    classDef startstop fill:#fff,stroke:#333,stroke-width:2px")

    # Assign node IDs
    node_ids = {}
    node_counter = 0

    for proc_name, proc_type, shapes, connections in process_sections:
        # Add section comment
        lines.append(f"    %% {proc_type}: {proc_name}")

        for name, (stype, label, config) in shapes.items():
            node_id = f"N{node_counter}"
            node_ids[name] = node_id
            node_counter += 1

            # Choose node shape
            if stype == "start":
                lines.append(f'    {node_id}(["{label}"])')
                lines.append(f'    class {node_id} startstop')
            elif stype == "stop":
                lines.append(f'    {node_id}(["{label}"])')
                lines.append(f'    class {node_id} startstop')
            elif stype in DECISION_SHAPES:
                lines.append(f'    {node_id}{{"{label}"}}')
                lines.append(f'    class {node_id} decision')
            elif stype == "processcall":
                lines.append(f'    {node_id}["{label}"]')
                lines.append(f'    class {node_id} subprocess')
            else:
                lines.append(f'    {node_id}["{label}"]')

        # Add edges
        for from_name, to_name, edge_label in connections:
            if from_name in node_ids and to_name in node_ids:
                from_id = node_ids[from_name]
                to_id = node_ids[to_name]
                if edge_label:
                    lines.append(f'    {from_id} -- "{edge_label}" --> {to_id}')
                else:
                    lines.append(f'    {from_id} --> {to_id}')

    lines.append("```")
    return "\n".join(lines)


def render_mermaid_svg(mermaid_code: str, svg_path: str) -> bool:
    """
    Render Mermaid code to SVG via Kroki API (POST, reliable for large diagrams).
    Returns True on success, False on failure.
    """
    try:
        # Extract mermaid code from markdown block
        code = mermaid_code.replace("```mermaid", "").replace("```", "").strip()

        # Use Kroki API (supports POST, more reliable)
        import zlib

        # Kroki expects zlib-compressed, base64-encoded data
        compressed = zlib.compress(code.encode('utf-8'))
        import base64
        encoded = base64.urlsafe_b64encode(compressed).decode().rstrip('=')

        url = f"https://kroki.io/mermaid/svg/{encoded}"

        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as response:
            svg_content = response.read().decode('utf-8')

        with open(svg_path, 'w', encoding='utf-8') as f:
            f.write(svg_content)

        print(f"    Mermaid SVG saved: {svg_path}")
        return True

    except Exception as e:
        print(f"    Mermaid API error: {e}")
        return False


class MermaidBusinessRenderer:
    """
    Entry point for TDDBuilder.
    Generates business-friendly Mermaid flow diagram.
    """

    def __init__(self, doc=None, svg_path=None):
        self.doc = doc
        self.svg_path = svg_path

    def render(self, hierarchy) -> bool:
        """
        Render business flow diagram from ProcessHierarchy.
        Returns True on success.
        """
        if not hierarchy or not self.svg_path:
            return False

        try:
            # Generate Mermaid code
            mermaid_code = build_mermaid_code(hierarchy, self.svg_path)
            if not mermaid_code:
                return False

            # Try to render via mermaid.ink API
            if render_mermaid_svg(mermaid_code, self.svg_path):
                return True

            # Fallback: save Mermaid code as text file
            md_path = self.svg_path.replace('.svg', '_mermaid.md')
            with open(md_path, 'w', encoding='utf-8') as f:
                f.write(mermaid_code)
            print(f"    Mermaid code saved: {md_path}")
            print(f"    View at: https://mermaid.live/")
            return False

        except Exception as e:
            import traceback
            print(f"    MermaidBusinessRenderer error: {e}")
            traceback.print_exc()
            return False
