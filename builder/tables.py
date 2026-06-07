# ─────────────────────────────────────────────────────────────────────────────
#  builder/tables.py  —  All table builders
# ─────────────────────────────────────────────────────────────────────────────
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from typing import List, Dict, Optional
from builder.styles import (
    header_cell, data_cell, add_all_borders, set_cell_shading,
    set_cell_margins, set_col_width, hex_to_rgb
)
from parser.models import ProcessData
from config.settings import COLORS, FONT_NAME


def _row_bg(i: int) -> str:
    return COLORS["white"] if i % 2 == 0 else COLORS["grey_light"]


# ── Revision History ──────────────────────────────────────────────────────────
def build_revision_table(doc: Document, revision: Dict) -> None:
    cols = [1.1, 1.5, 0.75, 1.5, 0.95, 0.95]
    table = doc.add_table(rows=2, cols=6)
    table.style = "Table Grid"
    headers = ["Date","Description","Version","Revision details","Author","Approver"]
    for i, (cell, h) in enumerate(zip(table.rows[0].cells, headers)):
        header_cell(cell, h, width_dxa=int(cols[i]*1440))
    values = [
        revision.get("date","TBD"), revision.get("desc","TDD"),
        revision.get("version","1.0"), revision.get("details","Initial Draft"),
        revision.get("author","TBD"), revision.get("approver","TBD"),
    ]
    for i, (cell, v) in enumerate(zip(table.rows[1].cells, values)):
        data_cell(cell, v, bg=COLORS["grey_light"], width_dxa=int(cols[i]*1440))


# ── References ────────────────────────────────────────────────────────────────
def build_references_table(doc: Document, rows: List[List[str]]) -> None:
    """
    Builds the 1.4 References table from rows extracted from the reference TDD.
    If rows is empty, shows a placeholder — never fabricates content.
    """
    from builder.styles import add_paragraph
    if not rows:
        add_paragraph(doc,
            "⚠  This section was not found in the reference TDD. "
            "Please copy it from your reference TDD template.",
            font_size=10, color="AA5500")
        return
    # Skip header row if present
    data_rows = [r for r in rows if r[0].lower() not in ("document name","doc name")]
    if not data_rows:
        add_paragraph(doc,
            "⚠  No reference rows extracted. Please copy from your reference TDD template.",
            font_size=10, color="AA5500")
        return
    table = doc.add_table(rows=1 + len(data_rows), cols=2)
    table.style = "Table Grid"
    header_cell(table.rows[0].cells[0], "Document Name", width_dxa=3*1440)
    header_cell(table.rows[0].cells[1], "Link to the document", width_dxa=3*1440)
    for i, row in enumerate(data_rows):
        bg = _row_bg(i)
        data_cell(table.rows[i+1].cells[0], row[0] if len(row)>0 else "", bg=bg, width_dxa=3*1440)
        data_cell(table.rows[i+1].cells[1], row[1] if len(row)>1 else "", bg=bg, width_dxa=3*1440)


# ── [FWK] Process Reference Table ────────────────────────────────────────────
def build_fwk_reference_table(doc: Document, proc: ProcessData) -> None:
    """
    Builds the [FWK] Process Reference Table.
    Only includes rows whose values are derivable from the XML — no hardcoded values.
    SOURCE_NAME / SOURCE_CONN_PROTOCOL only added when a connector_type is found.
    MODE: Asynchronous when action_type == Listen (fire-and-forget listener pattern).
    Solace connector → TCP protocol.
    """
    # Always present
    rows = [
        ("PROCESS_NAME", proc.name),
        ("PROCESS_ID",   proc.component_id),
        ("MODE",         "Asynchronous" if any(c.action_type == "Listen" for c in proc.connectors) else "Synchronous"),
    ]

    # Only add source rows when connector info exists
    source_name = _detect_source(proc)
    if source_name:
        rows.append(("SOURCE_NAME",          source_name))
        rows.append(("SOURCE_CONN_PROTOCOL", _detect_protocol(proc)))

    table = doc.add_table(rows=len(rows), cols=2)
    table.style = "Table Grid"
    for i, (key, val) in enumerate(rows):
        header_cell(table.rows[i].cells[0], key,
                    bg=COLORS["blue_header"], color=COLORS["blue_dark"],
                    width_dxa=int(2.1*1440))
        data_cell(table.rows[i].cells[1], val,
                  bg=_row_bg(i), width_dxa=int(4.3*1440))


