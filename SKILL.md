---
name: boomi-tdd-generator
description: >
  Generates a complete Boomi Technical Design Document (TDD) as a Word .docx file
  from Boomi XML process exports. Use this skill whenever the user uploads Boomi XML
  files and asks for a TDD, technical design document, process documentation, or
  integration spec. Also trigger when user says things like "document this process",
  "generate a TDD", "create a design doc for this Boomi integration", or "write up
  this integration". The skill produces a professional Word document with flow diagrams,
  process steps, test cases, deployment checklist and more — fully automated.
  Always use this skill even if the user only says "generate TDD" or "document my Boomi process".
---

# Boomi TDD Generator Skill

Generates a complete Technical Design Document (TDD) for Boomi integrations.
Combines Python (deterministic sections) + AI (narrative sections) into one Word doc.

## Configuration
```
AI Model Primary  : arcee-ai/trinity-large-preview:free  (via OpenRouter — FREE)
AI Model Fallback : stepfun-ai/step-3-5-flash:free       (via OpenRouter — FREE)
GitHub Repo       : https://github.com/mohdmule090793/tdd_generator
```

---

## IMPORTANT — Two Ways to Run This Skill

### Mode A — Claude Code (Recommended)
Claude Code runs on YOUR machine. Full internet access. No uploads needed.
See CLAUDE CODE WORKFLOW section below.

### Mode B — Claude.ai Browser Sandbox
Claude.ai sandbox has NO internet access — git clone and pip install are blocked.
Code must be uploaded as ZIP. See CLAUDE.AI WORKFLOW section below.

---

## What This Skill Produces

ZIP file containing:
- `TDD_ProcessName_YYYYMMDD.docx`        — full Word document
- `TDD_ProcessName_YYYYMMDD_flow.svg`    — editable in PowerPoint (Insert → Convert to Shape)
- `TDD_ProcessName_YYYYMMDD_flow.drawio` — editable at app.diagrams.net (open directly, no error)

### TDD Sections Generated

| # | Section | Source |
|---|---|---|
| — | Title Page + TOC | Python |
| 1 | Introduction — Scope, Out of Scope, Assumptions, References | AI + Template |
| 2 | Architecture Overview + FWK Framework Table | AI + Python |
| 3+ | Process Overview per XML — Flow Diagram, Steps, Branches | Python + AI |
| N | Missing Sub-process Stubs | AI |
| N+1 | Mapping Specifications — Retry, Scheduling, Tracking | Template + Python |
| N+2 | Dependency Map | Python |
| N+3 | Monitoring & Alerting | AI |
| N+4 | Security — Authentication Details | Python |
| N+5 | Process Settings & Known Limitations | Python |
| N+6 | Deployment Checklist | AI |
| N+7 | Unit Test Cases | AI |
| N+8 | Appendix — Sample Payload + Metadata | Python |

REMOVED sections (not generated): Extensions, Environment Config,
Key Notify Shapes (subsection), PII Handling (subsection)

---

## Inputs

| Input | Required | Notes |
|---|---|---|
| Boomi XML file(s) | YES | Export from Boomi AtomSphere — at least main process XML |
| OpenRouter API key | YES | Free at openrouter.ai — already set if using Claude Code |
| description.txt | No | Significantly improves AI narrative quality |
| Reference TDD .docx | No | Copies Audience, Assumptions, References, Retry from it |

---

## ═══════════════════════════════════════
## MODE A — CLAUDE CODE WORKFLOW
## ═══════════════════════════════════════

Claude Code runs on user's machine. Has full internet, full Python, reads local files.
No uploads needed. API key set once permanently.

### Claude Code — Step 1: First Time Setup (once only)

Install dependencies in the tdd_generator folder:
```bash
cd "C:/Users/Mohammad Irfan/Downloads/deepseek-ai-applications-main/deepseek-ai-applications-main/tdd_generator"
pip install python-docx requests lxml matplotlib numpy pillow
```

Set OpenRouter API key in config/settings.py:
```python
OPENROUTER_API_KEY = "sk-or-v1-your-key-here"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL_NAME = "arcee-ai/trinity-large-preview:free"
```

Create CLAUDE.md in tdd_generator folder (gives Claude Code permanent memory):
```markdown
# Boomi TDD Generator

## How to generate a TDD
Run: python main.py --xml-dir inputs/xmls --output output/TDD_output.docx
Add --reference inputs/reference_tdd.docx if reference TDD exists.

## Input locations
- XML files: inputs/xmls/*.xml
- description.txt: inputs/description.txt
- Reference TDD: inputs/reference_tdd.docx

## Output location
output/ folder — ZIP contains .docx + _flow.svg + _flow.drawio

## API key
Already set in config/settings.py — do not ask user for it.

## Model
arcee-ai/trinity-large-preview:free via OpenRouter — free, no cost.

## Fallback model if Arcee is down
sed -i "s|^MODEL_NAME.*|MODEL_NAME = \"stepfun-ai/step-3-5-flash:free\"|" config/settings.py
```

