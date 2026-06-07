# ─────────────────────────────────────────────────────────────────────────────
#  builder/flow_graph.py
#
#  Builds a high-level process flow diagram by WALKING the actual XML shape
#  graph (start → to_shapes → stop), supporting multiple XMLs where
#  sub-process shapes expand inline when their XML is provided.
#
#  Works for ANY Boomi process XML — zero hardcoded process-specific logic.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional, Dict, TYPE_CHECKING

if TYPE_CHECKING:
    from parser.models import ProcessData, ProcessHierarchy


# ── Shape collapsing groups ───────────────────────────────────────────────────
# Consecutive shapes of these types get collapsed into ONE diagram box
COLLAPSIBLE = {"documentproperties", "message", "notify"}

# Shape types we skip entirely (pure routing internals)
SKIP_TYPES  = {"returndocuments", "exception"}

# Human-readable labels for shape types
TYPE_LABELS = {
    "start":              "Start",
    "stop":               "Stop",
    "connectoraction":    "Connector",
    "documentproperties": "Set Properties",
    "message":            "Build Message",
    "dataprocess":        "Data Process",
    "flowcontrol":        "Flow Control",
    "catcherrors":        "Try / Catch",
    "branch":             "Branch",
    "businessrules":      "Business Rules",
    "decision":           "Decision",
    "processcall":        "Sub-process Call",
    "processroute":       "Process Route",
    "map":                "Map",
    "route":              "Route",
    "notify":             "Notify",
}


@dataclass
class FlowNode:
    """One box in the flow diagram."""
    label:      str
    shape_type: str
    is_branch:  bool                       = False
    is_subprocess: bool                    = False
    sub_available: bool                    = False   # True = sub XML was provided
    children:   List["FlowNode"]           = field(default_factory=list)
    branches:   List[List["FlowNode"]]     = field(default_factory=list)  # parallel paths
    branch_ids: List[str]                  = field(default_factory=list)  # path identifiers
    return_paths: Dict[str, List["FlowNode"]] = field(default_factory=dict)  # Success/Failure return paths from processcall