# build_error_props_table removed — hardcoded FWK error properties no longer included


# ── Audit Properties ──────────────────────────────────────────────────────────
def build_audit_props_table(doc: Document, proc: ProcessData) -> None:
    headers = ["Property Name","Property Description","Property Type"]
    # Build from actual DDPs
    ddp_rows = []
    seen = set()
    for d in proc.ddps:
        name = d.property_name.replace("Dynamic Document Property - ","").replace("Dynamic Process Property - ","")
        if name in seen:
            continue
        seen.add(name)
        ptype = "Dynamic process property" if "process." in d.property_id else "Dynamic document property"
        desc  = d.value if d.value and d.value_type == "static" else f"Set from {d.value_type}"
        ddp_rows.append((name, desc, ptype))

    if not ddp_rows:
        return  # No DDPs configured for this process — skip table

    widths = [int(2.0*1440), int(3.0*1440), int(1.5*1440)]
    table = doc.add_table(rows=1+len(ddp_rows), cols=3)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, row in enumerate(ddp_rows):
        bg = _row_bg(ri)
        for ci, val in enumerate(row):
            data_cell(table.rows[ri+1].cells[ci], str(val), bg=bg, width_dxa=widths[ci])


# ── DDP Inventory ─────────────────────────────────────────────────────────────
def build_ddp_inventory_table(doc: Document, proc: ProcessData) -> None:
    headers = ["Property Name","Type","Scope","Description / Value Set"]
    widths  = [int(1.8*1440), int(1.25*1440), int(1.1*1440), int(2.35*1440)]
    seen = {}
    for d in proc.ddps:
        name = d.property_name.replace("Dynamic Document Property - ","").replace("Dynamic Process Property - ","")
        if name not in seen:
            seen[name] = d

    rows = []
    for name, d in seen.items():
        ptype = "Dynamic Process" if "process." in d.property_id else "Dynamic Document"
        desc  = d.value or f"Set via {d.value_type}"
        rows.append((name, ptype, "Process-wide", desc))

    table = doc.add_table(rows=1+len(rows), cols=4)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, row in enumerate(rows):
        bg = _row_bg(ri)
        for ci, val in enumerate(row):
            data_cell(table.rows[ri+1].cells[ci], str(val), bg=bg, width_dxa=widths[ci])


# ── Mapping Specifications ────────────────────────────────────────────────────
def build_mapping_table(doc: Document, proc: ProcessData, doc_content: Dict = None) -> None:
    headers = ["Map Name","Source Profile","Target Profile","# Mappings"]
    widths  = [int(2.0*1440), int(1.8*1440), int(2.2*1440), int(0.55*1440)]

    # Get maps from parsed data
    maps = proc.maps or []
    if not maps:
        # Fallback placeholder
        maps = [{"map_id":"N/A","label":"Map"}]

    # Try to enrich from documentation content
    map_details = {}
    if doc_content and doc_content.get("map_details"):
        map_details = doc_content["map_details"]

    rows = []
    for m in maps:
        label = m.get("label") or m.get("map_id","")
        detail = map_details.get(m.get("map_id",""), {})
        rows.append((
            label,
            detail.get("source_profile", "post-create Request"),
            detail.get("target_profile",  "Target Profile"),
            str(detail.get("num_mappings", "N/A")),
        ))

    table = doc.add_table(rows=1+len(rows), cols=4)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, row in enumerate(rows):
        bg = _row_bg(ri)
        for ci, val in enumerate(row):
            align = "center" if ci == 3 else "left"
            data_cell(table.rows[ri+1].cells[ci], str(val), bg=bg, width_dxa=widths[ci], align=align)