### Claude Code — Step 2: Every Time You Generate a TDD

Copy XMLs to inputs folder:
```bash
rm -f inputs/xmls/*.xml
cp /path/to/your/*.xml inputs/xmls/
cp /path/to/description.txt inputs/   # optional
```

Start Claude Code in the tdd_generator folder:
```bash
cd tdd_generator
claude
```

Type in plain English:
```
Generate a TDD for all XMLs in inputs/xmls/ using inputs/description.txt
```

Claude Code will run python main.py automatically and tell you when done.
Output ZIP appears in output/ folder on your machine.

### Claude Code — Daily Shortcut (one liner)

```bash
claude -p "Generate a TDD for all XMLs in inputs/xmls/ using inputs/description.txt. Run python main.py."
```

---

## ═══════════════════════════════════════
## MODE B — CLAUDE.AI BROWSER WORKFLOW
## ═══════════════════════════════════════

IMPORTANT: Claude.ai sandbox has NO internet. Git clone is blocked.
Code must come from uploaded ZIP. API calls to OpenRouter are also blocked.
This mode can only run Python locally — AI content generation will not work
unless Anthropic has enabled outbound API calls in the sandbox.

### Claude.ai — Step 1: What user must upload

User must upload ALL of these in one message:
```
1. tdd_generator.zip    ← full code as zip (required)
2. *.xml files          ← Boomi XML files (required)
3. description.txt      ← optional
4. reference_tdd.docx   ← optional
```

How to create tdd_generator.zip on Windows:
Right-click tdd_generator folder → Send to → Compressed (zipped) folder

### Claude.ai — Step 2: Check and extract

```bash
ls /home/claude/tdd_generator/main.py 2>/dev/null && echo "FOUND" || echo "NOT FOUND"
```

If NOT FOUND — extract from uploaded ZIP:
```bash
cd /home/claude
unzip /mnt/user-data/uploads/tdd_generator.zip -d /home/claude/
ls /home/claude/tdd_generator/main.py
```

### Claude.ai — Step 3: Prepare input directories

```bash
mkdir -p /home/claude/tdd_generator/inputs/xmls
rm -f /home/claude/tdd_generator/inputs/xmls/*.xml
```

### Claude.ai — Step 4: Save uploaded files

```bash
# Save ALL XML files
for f in /mnt/user-data/uploads/*.xml; do
    [ -f "$f" ] && cp "$f" /home/claude/tdd_generator/inputs/xmls/ && \
    echo "Saved: $(basename $f)"
done

# Save description.txt if uploaded
[ -f /mnt/user-data/uploads/description.txt ] && \
    cp /mnt/user-data/uploads/description.txt /home/claude/tdd_generator/inputs/

# Save reference TDD if uploaded
for f in /mnt/user-data/uploads/*.docx; do
    [ -f "$f" ] && \
    cp "$f" /home/claude/tdd_generator/inputs/reference_tdd.docx && \
    echo "Saved reference: $(basename $f)"
done

# Confirm XMLs ready
echo "--- XMLs in inputs/xmls/ ---"
ls /home/claude/tdd_generator/inputs/xmls/
```

### Claude.ai — Step 5: Set API key

```bash
grep "^OPENROUTER_API_KEY" /home/claude/tdd_generator/config/settings.py
```

If shows YOUR_OPENROUTER_API_KEY_HERE — ask user for OpenRouter key, then:
```bash
sed -i "s/YOUR_OPENROUTER_API_KEY_HERE/<USER_KEY>/" \
    /home/claude/tdd_generator/config/settings.py
```

Verify model is set to free Arcee model:
```bash
grep "^MODEL_NAME" /home/claude/tdd_generator/config/settings.py
# Must be: arcee-ai/trinity-large-preview:free
```

If not set correctly:
```bash
sed -i "s|^MODEL_NAME.*|MODEL_NAME = \"arcee-ai/trinity-large-preview:free\"|" \
    /home/claude/tdd_generator/config/settings.py
```

### Claude.ai — Step 6: Install dependencies

```bash
cd /home/claude/tdd_generator
pip install python-docx requests lxml matplotlib numpy pillow \
    --break-system-packages -q 2>&1 | tail -5
python3 -c "import docx, matplotlib, requests; print('Dependencies OK')"
```

### Claude.ai — Step 7: Run the generator

With reference TDD:
```bash
cd /home/claude/tdd_generator
python main.py \
    --xml-dir inputs/xmls \
    --reference inputs/reference_tdd.docx \
    --output output/TDD_output.docx 2>&1
```

Without reference TDD:
```bash
cd /home/claude/tdd_generator
python main.py --xml-dir inputs/xmls --output output/TDD_output.docx 2>&1
```

Expected success output:
```
[1] Loading X XML file(s)
[2] Parsing Boomi XML files...
    ✓ Parsed: (MAIN)_ProcessName
    ✓ Parsed: SUB_ProcessName
[4] Linking process hierarchy...
[5] Extracting preserved sections...
[6] Generating AI content...
[7] Building TDD document...
    Flow diagram rendered via matplotlib
    Editable SVG saved: output/TDD_output_flow.svg
    Editable draw.io file saved: output/TDD_output_flow.drawio
    ✓ TDD saved to: output/TDD_output.docx
```

