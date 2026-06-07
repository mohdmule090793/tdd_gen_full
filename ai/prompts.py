# ─────────────────────────────────────────────────────────────────────────────
#  ai/prompts.py  —  All prompt templates for Claude Sonnet via OpenRouter
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a senior Boomi integration architect and technical writer. 
Your job is to write clear, professional content for Boomi Technical Design Documents (TDD).
Always write in third person, present tense, and use technical but readable language.
Match the tone of enterprise integration documentation.
When asked for JSON, return ONLY valid JSON with no markdown, no backticks, no preamble."""


PROMPTS = {

    # ── Architecture Overview ─────────────────────────────────────────────────
    "architecture_overview": """
Given the following Boomi integration process details, write ONE comprehensive
Architecture Overview paragraph (6-10 sentences) for a Technical Design Document.

Process Name: {process_name}
Folder Path: {folder_path}
Source Connectors: {source_connectors}
Target Connectors: {target_connectors}
Map Transformations: {map_transformations}
Sub-processes and Roles: {sub_process_roles}
Data Formats: {payload_formats}
Integration Pattern: {integration_pattern}
Branch/Decision Points: {branch_points}
Error Handlers: {error_handlers}
Tracking Properties: {tracking_properties}
Process Settings: {process_settings}

Write a narrative that explains:
- Where data originates (source system, connector type, trigger mechanism)
- What data format/type flows through the integration
- Key processing steps (transformations, routing decisions, sub-process calls)
- Where data ends up (target system, connector type, output format)
- How errors are handled (if applicable)
- The overall integration pattern (event-driven, request-response, batch)

CRITICAL RULES:
- Use ONLY the data provided above. Do not invent systems, formats, or steps.
- If a field says "None" or "N/A", do not mention it.
- If error_handlers is 0, do not mention error handling.
- If sub-processes is "None", do not mention sub-process calls.
- Keep it technical but readable — professional enterprise documentation tone.
- Return ONLY the paragraph text, no headings, labels, or bullet points.
""",

    # ── Process Overview ──────────────────────────────────────────────────────
    "process_overview": """
Write a professional Process Overview paragraph for a Boomi Technical Design Document.

Process Name: {process_name}
Is Main Process: {is_main}

Actual process flow (derived from the Boomi XML — steps, branches, sub-processes
and nesting are exactly as they appear in the integration):

{flow_text}

Using the flow above, write 5-8 sentences that:
- Describe what this process does and its business purpose
- Explain how it starts (trigger type, connector, source system)
- Describe the key steps and routing logic in execution order
- Mention any sub-processes called and their role
- Explain how errors and exceptions are handled
- Describe what it produces or delivers as output

Rules:
- Use only information present in the flow above — do not invent steps or systems
- Keep it generic and professional — no hardcoded assumptions
- Return ONLY the paragraph text, no headings or bullet points
""",

    # ── Branch Descriptions ───────────────────────────────────────────────────
    "branch_descriptions": """
Given these parallel branches in a Boomi process, describe each branch professionally.

Process Name: {process_name}
Branch Details: {branch_details}
Connectors Per Branch: {connector_details}

Return a JSON array like:
[
  {{"branch_number": 1, "description": "...", "purpose": "...", "success_path": "...", "failure_path": "..."}},
  {{"branch_number": 2, "description": "...", "purpose": "...", "success_path": "...", "failure_path": "..."}}
]
Return ONLY the JSON array.
""",

    # ── Test Cases ────────────────────────────────────────────────────────────
    "test_cases": """
Generate unit test case scenarios for a Boomi integration process TDD.

Process Name: {process_name}
Business Rules: {business_rules}
Connectors: {connectors}
Error Paths: {error_paths}
Message Payloads: {message_payloads}

Generate 8-10 test cases covering success paths, business rule validations, 
connector failures, and edge cases.

Return a JSON array like:
[
  {{"id": 1, "description": "...", "expected_result": "Success", "outcome": "Success"}},
  {{"id": 2, "description": "...", "expected_result": "Error", "outcome": "Error"}}
]
Return ONLY the JSON array.
""",

    # ── Error Descriptions ────────────────────────────────────────────────────
    "error_descriptions": """
Write professional error scenario descriptions for a Boomi TDD.

Process Name: {process_name}
Error Paths: {error_paths}
Message Payloads: {message_payloads}
Status Codes Set: {status_codes}

Return a JSON array like:
[
  {{"scenario": "...", "trigger": "...", "response": "...", "status_code": "500"}},
  ...
]
Return ONLY the JSON array.
""",

    # ── Deployment Checklist ──────────────────────────────────────────────────
    "deployment_checklist": """
Generate a deployment checklist for promoting this Boomi integration across environments.

Process Name: {process_name}
Connectors: {connectors}
Maps: {maps}
Sub-processes: {sub_processes}
Extensions (connections/process properties): {extensions}

Generate 10-14 checklist items covering: process deployment, connection configuration 
per environment, process property updates, cross-reference table updates, map deployment, 
sub-process deployment, testing, and sign-off.

Return a JSON array like:
[
  {{"step": 1, "item": "...", "owner": "Developer"}},
  {{"step": 2, "item": "...", "owner": "QA"}}
]
Return ONLY the JSON array.
""",

    # ── PII Analysis ──────────────────────────────────────────────────────────
    "pii_analysis": """
Identify PII (Personally Identifiable Information) and sensitive fields 
from this JSON payload sample used in a Boomi integration.

Payload Sample: {payload_sample}
Process Name: {process_name}

Return a JSON array like:
[
  {{"field_name": "<field_name>", "json_path": "<json_path>", "classification": "<e.g. PII – Date of Birth>", "handling": "Transmitted over HTTPS; not logged"}},
  ...
]
Identify fields like: names, dates of birth, IDs, phone numbers, tax IDs, addresses, etc.
Return ONLY the JSON array.
""",

    # ── Missing Sub-process Inference ─────────────────────────────────────────
    "infer_missing_subprocess": """
A Boomi sub-process is referenced in the main process but its XML was not provided.
Based on the sub-process ID and the parent process context, infer what this sub-process likely does.

Sub-process ID: {sub_process_id}
Parent Process Name: {parent_process_name}
Parent Process Description: {parent_description}
Context (shapes referencing this sub-process): {context}

Write 2-3 sentences describing what this sub-process likely does.
Return ONLY the description text.
""",

    # ── Scope Description ─────────────────────────────────────────────────────
    "scope_description": """
Write a professional Scope of Document paragraph for a Boomi TDD.

Process Name: {process_name}
Source Systems: {source_systems}
Target Systems: {target_systems}
Integration Description: {description}
Key Operations: {operations}

CRITICAL RULES:
- Use ONLY the systems and operations provided above.
- Do NOT invent business context, company names, or data types not present in the input.
- Keep it generic and technical.

Write 3-4 sentences describing the scope — what systems are connected, 
what data flows, and what the integration produces.
Return ONLY the paragraph text.
""",

    # ── Monitoring Guidance ───────────────────────────────────────────────────
    "monitoring_guidance": """
Write monitoring and alerting guidance for this Boomi integration process.

Process Name: {process_name}
Process Settings: {settings}
Error Paths: {error_paths}
Connectors: {connectors}
Tracking Properties: {tracking_props}

Write 4-6 bullet points describing:
- How to monitor this process in Boomi Manage
- Key properties to look for when diagnosing failures
- How to use the tracking ID for correlation
- What log settings are active

Return a JSON array of bullet point strings:
["bullet 1", "bullet 2", ...]
Return ONLY the JSON array.
""",
}