# ── Branch Breakdown ──────────────────────────────────────────────────────────
def build_branch_breakdown_table(doc: Document, branches: List[Dict]) -> None:
    headers = ["Branch","Purpose","Connector / Operation","Success Path","Failure Path"]
    widths  = [int(0.55*1440), int(1.7*1440), int(1.7*1440), int(1.5*1440), int(1.05*1440)]
    table = doc.add_table(rows=1+len(branches), cols=5)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, b in enumerate(branches):
        bg = _row_bg(ri)
        vals = [
            str(b.get("branch_number", ri+1)),
            b.get("purpose", b.get("description", "")),
            b.get("connector","N/A"),
            b.get("success_path","N/A"),
            b.get("failure_path","N/A"),
        ]
        for ci, val in enumerate(vals):
            align = "center" if ci == 0 else "left"
            data_cell(table.rows[ri+1].cells[ci], val, bg=bg, width_dxa=widths[ci], align=align)


# ── Business Rules ────────────────────────────────────────────────────────────
def build_business_rules_table(doc: Document, proc: ProcessData) -> None:
    headers = ["Field","Source Path","Condition 1","Condition 2"]
    widths  = [int(1.6*1440), int(1.5*1440), int(1.3*1440), int(2.1*1440)]
    rules   = proc.business_rules
    if not rules:
        return

    all_fields = []
    for rule in rules:
        for f in rule.fields:
            parts = f.split("(")
            fname = parts[0].strip()
            path  = parts[1].rstrip(")") if len(parts)>1 else "N/A"
            all_fields.append((fname, path))

    table = doc.add_table(rows=1+len(all_fields)+1, cols=4)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, (fname, path) in enumerate(all_fields):
        bg = _row_bg(ri)
        for ci, val in enumerate([fname, path, "is not empty", "does not contain special chars"]):
            data_cell(table.rows[ri+1].cells[ci], val, bg=bg, width_dxa=widths[ci])

    # Note row
    note_row = table.rows[-1]
    note_row.cells[0].merge(note_row.cells[-1])
    set_cell_shading(note_row.cells[0], COLORS["amber_light"])
    add_all_borders(note_row.cells[0])
    set_cell_margins(note_row.cells[0])
    para = note_row.cells[0].paragraphs[0]
    run  = para.add_run("All conditions must be satisfied (AND logic). Rejected path → error response.")
    run.font.name = FONT_NAME
    run.font.size = Pt(9)
    from docx.shared import RGBColor
    run.font.color.rgb = RGBColor(*hex_to_rgb("5C3D00"))


# ── Error Handling Matrix ─────────────────────────────────────────────────────
def build_error_matrix_table(doc: Document, proc: ProcessData,
                              ai_errors: List[Dict] = None) -> None:
    headers = ["Shape","Branch","What It Catches","Success Path","Error Path"]
    widths  = [int(0.9*1440), int(1.0*1440), int(2.0*1440), int(1.6*1440), int(1.0*1440)]
    rows    = []
    for ep in proc.error_paths:
        rows.append([
            ep.shape_name,
            ep.branch or "Pre-branch",
            f"All errors (catchAll={ep.catch_all}, retry={ep.retry_count})",
            ep.success_path or "N/A",
            ep.error_path   or "N/A",
        ])
    if not rows:
        rows = [["N/A","N/A","No Try/Catch blocks found","N/A","N/A"]]
    table = doc.add_table(rows=1+len(rows), cols=5)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, row in enumerate(rows):
        bg = _row_bg(ri)
        for ci, val in enumerate(row):
            data_cell(table.rows[ri+1].cells[ci], str(val), bg=bg, width_dxa=widths[ci])


# ── HTTP Status Codes ─────────────────────────────────────────────────────────
def build_http_status_table(doc: Document, ai_errors: List[Dict] = None) -> None:
    headers = ["HTTP Status","Scenario","Response Payload","Triggered By"]
    widths  = [int(0.9*1440), int(1.5*1440), int(2.3*1440), int(1.8*1440)]
    rows = [
        ("200", COLORS["green_light"], "1A5C1A",
         "Successful processing",
         "Normal response payload",
         "Success path → Return Documents"),
        ("400", COLORS["amber_light"], "5C3D00",
         "Business rules validation failed / Bad Request",
         '{"error-message": "Internal Server Error", "x-traceability-id": "<id>"}',
         "Rejected path / Validation failure"),
        ("500", COLORS["red_light"], "7A1A1A",
         "Internal connector error / mapping failure",
         '{"x-traceability-id":"<id>","status":"<code>","error-message":"<detail>"}',
         "Any catch-all Try/Catch error path"),
    ]
    if ai_errors:
        # Prefer AI-generated errors if available
        pass

    table = doc.add_table(rows=1+len(rows), cols=4)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, (code, bg, fg, scenario, payload, trigger) in enumerate(rows):
        for ci, (val, w) in enumerate(zip([code, scenario, payload, trigger], widths)):
            cell = table.rows[ri+1].cells[ci]
            align = "center" if ci == 0 else "left"
            data_cell(cell, val, bg=bg, color=fg, width_dxa=w,
                      bold=(ci==0), align=align)


