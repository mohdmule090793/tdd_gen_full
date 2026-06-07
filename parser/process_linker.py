# ─────────────────────────────────────────────────────────────────────────────
#  parser/process_linker.py  — DYNAMIC: no hardcoded sub-process names
#
#  Sub-process names come from:
#  1. The XML processName attribute (if provided in the processcall shape)
#  2. The parsed ProcessData.name (if sub XML is provided)
#  3. A generic label derived from the sub-process UUID (last resort)
# ─────────────────────────────────────────────────────────────────────────────
from typing import List, Dict
from parser.models import ProcessData, ProcessHierarchy


class ProcessLinker:

    def link(self, processes: List[ProcessData], parsed_desc=None, process_routes=None) -> ProcessHierarchy:
        """
        Link processes into hierarchy.
        parsed_desc: optional ParsedDescription — provides sub-process names
        from description.txt when sub XMLs are not supplied.
        process_routes: optional list of ProcessRouteInfo — route-referenced
        processes also count as referenced (not main).
        """
        hierarchy = ProcessHierarchy()

        if not processes:
            return hierarchy

        by_id = {p.component_id: p for p in processes}
        referenced_sub_ids = set()
        for p in processes:
            for sub_id in p.sub_process_ids:
                referenced_sub_ids.add(sub_id)

        # Also mark processes referenced by process routes
        if process_routes:
            for route in process_routes:
                for entry in route.entries:
                    referenced_sub_ids.add(entry.process_id)

        hierarchy.process_routes = process_routes or []

        # Main = not referenced by any other process
        mains = [p for p in processes if p.component_id not in referenced_sub_ids]
        subs  = [p for p in processes if p.component_id in referenced_sub_ids]

        if len(mains) == 1:
            hierarchy.main_process = mains[0]
        elif len(mains) > 1:
            mains.sort(key=lambda p: len(p.sub_process_ids), reverse=True)
            hierarchy.main_process = mains[0]
            subs = subs + mains[1:]
        else:
            hierarchy.main_process = processes[0]
            subs = processes[1:]

        hierarchy.main_process.is_main = True
        for sp in subs:
            sp.is_main = False
            sp.parent_id = hierarchy.main_process.component_id

        hierarchy.sub_processes = subs
        hierarchy.all_processes = [hierarchy.main_process] + subs

        # ── Build dynamic sub-process name map ───────────────────────────────
        # Priority: name from provided XML > name from processcall shape config > short UUID
        dynamic_names: Dict[str, str] = {}

        # Names from provided XML files
        for p in processes:
            dynamic_names[p.component_id] = p.name

        # Names from processcall shape config in the main process XML
        if hierarchy.main_process:
            for shape in hierarchy.main_process.shapes:
                if shape.shape_type == "processcall":
                    sub_id   = shape.config.get("sub_process_id", "")
                    sub_name = shape.config.get("sub_process_name", "")
                    if sub_id and sub_name and sub_id not in dynamic_names:
                        dynamic_names[sub_id] = sub_name

        # Names from description.txt "Sub Process Component Names" field
        # These are matched positionally to missing sub IDs in call order
        if parsed_desc and parsed_desc.sub_process_names:
            desc_names = parsed_desc.sub_process_names
            # Find missing IDs in call order from main process shapes
            call_order = []
            if hierarchy.main_process:
                for shape in hierarchy.main_process.shapes:
                    if shape.shape_type == "processcall":
                        sid = shape.config.get("sub_process_id", "")
                        if sid and sid not in [p.component_id for p in processes]:
                            if sid not in call_order:
                                call_order.append(sid)
            # Map positionally: first desc name → first missing ID etc.
            for i, sid in enumerate(call_order):
                if sid not in dynamic_names and i < len(desc_names):
                    dynamic_names[sid] = desc_names[i]

        hierarchy.known_sub_names = dynamic_names

        # ── Deduplicated missing sub-process IDs ─────────────────────────────
        provided_ids = set(by_id.keys())
        seen_missing = set()
        if hierarchy.main_process:
            for sub_id in hierarchy.main_process.sub_process_ids:
                if sub_id not in provided_ids and sub_id not in seen_missing:
                    seen_missing.add(sub_id)
                    hierarchy.missing_sub_ids.append(sub_id)
                    name = dynamic_names.get(sub_id, "")
                    label = f"'{name}'" if name else f"(UUID: {sub_id[:8]}...)"
                    print(f"  ⚠ Sub-process XML not provided: {sub_id} {label}")

        print(f"\n  Process Hierarchy:")
        print(f"  Main:  {hierarchy.main_process.name} ({hierarchy.main_process.component_id})")
        for sp in hierarchy.sub_processes:
            print(f"  Sub:   {sp.name} ({sp.component_id})")
        if hierarchy.missing_sub_ids:
            print(f"  Missing ({len(hierarchy.missing_sub_ids)} unique): {hierarchy.missing_sub_ids}")

        return hierarchy
