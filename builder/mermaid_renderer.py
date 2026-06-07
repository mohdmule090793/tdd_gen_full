# builder/mermaid_renderer.py
# Converts FlowNodes to Mermaid flowchart, renders via mermaid.ink, embeds PNG in Word.
# Fully generic - zero hardcoded values.
from __future__ import annotations
import base64, requests, tempfile, os
from typing import List, Optional, TYPE_CHECKING
if TYPE_CHECKING:
    from docx import Document
    from builder.flow_graph import FlowNode

# Labels wrapped in double-quotes inside shape syntax - safe for any special char
# Template placeholder {label} replaced via .replace() not .format()
# Mermaid quoted syntax:
#   id["label"]    rectangle
#   id(["label"])  stadium/rounded
#   id{"label"}    diamond
#   id[["label"]]  subroutine box
SHAPE_SYNTAX = {
    "start":              '(["  {label}  "])',
    "stop":               '(["  {label}  "])',
    "connectoraction":    '["{label}"]',
    "documentproperties": '["{label}"]',
    "message":            '["{label}"]',
    "catcherrors":        '["{label}"]',
    "branch":             '["{label}"]',
    "businessrules":      '{"{label}"}',
    "decision":           '{"{label}"}',
    "processcall":        '[["{label}"]]',
    "dataprocess":        '["{label}"]',
    "flowcontrol":        '["{label}"]',
    "map":                '["{label}"]',
    "route":              '["{label}"]',
    "notify":             '["{label}"]',
    "default":            '["{label}"]',
}

STYLE_CLASSES = {
    "start":              "classStart",
    "stop":               "classStop",
    "connectoraction":    "classConnector",
    "documentproperties": "classSetProps",
    "message":            "classSetProps",
    "notify":             "classSetProps",
    "catcherrors":        "classTryCatch",
    "branch":             "classBranch",
    "businessrules":      "classDecision",
    "decision":           "classDecision",
    "processcall":        "classSubProcess",
    "dataprocess":        "classProcess",
    "flowcontrol":        "classProcess",
    "map":                "classMap",
    "default":            "classDefault",
}

STYLE_DEFS = [
    "classDef classStart      fill:#1B3A6B,color:#fff,stroke:#1B3A6B",
    "classDef classStop       fill:#1B3A6B,color:#fff,stroke:#1B3A6B",
    "classDef classConnector  fill:#1F5C99,color:#fff,stroke:#1F5C99",
    "classDef classSetProps   fill:#2C7BB6,color:#fff,stroke:#2C7BB6",
    "classDef classTryCatch   fill:#8B0000,color:#fff,stroke:#8B0000",
    "classDef classBranch     fill:#6A1A8C,color:#fff,stroke:#6A1A8C",
    "classDef classDecision   fill:#1A7A4A,color:#fff,stroke:#1A7A4A",
    "classDef classSubProcess fill:#D35400,color:#fff,stroke:#D35400",
    "classDef classProcess    fill:#2980B9,color:#fff,stroke:#2980B9",
    "classDef classMap        fill:#16A085,color:#fff,stroke:#16A085",
    "classDef classDefault    fill:#4472C4,color:#fff,stroke:#4472C4",
    "classDef classMissing    fill:#E67E22,color:#fff,stroke:#E67E22",
    "classDef classFWK        fill:#1A7A8C,color:#fff,stroke:#1A7A8C",
]