# ── Environment Config ────────────────────────────────────────────────────────
def build_env_config_table(doc: Document, proc: ProcessData) -> None:
    headers = ["Parameter","DEV","QA","PROD"]
    widths  = [int(1.8*1440), int(1.7*1440), int(1.7*1440), int(1.8*1440)]
    # Build rows from connectors
    conn_rows = []
    seen = set()
    for c in proc.connectors:
        if c.connection_id and c.connection_id not in seen:
            seen.add(c.connection_id)
            conn_rows.append((
                f"{c.connector_type.upper()} URL",
                f"<dev-{c.connector_type}-url>",
                f"<qa-{c.connector_type}-url>",
                f"<prod-{c.connector_type}-url>",
            ))
    if not conn_rows:
        conn_rows = [("Connection URL","<dev-url>","<qa-url>","<prod-url>")]

    table = doc.add_table(rows=1+len(conn_rows), cols=4)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, row in enumerate(conn_rows):
        bg = _row_bg(ri)
        data_cell(table.rows[ri+1].cells[0], row[0], bg=COLORS["blue_header"],
                  bold=True, color=COLORS["blue_dark"], width_dxa=widths[0])
        for ci in range(1, 4):
            data_cell(table.rows[ri+1].cells[ci], row[ci], bg=bg, width_dxa=widths[ci])


# ── Dependency Map ────────────────────────────────────────────────────────────
def build_dependency_map_table(doc: Document, proc: ProcessData) -> None:
    headers = ["Branch/Scope","External System","Dependency","Impact if Down","Connection ID"]
    widths  = [int(0.8*1440), int(1.4*1440), int(1.6*1440), int(1.5*1440), int(1.2*1440)]
    rows = []
    seen = set()
    for c in proc.connectors:
        if c.connection_id in seen:
            continue
        seen.add(c.connection_id)
        rows.append([
            "All",
            c.connector_type.upper(),
            f"{c.action_type} operations via {c.connector_type}",
            f"Operations using {c.connector_type} will fail",
            c.connection_id or "N/A",
        ])
    if not rows:
        rows = [["All","External System","Integration dependency","Process fails","N/A"]]

    table = doc.add_table(rows=1+len(rows), cols=5)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, row in enumerate(rows):
        bg = _row_bg(ri)
        for ci, val in enumerate(row):
            data_cell(table.rows[ri+1].cells[ci], val, bg=bg, width_dxa=widths[ci])


# ── Process Settings ──────────────────────────────────────────────────────────
def build_process_settings_table(doc: Document, proc: ProcessData) -> None:
    headers = ["Setting","Value","Implication"]
    widths  = [int(2.1*1440), int(1.1*1440), int(3.3*1440)]
    implications = {
        "allowSimultaneous":             ("true",  COLORS["green_light"], "1A5C1A",
                                          "Multiple concurrent executions permitted. No mutex/lock applied."),
        "enableUserLog":                 ("false", COLORS["amber_light"], "5C3D00",
                                          "User-defined log messages disabled. Use Notify shapes for debugging."),
        "processLogOnErrorOnly":         ("false", COLORS["green_light"], "1A5C1A",
                                          "Full process logs generated for every execution."),
        "purgeDataImmediately":          ("false", COLORS["green_light"], "1A5C1A",
                                          "Document data retained for post-execution inspection."),
        "stopProcessingIfZeroDocuments": ("true",  COLORS["amber_light"], "5C3D00",
                                          "Process halts if zero documents received. Always send non-empty payload."),
        "updateRunDates":                ("false", COLORS["grey_light"], "1A1A1A",
                                          "Run dates not updated on each execution."),
        "workload":                      ("general",COLORS["blue_light"], COLORS["blue_dark"],
                                          "General workload mode. Suitable for standard throughput."),
    }

    settings = proc.settings or {}
    rows = []
    for key, default_val in settings.items():
        if key in implications:
            _, bg, fg, impl = implications[key]
            rows.append((key, default_val, bg, fg, impl))
        else:
            rows.append((key, default_val, COLORS["white"], "1A1A1A", "See Boomi documentation."))

    table = doc.add_table(rows=1+len(rows), cols=3)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, row in enumerate(rows):
        key, val, bg, fg, impl = row
        data_cell(table.rows[ri+1].cells[0], key,  bg=COLORS["grey_light"] if ri%2 else COLORS["white"], width_dxa=widths[0])
        data_cell(table.rows[ri+1].cells[1], val,  bg=bg, color=fg, bold=True, align="center", width_dxa=widths[1])
        data_cell(table.rows[ri+1].cells[2], impl, bg=COLORS["grey_light"] if ri%2 else COLORS["white"], width_dxa=widths[2])