# ── Graph Walker ──────────────────────────────────────────────────────────────
class FlowGraphWalker:

    def __init__(self, hierarchy: "ProcessHierarchy"):
        self.hierarchy    = hierarchy
        # Build lookup: component_id → ProcessData for all provided sub-process XMLs
        self.sub_by_id: Dict[str, "ProcessData"] = {
            sp.component_id: sp
            for sp in hierarchy.sub_processes
        }
        self.known_names  = getattr(hierarchy, "known_sub_names", {})

    def walk(self, proc: "ProcessData") -> List[FlowNode]:
        """Walk proc's shape graph and return a high-level FlowNode list."""
        shape_map = {s.name: s for s in proc.shapes}
        start     = next((s for s in proc.shapes if s.shape_type == "start"), None)
        if not start:
            return []
        nodes = []
        self._walk_shape(start.name, shape_map, nodes, visited=set(), depth=0, visited_sub_ids=set())
        return nodes

    # ── Internal walker ───────────────────────────────────────────────────────
    def _walk_shape(
        self,
        shape_name: str,
        shape_map:  Dict,
        out:        List[FlowNode],
        visited:    set,
        depth:      int,
        is_processroute: bool = False,
        visited_sub_ids: set = None,
    ):
        if visited_sub_ids is None:
            visited_sub_ids = set()
        if shape_name in visited or shape_name == "unset" or not shape_name:
            return
        visited.add(shape_name)

        shape = shape_map.get(shape_name)
        if not shape:
            return

        stype = shape.shape_type

        if is_processroute and stype == "stop":
            return

        if stype in SKIP_TYPES:
            for nxt in shape.to_shapes:
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, visited_sub_ids)
            return

        if stype in COLLAPSIBLE:
            label = self._shape_label(shape)
            while True:
                nexts = [t for t in shape.to_shapes if t["toShape"] not in visited and t["toShape"] != "unset"]
                if len(nexts) != 1:
                    break
                nxt_shape = shape_map.get(nexts[0]["toShape"])
                if not nxt_shape or nxt_shape.shape_type not in COLLAPSIBLE:
                    break
                visited.add(nexts[0]["toShape"])
                shape = nxt_shape
                extra = self._shape_label(shape)
                if extra and extra.lower() != label.lower() and extra not in label:
                    label = label + " → " + extra

            node = FlowNode(label=label, shape_type=stype)
            out.append(node)
            for nxt in shape.to_shapes:
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, visited_sub_ids)
            return

        if stype == "branch":
            node = FlowNode(
                label      = self._shape_label(shape) or "Branch",
                shape_type = "branch",
                is_branch  = True,
            )
            for path in shape.to_shapes:
                path_nodes: List[FlowNode] = []
                path_visited = set(visited)
                # Pass a copy of visited_sub_ids so each branch can expand sub-processes independently
                self._walk_shape(path["toShape"], shape_map, path_nodes, path_visited, depth + 1, is_processroute, set(visited_sub_ids))
                node.branches.append(path_nodes)
                node.branch_ids.append(path.get("text", "") or path.get("identifier", ""))
            out.append(node)
            for nxt in shape.to_shapes:
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, visited_sub_ids)
            return

        if stype == "catcherrors":
            node = FlowNode(label="Error Handling", shape_type="catcherrors", is_branch=True)
            success_path: List[FlowNode] = []
            error_path:   List[FlowNode] = []
            for path in shape.to_shapes:
                ident = path.get("identifier", "")
                pnodes: List[FlowNode] = []
                pvis   = set(visited)
                self._walk_shape(path["toShape"], shape_map, pnodes, pvis, depth + 1, is_processroute, visited_sub_ids)
                if ident == "error":
                    error_path = pnodes
                else:
                    success_path = pnodes
            node.branches   = [success_path, error_path]
            node.branch_ids = ["success", "error"]
            out.append(node)
            for nxt in shape.to_shapes:
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, visited_sub_ids)
            return

        if stype in ("decision", "businessrules"):
            label = self._shape_label(shape) or TYPE_LABELS.get(stype, stype)
            node  = FlowNode(label=label, shape_type=stype, is_branch=True)
            for path in shape.to_shapes:
                pnodes: List[FlowNode] = []
                pvis   = set(visited)
                self._walk_shape(path["toShape"], shape_map, pnodes, pvis, depth + 1, is_processroute, visited_sub_ids)
                node.branches.append(pnodes)
                node.branch_ids.append(path.get("identifier", ""))
            out.append(node)
            for nxt in shape.to_shapes:
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, visited_sub_ids)
            return

        if stype == "processroute":
            node = FlowNode(
                label      = "Process Route",
                shape_type = "processroute",
                is_branch  = True,
            )
            for path in shape.to_shapes:
                path_nodes: List[FlowNode] = []
                path_visited = set(visited)
                self._walk_shape(path["toShape"], shape_map, path_nodes, path_visited, depth + 1, is_processroute, visited_sub_ids)
                node.branches.append(path_nodes)
                path_id = path.get("identifier", "")
                if not path_id:
                    for pn in path_nodes:
                        if pn.shape_type == "processcall" and pn.is_subprocess:
                            path_id = pn.label
                            break
                node.branch_ids.append(path_id or "path")
            out.append(node)
            for nxt in shape.to_shapes:
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, False, visited_sub_ids)
            return

        if stype == "processcall":
            sub_id   = shape.config.get("sub_process_id", "")
            sub_proc = self.sub_by_id.get(sub_id)
            sub_name = self.known_names.get(sub_id, f"Sub-process {sub_id[:8]}") if sub_id else "Sub-process"

            node = FlowNode(
                label         = sub_name,
                shape_type    = "processcall",
                is_subprocess = True,
                sub_available = sub_proc is not None,
            )

            if sub_proc and sub_id not in visited_sub_ids:
                visited_sub_ids.add(sub_id)
                sub_shape_map = {s.name: s for s in sub_proc.shapes}
                sub_start     = next((s for s in sub_proc.shapes if s.shape_type == "start"), None)
                if sub_start:
                    sub_visited = set()
                    self._walk_shape(sub_start.name, sub_shape_map, node.children, sub_visited, depth + 1, False, visited_sub_ids)

            # Capture return path labels (Success/Failure) from dragpoints
            for dp in shape.to_shapes:
                ret_label = dp.get("identifier", "") or dp.get("text", "")
                ret_shape = dp.get("toShape", "")
                if ret_label and ret_shape:
                    ret_nodes = [n for n in node.children if n.label and ret_shape in str(n.label)]
                    node.return_paths[ret_label] = ret_nodes

            out.append(node)
            for nxt in shape.to_shapes:
                # Pass a COPY of visited_sub_ids so continuation nodes can also expand sub-processes
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, set(visited_sub_ids))
            return

        if stype == "connectoraction":
            if shape.connector:
                ct  = shape.connector.connector_type.upper()
                act = shape.connector.action_type
                lbl = f"{ct} — {act}"
            else:
                lbl = self._shape_label(shape) or "Connector"
            node = FlowNode(label=lbl, shape_type="connectoraction")
            out.append(node)
            for nxt in shape.to_shapes:
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, visited_sub_ids)
            return

        if stype == "map":
            node = FlowNode(label="Map", shape_type="map")
            out.append(node)
            for nxt in shape.to_shapes:
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, visited_sub_ids)
            return

        if stype == "tradingpartneraction":
            node = FlowNode(label="Trading Partner", shape_type="tradingpartneraction")
            out.append(node)
            for nxt in shape.to_shapes:
                self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, visited_sub_ids)
            return

        label = self._shape_label(shape) or TYPE_LABELS.get(stype, stype.title())
        node  = FlowNode(label=label, shape_type=stype)
        out.append(node)
        for nxt in shape.to_shapes:
            self._walk_shape(nxt["toShape"], shape_map, out, visited, depth, is_processroute, visited_sub_ids)

    # ── Label helper ──────────────────────────────────────────────────────────
    def _shape_label(self, shape) -> str:
        """Return best human-readable label for a shape."""
        if shape.label and shape.label.strip():
            return shape.label.strip()
        if shape.connector:
            ct  = shape.connector.connector_type.upper()
            act = shape.connector.action_type
            return f"{ct} {act}"
        return ""


