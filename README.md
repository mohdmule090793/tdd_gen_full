# Boomi TDD Generator

Automatically generates a professional Technical Design Document (TDD) 
from Boomi process XML files using Claude Sonnet via OpenRouter AI.

---

## Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Add your OpenRouter API key
Edit `config/settings.py`:
```python
OPENROUTER_API_KEY = "your-openrouter-api-key-here"
```
Or pass it via command line:
```bash
python main.py --api-key your-openrouter-api-key-here
```

### 3. Place your input files
```
inputs/
├── xmls/
│   ├── main_process.xml       ← Your main Boomi process XML
│   ├── sub_process_1.xml      ← Sub-process XMLs (optional, add as many as needed)
│   └── sub_process_2.xml
├── reference_tdd.docx         ← Your reference TDD template (for preserved sections)
└── description.txt            ← Optional: brief integration description
```

### 4. Run
```bash
python main.py
```

Output will be saved to:
```
output/TDD_<process_name>_<date>.docx
```

---

## Command Line Options

| Option | Default | Description |
|--------|---------|-------------|
| `--xml-dir` | `inputs/xmls` | Directory containing Boomi XML files |
| `--reference` | `inputs/reference_tdd.docx` | Reference TDD docx path |
| `--description` | (empty) | Brief integration description |
| `--output` | `output/TDD_<name>_<date>.docx` | Output file path |
| `--api-key` | (from settings.py) | OpenRouter API key |
| `--no-ai` | False | Skip AI, use placeholders (no API calls) |

### Examples
```bash
# Basic run
python main.py

# With custom API key and description
python main.py --api-key sk-or-xxx --description "SFDC to SAP material sync"

# Test without API calls (no cost)
python main.py --no-ai

# Custom output path
python main.py --output "C:/TDDs/my_integration_tdd.docx"

# Multiple XMLs in custom folder
python main.py --xml-dir "C:/boomi_exports/my_process"
```

---

## What Gets Generated

The TDD includes these sections:

| Section | Source |
|---------|--------|
| Title Page + Revision History | Auto-generated |
| About This Document + Purpose | Claude Sonnet AI |
| **Intended Audience** | **PRESERVED from reference TDD** |
| **1.3 Assumptions & Dependencies** | **PRESERVED from reference TDD** |
| **1.4 References** | **PRESERVED from reference TDD** |
| Architecture Overview + Flow Diagram | Claude AI + XML parsing |
| Process Overview (per process) | Claude AI + XML parsing |
| [FWK]_ Reference Tables | XML parsing (preserved) |
| Business Rules Logic | XML parsing |
| Branch Breakdown | Claude AI + XML parsing |
| DDP Full Inventory | XML parsing |
| **3.1 Retry Mechanism** | **PRESERVED from reference TDD** |
| **3.2 Process Scheduling** | **PRESERVED from reference TDD** |
| Error Handling Matrix | XML parsing |
| HTTP Status Code Table | Claude AI |
| Extensions | XML parsing |
| Environment Config (DEV/QA/PROD) | XML parsing |
| Dependency Map | XML parsing |
| Monitoring & Alerting | Claude AI |
| Security (Auth + PII) | Claude AI + XML parsing |
| Process Settings & Limitations | XML parsing |
| Deployment Checklist | Claude AI |
| Unit Test Cases | Claude AI |
| Appendix (Sample Payload + Metadata) | XML parsing |

---

## Multiple XML Support

The tool automatically handles multiple XMLs:
- **Main process** = identified as the process NOT referenced by any other
- **Sub-processes** = identified by `processId` in `processcall` shapes
- **Missing sub-XMLs** = if a sub-process is referenced but XML not provided, 
  Claude Sonnet infers a description from the parent context

Example with 3 XMLs:
```
inputs/xmls/
├── main_SFDC_routing.xml
├── sub_CPR_transform.xml
└── sub_PLM_transform.xml
```

---

## Preserved Sections (from your reference TDD)

The following sections are **never modified** — they are extracted 
exactly from your `reference_tdd.docx` and inserted verbatim:

- **Intended Audience** (exact bullet points)
- **1.3 Assumptions and Dependencies** (exact text)
- **1.4 References** (exact table with links)
- **3.1 Retry Mechanism** (exact bullets)
- **3.2 Process Scheduling** (exact text)
- **All [FWK]_ tagged text** (never edited or removed)
- **[FWK]_SUB_SET_FINAL_AUDIT_LOG** (preserved in every process overview)
- **[FWK]_SUB_AUDIT_FINALIZE** (preserved in every process overview)
- **[FWK]_PROCESS_REFERENCE_TABLE** (structure preserved, values from XML)
- **3 numbered FWK points** under each process overview

---

## Project Structure

```
tdd_generator/
├── main.py                    ← Entry point
├── requirements.txt
├── README.md
│
├── inputs/
│   ├── xmls/                  ← Place XML files here
│   ├── reference_tdd.docx     ← Your reference template
│   └── description.txt        ← Optional description
│
├── config/
│   └── settings.py            ← API key, colors, preserved section names
│
├── parser/
│   ├── models.py              ← Data classes
│   ├── xml_parser.py          ← Boomi XML parser
│   └── process_linker.py      ← Process hierarchy builder
│
├── extractor/
│   └── docx_extractor.py      ← Extracts preserved sections from reference TDD
│
├── ai/
│   ├── openrouter_client.py   ← OpenRouter API wrapper
│   ├── prompts.py             ← All Claude prompt templates
│   └── content_generator.py  ← Orchestrates all AI calls
│
├── builder/
│   ├── tdd_builder.py         ← Master document assembler
│   ├── tables.py              ← All table builders
│   └── styles.py              ← Document styling helpers
│
└── output/                    ← Generated TDD files appear here
```

---

## Cost Estimate

Using Claude Sonnet 4.5 via OpenRouter:
- ~9 API calls per TDD generation
- ~15,000 tokens total (input + output)
- **Estimated cost: $0.15 – $0.30 per TDD**

Your OpenRouter free credits (~$5) can generate **15–30 TDD documents**.

Use `--no-ai` flag for zero-cost runs with placeholder text.

---

## Troubleshooting

**"No XML files found"**
→ Make sure your .xml files are in `inputs/xmls/` folder

**"API key not configured"**
→ Set `OPENROUTER_API_KEY` in `config/settings.py` or use `--api-key` flag

**"Could not open reference docx"**
→ Place your reference TDD as `inputs/reference_tdd.docx`
→ Or run without it — defaults will be used

**"Could not parse JSON response"**
→ Temporary AI response issue. The tool falls back to empty lists gracefully.
→ The document will still be generated with available data.

**ImportError**
→ Run `pip install -r requirements.txt` first