# ── Deployment Checklist ──────────────────────────────────────────────────────
def build_deployment_checklist_table(doc: Document, checklist: List[Dict]) -> None:
    if not checklist:
        checklist = [
            {"step":1,"item":"Deploy process component to target Atom/Cloud","owner":"Developer"},
            {"step":2,"item":"Update all connection extensions per environment","owner":"Developer"},
            {"step":3,"item":"Update [FWK]_PROCESS_REFERENCE_TABLE cross-reference","owner":"Developer"},
            {"step":4,"item":"Verify all maps are deployed","owner":"Developer"},
            {"step":5,"item":"Run unit test cases and confirm expected outcomes","owner":"QA"},
            {"step":6,"item":"Obtain approver sign-off","owner":"Approver"},
        ]
    headers = ["#","Checklist Item","Owner","Status"]
    widths  = [int(0.4*1440), int(4.0*1440), int(1.3*1440), int(0.85*1440)]
    table = doc.add_table(rows=1+len(checklist), cols=4)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, item in enumerate(checklist):
        bg = _row_bg(ri)
        vals = [
            str(item.get("step", ri+1)),
            item.get("item",""),
            item.get("owner","Developer"),
            "[ ]",
        ]
        for ci, val in enumerate(vals):
            align = "center" if ci in (0,3) else "left"
            data_cell(table.rows[ri+1].cells[ci], val, bg=bg, width_dxa=widths[ci], align=align)


# ── Unit Test Cases ───────────────────────────────────────────────────────────
def build_unit_test_table(doc: Document, test_cases: List[Dict]) -> None:
    if not test_cases:
        test_cases = [
            {"id":1,"description":"Valid request processed successfully","expected_result":"Success","outcome":"Success"},
            {"id":2,"description":"Business rules validation fails","expected_result":"Error","outcome":"Error"},
        ]
    headers = ["ID","Use Case Description","Expected Result","Outcome"]
    widths  = [int(0.4*1440), int(4.2*1440), int(1.3*1440), int(0.65*1440)]
    table = doc.add_table(rows=1+len(test_cases), cols=4)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, tc in enumerate(test_cases):
        result  = str(tc.get("expected_result","Success"))
        outcome = str(tc.get("outcome","Success"))
        res_bg  = COLORS["green_light"] if "success" in result.lower() else COLORS["red_light"]
        res_fg  = "1A5C1A"             if "success" in result.lower() else "7A1A1A"
        bg      = _row_bg(ri)
        data_cell(table.rows[ri+1].cells[0], str(tc.get("id",ri+1)),
                  bg=bg, bold=True, color=COLORS["blue_med"], align="center", width_dxa=widths[0])
        data_cell(table.rows[ri+1].cells[1], tc.get("description",""), bg=bg, width_dxa=widths[1])
        data_cell(table.rows[ri+1].cells[2], result,  bg=res_bg, color=res_fg, bold=True, align="center", width_dxa=widths[2])
        data_cell(table.rows[ri+1].cells[3], outcome, bg=res_bg, color=res_fg, bold=True, align="center", width_dxa=widths[3])


