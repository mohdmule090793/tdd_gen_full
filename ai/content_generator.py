# ─────────────────────────────────────────────────────────────────────────────
#  ai/content_generator.py  — FIXED: robust fallbacks when AI returns empty JSON
# ─────────────────────────────────────────────────────────────────────────────
import re
from typing import Dict, List, Optional
from ai.openrouter_client import OpenRouterClient
from ai.prompts import PROMPTS
from parser.models import ProcessHierarchy, ProcessData


class ContentGenerator:

    def __init__(self, client: OpenRouterClient):
        self.client = client
        self.parsed_desc = None  # set by generate_all

    def generate_all(self, hierarchy: ProcessHierarchy, description: str = "", parsed_desc=None, review_mode: bool = False) -> Dict:
        """Generate all AI content. parsed_desc provides structured data from description.txt.
        If review_mode=True, only generate content needed for Sections 1-2 (faster)."""
        self.parsed_desc = parsed_desc  # store for use in individual generators
        content = {}
        print("\n[AI] Generating content via AI model...")

        print("  → Architecture overview...")
        content["architecture_overview"] = self._architecture_overview(
            hierarchy.main_process, hierarchy, description)

        if review_mode:
            # Only need scope_description for "About this Document" section
            print("  → Scope description...")
            content["scope_description"] = self._scope_description(hierarchy.main_process, description)
            # Fill in empty dicts/lists for sections we're not generating
            content["process_overviews"] = {}
            content["branch_descriptions"] = {}
            content["test_cases"] = self._test_cases_fallback(hierarchy)
            content["error_descriptions"] = []
            content["deployment_checklist"] = self._deployment_checklist_fallback(hierarchy)
            content["pii_fields"] = []
            content["monitoring_guidance"] = self._monitoring_fallback(hierarchy.main_process)
            content["missing_subprocess_descriptions"] = {}
            print("  ✓ AI content generation complete (review mode — Sections 1-2 only).\n")
            return content

        # Build flow text for every process from the XML graph walker
        from builder.flow_graph import FlowGraphWalker, FlowTextConverter
        walker    = FlowGraphWalker(hierarchy)
        converter = FlowTextConverter()
        flow_texts = {}
        for proc in hierarchy.all_processes:
            nodes = walker.walk(proc)
            flow_texts[proc.component_id] = converter.convert(proc.name, nodes)

        content["process_overviews"] = {}
        for proc in hierarchy.all_processes:
            print(f"  → Process overview: {proc.name}...")
            flow_text = flow_texts.get(proc.component_id, "")
            content["process_overviews"][proc.component_id] = self._process_overview(
                proc, description, flow_text)

        content["branch_descriptions"] = {}
        for proc in hierarchy.all_processes:
            branches = self._find_branches(proc)
            if branches:
                print(f"  → Branch descriptions: {proc.name}...")
                result = self._branch_descriptions(proc, branches)
                # FIXED: always guarantee at least fallback data
                content["branch_descriptions"][proc.component_id] = result or self._branch_fallback(proc, branches)

        print("  → Generating test cases...")
        test_cases = self._test_cases(hierarchy)
        content["test_cases"] = test_cases if len(test_cases) >= 3 else self._test_cases_fallback(hierarchy)

        print("  → Error scenario descriptions...")
        content["error_descriptions"] = self._error_descriptions(hierarchy.main_process)

        print("  → Deployment checklist...")
        checklist = self._deployment_checklist(hierarchy)
        content["deployment_checklist"] = checklist if len(checklist) >= 5 else self._deployment_checklist_fallback(hierarchy)

        payload_sample = self._get_payload_sample(hierarchy)
        if payload_sample:
            print("  → PII field analysis...")
            content["pii_fields"] = self._pii_analysis(hierarchy.main_process, payload_sample)
        else:
            content["pii_fields"] = []

        print("  → Monitoring guidance...")
        monitoring = self._monitoring_guidance(hierarchy.main_process)
        content["monitoring_guidance"] = monitoring if len(monitoring) >= 3 else self._monitoring_fallback(hierarchy.main_process)

        print("  → Scope description...")
        content["scope_description"] = self._scope_description(hierarchy.main_process, description)

        content["missing_subprocess_descriptions"] = {}
        for missing_id in hierarchy.missing_sub_ids:
            print(f"  → Inferring missing sub-process: {missing_id}...")
            content["missing_subprocess_descriptions"][missing_id] = self._infer_missing_subprocess(
                missing_id, hierarchy.main_process, description)

        print("  ✓ AI content generation complete.\n")
        return content

    # ── Individual generators ─────────────────────────────────────────────────

    def _architecture_overview(self, proc, hierarchy, description: str) -> str:
        if not proc:
            return "This integration connects source and target systems via Boomi."

        # Validate that description.txt matches the actual XML process
        desc_mismatch = False
        if self.parsed_desc and self.parsed_desc.source_process_name:
            src_name = self.parsed_desc.source_process_name
            xml_name = proc.name
            src_norm = re.sub(r'[^a-zA-Z0-9]', '', src_name).lower()
            xml_norm = re.sub(r'[^a-zA-Z0-9]', '', xml_name).lower()
            if src_norm != xml_norm and not (xml_norm in src_norm or src_norm in xml_norm):
                desc_mismatch = True
                print(f"    ⚠ Description.txt process name mismatch — using XML-only context")

        # Extract enriched context from XML
        source_connectors = self._extract_source_connectors(proc)
        target_connectors = self._extract_target_connectors(proc)
        map_transformations = self._extract_map_transformations(proc)
        sub_process_roles = self._extract_sub_process_roles(hierarchy)
        payload_formats = self._detect_payload_formats(proc)
        integration_pattern = self._detect_integration_pattern(proc)
        branch_points = sum(1 for s in proc.shapes if s.shape_type in ("branch", "decision", "businessrules"))
        error_handlers = sum(1 for s in proc.shapes if s.shape_type == "catcherrors")
        tracking_properties = self._extract_tracking_properties(proc)
        process_settings = self._extract_process_settings(proc)

        enriched_desc = description or proc.name
        if self.parsed_desc and not desc_mismatch:
            if self.parsed_desc.overview:
                enriched_desc = self.parsed_desc.overview
            if self.parsed_desc.business_context:
                enriched_desc += "\n\nBusiness Context: " + self.parsed_desc.business_context_as_text()

        prompt = PROMPTS["architecture_overview"].format(
            process_name        = proc.name,
            folder_path         = proc.folder_path,
            source_connectors   = source_connectors or "None",
            target_connectors   = target_connectors or "None",
            map_transformations = map_transformations or "None",
            sub_process_roles   = sub_process_roles or "None",
            payload_formats     = payload_formats or "None",
            integration_pattern = integration_pattern or "N/A",
            branch_points       = str(branch_points),
            error_handlers      = str(error_handlers),
            tracking_properties = tracking_properties or "None",
            process_settings    = process_settings or "N/A",
        )
        result = self.client.call(prompt)
        return result or self._fallback_architecture(proc, source_connectors, target_connectors, map_transformations, sub_process_roles)

    def _process_overview(self, proc: ProcessData, description: str, flow_text: str = "") -> str:
        """
        Generate a process overview paragraph from the XML graph walk text.
        flow_text is the structured flow produced by FlowTextConverter — covers
        any process at any depth: main, sub, sub-sub etc.
        Falls back to raw shape data if flow_text is empty.
        """
        # flow_text is unique per process — produced by FlowTextConverter walking
        # THAT process's own XML shape graph. Never mix in description.txt overview
        # (which describes the whole integration) as it causes all overviews to be identical.
        connectors = [f"{c.connector_type} ({c.action_type})" for c in proc.connectors]
        fallback   = f"Process: {proc.name}\nConnectors: {', '.join(connectors)}" if connectors else f"Process: {proc.name}"

        prompt = PROMPTS["process_overview"].format(
            process_name = proc.name,
            is_main      = proc.is_main,
            flow_text    = flow_text or fallback,
        )
        result = self.client.call(prompt)
        return result or f"The {proc.name} process handles integration operations."

    def _branch_descriptions(self, proc: ProcessData, branches: List) -> List[Dict]:
        prompt = PROMPTS["branch_descriptions"].format(
            process_name     = proc.name,
            branch_details   = str(branches),
            connector_details= "\n".join(f"{c.connector_type} ({c.action_type})" for c in proc.connectors),
        )
        result = self.client.call_json(prompt)
        return result if isinstance(result, list) and len(result) > 0 else []

    def _branch_fallback(self, proc: ProcessData, branches: List) -> List[Dict]:
        """Build branch descriptions purely from XML data when AI fails."""
        result = []
        for i, b in enumerate(branches[:4]):
            paths = b.get("paths", [])
            result.append({
                "branch_number": i + 1,
                "description":   f"Branch {i+1} — parallel processing path",
                "purpose":       f"Handles path {i+1} of parallel execution",
                "connector":     "See shape flow",
                "success_path":  paths[0]["to"] if len(paths) > 0 else "N/A",
                "failure_path":  paths[1]["to"] if len(paths) > 1 else "N/A",
            })
        return result

    def _test_cases(self, hierarchy: ProcessHierarchy) -> List[Dict]:
        proc = hierarchy.main_process
        if not proc:
            return []
        br_fields  = [f.split("(")[0].strip() for br in proc.business_rules for f in br.fields]
        connectors = [f"{c.connector_type} ({c.action_type})" for c in proc.connectors]
        error_paths= [f"{ep.shape_name}: {ep.success_path} / error: {ep.error_path}" for ep in proc.error_paths]
        prompt = PROMPTS["test_cases"].format(
            process_name    = proc.name,
            business_rules  = ", ".join(br_fields) if br_fields else "N/A",
            connectors      = ", ".join(connectors),
            error_paths     = "\n".join(error_paths[:5]),
            message_payloads= "\n".join(proc.message_payloads[:2]),
        )
        result = self.client.call_json(prompt)
        return result if isinstance(result, list) and len(result) >= 3 else []

    def _test_cases_fallback(self, hierarchy: ProcessHierarchy) -> List[Dict]:
        """Generate test cases from process XML data when AI fails."""
        proc = hierarchy.main_process
        cases = [
            {"id":1,"description":f"Process starts successfully and {proc.name if proc else 'integration'} initialises","expected_result":"Success","outcome":"Success"},
            {"id":2,"description":"Valid data retrieved and processed through success path","expected_result":"Success","outcome":"Success"},
        ]
        if proc:
            for i, ep in enumerate(proc.error_paths[:3]):
                cases.append({"id":len(cases)+1,
                    "description":f"Error caught by {ep.shape_name} (catchAll={ep.catch_all}, retry={ep.retry_count})",
                    "expected_result":"Error","outcome":"Error"})
            for i, br in enumerate(proc.business_rules[:3]):
                cases.append({"id":len(cases)+1,
                    "description":f"Business rule '{br.profile_name}' passes validation",
                    "expected_result":"Success","outcome":"Success"})
                cases.append({"id":len(cases)+1,
                    "description":f"Business rule '{br.profile_name}' rejects invalid data",
                    "expected_result":"Error","outcome":"Error"})
            for c in proc.connectors[:2]:
                cases.append({"id":len(cases)+1,
                    "description":f"{c.connector_type.upper()} {c.action_type} connector fails — error handling triggered",
                    "expected_result":"Error","outcome":"Error"})
        return cases

    def _deployment_checklist(self, hierarchy: ProcessHierarchy) -> List[Dict]:
        proc = hierarchy.main_process
        if not proc:
            return []
        connectors  = list({c.connector_type for c in proc.connectors})
        sub_names   = [sp.name for sp in hierarchy.sub_processes]
        missing_names = [getattr(hierarchy, "known_sub_names", {}).get(mid, mid[:8]) for mid in hierarchy.missing_sub_ids]
        all_subs    = sub_names + missing_names
        map_ids     = [m.get("label") or m.get("map_id","") for m in proc.maps]
        extensions  = list({c.connection_id for c in proc.connectors if c.connection_id})
        prompt = PROMPTS["deployment_checklist"].format(
            process_name = proc.name,
            connectors   = ", ".join(connectors),
            maps         = ", ".join(map_ids) if map_ids else "N/A",
            sub_processes= ", ".join(all_subs) if all_subs else "None",
            extensions   = ", ".join(extensions[:6]),
        )
        result = self.client.call_json(prompt)
        return result if isinstance(result, list) and len(result) >= 5 else []

    def _deployment_checklist_fallback(self, hierarchy: ProcessHierarchy) -> List[Dict]:
        """Build checklist from process data when AI fails."""
        proc = hierarchy.main_process
        known_names = getattr(hierarchy, "known_sub_names", {})
        items = [
            {"step":1,"item":f"Deploy main process '{proc.name if proc else 'process'}' component to target Atom/Cloud","owner":"Developer"},
            {"step":2,"item":"Update all connection extensions per environment","owner":"Developer"},
            {"step":3,"item":"Update [FWK]_PROCESS_REFERENCE_TABLE cross-reference entry","owner":"Developer"},
        ]
        if proc:
            for i, c in enumerate(proc.connectors):
                items.append({"step":len(items)+1,
                    "item":f"Configure {c.connector_type.upper()} connection ({c.connection_id or 'N/A'}) extensions for target environment",
                    "owner":"Developer"})
            for mid in hierarchy.missing_sub_ids:
                name = known_names.get(mid, f"sub-process {mid[:8]}")
                items.append({"step":len(items)+1,
                    "item":f"Deploy sub-process '{name}' to target Atom/Cloud",
                    "owner":"Developer"})
        items.append({"step":len(items)+1,"item":"Run unit test cases and confirm expected outcomes","owner":"QA"})
        items.append({"step":len(items)+1,"item":"Obtain approver sign-off before PROD promotion","owner":"Approver"})
        return items

    def _error_descriptions(self, proc) -> List[Dict]:
        if not proc:
            return []
        error_paths = [f"{ep.shape_name}: success→{ep.success_path}, error→{ep.error_path}" for ep in proc.error_paths]
        status_codes= list({d.value for d in proc.ddps if "statuscode" in d.property_id.lower() and d.value_type == "static"})
        prompt = PROMPTS["error_descriptions"].format(
            process_name    = proc.name,
            error_paths     = "\n".join(error_paths),
            message_payloads= "\n".join(proc.message_payloads[:2]),
            status_codes    = ", ".join(status_codes),
        )
        result = self.client.call_json(prompt)
        return result if isinstance(result, list) else []

    def _pii_analysis(self, proc, payload: str) -> List[Dict]:
        if not proc:
            return []
        prompt = PROMPTS["pii_analysis"].format(payload_sample=payload[:1500], process_name=proc.name)
        result = self.client.call_json(prompt)
        return result if isinstance(result, list) else []

    def _monitoring_guidance(self, proc) -> List[str]:
        if not proc:
            return []
        tracking = [d.property_name for d in proc.ddps if "tracking" in d.property_name.lower()]
        error_paths = [f"{ep.shape_name}: {ep.error_path}" for ep in proc.error_paths[:4]]
        prompt = PROMPTS["monitoring_guidance"].format(
            process_name  = proc.name,
            settings      = str(proc.settings),
            error_paths   = "\n".join(error_paths),
            connectors    = ", ".join({c.connector_type for c in proc.connectors}),
            tracking_props= ", ".join(tracking) if tracking else "ProcessName, ExecutionID",
        )
        result = self.client.call_json(prompt)
        return result if isinstance(result, list) and len(result) >= 3 else []

    def _monitoring_fallback(self, proc) -> List[str]:
        name = proc.name if proc else "this process"
        return [
            f"Navigate to Manage → Process Reporting in Boomi AtomSphere to monitor {name}.",
            "Filter by process name to find specific executions.",
            "Use ProcessName and ExecutionID dynamic properties to correlate executions end-to-end.",
            f"processLogOnErrorOnly={proc.settings.get('processLogOnErrorOnly','false') if proc else 'false'} — full logs generated for every execution." if proc else "Full process logs generated for every execution.",
            f"allowSimultaneous={proc.settings.get('allowSimultaneous','false') if proc else 'false'} — monitor for concurrent execution issues." if proc else "Monitor for concurrent execution issues.",
            "Check error handler sub-process logs for details on any unrecoverable failures.",
        ]

    def _scope_description(self, proc, description: str) -> str:
        if not proc:
            return description or "Integration scope to be defined."
        sources = list({c.connector_type for c in proc.connectors if c.action_type == "Listen"})
        targets = list({c.connector_type for c in proc.connectors if c.action_type in ("Send","Get")})
        ops     = list({c.action_type for c in proc.connectors})
        prompt  = PROMPTS["scope_description"].format(
            process_name   = proc.name,
            source_systems = ", ".join(sources) if sources else "Scheduled",
            target_systems = ", ".join(targets) if targets else "N/A",
            description    = description or proc.name,
            operations     = ", ".join(ops),
        )
        result = self.client.call(prompt)
        return result or description or f"The {proc.name} process integrates source and target systems."

    def _infer_missing_subprocess(self, sub_id: str, parent, description: str) -> str:
        parent_name = parent.name if parent else "Unknown"
        prompt = PROMPTS["infer_missing_subprocess"].format(
            sub_process_id     = sub_id,
            parent_process_name= parent_name,
            parent_description = description,
            context            = f"Referenced in {parent_name}",
        )
        result = self.client.call(prompt)
        return result or ""

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _extract_source_connectors(self, proc) -> str:
        """Extract source (Listen) connectors with types."""
        sources = []
        for c in proc.connectors:
            if c.action_type == "Listen":
                ct = c.connector_type.replace("solacetpp-", "Solace ").replace("-", " ").title()
                sources.append(f"{ct} (Listen)")
        return ", ".join(sources) if sources else ""

    def _extract_target_connectors(self, proc) -> str:
        """Extract target (Send/Get) connectors with types."""
        targets = []
        for c in proc.connectors:
            if c.action_type in ("Send", "Get"):
                ct = c.connector_type.replace("solacetpp-", "Solace ").replace("-", " ").title()
                targets.append(f"{ct} ({c.action_type})")
        return ", ".join(targets) if targets else ""

    def _extract_map_transformations(self, proc) -> str:
        """Extract map transformations with inferred format conversions."""
        maps = []
        for m in proc.maps:
            label = m.get("label", m.get("map_id", "Map"))
            # Infer format from map name
            fmt = self._infer_map_format(label)
            if fmt:
                maps.append(f"{label} ({fmt})")
            else:
                maps.append(label)
        return ", ".join(maps) if maps else ""

    def _infer_map_format(self, map_name: str) -> str:
        """Infer data format from map name keywords."""
        name_lower = map_name.lower()
        formats = []
        if any(k in name_lower for k in ["edi", "x12", "810", "850", "856", "997", "999", "ta1"]):
            formats.append("EDI")
        if any(k in name_lower for k in ["json"]):
            formats.append("JSON")
        if any(k in name_lower for k in ["xml"]):
            formats.append("XML")
        if any(k in name_lower for k in ["csv", "flat", "delimited"]):
            formats.append("CSV/Flat")
        if any(k in name_lower for k in ["db", "database", "sql"]):
            formats.append("Database")
        return " → ".join(formats) if len(formats) >= 2 else (formats[0] if formats else "")

    def _extract_sub_process_roles(self, hierarchy) -> str:
        """Extract sub-process names with inferred roles."""
        roles = []
        for sp in hierarchy.sub_processes:
            role = self._infer_subprocess_role(sp.name)
            roles.append(f"{sp.name} ({role})")
        return ", ".join(roles) if roles else ""

    def _infer_subprocess_role(self, name: str) -> str:
        """Infer sub-process role from name keywords."""
        name_lower = name.lower()
        if any(k in name_lower for k in ["audit", "log", "track"]):
            return "audit logging"
        if any(k in name_lower for k in ["exception", "error", "fault", "fail"]):
            return "exception handling"
        if any(k in name_lower for k in ["send", "outbound", "route", "deliver"]):
            return "outbound routing"
        if any(k in name_lower for k in ["retrieve", "fetch", "get", "query"]):
            return "data retrieval"
        if any(k in name_lower for k in ["transform", "map", "convert"]):
            return "data transformation"
        if any(k in name_lower for k in ["set_", "set "]):
            return "property setting"
        if any(k in name_lower for k in ["notify", "email", "mail"]):
            return "notification"
        return "processing"

    def _detect_payload_formats(self, proc) -> str:
        """Detect data formats from message payloads and map names."""
        formats = set()
        for msg in proc.message_payloads:
            if msg.strip().startswith("[") or msg.strip().startswith("{"):
                formats.add("JSON")
            elif msg.strip().startswith("<"):
                formats.add("XML")
            elif "ISA*" in msg or "ST*" in msg:
                formats.add("EDI X12")
        # Also check map names
        for m in proc.maps:
            label = m.get("label", m.get("map_id", "")).lower()
            if any(k in label for k in ["edi", "x12", "810", "850", "856"]):
                formats.add("EDI X12")
            if "json" in label:
                formats.add("JSON")
            if "xml" in label:
                formats.add("XML")
        return ", ".join(sorted(formats)) if formats else ""

    def _detect_integration_pattern(self, proc) -> str:
        """Detect integration pattern from connector actions."""
        has_listen = any(c.action_type == "Listen" for c in proc.connectors)
        has_send = any(c.action_type == "Send" for c in proc.connectors)
        has_get = any(c.action_type == "Get" for c in proc.connectors)
        has_http = any(c.connector_type in ("http", "wss") for c in proc.connectors)

        if has_listen and has_send:
            return "Event-driven (asynchronous message processing)"
        if has_http and has_send:
            return "Request-response (synchronous API)"
        if has_listen and not has_send:
            return "Event-driven (message consumption)"
        if has_get:
            return "Data retrieval (polling/scheduled)"
        if proc.settings.get("updateRunDates") == "true":
            return "Batch (scheduled execution)"
        return "Integration process"

    def _extract_tracking_properties(self, proc) -> str:
        """Extract DDPs used for tracking/correlation."""
        tracking = []
        for d in proc.ddps:
            name = d.property_name.replace("Dynamic Document Property - ", "").replace("Dynamic Process Property - ", "")
            if any(k in name.lower() for k in ["tracking", "execution", "processname", "trace", "correlation", "id"]):
                tracking.append(name)
        return ", ".join(tracking) if tracking else ""

    def _extract_process_settings(self, proc) -> str:
        """Extract relevant process settings."""
        settings = []
        s = proc.settings or {}
        if s.get("allowSimultaneous") == "true":
            settings.append("Concurrent execution: enabled")
        elif s.get("allowSimultaneous") == "false":
            settings.append("Concurrent execution: disabled")
        if s.get("processLogOnErrorOnly") == "true":
            settings.append("Logging: error-only")
        if s.get("stopProcessingIfZeroDocuments") == "true":
            settings.append("Zero-document stop: enabled")
        if s.get("updateRunDates") == "true":
            settings.append("Run date tracking: enabled")
        return ", ".join(settings) if settings else ""

    def _fallback_architecture(self, proc, source_ct, target_ct, maps, sub_roles) -> str:
        """Generate fallback architecture paragraph from XML data when AI fails."""
        parts = []
        if source_ct:
            parts.append(f"The integration receives data from {source_ct}.")
        if target_ct:
            parts.append(f"Processed data is sent to {target_ct}.")
        if maps:
            parts.append(f"Data transformations are applied via {maps}.")
        if sub_roles:
            parts.append(f"The process delegates specialized tasks to sub-processes: {sub_roles}.")
        if proc.folder_path:
            org = proc.folder_path.split("/")[0]
            parts.append(f"This integration follows the {org} Foundation Architecture.")
        return " ".join(parts) if parts else f"The {proc.name} process orchestrates data flow across configured connectors."

    def _summarize_shapes(self, proc: ProcessData) -> str:
        counts = {}
        for s in proc.shapes:
            counts[s.shape_type] = counts.get(s.shape_type, 0) + 1
        return ", ".join(f"{v} {k}" for k, v in counts.items())

    def _find_branches(self, proc: ProcessData) -> List:
        branches = []
        for s in proc.shapes:
            if s.shape_type == "branch":
                paths = [{"path": dp["identifier"], "to": dp["toShape"]} for dp in s.to_shapes]
                branches.append({"shape": s.name, "paths": paths})
        return branches

    def _get_payload_sample(self, hierarchy: ProcessHierarchy) -> str:
        for proc in hierarchy.all_processes:
            for msg in proc.message_payloads:
                if len(msg) > 100 and "{" in msg and "<html" not in msg.lower():
                    return msg
        return ""