### Claude.ai — Step 8: Deliver output

```bash
DOCX=$(ls /home/claude/tdd_generator/output/*.docx 2>/dev/null | head -1)
SVG=$(ls /home/claude/tdd_generator/output/*.svg 2>/dev/null | head -1)
DRAWIO=$(ls /home/claude/tdd_generator/output/*.drawio 2>/dev/null | head -1)

[ -n "$DOCX" ]   && cp "$DOCX"   /mnt/user-data/outputs/
[ -n "$SVG" ]    && cp "$SVG"    /mnt/user-data/outputs/
[ -n "$DRAWIO" ] && cp "$DRAWIO" /mnt/user-data/outputs/

echo "Files ready:"
ls /mnt/user-data/outputs/*.docx /mnt/user-data/outputs/*.svg \
   /mnt/user-data/outputs/*.drawio 2>/dev/null
```

Use present_files tool to deliver all files to user.

---

## Error Handling

| Error | Cause | Fix |
|---|---|---|
| `No XML files found` | Files not copied | Re-run file copy step, check ls inputs/xmls/ |
| `No processes parsed` | Wrong XML format | Confirm XML exported from Boomi AtomSphere |
| `API key not configured` | Key not set | Set in config/settings.py |
| `ModuleNotFoundError` | Missing package | Re-run pip install step |
| `MatplotlibFlowRenderer error` | Non-fatal | Auto-falls back to Word box renderer |
| `DrawioRenderer error` | Non-fatal | Only .drawio missing — docx still generated |
| `Could not add object diagram` | Old drawio bug | Fixed in latest code — mxfile root structure |
| `AI content empty / JSON error` | API issue | Switch to fallback model (see below) |
| `Could not resolve host` | No internet in sandbox | Use Claude Code instead (Mode A) |

Switch to fallback model if Arcee is down:
```bash
sed -i "s|^MODEL_NAME.*|MODEL_NAME = \"stepfun-ai/step-3-5-flash:free\"|" \
    /home/claude/tdd_generator/config/settings.py
```

---

## Diagram Editing Guide

| File | Tool | Steps |
|---|---|---|
| `_flow.drawio` | app.diagrams.net | File → Open From → Device → select .drawio file |
| `_flow.drawio` | VS Code | Install Draw.io Integration extension, double-click file |
| `_flow.svg` | PowerPoint | Insert → Pictures → SVG → right-click → Convert to Shape |
| `_flow.svg` | vectr.com | Upload SVG online, edit shapes and text |

Note: SVG uses fonttype=none — all shape labels are real text, preserved in PowerPoint.
Note: .drawio uses correct mxfile root structure — opens in diagrams.net with no errors.

---

## After Delivery — Always Offer User

1. "Want me to explain any section of the TDD?"
2. "Edit flow diagram → open .drawio at app.diagrams.net (no error, fully editable)"
3. "Edit in PowerPoint → Insert .svg → right-click → Convert to Shape (labels preserved)"
4. "Want to regenerate with description.txt for better AI narrative content?"
5. "Need a plain English summary of this TDD?"

---

## description.txt Format

```
Overview: What this integration does end to end in plain English

Schedule: Event-driven / Daily at 02:00 UTC / Manual trigger

Sub-processes:
dfe9011f-c958-4c76-b95e-770b0af49e96=[FWK]SUB_SET_FINAL_AUDIT
181fcb4c-9054-472c-bfca-822ab09da45c=[FWK]SUB_SET_SUCCESS

Environment:
SOLACE_HOST=solace-prod.company.com
SAP_HOST=sap-prod.company.com:8443
```

---

## Key Files in tdd_generator

```
tdd_generator/
├── main.py                          ← Entry point — run this
├── api.py                           ← FastAPI server POST /generate → ZIP
├── CLAUDE.md                        ← Claude Code permanent memory (create this)
├── config/settings.py               ← API key + MODEL_NAME here
├── inputs/xmls/                     ← Drop Boomi XML files here
├── inputs/description.txt           ← Optional context
├── inputs/reference_tdd.docx        ← Optional reference
├── output/                          ← Generated TDD files appear here
├── ai/content_generator.py          ← 9 AI prompts (scope, arch, overview...)
├── ai/openrouter_client.py          ← OpenRouter HTTP client
├── builder/tdd_builder.py           ← Master assembler all sections
├── builder/matplotlib_renderer.py   ← PNG + SVG (fonttype=none for PPT)
├── builder/drawio_renderer.py       ← .drawio (mxfile structure — no errors)
├── builder/flow_graph.py            ← Walks XML shape graph
├── builder/tables.py                ← All Word table builders
├── parser/xml_parser.py             ← Reads Boomi XML shapes/connectors
├── parser/process_linker.py         ← Links main → sub-processes
└── extractor/docx_extractor.py      ← Copies sections from reference TDD
```