# ─────────────────────────────────────────────────────────────────────────────
#  FlowTextConverter
#
#  Converts a FlowNode tree (produced by FlowGraphWalker) into a structured
#  plain-text description suitable for passing into an AI prompt.
#
#  Fully generic — works for any Boomi process at any depth:
#    main only / main + subs / main + subs + sub-subs / any nesting
#  Zero hardcoded process-specific text.
# ─────────────────────────────────────────────────────────────────────────────
class FlowTextConverter:

    def convert(self, process_name: str, nodes: List[FlowNode]) -> str:
        """
        Convert a FlowNode list into structured text.
        Entry point — call once per process.
        """
        lines = [f"Process: {process_name}", ""]
        self._nodes_to_lines(nodes, lines, depth=0, counter=[1])
        return "\n".join(lines)

    # ── Recursive node renderer ───────────────────────────────────────────────
    def _nodes_to_lines(
        self,
        nodes:   List[FlowNode],
        lines:   List[str],
        depth:   int,
        counter: List[int],   # mutable int — shared step counter per level
    ):
        indent = "  " * depth

        for node in nodes:
            stype = node.shape_type

            # ── Skip start/stop at sub-process level (already implied) ────────
            if depth > 0 and stype in ("start", "stop"):
                continue

            # ── Branch / Try-Catch / Decision ─────────────────────────────────
            if node.is_branch and node.branches:
                label = node.label or TYPE_LABELS.get(stype, stype.title())
                type_tag = TYPE_LABELS.get(stype, stype.upper())
                lines.append(f"{indent}Step {counter[0]}: [{type_tag}] {label}")
                counter[0] += 1

                for path_nodes, path_id in zip(node.branches, node.branch_ids):
                    if not path_nodes:
                        continue
                    path_label = f"Path '{path_id}'" if path_id else "Path"
                    lines.append(f"{indent}  {path_label}:")
                    sub_counter = [1]
                    self._nodes_to_lines(path_nodes, lines, depth + 2, sub_counter)

            # ── Sub-process ───────────────────────────────────────────────────
            elif node.is_subprocess:
                status = "expanded below" if node.sub_available else "XML not provided"
                lines.append(
                    f"{indent}Step {counter[0]}: [SUB-PROCESS] {node.label} ({status})"
                )
                counter[0] += 1

                if node.sub_available and node.children:
                    inner = [c for c in node.children
                             if c.shape_type not in ("start", "stop")]
                    if inner:
                        sub_counter = [1]
                        self._nodes_to_lines(inner, lines, depth + 2, sub_counter)

            # ── All other shapes ──────────────────────────────────────────────
            else:
                label    = node.label or TYPE_LABELS.get(stype, stype.title())
                type_tag = TYPE_LABELS.get(stype, stype.upper())
                lines.append(f"{indent}Step {counter[0]}: [{type_tag}] {label}")
                counter[0] += 1
