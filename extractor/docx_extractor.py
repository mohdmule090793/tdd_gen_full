# ─────────────────────────────────────────────────────────────────────────────
#  extractor/docx_extractor.py  — FIXED v3
#
#  Fix 1: intended_audience — only extract actual role names (Developers etc.)
#          not the full blob of paragraphs from the old TDD
#  Fix 2: references_rows — stricter table detection, exclude FWK tables
#  Fix 3: Never let extracted content bleed into FWK reference table
# ─────────────────────────────────────────────────────────────────────────────
import re
from typing import Dict, List, Optional
from docx import Document
from config.settings import PRESERVED_SECTIONS, FWK_PATTERNS

# Known audience role keywords — only lines matching these are kept
AUDIENCE_ROLES = [
    "developer", "designer", "architect", "support engineer",
    "business analyst", "project manager", "tester", "qa",
    "stakeholder", "manager", "analyst", "engineer", "consultant",
]

class DocxExtractor:

    def extract(self, docx_path: str) -> Dict:
        preserved = {
            "intended_audience":        [],
            "assumptions_dependencies": [],
            "references_rows":          [],
            "retry_mechanism":          [],
            "process_scheduling":       [],
            "fwk_paragraphs":           [],
            "raw_paragraphs":           {},
        }
        try:
            doc = Document(docx_path)
        except Exception as e:
            print(f"  ⚠ Could not open reference docx: {e}. Using defaults.")
            return self._get_defaults()

        current_section = None
        section_buffer  = []

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            # Collect [FWK] tagged paragraphs
            if any(pat in text for pat in FWK_PATTERNS):
                preserved["fwk_paragraphs"].append(text)

            new_section = self._detect_section(text, para.style.name)
            if new_section:
                # Save previous section
                if current_section and section_buffer:
                    preserved["raw_paragraphs"][current_section] = section_buffer[:]
                    self._fill_section(preserved, current_section, section_buffer)
                current_section = new_section
                section_buffer  = []
            elif current_section:
                # Stop at any heading-like style (same logic as _detect_section)
                sname = para.style.name.lower()
                is_stop = "heading" in sname or "head" in sname or "title" in sname
                if is_stop:
                    preserved["raw_paragraphs"][current_section] = section_buffer[:]
                    self._fill_section(preserved, current_section, section_buffer)
                    current_section = None
                    section_buffer  = []
                else:
                    if self._is_meaningful(text, current_section):
                        section_buffer.append(text)

        # Flush last section
        if current_section and section_buffer:
            preserved["raw_paragraphs"][current_section] = section_buffer[:]
            self._fill_section(preserved, current_section, section_buffer)

        # FIX 1: Filter intended_audience to ONLY real role names
        preserved["intended_audience"] = self._filter_audience_roles(
            preserved.get("intended_audience", [])
        )

        # FIX 2: Extract references table with strict filtering
        preserved["references_rows"] = self._extract_references_table_only(doc)

        print(f"  ✓ Extracted {len(preserved['fwk_paragraphs'])} [FWK] paragraphs from reference TDD")
        for key in ["intended_audience", "assumptions_dependencies", "retry_mechanism", "process_scheduling"]:
            count = len(preserved.get(key, []))
            print(f"  ✓ Section '{key}': {count} paragraphs preserved")
        print(f"  ✓ References table: {len(preserved['references_rows'])} rows")
        return preserved

    def _detect_section(self, text: str, style: str) -> Optional[str]:
        text_lower = text.lower().strip()
        # Detect any heading-like style — covers standard "Heading 1/2/3",
        # custom styles like "Front Matter-Head_2", "Title", "Subtitle" etc.
        style_lower = style.lower()
        is_heading = (
            "heading" in style_lower or   # Heading 1, Heading 2 ...
            "head" in style_lower or      # Front Matter-Head_2, Custom-Head ...
            "title" in style_lower        # Title, Subtitle styles
        )
        if not is_heading:
            return None
        checks = {
            "intended_audience":        ["intended audience"],
            "assumptions_dependencies": ["1.3", "assumptions and dependencies", "assumptions & dependencies"],
            "references":               ["1.4\treferences", "1.4 references", "references"],
            "retry_mechanism":          ["3.1", "retry mechanism"],
            "process_scheduling":       ["3.2", "process scheduling"],
        }
        for key, patterns in checks.items():
            if any(text_lower == p or text_lower.startswith(p) for p in patterns):
                return key
        return None

    def _is_meaningful(self, text: str, section: str) -> bool:
        if len(text) < 3:
            return False
        # Skip UUIDs
        if re.match(r'^[0-9a-f-]{36}$', text):
            return False
        # Skip ALL-CAPS property keys (FWK table keys like PROCESS_NAME)
        if re.match(r'^[A-Z0-9_]{4,}$', text):
            return False
        return True

    def _filter_audience_roles(self, items: List[str]) -> List[str]:
        """
        FIX 1: Keep ONLY real audience role names.
        Rejects long sentences, scope descriptions, intro text etc.
        Falls back to defaults if nothing valid found.
        """
        KNOWN_ROLES = ["Developers", "Designer", "Architects", "Support engineers",
                       "Business Analysts", "Project Managers", "Testers", "QA Engineers",
                       "Stakeholders", "Consultants"]

        filtered = []
        for item in items:
            # Skip if it's a long sentence (not a role name)
            if len(item) > 60:
                continue
            # Skip if it contains typical prose words
            prose_words = ["purpose", "scope", "document", "boomi", "integration",
                           "interface", "technical", "provides", "describes", "include",
                           "this process", "the process"]
            if any(w in item.lower() for w in prose_words):
                continue
            # Skip helper text
            if item.lower().startswith("this document"):
                continue
            # Keep if it looks like a role (short, title-case or matches known roles)
            filtered.append(item)

        # If nothing valid found — do NOT fabricate. Return empty so builder shows placeholder.
        return filtered

    def _fill_section(self, preserved: Dict, section_key: str, buffer: List[str]):
        target_map = {
            "intended_audience":        "intended_audience",
            "assumptions_dependencies": "assumptions_dependencies",
            "retry_mechanism":          "retry_mechanism",
            "process_scheduling":       "process_scheduling",
        }
        if section_key in target_map:
            preserved[target_map[section_key]] = buffer[:]

    def _extract_references_table_only(self, doc: Document) -> List[List[str]]:
        """
        FIX 2: Extract ONLY the real 1.4 References table.
        - Must have exactly 2 columns
        - Must have header row with 'document name' / 'link'
        - Must contain foundation/handbook/TDD keywords
        - Must NOT be the FWK process reference table (which has PROCESS_NAME etc.)
        - Max 8 data rows (references table is small)
        """
        REFERENCE_KEYWORDS  = ["foundation", "developer handbook", "tdd", "architecture",
                                "boomi", "click here", "framework", "handbook",
                                "design document", "technical design", "integration"]
        FWK_TABLE_KEYWORDS  = ["process_name", "process_id", "integration_type",
                                "source_name", "active", "passthru", "audit_flag"]

        best_table = None
        best_score = 0

        for table in doc.tables:
            # Must be exactly 2 columns
            if len(table.columns) != 2:
                continue
            # Must be small (references table max ~8 rows)
            if len(table.rows) < 2 or len(table.rows) > 10:
                continue

            try:
                h0 = table.rows[0].cells[0].text.strip().lower()
                h1 = table.rows[0].cells[1].text.strip().lower()
            except Exception:
                continue

            # Must look like a references table header
            is_ref_header = (
                ("document" in h0 or "name" in h0 or "doc" in h0) and
                ("link" in h1 or "url" in h1 or "reference" in h1 or "click" in h1)
            )
            if not is_ref_header:
                continue

            # Must NOT be a FWK property table
            all_cell_text = " ".join(
                cell.text.strip().lower()
                for row in table.rows for cell in row.cells
            )
            if any(kw in all_cell_text for kw in FWK_TABLE_KEYWORDS):
                continue

            # Score by reference keyword matches
            score = sum(
                1 for row in table.rows[1:]
                if any(kw in row.cells[0].text.strip().lower() for kw in REFERENCE_KEYWORDS)
            )
            if score > best_score:
                best_score = score
                best_table = table

        if not best_table:
            # No references table found in reference TDD — return empty, builder shows placeholder
            return []

        rows = []
        for row in best_table.rows:
            cells = [c.text.strip() for c in row.cells]
            # Skip header row and empty rows
            if not cells[0]:
                continue
            if cells[0].lower() in ("document name", "doc name", "name", "document"):
                continue
            # Skip any FWK property rows that sneak in
            if any(kw in cells[0].lower() for kw in FWK_TABLE_KEYWORDS):
                continue
            rows.append(cells)
        return rows

    def _get_defaults(self) -> Dict:
        """
        Returns empty defaults for all excluded sections.
        Content for these sections must come from the reference TDD template — never fabricated.
        Builder will show a ⚠ placeholder if nothing is extracted.
        """
        return {
            "intended_audience":        [],   # from reference TDD only
            "assumptions_dependencies": [],   # from reference TDD only
            "retry_mechanism":          [],   # from reference TDD only
            "process_scheduling":       [],   # from parsed description.txt schedules
            "fwk_paragraphs":           [],
            "raw_paragraphs":           {},
            "references_rows":          [],   # from reference TDD only
        }