# ── PII Fields ────────────────────────────────────────────────────────────────
def build_pii_table(doc: Document, pii_fields: List[Dict]) -> None:
    if not pii_fields:
        return
    headers = ["PII Field","JSON Path","Classification","Handling"]
    widths  = [int(1.4*1440), int(1.6*1440), int(2.0*1440), int(1.5*1440)]
    table = doc.add_table(rows=1+len(pii_fields), cols=4)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, f in enumerate(pii_fields):
        bg = _row_bg(ri)
        vals = [
            f.get("field_name",""),
            f.get("json_path",""),
            f.get("classification",""),
            f.get("handling","Transmitted over HTTPS"),
        ]
        for ci, val in enumerate(vals):
            data_cell(table.rows[ri+1].cells[ci], val, bg=bg, width_dxa=widths[ci])


# ── Authentication ────────────────────────────────────────────────────────────
def build_auth_table(doc: Document, proc: ProcessData) -> None:
    headers = ["System","Auth Method","Credential Storage","Notes"]
    widths  = [int(1.4*1440), int(1.5*1440), int(2.0*1440), int(1.6*1440)]
    rows = []
    seen = set()
    for c in proc.connectors:
        if c.connector_type in seen:
            continue
        seen.add(c.connector_type)
        auth_map = {
            "salesforce": ("Username + Password + Security Token",
                           "Boomi encrypted extensions",
                           "Max concurrent connections as configured"),
            "http":       ("OAuth2 / API Key",
                           "Boomi encrypted connection extensions",
                           f"Connection ID: {c.connection_id or 'N/A'}"),
            "wss":        ("Token / None (as configured)",
                           "Boomi connection extensions",
                           "Callers must supply traceability header"),
        }
        auth, storage, notes = auth_map.get(
            c.connector_type.lower(),
            ("As configured", "Boomi extensions", "See connection settings")
        )
        rows.append([c.connector_type.upper(), auth, storage, notes])

    if not rows:
        rows = [["WSS","Token/None","Boomi extensions","Configure as needed"]]

    table = doc.add_table(rows=1+len(rows), cols=4)
    table.style = "Table Grid"
    for i, h in enumerate(headers):
        header_cell(table.rows[0].cells[i], h, width_dxa=widths[i])
    for ri, row in enumerate(rows):
        bg = _row_bg(ri)
        for ci, val in enumerate(row):
            data_cell(table.rows[ri+1].cells[ci], val, bg=bg, width_dxa=widths[ci])


# ── Boomi Metadata Summary ────────────────────────────────────────────────────
def build_metadata_table(doc: Document, proc: ProcessData) -> None:
    connectors_str = ", ".join(f"{c.connector_type}({c.action_type})" for c in proc.connectors)
    maps_str       = ", ".join((m.get("label") or m.get("map_id",""))[:30] for m in proc.maps)
    rows = [
        ("Process Name",  proc.name),
        ("Component ID",  proc.component_id),
        ("Version",       proc.version),
        ("Folder Path",   proc.folder_path),
        ("Created By",    proc.created_by),
        ("Created Date",  proc.created_date),
        ("Last Modified", proc.modified_date),
        ("Total Steps",   str(len(proc.shapes))),
        ("Maps",          maps_str or "N/A"),
        ("Connectors",    connectors_str or "N/A"),
        ("Sub-processes", str(len(proc.sub_process_ids))),
    ]
    widths = [int(2.1*1440), int(4.4*1440)]
    table  = doc.add_table(rows=len(rows), cols=2)
    table.style = "Table Grid"
    for ri, (key, val) in enumerate(rows):
        data_cell(table.rows[ri].cells[0], key,
                  bg=COLORS["blue_header"], bold=True, color=COLORS["blue_dark"],
                  width_dxa=widths[0])
        data_cell(table.rows[ri].cells[1], val,
                  bg=_row_bg(ri), width_dxa=widths[1])