class MermaidRenderer:

    MERMAID_INK_URL  = "https://mermaid.ink/img/{encoded}"       # primary
    KROKI_URL        = "https://kroki.io/mermaid/png"                # fallback
    TIMEOUT = 30

    def __init__(self, doc):
        self.doc = doc
        self._ctr = 0
        self._node_map = {}  # id(node) -> mermaid node ID

    def render(self, nodes) -> bool:
        self._ctr = 0
        self._node_map = {}
        mermaid_code = self._build_mermaid(nodes)
        if not mermaid_code:
            return False
        print("    Sending diagram to mermaid.ink...")
        png_bytes = self._render_png(mermaid_code)
        if not png_bytes:
            return False
        self._embed(png_bytes)
        return True

    def _build_mermaid(self, nodes) -> str:
        node_lines, connections, class_assigns = [], [], []
        self._walk(nodes, node_lines, connections, class_assigns, prev_ids=[])
        lines = ["flowchart TD", ""]
        for sd in STYLE_DEFS:
            lines.append(f"    {sd}")
        lines.append("")
        lines.extend(node_lines)
        if connections:
            lines.append("")
            lines.extend(connections)
        if class_assigns:
            lines.append("")
            lines.extend(class_assigns)
        return "\n".join(lines)

    def _walk(self, nodes, node_lines, connections, class_assigns, prev_ids):
        current_prev = list(prev_ids)
        for node in nodes:
            stype = node.shape_type

            if node.is_branch and node.branches and stype in ("decision", "businessrules"):
                nid = self._emit_node(node, node_lines, class_assigns)
                for p in current_prev:
                    connections.append(f"    {p} --> {nid}")
                terminal_ids = []
                for path_nodes, path_id in zip(node.branches, node.branch_ids):
                    if not path_nodes:
                        continue
                    ends = self._walk(path_nodes, node_lines, connections, class_assigns, prev_ids=[])
                    first_id = self._node_map.get(id(path_nodes[0]))
                    if first_id:
                        lbl = self._safe(str(path_id)) if path_id else ""
                        arrow = f"    {nid} -->|{lbl}| {first_id}" if lbl else f"    {nid} --> {first_id}"
                        connections.append(arrow)
                    terminal_ids.extend(ends)
                current_prev = terminal_ids

            elif node.is_branch and node.branches and stype == "catcherrors":
                nid = self._emit_node(node, node_lines, class_assigns)
                for p in current_prev:
                    connections.append(f"    {p} --> {nid}")
                terminal_ids = []
                path_labels = ["success", "error"]
                for i, (path_nodes, _) in enumerate(zip(node.branches, node.branch_ids)):
                    if not path_nodes:
                        continue
                    ends = self._walk(path_nodes, node_lines, connections, class_assigns, prev_ids=[])
                    first_id = self._node_map.get(id(path_nodes[0]))
                    if first_id:
                        lbl = path_labels[i] if i < len(path_labels) else str(i)
                        connections.append(f"    {nid} -->|{lbl}| {first_id}")
                    terminal_ids.extend(ends)
                current_prev = terminal_ids

            elif node.is_branch and node.branches and stype == "branch":
                nid = self._emit_node(node, node_lines, class_assigns)
                for p in current_prev:
                    connections.append(f"    {p} --> {nid}")
                terminal_ids = []
                for path_nodes, path_id in zip(node.branches, node.branch_ids):
                    if not path_nodes:
                        continue
                    ends = self._walk(path_nodes, node_lines, connections, class_assigns, prev_ids=[])
                    first_id = self._node_map.get(id(path_nodes[0]))
                    if first_id:
                        lbl = self._safe(str(path_id)) if path_id else ""
                        arrow = f"    {nid} -->|{lbl}| {first_id}" if lbl else f"    {nid} --> {first_id}"
                        connections.append(arrow)
                    terminal_ids.extend(ends)
                current_prev = terminal_ids

            elif node.is_subprocess:
                nid = self._emit_subprocess(node, node_lines, class_assigns)
                for p in current_prev:
                    connections.append(f"    {p} --> {nid}")
                # If sub-process XML was provided, expand its children inline
                if node.sub_available and node.children:
                    inner = [c for c in node.children
                             if c.shape_type not in ("start", "stop")]
                    if inner:
                        child_ends = self._walk(
                            inner, node_lines, connections,
                            class_assigns, prev_ids=[nid]
                        )
                        current_prev = child_ends if child_ends else [nid]
                    else:
                        current_prev = [nid]
                else:
                    current_prev = [nid]

            else:
                nid = self._emit_node(node, node_lines, class_assigns)
                for p in current_prev:
                    connections.append(f"    {p} --> {nid}")
                current_prev = [nid]

        return current_prev

    def _emit_node(self, node, node_lines, class_assigns) -> str:
        nid = self._next_id()
        label = self._safe(node.label or node.shape_type.upper())
        tpl = SHAPE_SYNTAX.get(node.shape_type, SHAPE_SYNTAX["default"])
        syntax = tpl.replace("{label}", label)
        node_lines.append(f"    {nid}{syntax}")
        css = STYLE_CLASSES.get(node.shape_type, "classDefault")
        class_assigns.append(f"    class {nid} {css}")
        self._node_map[id(node)] = nid
        return nid

    def _emit_subprocess(self, node, node_lines, class_assigns) -> str:
        nid = self._next_id()
        label = self._safe(node.label or "Sub-process")
        node_lines.append(f'    {nid}[["{label}"]]')
        is_fwk = node.label.startswith("[FWK]") or node.label.startswith("[FWK_")
        css = "classFWK" if is_fwk else ("classMissing" if not node.sub_available else "classSubProcess")
        class_assigns.append(f"    class {nid} {css}")
        self._node_map[id(node)] = nid
        return nid

    def _next_id(self) -> str:
        self._ctr += 1
        return f"N{self._ctr}"

    @staticmethod
    def _safe(text: str) -> str:
        if not text:
            return "?"
        text = text.replace('"', "'")  # escape double quotes
        text = text.replace("<",  " lt ")  # angle brackets break mermaid
        text = text.replace(">",  " gt ")  # angle brackets break mermaid
        text = text.replace("&",  " and ")
        text = text.replace(chr(10), " ")  # newlines
        if len(text) > 45:
            text = text[:43] + ".."
        return text.strip()
    def _render_png(self, mermaid_code: str):
        """Try mermaid.ink first, fall back to kroki.io if unavailable."""
        # --- Attempt 1: mermaid.ink ---
        result = self._try_mermaid_ink(mermaid_code)
        if result:
            return result
        # --- Attempt 2: kroki.io ---
        print("    Trying kroki.io as fallback...")
        return self._try_kroki(mermaid_code)

    def _try_mermaid_ink(self, mermaid_code: str):
        try:
            encoded  = base64.urlsafe_b64encode(mermaid_code.encode("utf-8")).decode("ascii")
            url      = self.MERMAID_INK_URL.format(encoded=encoded)
            response = requests.get(url, timeout=self.TIMEOUT)
            if response.status_code == 200 and response.content[:4] == bytes([0x89, 0x50, 0x4E, 0x47]):
                print(f"    Diagram PNG rendered via mermaid.ink ({len(response.content)//1024} KB)")
                return response.content
            print(f"    mermaid.ink HTTP {response.status_code} - trying fallback")
            return None
        except requests.exceptions.ConnectionError:
            print("    mermaid.ink unreachable - trying fallback")
            return None
        except requests.exceptions.Timeout:
            print(f"    mermaid.ink timed out - trying fallback")
            return None
        except Exception as e:
            print(f"    mermaid.ink error: {e} - trying fallback")
            return None

    def _try_kroki(self, mermaid_code: str):
        try:
            # kroki.io accepts POST with plain text body
            response = requests.post(
                self.KROKI_URL,
                data    = mermaid_code.encode("utf-8"),
                headers = {"Content-Type": "text/plain"},
                timeout = self.TIMEOUT,
            )
            if response.status_code == 200 and response.content[:4] == bytes([0x89, 0x50, 0x4E, 0x47]):
                print(f"    Diagram PNG rendered via kroki.io ({len(response.content)//1024} KB)")
                return response.content
            print(f"    kroki.io HTTP {response.status_code}: {response.text[:200]}")
            return None
        except requests.exceptions.ConnectionError:
            print("    kroki.io unreachable - no internet?")
            return None
        except requests.exceptions.Timeout:
            print(f"    kroki.io timed out ({self.TIMEOUT}s)")
            return None
        except Exception as e:
            print(f"    kroki.io error: {e}")
            return None
    def _embed(self, png_bytes: bytes) -> None:
        from docx.shared import Inches
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        try:
            tmp.write(png_bytes)
            tmp.flush()
            tmp.close()
            self.doc.add_picture(tmp.name, width=Inches(6.0))
            self.doc.add_paragraph()
        finally:
            try:
                os.unlink(tmp.name)
            except Exception:
                pass
