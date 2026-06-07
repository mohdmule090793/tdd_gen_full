# ─────────────────────────────────────────────────────────────────────────────
#  builder/tdd_builder.py  — FIXED: flow diagram, scheduling, numbering,
#                             sub-process naming, appendix payload
# ─────────────────────────────────────────────────────────────────────────────
import os
import re
from datetime import date, datetime
from typing import Dict, List, Optional
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from builder.styles import (
    add_heading, add_paragraph, add_bullet, add_numbered,
    add_code_block, add_page_break, setup_document, hex_to_rgb
)
from builder.tables import (
    build_revision_table, build_references_table, build_fwk_reference_table,
    build_audit_props_table, build_ddp_inventory_table,
    build_mapping_table, build_branch_breakdown_table, build_business_rules_table,
    build_env_config_table,
    build_dependency_map_table, build_process_settings_table,
    build_deployment_checklist_table, build_unit_test_table, build_pii_table,
    build_auth_table, build_metadata_table
)
from parser.models import ProcessHierarchy, ProcessData
from config.settings import (
    COLORS, DEFAULT_REVISION, FONT_NAME
)


PLACEHOLDER_TEXT = (
    "⚠  This section was not found in the reference TDD. "
    "Please copy it from your reference TDD template."
)

class TDDBuilder:

    def __init__(self, hierarchy: ProcessHierarchy,
                 preserved: Dict, ai_content: Dict):
        self.hierarchy   = hierarchy
        self.preserved   = preserved
        self.ai          = ai_content
        self.parsed_desc = ai_content.get("parsed_desc", None)  # structured description
        self.doc         = Document()
        setup_document(self.doc)
        # Known sub-process names from linker
        self.known_sub_names = getattr(hierarchy, "known_sub_names", {})

    def build(self, output_path: str) -> str:
        print("[Builder] Assembling TDD document...")
        proc = self.hierarchy.main_process
        # Unique filenames with datetime
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        proc_name = proc.name if proc else "process"
        safe_name = re.sub(r'[^a-zA-Z0-9]+', '_', proc_name).strip('_')
        base_name = f"{safe_name}_{timestamp}"
        output_dir = os.path.dirname(output_path) or "output"
        # Rename output_path to include timestamp
        output_path = os.path.join(output_dir, f"{base_name}.docx")
        self._svg_path    = os.path.join(output_dir, f"{base_name}_flow.svg")
        self._drawio_path = os.path.join(output_dir, f"{base_name}_flow.drawio")

        self._title_page(proc)
        add_page_break(self.doc)
        self._table_of_contents()
        add_page_break(self.doc)
        self._about_document(proc)
        add_page_break(self.doc)
        self._section_1_introduction(proc)
        add_page_break(self.doc)
        self._section_2_architecture(proc)
        add_page_break(self.doc)

        # ── Section counter starts at 3 ───────────────────────────────────────
        sec = 3

        # Main process overview
        self._process_overview_section(proc, str(sec), is_main=True)
        sec += 1
        add_page_break(self.doc)

        # Sub-process overviews (provided XMLs) — skip [FWK] framework processes
        for sp in self.hierarchy.sub_processes:
            if sp.name.startswith("[FWK]") or sp.name.startswith("[FWK_"):
                continue
            self._process_overview_section(sp, str(sec), is_main=False)
            sec += 1
            add_page_break(self.doc)

        # Missing sub-process stubs — skip [FWK] framework processes (no XML expected)
        for mid in self.hierarchy.missing_sub_ids:
            name = self.known_sub_names.get(mid, f"Sub-process {mid[:8]}...")
            if name.startswith("[FWK]") or name.startswith("[FWK_"):
                continue
            self._missing_subprocess_section(mid, name, str(sec))
            sec += 1
            add_page_break(self.doc)

        # DDP inventory section removed

        # Remaining fixed sections
        self._section_mapping(proc, sec);          sec += 1; add_page_break(self.doc)
        # Section 9 Error Handling removed
        # Sections Extensions and Env Config removed per request
        self._section_dependency_map(proc, sec);   sec += 1; add_page_break(self.doc)
        self._section_monitoring(proc, sec);       sec += 1; add_page_break(self.doc)
        self._section_security(proc, sec);         sec += 1; add_page_break(self.doc)
        self._section_settings(proc, sec);         sec += 1; add_page_break(self.doc)
        self._section_deployment(sec);             sec += 1; add_page_break(self.doc)
        self._section_unit_tests(sec);             sec += 1; add_page_break(self.doc)
        self._section_appendix(proc, sec)

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        self.doc.save(output_path)
        print(f"  ✓ TDD saved to: {output_path}")
        return output_path

    # ─────────────────────────────────────────────────────────────────────────
    #  Title Page
    # ─────────────────────────────────────────────────────────────────────────
    def _table_of_contents(self):
        """
        Insert a Table of Contents page using Word's built-in TOC field.
        Word populates page numbers automatically when the user opens the doc
        and selects Update Field (or it auto-updates on open).
        Collects Heading 1, 2, 3 styles — all section headings in the TDD.
        """
        from docx.oxml.ns import qn
        from docx.oxml   import OxmlElement
        from docx.shared import Pt, RGBColor
        from builder.styles import FONT_NAME, COLORS

        # ── Heading ───────────────────────────────────────────────────────────
        heading = self.doc.add_paragraph()
        heading.style = self.doc.styles["Heading 1"]
        run = heading.add_run("Table of Contents")
        run.font.name = FONT_NAME
        run.font.size = Pt(16)
        run.font.color.rgb = RGBColor(*hex_to_rgb(COLORS["blue_dark"]))
        self.doc.add_paragraph()

        # ── Instruction note ──────────────────────────────────────────────────
        note = self.doc.add_paragraph()
        nr = note.add_run(
            'Right-click the table below in Microsoft Word and select '
            '"Update Field" to populate page numbers.'
        )
        nr.font.size   = Pt(9)
        nr.font.name   = FONT_NAME
        nr.font.italic = True
        nr.font.color.rgb = RGBColor(*hex_to_rgb("888888"))
        self.doc.add_paragraph()

        # ── TOC field ─────────────────────────────────────────────────────────
        # \o "1-3" = collect Heading 1-3
        # \h       = make entries clickable hyperlinks
        # \z       = hide tab/page in web view
        # \u       = use paragraph outline level
        para = self.doc.add_paragraph()

        fld_begin = OxmlElement("w:fldChar")
        fld_begin.set(qn("w:fldCharType"), "begin")
        fld_begin.set(qn("w:dirty"), "true")   # forces Word to update on open

        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = ' TOC \\o "1-3" \\h \\z \\u '

        fld_sep = OxmlElement("w:fldChar")
        fld_sep.set(qn("w:fldCharType"), "separate")

        placeholder_r = OxmlElement("w:r")
        placeholder_t = OxmlElement("w:t")
        placeholder_t.text = "[ Right-click this area in Word then select Update Field ]"
        placeholder_r.append(placeholder_t)

        fld_end = OxmlElement("w:fldChar")
        fld_end.set(qn("w:fldCharType"), "end")

        run_begin = OxmlElement("w:r")
        run_begin.append(fld_begin)

        run_instr = OxmlElement("w:r")
        run_instr.append(instr)

        run_sep = OxmlElement("w:r")
        run_sep.append(fld_sep)

        run_end = OxmlElement("w:r")
        run_end.append(fld_end)

        para._p.append(run_begin)
        para._p.append(run_instr)
        para._p.append(run_sep)
        para._p.append(placeholder_r)
        para._p.append(run_end)

    def _title_page(self, proc):
        name = proc.name if proc else "Integration Process"

        # ── Org / company name — derived from folder_path root ───────────────
        folder  = getattr(proc, "folder_path", "") if proc else ""
        org     = folder.split("/")[0] if folder and "/" in folder else folder or "Boomi Integration"

        # ── Company / org name (large, top) ──────────────────────────────────
        self.doc.add_paragraph()
        p0 = self.doc.add_paragraph(); p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r0 = p0.add_run(org)
        r0.bold = True; r0.font.size = Pt(26)
        r0.font.color.rgb = RGBColor(*hex_to_rgb(COLORS["blue_dark"]))
        r0.font.name = FONT_NAME

        # ── TDD label ────────────────────────────────────────────────────────
        self.doc.add_paragraph()
        p = self.doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run("Boomi Technical Design Document")
        r.bold = True; r.font.size = Pt(20)
        r.font.color.rgb = RGBColor(*hex_to_rgb(COLORS["blue_med"]))
        r.font.name = FONT_NAME

        # ── Process name ─────────────────────────────────────────────────────
        self.doc.add_paragraph()
        p2 = self.doc.add_paragraph(); p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r2 = p2.add_run(name)
        r2.bold = True; r2.font.size = Pt(16)
        r2.font.color.rgb = RGBColor(*hex_to_rgb(COLORS["blue_dark"]))
        r2.font.name = FONT_NAME

        # ── Version and date ─────────────────────────────────────────────────
        self.doc.add_paragraph()
        p3 = self.doc.add_paragraph(); p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r3 = p3.add_run(f"Version 1.0  |  {date.today().strftime('%d-%m-%Y')}")
        r3.font.size = Pt(11); r3.font.name = FONT_NAME
        r3.font.color.rgb = RGBColor(*hex_to_rgb("777777"))

        # ── Revision History ─────────────────────────────────────────────────
        self.doc.add_paragraph()
        add_paragraph(self.doc, "Revision History:", bold=True,
                      font_size=11, color=COLORS["blue_dark"])
        self.doc.add_paragraph()

        # Dynamic: use process metadata for author; today's date auto-filled
        created_by = getattr(proc, "created_by", "") if proc else ""
        # Extract just the name part before @ if it's an email
        if created_by and "@" in created_by:
            created_by = created_by.split("@")[0].replace(".", " ").title()
        revision = dict(DEFAULT_REVISION)
        revision["author"] = created_by or "TBD"
        build_revision_table(self.doc, revision)

    # ─────────────────────────────────────────────────────────────────────────
    #  About This Document
    # ─────────────────────────────────────────────────────────────────────────
    def _about_document(self, proc):
        add_heading(self.doc, "About this Document", 1)
        add_heading(self.doc, "Purpose", 2)
        desc_mismatch = self._check_description_mismatch(proc)
        if self.parsed_desc and self.parsed_desc.overview and not desc_mismatch:
            purpose_text = (
                f"The purpose of this Technical Design Document is to present the technical "
                f"specifications for the {proc.name if proc else 'integration'} process. "
                f"{self.parsed_desc.overview}"
            )
        else:
            description = self.ai.get("description", "")
            sentences = [s.strip() for s in description.replace("\n"," ").split(".") if len(s.strip()) > 20]
            desc_preview = ". ".join(sentences[:2]) + "." if sentences else ""
            purpose_text = (
                f"The purpose of this Technical Design Document is to present the technical "
                f"specifications for the {proc.name if proc else 'integration'} process. "
                f"{desc_preview}"
            )
        add_paragraph(self.doc, purpose_text, font_size=10)
        self.doc.add_paragraph()

        add_heading(self.doc, "Intended Audience", 2)
        audience = self.preserved.get("intended_audience") or []
        if audience:
            add_paragraph(self.doc, "This document will help:", font_size=10)
            for item in audience:
                if item and len(item) > 1:
                    add_bullet(self.doc, item)
        else:
            add_paragraph(self.doc, PLACEHOLDER_TEXT, font_size=10, color="AA5500")

        self.doc.add_paragraph()
        add_heading(self.doc, "Scope of the Document", 2)
        scope_text = self.ai.get("scope_description", "")
        add_paragraph(self.doc,
            scope_text or f"This document covers the technical design of the "
            f"{proc.name if proc else 'integration'} Boomi process, including connector "
            f"configurations, error handling, mapping logic, and deployment specifications.",
            font_size=10)

    def _check_description_mismatch(self, proc) -> bool:
        """Check if description.txt describes a different process than the loaded XML."""
        if not self.parsed_desc or not self.parsed_desc.source_process_name or not proc:
            return False
        src_name = self.parsed_desc.source_process_name
        xml_name = proc.name
        src_norm = re.sub(r'[^a-zA-Z0-9]', '', src_name).lower()
        xml_norm = re.sub(r'[^a-zA-Z0-9]', '', xml_name).lower()
        return src_norm != xml_norm and not (xml_norm in src_norm or src_norm in xml_norm)

    # ─────────────────────────────────────────────────────────────────────────
    #  Section 1 — Introduction (DYNAMIC: generated from XML data)
    # ─────────────────────────────────────────────────────────────────────────
    def _section_1_introduction(self, proc):
        add_heading(self.doc, "1\tIntroduction", 1)
        
        # Dynamic introduction from XML
        intro_text = self._generate_introduction(proc)
        add_paragraph(self.doc, intro_text, font_size=10)
        self.doc.add_paragraph()

        add_heading(self.doc, "1.1\tScope", 2)
        scope_items = self._generate_scope(proc)
        for item in scope_items:
            add_bullet(self.doc, item)
        self.doc.add_paragraph()

        # Keep 1.2 Out of Scope as-is
        add_heading(self.doc, "1.2\tOut of Scope", 2)
        add_paragraph(self.doc, "We understand that Boomi will not include the functionality below.", font_size=10)
        add_bullet(self.doc, "Creation and management of credentials, profiles, or permission sets in target systems.")
        add_bullet(self.doc, "Infra / Network connectivity and DNS resolution.")
        add_bullet(self.doc, "Upstream system changes or API contract modifications.")
        add_bullet(self.doc, "Creation and maintenance of OAuth tokens or connected app credentials.")
        self.doc.add_paragraph()

        add_heading(self.doc, "1.3\tAssumptions and Dependencies", 2)
        assumptions = self._generate_assumptions(proc)
        for item in assumptions:
            add_bullet(self.doc, item)
        self.doc.add_paragraph()

        add_heading(self.doc, "1.4\tReferences", 2)
        add_paragraph(self.doc,
            "Please refer to the below document for the Foundation Architecture, TDD and "
            "Developer Handbook to build integrations as per the agreed standard.", font_size=10)
        self.doc.add_paragraph()
        ref_rows = self._generate_references(proc)
        build_references_table(self.doc, ref_rows)

    def _generate_introduction(self, proc) -> str:
        """Generate dynamic introduction from XML process data."""
        if not proc:
            return "This document describes the technical details of the integration process."
        
        # Extract org name from folder_path
        org_name = ""
        if proc.folder_path:
            parts = proc.folder_path.split("/")
            if parts:
                org_name = parts[0]
        
        # Build connector summary
        connectors = proc.connectors
        listen_connectors = [c for c in connectors if c.action_type == "Listen"]
        send_connectors = [c for c in connectors if c.action_type == "Send"]
        get_connectors = [c for c in connectors if c.action_type == "Get"]
        
        source_systems = []
        target_systems = []
        
        for c in listen_connectors:
            ct = c.connector_type.replace("solacetpp-", "Solace ").replace("-", " ").title()
            source_systems.append(ct)
        
        for c in send_connectors + get_connectors:
            ct = c.connector_type.replace("solacetpp-", "Solace ").replace("-", " ").title()
            if ct not in target_systems:
                target_systems.append(ct)
        
        source_text = ", ".join(source_systems) if source_systems else "Scheduled/Event-driven"
        target_text = ", ".join(target_systems) if target_systems else "N/A"
        
        intro = (
            f"This document describes the technical details of the {proc.name} process. "
            f"This integration listens to {source_text} for incoming messages and processes them for delivery to {target_text}. "
            f"The process is deployed in the Boomi AtomSphere platform and uses the following connectors: "
            f"{', '.join(set([c.connector_type.replace('-', ' ').title() for c in connectors])) or 'N/A'}. "
        )
        
        if org_name:
            intro += f"This integration follows the {org_name} Foundation Architecture guidelines."
        
        return intro

    def _generate_scope(self, proc) -> list:
        """Generate dynamic scope bullets from XML process data."""
        if not proc:
            return ["Provide technical specifications for this integration."]
        
        scope = []
        
        # Always include process name
        scope.append(f"Provide technical specifications for the {proc.name} integration.")
        
        # Add connector configurations
        connectors = proc.connectors
        if connectors:
            ct_types = list({c.connector_type.replace('-', ' ').title() for c in connectors})
            scope.append(f"Connector configurations for: {', '.join(ct_types)}")
        
        # Add map information
        if proc.maps:
            map_info = ", ".join([m.get("label", m.get("map_id", "Map"))[:30] for m in proc.maps[:5]])
            scope.append(f"Mapping logic using {len(proc.maps)} map(s): {map_info}")
        
        # Add error handling info
        if proc.error_paths:
            err_handlers = len(proc.error_paths)
            catch_all = sum(1 for e in proc.error_paths if e.catch_all)
            scope.append(f"Error handling with {err_handlers} Try/Catch shape(s) ({catch_all} catch-all handlers)")
        
        # Add business rules info
        if proc.business_rules:
            br_count = len(proc.business_rules)
            scope.append(f"Business validation rules: {br_count} rule(s) configured")
        
        # Add process settings
        settings = proc.settings or {}
        if settings.get("allowSimultaneous") == "true":
            scope.append("Concurrent execution: enabled (multiple parallel executions allowed)")
        else:
            scope.append("Concurrent execution: disabled (single execution at a time)")
        
        # Add DDP information
        if proc.ddps:
            ddp_count = len(proc.ddps)
            scope.append(f"Dynamic document/process properties: {ddp_count} property(s) configured")
        
        scope.append("Security considerations including authentication and data protection.")
        scope.append("Deployment and monitoring guidelines.")
        
        return scope

    def _generate_assumptions(self, proc) -> list:
        """Generate dynamic assumptions from connector types."""
        if not proc:
            return ["This integration follows standard Boomi integration patterns."]
        
        assumptions = []
        
        # Solace assumption
        has_solace = any("solace" in c.connector_type.lower() for c in proc.connectors)
        if has_solace:
            assumptions.append(
                "This Interface is designed based on the Foundation Architecture agreement. "
                "The underlying messaging topology will be Solace PubSub+ Queue."
            )
            assumptions.append(
                "TID Management database is not present for the DEV environment. "
                "As per the recommendation it will be placed for higher environment QA and PROD."
            )
        
        # Check for HTTP/REST connectors
        has_http = any(c.connector_type in ("http", "wss") for c in proc.connectors)
        if has_http:
            assumptions.append(
                "Authentication credentials (username/password or API keys) must be configured "
                "as connection extensions per environment (DEV, QA, PROD)."
            )
        
        # Check for Trading Partner (AS2/EDI)
        has_tp = any(c.connector_type == "tradingpartneraction" for c in proc.connectors)
        if has_tp:
            assumptions.append(
                "Trading Partner agreements (AS2/EDI) must be established and certificates configured "
                "before testing can commence."
            )
        
        # General assumptions
        assumptions.append(
            "Network connectivity between Boomi Atom and all integration endpoints is verified."
        )
        assumptions.append(
            "All source and target system credentials are stored securely in Boomi extensions, "
            "not hardcoded in process logic."
        )
        
        # Process settings assumptions
        settings = proc.settings or {}
        if settings.get("stopProcessingIfZeroDocuments") == "true":
            assumptions.append(
                "Process is configured to halt when zero documents are received. "
                "Ensure source systems will send valid payloads."
            )
        
        if not assumptions:
            assumptions.append("This integration follows standard Boomi integration patterns.")
            assumptions.append("All dependencies and prerequisites must be confirmed before deployment.")
        
        return assumptions

    def _generate_references(self, proc) -> list:
        """Generate dynamic references table from folder_path."""
        org_name = "International Flavors & Fragrances Inc."
        if proc and proc.folder_path:
            parts = proc.folder_path.split("/")
            if parts:
                org_name = parts[0]

        ref_rows = [
            [f"{org_name} Foundation Architecture", "Latest"],
            [f"{org_name} TDD Template", "1.0"],
            [f"{org_name} Developer Handbook", "Latest"],
        ]

        preserved_refs = self.preserved.get("references_rows", [])
        if preserved_refs and len(preserved_refs) > 3:
            for row in preserved_refs[3:]:
                if isinstance(row, dict):
                    ref_rows.append([row.get("document", ""), row.get("link", "")])
                elif isinstance(row, (list, tuple)):
                    ref_rows.append(list(row))

        return ref_rows

    # ─────────────────────────────────────────────────────────────────────────
    #  Section 2 — Architecture Overview (single rich paragraph + diagram)
    # ─────────────────────────────────────────────────────────────────────────
    def _section_2_architecture(self, proc):
        name = proc.name if proc else "Integration"
        add_heading(self.doc, f"2\tArchitecture Overview for {name}", 1)

        # Single comprehensive paragraph from AI (enriched XML context)
        ai_arch = self.ai.get("architecture_overview", "")
        if ai_arch and len(ai_arch) > 50:
            add_paragraph(self.doc, ai_arch, font_size=10)
        else:
            # Fallback to XML-derived architecture text
            xml_arch = self._generate_architecture_overview(proc)
            add_paragraph(self.doc, xml_arch, font_size=10)

        self.doc.add_paragraph()

        if proc:
            self._build_flow_diagram(proc)

    def _generate_architecture_overview(self, proc) -> str:
        """Generate architecture overview from XML data without AI."""
        if not proc:
            return "This integration connects source and target systems via Boomi."
        
        # Extract connector information
        connectors = proc.connectors
        listen_conns = [c for c in connectors if c.action_type == "Listen"]
        send_conns = [c for c in connectors if c.action_type == "Send"]
        get_conns = [c for c in connectors if c.action_type == "Get"]
        
        # Build source/target description
        source_desc = ""
        if listen_conns:
            source_list = []
            for c in listen_conns:
                ct = c.connector_type.replace("solacetpp-", "Solace ").replace("-", " ").title()
                source_list.append(f"{ct} listener")
            source_desc = "The integration receives data from " + ", ".join(source_list) + "."
        else:
            source_desc = "This integration is event-driven or scheduled."
        
        target_desc = ""
        if send_conns or get_conns:
            target_list = []
            for c in send_conns + get_conns:
                ct = c.connector_type.replace("solacetpp-", "Solace ").replace("-", " ").title()
                if ct not in target_list:
                    target_list.append(ct)
            target_desc = " Data is sent to " + ", ".join(target_list) + "."
        
        # Process structure description
        shape_count = len(proc.shapes) if proc.shapes else 0
        branch_count = sum(1 for s in proc.shapes if s.shape_type == "branch")
        catch_count = sum(1 for s in proc.shapes if s.shape_type == "catcherrors")
        map_count = len(proc.maps) if proc.maps else 0
        
        structure_desc = (
            f"The process contains {shape_count} shapes including {branch_count} branch(es) "
            f"for parallel processing, {catch_count} error handler(s), and {map_count} map transformation(s)."
        )
        
        # Sub-processes description
        sub_desc = ""
        if proc.sub_process_ids:
            sub_desc = f" The process calls {len(proc.sub_process_ids)} sub-process(es) for modular functionality."
        
        # Combine all parts
        arch_text = (
            f"{source_desc}{target_desc} {structure_desc}{sub_desc}"
        )
        
        # Add folder path context
        if proc.folder_path:
            org_parts = proc.folder_path.split("/")
            if org_parts:
                arch_text += f" This integration follows the {org_parts[0]} Foundation Architecture."
        
        return arch_text

    def _build_flow_diagram(self, proc: ProcessData):
        """
        Render the process flow diagram.

        Priority:
          1. LogicalFlowRenderer     — single diagram, all subs expanded, B&W
          2. MermaidBusinessRenderer — business-friendly single diagram
          3. SVGFlowRenderer         — B&W SVG using Boomi x/y coordinates
          4. MatplotlibFlowRenderer  — pure Python, no internet, B&W flowchart
          5. FlowRenderer            — Word coloured-box fallback (always works)
        """
        from builder.flow_graph import FlowGraphWalker
        walker = FlowGraphWalker(self.hierarchy)
        nodes  = walker.walk(proc)
        if not nodes:
            add_paragraph(self.doc, "No shapes found in process XML.", font_size=10)
            return

        # 1. Try Logical Flow Renderer (single diagram, all subs expanded inline)
        try:
            from builder.logical_flow_renderer import LogicalFlowRenderer
            from builder.drawio_mcp_renderer import DrawioMcpRenderer
            svg_path = getattr(self, "_svg_path", None)
            drawio_path = getattr(self, "_drawio_path", None)
            renderer = LogicalFlowRenderer(self.doc, svg_path=svg_path)
            if renderer.render(self.hierarchy):
                # Add caption
                caption = self.doc.add_paragraph()
                caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cr = caption.add_run("Figure 1: Process Flow Diagram")
                cr.font.size = Pt(9)
                cr.font.name = FONT_NAME
                cr.font.italic = True
                cr.font.color.rgb = RGBColor(*hex_to_rgb("666666"))

                # Generate interactive draw.io from the same graph data
                if drawio_path:
                    try:
                        if hasattr(renderer, 'get_graph_data'):
                            nodes_data, edges_data = renderer.get_graph_data(self.hierarchy)
                            if nodes_data and edges_data:
                                DrawioMcpRenderer(drawio_path, nodes_data, edges_data).render()
                                url = DrawioMcpRenderer.generate_drawio_url(drawio_path)
                                if url:
                                    self._add_drawio_link(url)
                    except Exception as de:
                        import traceback
                        print(f"    DrawioMcpRenderer error: {de}")
                        traceback.print_exc()
                print("    Flow diagram rendered via LogicalFlowRenderer")
                return
        except Exception as e:
            import traceback
            print(f"    LogicalFlowRenderer error: {e}")
            traceback.print_exc()

        # 2. Try Mermaid business renderer
        try:
            from builder.mermaid_business_renderer import MermaidBusinessRenderer
            from builder.drawio_mcp_renderer import DrawioMcpRenderer
            svg_path = getattr(self, "_svg_path", None)
            drawio_path = getattr(self, "_drawio_path", None)
            renderer = MermaidBusinessRenderer(self.doc, svg_path=svg_path)
            if renderer.render(self.hierarchy):
                # Add caption
                caption = self.doc.add_paragraph()
                caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cr = caption.add_run("Figure 1: Process Flow Diagram")
                cr.font.size = Pt(9)
                cr.font.name = FONT_NAME
                cr.font.italic = True
                cr.font.color.rgb = RGBColor(*hex_to_rgb("666666"))

                # Generate interactive draw.io from the same graph data
                if drawio_path:
                    try:
                        if hasattr(renderer, 'get_graph_data'):
                            nodes_data, edges_data = renderer.get_graph_data(self.hierarchy)
                            if nodes_data and edges_data:
                                DrawioMcpRenderer(drawio_path, nodes_data, edges_data).render()
                                url = DrawioMcpRenderer.generate_drawio_url(drawio_path)
                                if url:
                                    self._add_drawio_link(url)
                    except Exception as de:
                        print(f"    DrawioMcpRenderer error: {de}")
                print("    Flow diagram rendered via Mermaid")
                return
        except Exception as e:
            import traceback
            print(f"    MermaidBusinessRenderer error: {e}")
            traceback.print_exc()

        # 3. Try B&W SVG renderer (uses x/y coordinates)
        try:
            from builder.svg_flow_renderer import SVGFlowRenderer
            from builder.drawio_mcp_renderer import DrawioMcpRenderer
            svg_path = getattr(self, "_svg_path", None)
            drawio_path = getattr(self, "_drawio_path", None)
            all_procs = [self.hierarchy.main_process] + self.hierarchy.sub_processes
            renderer = SVGFlowRenderer(self.doc, svg_path=svg_path)
            if renderer.render_from_procs(all_procs):
                if drawio_path:
                    try:
                        DrawioRenderer(drawio_path).render(nodes)
                    except Exception as de:
                        print(f"    DrawioRenderer error: {de}")
                print("    Flow diagram rendered via SVG renderer")
                return
        except Exception as e:
            import traceback
            print(f"    SVGFlowRenderer error: {e}")
            traceback.print_exc()

        # 4. Try pure-Python matplotlib renderer
        try:
            from builder.matplotlib_renderer import MatplotlibFlowRenderer
            from builder.drawio_mcp_renderer import DrawioMcpRenderer
            svg_path = getattr(self, "_svg_path", None)
            drawio_path = getattr(self, "_drawio_path", None)
            if MatplotlibFlowRenderer(self.doc, svg_path=svg_path).render(nodes):
                if drawio_path:
                    try:
                        DrawioRenderer(drawio_path).render(nodes)
                    except Exception as de:
                        print(f"    DrawioRenderer error: {de}")
                print("    Flow diagram rendered via matplotlib")
                return
        except Exception as e:
            import traceback
            print(f"    MatplotlibFlowRenderer error: {e}")
            traceback.print_exc()

        # 5. Word coloured-box fallback
        from builder.flow_renderer import FlowRenderer
        FlowRenderer(self.doc).render(nodes)

    def _add_drawio_link(self, url: str):
        """Add a centered 'Edit diagram in draw.io' hyperlink below the diagram."""
        HYPERLINK_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_id = self.doc.part.relate_to(url, HYPERLINK_REL, is_external=True)
        hyperlink = OxmlElement("w:hyperlink")
        hyperlink.set(qn("r:id"), r_id)
        hyperlink.set(qn("w:history"), "1")
        run = OxmlElement("w:r")
        rPr = OxmlElement("w:rPr")
        color_elem = OxmlElement("w:color")
        color_elem.set(qn("w:val"), "0066CC")
        rPr.append(color_elem)
        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), "18")
        rPr.append(sz)
        rFonts = OxmlElement("w:rFonts")
        rFonts.set(qn("w:ascii"), FONT_NAME)
        rFonts.set(qn("w:hAnsi"), FONT_NAME)
        rPr.append(rFonts)
        u = OxmlElement("w:u")
        u.set(qn("w:val"), "single")
        rPr.append(u)
        run.append(rPr)
        run_text = OxmlElement("w:t")
        run_text.text = "Edit diagram in draw.io"
        run.append(run_text)
        hyperlink.append(run)
        p._p.append(hyperlink)

    def _add_process_characteristics(self, proc: ProcessData):
        """Add XML-derived process characteristics — no hardcoded content."""
        if not proc:
            return
        characteristics = []
        has_ddps = len(proc.ddps) > 0
        has_maps = len(proc.maps) > 0
        has_branches = any(s.shape_type == "branch" for s in proc.shapes)
        has_errors = any(s.shape_type == "catcherrors" for s in proc.shapes)
        has_returns = any(s.shape_type == "returndocuments" for s in proc.shapes)
        has_set_props = any(s.shape_type == "setproperties" for s in proc.shapes)
        fwk_subs = [sp.name for sp in self.hierarchy.sub_processes if sp.name.startswith("[FWK]")]

        if has_ddps:
            characteristics.append(f"Dynamic properties: {len(proc.ddps)} property(s) configured for tracking and routing")
        if has_maps:
            characteristics.append(f"Data transformations: {len(proc.maps)} map(s) applied")
        if has_branches:
            branch_count = sum(1 for s in proc.shapes if s.shape_type == "branch")
            characteristics.append(f"Branching: {branch_count} branch(es) for parallel processing paths")
        if has_errors:
            err_count = sum(1 for s in proc.shapes if s.shape_type == "catcherrors")
            characteristics.append(f"Error handling: {err_count} Try/Catch block(s) configured")
        if has_returns:
            characteristics.append("Document routing: Success and failure paths defined via Return Documents shapes")
        if has_set_props:
            characteristics.append("Property management: Set Properties shapes used for data enrichment")
        if fwk_subs:
            fwk_list = ", ".join(fwk_subs)
            characteristics.append(f"Framework sub-processes: {fwk_list}")

        if not characteristics:
            return

        for c in characteristics:
            add_paragraph(self.doc, c, font_size=10)
        self.doc.add_paragraph()
    # ─────────────────────────────────────────────────────────────────────────
    #  Process Overview Section
    # ─────────────────────────────────────────────────────────────────────────
    def _process_overview_section(self, proc: ProcessData, section_num: str, is_main: bool):
        label = "Main" if is_main else "Sub"
        add_heading(self.doc, f"{section_num}\tProcess Overview ({label}): {proc.name}", 1)
        add_heading(self.doc, "Overview", 2)

        # AI-generated prose paragraphs from flow_text (FlowTextConverter output).
        # Fallback to description.txt overview for main, then generic.
        overview = self.ai.get("process_overviews", {}).get(proc.component_id, "")
        if not overview and self.parsed_desc and self.parsed_desc.overview and proc.is_main:
            overview = self.parsed_desc.overview
        add_paragraph(self.doc,
            overview or f"This process '{proc.name}' handles integration operations.",
            font_size=10)
        self.doc.add_paragraph()

        # XML-derived process characteristics
        self._add_process_characteristics(proc)

        add_paragraph(self.doc, "Location:", bold=True, font_size=10)
        add_paragraph(self.doc, proc.folder_path, font_size=10)
        self.doc.add_paragraph()
        build_fwk_reference_table(self.doc, proc)
        self.doc.add_paragraph()

        if proc.business_rules:
            add_heading(self.doc, "Business Rules Logic", 3)
            add_paragraph(self.doc,
                "The following validation rules are applied to incoming data. "
                "All conditions must pass (AND logic).", font_size=10)
            self.doc.add_paragraph()
            build_business_rules_table(self.doc, proc)
            self.doc.add_paragraph()

        branches_ai = self.ai.get("branch_descriptions", {}).get(proc.component_id, [])
        has_branches = any(s.shape_type == "branch" for s in proc.shapes)
        if has_branches:
            add_heading(self.doc, "Branch Breakdown", 3)
            add_paragraph(self.doc,
                "The process splits into parallel branches. "
                "The table below summarises each branch's purpose and paths.", font_size=10)
            self.doc.add_paragraph()
            # If AI returned nothing, build from raw shape data
            if not branches_ai:
                branches_ai = self._build_branch_fallback(proc)
            build_branch_breakdown_table(self.doc, branches_ai)
            self.doc.add_paragraph()

        add_heading(self.doc, "Set Audit Properties", 3)
        self.doc.add_paragraph()
        build_audit_props_table(self.doc, proc)

        # ── Detailed Process Steps — from parsed description.txt ──────────────
        # Use description steps for main process; XML shapes as fallback
        if proc.is_main and self.parsed_desc and self.parsed_desc.process_steps:
            self.doc.add_paragraph()
            add_heading(self.doc, "Detailed Process Steps", 3)
            add_paragraph(self.doc,
                "The table below describes each step in the process as documented "
                "in the process description.", font_size=10)
            self.doc.add_paragraph()
            self._build_steps_table_from_desc(self.parsed_desc.process_steps)
        elif proc.shapes:
            self.doc.add_paragraph()
            add_heading(self.doc, "Detailed Process Steps", 3)
            add_paragraph(self.doc,
                "The table below describes each step derived from the process XML.",
                font_size=10)
            self.doc.add_paragraph()
            self._build_steps_table_from_xml(proc)

    def _build_steps_table_from_desc(self, steps) -> None:
        """Build a detailed steps table from parsed description.txt steps."""
        from builder.tables import header_cell, data_cell, _row_bg
        from builder.styles import COLORS, FONT_NAME
        from docx.shared import Pt
        from docx.oxml.ns import qn

        headers = ["#", "Step Name", "Type", "Description", "Sub-process"]
        widths  = [int(0.3*1440), int(1.5*1440), int(1.0*1440), int(4.5*1440), int(1.5*1440)]

        table = self.doc.add_table(rows=1 + len(steps), cols=5)
        table.style = "Table Grid"

        for i, (cell, h) in enumerate(zip(table.rows[0].cells, headers)):
            header_cell(cell, h, width_dxa=widths[i])

        for ri, step in enumerate(steps):
            bg = _row_bg(ri)
            vals = [
                str(ri + 1),
                step.display_name,
                step.step_type.replace("documentproperties", "Doc Properties")
                              .replace("processcall", "Process Call")
                              .replace("trycatch", "Try/Catch")
                              .replace("dataprocess", "Data Process")
                              .replace("flowcontrol", "Flow Control")
                              .title(),
                step.description,
                step.sub_process or "",
            ]
            aligns = ["center", "left", "center", "left", "left"]
            for ci, (val, align) in enumerate(zip(vals, aligns)):
                data_cell(table.rows[ri+1].cells[ci], val,
                          bg=bg, width_dxa=widths[ci], align=align)

    def _build_steps_table_from_xml(self, proc: ProcessData) -> None:
        """Build a steps table from XML shapes when description.txt steps not available."""
        from builder.tables import header_cell, data_cell, _row_bg

        headers = ["#", "Shape Name", "Shape Type", "Notes"]
        widths  = [int(0.3*1440), int(2.0*1440), int(1.5*1440), int(4.0*1440)]

        # Filter out internal/technical shapes
        visible = [s for s in proc.shapes
                   if s.shape_type not in ("start", "stop") or s.name]

        if not visible:
            return

        table = self.doc.add_table(rows=1 + len(visible), cols=4)
        table.style = "Table Grid"

        for i, (cell, h) in enumerate(zip(table.rows[0].cells, headers)):
            header_cell(cell, h, width_dxa=widths[i])

        for ri, shape in enumerate(visible):
            bg = _row_bg(ri)
            conn_note = ""
            if shape.connector:
                conn_note = (f"{shape.connector.connector_type.upper()} "
                             f"{shape.connector.action_type}")
            vals = [
                str(ri + 1),
                shape.name,
                shape.shape_type.replace("catcherrors", "Try/Catch")
                                .replace("documentproperties", "Doc Properties")
                                .replace("processcall", "Process Call")
                                .replace("dataprocess", "Data Process")
                                .replace("flowcontrol", "Flow Control")
                                .title(),
                conn_note or shape.label or "",
            ]
            aligns = ["center", "left", "center", "left"]
            for ci, (val, align) in enumerate(zip(vals, aligns)):
                data_cell(table.rows[ri+1].cells[ci], val,
                          bg=bg, width_dxa=widths[ci], align=align)

    def _build_branch_fallback(self, proc: ProcessData) -> List[Dict]:
        """Build branch data from raw shape data when AI returns nothing."""
        branches = []
        branch_shapes = [s for s in proc.shapes if s.shape_type == "branch"]
        shape_map = {s.name: s for s in proc.shapes}
        for bi, bs in enumerate(branch_shapes[:4]):
            paths = bs.to_shapes
            b_info = {
                "branch_number": bi + 1,
                "description":   f"Branch {bi+1} from shape {bs.name}",
                "purpose":       f"Parallel path {bi+1}",
                "connector":     "N/A",
                "success_path":  paths[0]["toShape"] if len(paths) > 0 else "N/A",
                "failure_path":  paths[1]["toShape"] if len(paths) > 1 else "N/A",
            }
            # Try to enrich with connector info
            for path in paths:
                to_shape = shape_map.get(path["toShape"])
                if to_shape and to_shape.connector:
                    b_info["connector"] = f"{to_shape.connector.connector_type} ({to_shape.connector.action_type})"
                    break
            branches.append(b_info)
        return branches

    # ─────────────────────────────────────────────────────────────────────────
    #  Missing Sub-process (FIXED: shows name, not raw UUID)
    # ─────────────────────────────────────────────────────────────────────────
    def _missing_subprocess_section(self, sub_id: str, sub_name: str, section_num: str):
        add_heading(self.doc, f"{section_num}\tProcess Overview (Sub): {sub_name}", 1)
        add_heading(self.doc, "Overview", 2)
        desc = self.ai.get("missing_subprocess_descriptions", {}).get(sub_id, "")
        if not desc:
            # Generate a meaningful description from known names
            desc = self._default_subprocess_description(sub_name, sub_id)
        add_paragraph(self.doc, desc, font_size=10)
        self.doc.add_paragraph()
        add_paragraph(self.doc,
            f"⚠ Note: The XML for this sub-process (ID: {sub_id}) was not provided. "
            "Please supply the sub-process XML for complete documentation.",
            font_size=10, color="AA5500")

    def _default_subprocess_description(self, name: str, sub_id: str) -> str:
        """
        DYNAMIC: Generate a description from the sub-process name keywords.
        No hardcoded process-specific names — works for any Boomi process.
        """
        name_lower = name.lower()

        # Pattern-based generic descriptions derived from name keywords
        if any(k in name_lower for k in ["error", "exception", "fault", "fail"]):
            return (
                f"The '{name}' subprocess manages error and exception handling. "
                f"It captures error details from dynamic document/process properties, "
                f"formats error notifications, and routes them to the appropriate logging "
                f"and notification channels, ensuring all exceptions are tracked and "
                f"stakeholders are notified promptly."
            )
        if any(k in name_lower for k in ["disk", "file", "storage", "write", "save", "output"]):
            return (
                f"The '{name}' subprocess handles file output and disk storage operations. "
                f"It writes processed documents to the designated storage directory using "
                f"file names and paths configured via dynamic process properties. "
                f"This subprocess ensures documents are persisted reliably to the target location."
            )
        if any(k in name_lower for k in ["retrieve", "fetch", "get", "query", "read", "load"]):
            return (
                f"The '{name}' subprocess retrieves data from the source system using "
                f"configured API parameters or connection settings. It returns the retrieved "
                f"data to the main process via return document paths for further processing."
            )
        if any(k in name_lower for k in ["send", "mail", "email", "notify", "notification"]):
            return (
                f"The '{name}' subprocess handles outbound notifications and messaging. "
                f"It configures message properties, formats the notification payload, and "
                f"delivers it to the configured recipients or messaging system."
            )
        if any(k in name_lower for k in ["transform", "map", "convert", "process"]):
            return (
                f"The '{name}' subprocess applies data transformation and processing logic. "
                f"It maps, converts, or enriches the input data before passing it back "
                f"to the main process for downstream routing."
            )
        if any(k in name_lower for k in ["audit", "log", "track", "monitor"]):
            return (
                f"The '{name}' subprocess manages audit logging and tracking. "
                f"It captures execution metadata and writes audit records to the "
                f"configured logging infrastructure per the Foundation Framework design."
            )

        # Generic fallback — works for any unrecognised sub-process
        return (
            f"The '{name}' subprocess (ID: {sub_id}) is invoked by the main process "
            f"to handle a specific stage of the integration workflow. "
            f"Provide the sub-process XML for full documentation of its steps, "
            f"connectors, and logic."
        )

    # ─────────────────────────────────────────────────────────────────────────
    #  DDP Inventory
    # ─────────────────────────────────────────────────────────────────────────
    def _section_ddp_inventory(self, proc, section_num: str):
        add_heading(self.doc, f"{section_num}\tDynamic Document / Process Property (DDP) Full Inventory", 1)
        add_paragraph(self.doc,
            "The table below is a consolidated inventory of all dynamic document and process "
            "properties set across the process, used for routing, error tracking, and traceability.",
            font_size=10)
        self.doc.add_paragraph()
        if proc:
            build_ddp_inventory_table(self.doc, proc)

    # ─────────────────────────────────────────────────────────────────────────
    #  Section: Mapping (FIXED: scheduling shows actual data, not NA)
    # ─────────────────────────────────────────────────────────────────────────
    def _section_mapping(self, proc, sec: int):
        add_heading(self.doc, f"{sec}\tMapping Specifications", 1)
        add_paragraph(self.doc,
            "Please refer to the mapping documents for full field-level mapping details. "
            "Below is a summary of all maps used in this process.", font_size=10)
        self.doc.add_paragraph()
        if proc:
            build_mapping_table(self.doc, proc)
        self.doc.add_paragraph()

        add_heading(self.doc, f"{sec}.1\tRetry Mechanism", 2)
        retry = (self.preserved.get("retry_mechanism") or
                 self.preserved.get("raw_paragraphs", {}).get("retry_mechanism") or [])
        if retry:
            for item in retry:
                if item and len(item) > 10:
                    add_bullet(self.doc, item)
        else:
            # No content extracted from reference TDD — show placeholder only
            add_paragraph(self.doc, PLACEHOLDER_TEXT, font_size=10, color="AA5500")
        self.doc.add_paragraph()

        # ── FIXED: Process scheduling — show actual schedules if available ───
        add_heading(self.doc, f"{sec}.2\tProcess Scheduling", 2)
        sched_text = self._get_scheduling_content(proc)
        if isinstance(sched_text, list):
            for item in sched_text:
                if item and len(item) > 3:
                    add_paragraph(self.doc, item, font_size=10)
        else:
            add_paragraph(self.doc, sched_text, font_size=10)
        self.doc.add_paragraph()

        add_heading(self.doc, f"{sec}.3\tTracking Field and LowLatency Mode", 2)
        add_paragraph(self.doc,
            "Bridge Mode results in improved performance over General Mode and full process logging. "
            "Bridge Mode is ideal for high-volume, event-based processes for which you want to "
            "capture log data. The logs available are not complete as in the case of General Mode.",
            font_size=10)

    def _get_scheduling_content(self, proc) -> object:
        """
        Returns scheduling content — priority:
        1. Parsed schedules from description.txt (most accurate)
        2. Preserved from reference TDD (if not NA)
        3. AI content
        4. Process settings inference
        """
        # ── Priority 1: parsed_desc schedules (from description.txt) ─────────
        if self.parsed_desc and self.parsed_desc.schedules:
            lines = []
            for i, s in enumerate(self.parsed_desc.schedules, 1):
                hours_part = f", {s.hours}" if s.hours else ""
                lines.append(
                    f"Schedule {i}: {s.minutes}{hours_part} — "
                    f"Days: {s.days_week}, {s.days_month}, {s.months}"
                )
            return lines

        # ── Priority 2: preserved from reference TDD ──────────────────────────
        sched = (self.preserved.get("process_scheduling") or
                 self.preserved.get("raw_paragraphs", {}).get("process_scheduling") or [])
        sched_filtered = [s for s in sched if s and s.strip().upper() not in ("NA", "N/A", "N.A.")]
        if sched_filtered:
            return sched_filtered

        # ── Priority 3: AI content ────────────────────────────────────────────
        ai_sched = self.ai.get("scheduling_info", "")
        if ai_sched:
            return [ai_sched]

        # ── Priority 4: infer from process settings ───────────────────────────
        if proc and proc.settings:
            update_run = proc.settings.get("updateRunDates", "false")
            allow_sim  = proc.settings.get("allowSimultaneous", "false")
            if update_run == "true":
                return [
                    f"This process is scheduled to run automatically. updateRunDates=true indicates "
                    f"an active schedule is configured on the deployed atom. "
                    f"allowSimultaneous={allow_sim} — "
                    + ("only one concurrent execution permitted per atom." if allow_sim == "false"
                       else "concurrent executions are permitted."),
                    "Refer to Boomi AtomSphere Manage → Scheduling for the exact schedule per environment."
                ]

        return ["Refer to Boomi AtomSphere Manage → Scheduling for schedule configuration."]

    # ─────────────────────────────────────────────────────────────────────────
    #  Error Handling
    # ─────────────────────────────────────────────────────────────────────────
    def _section_error_handling(self, proc, sec: int):
        add_heading(self.doc, f"{sec}\tError Handling", 1)
        add_heading(self.doc, f"{sec}.1\tError Handling Matrix", 2)
        add_paragraph(self.doc,
            "The table below maps every Try/Catch shape to its branch, "
            "what it catches, and its success vs error routing.", font_size=10)
        self.doc.add_paragraph()
        if proc:
            build_error_matrix_table(self.doc, proc, self.ai.get("error_descriptions", []))
        self.doc.add_paragraph()

        add_heading(self.doc, f"{sec}.2\tHTTP Status Code Response Table", 2)
        add_paragraph(self.doc,
            "The process returns structured responses with the following HTTP status codes.",
            font_size=10)
        self.doc.add_paragraph()
        build_http_status_table(self.doc, self.ai.get("error_descriptions", []))
        self.doc.add_paragraph()
        add_paragraph(self.doc, "Error Response Payload Structure (400 / 500):", bold=True, font_size=10)
        add_code_block(self.doc, '{"x-traceability-id": "<id>", "status": "<code>", "error-message": "<detail>"}')

    # ─────────────────────────────────────────────────────────────────────────
    #  Extensions
    # ─────────────────────────────────────────────────────────────────────────
    def _section_extensions(self, proc, sec: int):
        add_heading(self.doc, f"{sec}\tExtensions", 1)
        add_paragraph(self.doc,
            "Below are the connection extensions and process properties configured for this integration.",
            font_size=10)
        self.doc.add_paragraph()
        if not proc:
            return
        from builder.styles import header_cell as hc, data_cell as dc
        from builder.tables import _row_bg
        seen = set()
        for c in proc.connectors:
            if c.connection_id in seen:
                continue
            seen.add(c.connection_id)
            add_paragraph(self.doc,
                f"Connection: {c.connector_type.upper()} (ID: {c.connection_id or 'N/A'})",
                bold=True, font_size=10, color=COLORS["blue_dark"])
            self.doc.add_paragraph()
            table = self.doc.add_table(rows=3, cols=4); table.style = "Table Grid"
            widths = [int(1.3*1440), int(1.6*1440), int(1.5*1440), int(2.1*1440)]
            for i, h in enumerate(["Extension Type", "Extension Name", "Field", "Value"]):
                hc(table.rows[0].cells[i], h, width_dxa=widths[i])
            rows_data = [
                ["Connection", f"{c.connector_type.upper()}_Connection", "URL", f"<{c.connector_type}-endpoint>"],
                ["Connection", f"{c.connector_type.upper()}_Connection", "Action Type", c.action_type],
            ]
            for ri, row in enumerate(rows_data):
                for ci, val in enumerate(row):
                    dc(table.rows[ri+1].cells[ci], val, bg=_row_bg(ri), width_dxa=widths[ci])
            self.doc.add_paragraph()

    # ─────────────────────────────────────────────────────────────────────────
    #  Remaining sections
    # ─────────────────────────────────────────────────────────────────────────
    def _section_env_config(self, proc, sec: int):
        add_heading(self.doc, f"{sec}\tEnvironment-Specific Configuration", 1)
        add_paragraph(self.doc,
            "Update the following connection values in Boomi extensions "
            "when promoting across DEV, QA, and PROD environments.", font_size=10)
        self.doc.add_paragraph()
        if proc: build_env_config_table(self.doc, proc)

    def _section_dependency_map(self, proc, sec: int):
        add_heading(self.doc, f"{sec}\tDependency Map", 1)
        add_paragraph(self.doc,
            "The table below identifies all external systems this integration depends on "
            "and the impact if they are unavailable.", font_size=10)
        self.doc.add_paragraph()
        if proc: build_dependency_map_table(self.doc, proc)

    def _section_monitoring(self, proc, sec: int):
        add_heading(self.doc, f"{sec}\tMonitoring & Alerting Guidance", 1)
        add_heading(self.doc, f"{sec}.1\tBoomi Process Log Monitoring", 2)
        monitoring = self.ai.get("monitoring_guidance", [])
        if monitoring and isinstance(monitoring, list):
            for item in monitoring:
                if isinstance(item, str):
                    add_bullet(self.doc, item)
        else:
            add_bullet(self.doc, f"Navigate to Manage → Process Reporting in Boomi AtomSphere to monitor {proc.name if proc else 'this process'}.")
            add_bullet(self.doc, "Use the tracking property to correlate executions to caller requests.")
            log_on_error   = proc.settings.get("processLogOnErrorOnly", "false") if proc else "false"
            purge_immed    = proc.settings.get("purgeDataImmediately",   "false") if proc else "false"
            log_note  = "Logs generated on error only." if log_on_error == "true" else "Full logs generated for every execution."
            purge_note = "Document data purged immediately after execution." if purge_immed == "true" else "Document data retained post-execution for inspection."
            add_bullet(self.doc, f"{log_note} (processLogOnErrorOnly={log_on_error})")
            add_bullet(self.doc, f"{purge_note} (purgeDataImmediately={purge_immed})")

    def _section_security(self, proc, sec: int):
        add_heading(self.doc, f"{sec}\tSecurity", 1)
        add_heading(self.doc, f"{sec}.1\tAuthentication Details", 2)
        add_paragraph(self.doc,
            "The table below summarises the authentication method for each system integration.",
            font_size=10)
        self.doc.add_paragraph()
        if proc: build_auth_table(self.doc, proc)
        self.doc.add_paragraph()
    def _section_settings(self, proc, sec: int):
        add_heading(self.doc, f"{sec}\tProcess Settings & Known Limitations", 1)
        add_paragraph(self.doc,
            "The following process-level settings are configured in the Boomi process "
            "and have operational implications.", font_size=10)
        self.doc.add_paragraph()
        if proc: build_process_settings_table(self.doc, proc)
        self.doc.add_paragraph()
        add_heading(self.doc, f"{sec}.1\tKey Constraints", 2)
        if proc:
            err_retry = next((ep.retry_count for ep in proc.error_paths), 0)
            add_bullet(self.doc, f"Retry count: Try/Catch shapes have retryCount={err_retry}. Failed executions must be manually retried via Boomi Manage.")
            if proc.settings.get("stopProcessingIfZeroDocuments") == "true":
                add_bullet(self.doc, "Zero document stop: Process halts if an empty payload is received.")
            if proc.settings.get("allowSimultaneous") == "false":
                add_bullet(self.doc, "No concurrent execution: Only one instance runs at a time. Monitor for long-running executions causing queue buildup.")

    def _section_deployment(self, sec: int):
        add_heading(self.doc, f"{sec}\tDeployment Checklist", 1)
        add_paragraph(self.doc,
            "Use the checklist below when promoting this integration to a new environment.",
            font_size=10)
        self.doc.add_paragraph()
        checklist = self.ai.get("deployment_checklist", [])
        build_deployment_checklist_table(self.doc, checklist)

    def _section_unit_tests(self, sec: int):
        add_heading(self.doc, f"{sec}\tUnit Test Cases Scenario", 1)
        add_heading(self.doc, f"{sec}.1\tUse-Case Scenarios", 2)
        self.doc.add_paragraph()
        build_unit_test_table(self.doc, self.ai.get("test_cases", []))

    # ─────────────────────────────────────────────────────────────────────────
    #  Appendix
    # ─────────────────────────────────────────────────────────────────────────
    def _section_appendix(self, proc, sec: int):
        add_heading(self.doc, f"{sec}\tAppendix", 1)
        add_heading(self.doc, f"{sec}.1\tSample Input Message", 2)

        if proc and proc.message_payloads:
            # FIXED: Find the best payload — prefer JSON objects, skip HTML email templates
            best_payload = ""
            for msg in proc.message_payloads:
                # Skip HTML email templates
                if "<html" in msg.lower() or "<body" in msg.lower():
                    continue
                # Prefer JSON arrays or objects
                if (msg.strip().startswith("[") or msg.strip().startswith("{")) and len(msg) > 50:
                    best_payload = msg
                    break

            if best_payload:
                add_paragraph(self.doc, "Sample payload extracted from process XML:", font_size=10)
                self.doc.add_paragraph()
                chunks = [best_payload[i:i+100] for i in range(0, min(len(best_payload), 800), 100)]
                for chunk in chunks:
                    add_code_block(self.doc, chunk)
            else:
                add_paragraph(self.doc,
                    "No structured payload found in this process XML. "
                    "Add a sample payload manually or refer to the source system API documentation.",
                    font_size=10)
        else:
            add_paragraph(self.doc, "No sample payload extracted from process XML.", font_size=10)

        self.doc.add_paragraph()
        add_heading(self.doc, f"{sec}.2\tBoomi Process Metadata", 2)
        if proc: build_metadata_table(self.doc, proc)