# ── Process Flow Diagram (text-based) ─────────────────────────────────────────
def build_flow_diagram(doc: Document, proc: ProcessData) -> None:
    """
    Build a text-based visual flow diagram — fully dynamic from XML shapes.
    No hardcoded connector types, branch labels, or process-specific logic.
    """
    start_conn   = next((c for c in proc.connectors if c.action_type in ("Listen","LISTEN")), None)
    has_listener = bool(start_conn)
    has_branches = any(s.shape_type == "branch" for s in proc.shapes)
    has_br       = bool(proc.business_rules)
    has_trycatch = any(s.shape_type == "catcherrors" for s in proc.shapes)

    steps = []

    # Step 1: Trigger — derived from actual connector type in XML
    if has_listener:
        conn_type = start_conn.connector_type.upper()
        steps.append((f"1. {conn_type} Listener — Receive Request", COLORS["blue_dark"]))
    else:
        steps.append(("1. Scheduled Trigger → Initialize Process Properties", COLORS["blue_dark"]))

    # Step 2: Business rules (if present)
    if has_br:
        steps.append(("2. Business Rules Validation", COLORS["blue_med"]))

    # Step 3: Error boundary
    if has_trycatch:
        steps.append(("3. Try/Catch Error Boundary", "4472C4"))

    # Step 4: Branches — derived from actual branch shapes and connector types in XML
    if has_branches:
        # Build branch labels from actual non-listener connectors in the process
        branch_labels = []
        for i, c in enumerate(proc.connectors):
            if c.action_type not in ("Listen", "LISTEN"):
                lbl = c.label if c.label else f"{c.connector_type.upper()} {c.action_type}"
                branch_labels.append(f"Branch {i+1}: {lbl}")
        if branch_labels:
            steps.append(("\n".join(branch_labels[:4]), COLORS["blue_light"]))
        else:
            steps.append(("Parallel Branch Processing", COLORS["blue_light"]))
    else:
        for c in proc.connectors:
            if c.action_type not in ("Listen", "LISTEN"):
                lbl = c.label if c.label else f"{c.connector_type.upper()} {c.action_type}"
                steps.append((f"→ {lbl}", COLORS["blue_med"]))

    steps.append(("Return Documents to Caller / Stop", COLORS["blue_dark"]))

    table = doc.add_table(rows=len(steps)*2-1, cols=1)
    table.style = "Table Grid"

    for i, (text, bg) in enumerate(steps):
        row_idx = i * 2
        cell    = table.rows[row_idx].cells[0]
        text_color = COLORS["white"] if bg != COLORS["blue_light"] else COLORS["blue_dark"]
        set_cell_shading(cell, bg)
        add_all_borders(cell, color="AAAAAA")
        set_cell_margins(cell, top=100, bottom=100, left=200, right=200)
        para = cell.paragraphs[0]
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for line in text.split("\n"):
            run = para.add_run(line + ("" if line == text.split("\n")[-1] else "\n"))
            run.font.name  = FONT_NAME
            run.font.size  = Pt(10)
            run.bold       = True
            run.font.color.rgb = RGBColor(*hex_to_rgb(text_color))

        # Arrow between steps
        if i < len(steps) - 1:
            arrow_cell = table.rows[row_idx+1].cells[0]
            set_cell_shading(arrow_cell, COLORS["white"])
            for b in ["top","bottom","left","right"]:
                pass   # no border on arrow rows
            set_cell_margins(arrow_cell, top=40, bottom=40)
            para2 = arrow_cell.paragraphs[0]
            para2.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run2 = para2.add_run("\u2193")
            run2.font.size  = Pt(12)
            run2.font.color.rgb = RGBColor(*hex_to_rgb("555555"))


# ── Helpers ───────────────────────────────────────────────────────────────────
def _detect_source(proc: ProcessData) -> str:
    """Return the source connector name, or empty string if no connector found."""
    for c in proc.connectors:
        if c.action_type == "Listen":
            return c.connector_type.upper()
    # No listen connector — return empty so caller can skip the row
    return ""


def _detect_protocol(proc: ProcessData) -> str:
    """Return protocol for the Listen connector. Solace/JMS/MQ → TCP."""
    for c in proc.connectors:
        if c.action_type == "Listen":
            ct = c.connector_type.lower()
            # Check if name contains solace/jms/mq anywhere (handles SOLACETPP etc.)
            if any(kw in ct for kw in ("solace", "jms", "mq", "amqp", "rabbit")):
                return "TCP"
            proto = {
                "wss":        "HTTPS",
                "http":       "HTTPS",
                "salesforce": "HTTPS",
            }.get(ct, "HTTPS")
            return proto
    return ""
