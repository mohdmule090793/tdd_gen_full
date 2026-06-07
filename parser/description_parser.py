# ─────────────────────────────────────────────────────────────────────────────
#  parser/description_parser.py
#
#  Parses the structured description.txt file into individual sections:
#    - overview           : full process overview paragraph
#    - metadata           : process name, version, folder, step count etc.
#    - business_context   : applications + connector descriptions
#    - process_steps      : list of {name, stepname, type, description}
#    - schedule           : list of {runtime_id, minutes, hours, days}
#    - sub_process_names  : list of sub-process names from metadata
# ─────────────────────────────────────────────────────────────────────────────
import re
from dataclasses import dataclass, field
from typing import List, Dict, Optional


@dataclass
class StepInfo:
    display_name: str          # e.g. "Initialize Error Handler"
    step_name:    str          # e.g. "Document Properties"
    step_type:    str          # e.g. "documentproperties", "processcall", "branch"
    description:  str          # full description paragraph
    sub_process:  str = ""     # if processcall, the sub-process name


@dataclass
class ScheduleInfo:
    runtime_id:  str
    minutes:     str
    hours:       str
    days_week:   str
    days_month:  str
    months:      str
    years:       str


@dataclass
class ParsedDescription:
    # Raw full text (fallback)
    raw: str = ""

    # Process name extracted from first line of description.txt
    source_process_name: str = ""

    # Parsed sections
    overview:           str              = ""
    metadata:           Dict[str, str]   = field(default_factory=dict)
    business_context:   Dict[str, str]   = field(default_factory=dict)  # app_name -> description
    process_steps:      List[StepInfo]   = field(default_factory=list)
    schedules:          List[ScheduleInfo] = field(default_factory=list)
    sub_process_names:  List[str]        = field(default_factory=list)
    applications:       List[str]        = field(default_factory=list)

    # Convenience accessors
    @property
    def process_name(self) -> str:
        return self.metadata.get("Process Name", "")

    @property
    def version(self) -> str:
        return self.metadata.get("Version", "")

    @property
    def folder_path(self) -> str:
        return self.metadata.get("Folder Full Path", "")

    @property
    def step_count(self) -> str:
        return self.metadata.get("Number of Connected Steps", "")

    @property
    def created_date(self) -> str:
        return self.metadata.get("Process Created on", "")

    @property
    def modified_date(self) -> str:
        return self.metadata.get("Process Modified on", "")

    def steps_as_text(self) -> str:
        """Return all steps as a formatted text block for AI prompts."""
        lines = []
        for i, s in enumerate(self.process_steps, 1):
            line = f"{i}. [{s.step_type.upper()}] {s.display_name}: {s.description}"
            if s.sub_process:
                line += f" (calls: {s.sub_process})"
            lines.append(line)
        return "\n".join(lines)

    def schedule_as_text(self) -> str:
        """Return schedules as readable text."""
        if not self.schedules:
            return "NA"
        lines = []
        for i, s in enumerate(self.schedules, 1):
            lines.append(
                f"Schedule {i}: {s.minutes}, {s.hours}, "
                f"Days: {s.days_week}, {s.days_month}, {s.months}, {s.years}"
            )
        return "\n".join(lines)

    def business_context_as_text(self) -> str:
        """Return business context as readable text."""
        if not self.business_context:
            return ""
        parts = []
        for app, desc in self.business_context.items():
            parts.append(f"{app}: {desc}")
        return "\n".join(parts)


# ─────────────────────────────────────────────────────────────────────────────
class DescriptionParser:

    # Known section header names
    SECTION_HEADERS = [
        "Overview",
        "Process Metadata",
        "Business Context",
        "Process Steps and Functions",
        "Process Schedule",
        "Process Extensions",
    ]

    def parse(self, text: str) -> ParsedDescription:
        result = ParsedDescription(raw=text)
        if not text or not text.strip():
            return result

        # Extract process name from first line: "Documentation for process: <name>"
        first_line = text.splitlines()[0].strip()
        if "Documentation for process:" in first_line:
            result.source_process_name = first_line.split("Documentation for process:")[1].strip()

        sections = self._split_sections(text)

        if "Overview" in sections:
            result.overview = sections["Overview"].strip()

        if "Process Metadata" in sections:
            result.metadata = self._parse_metadata(sections["Process Metadata"])
            # Extract sub-process names from metadata
            sub_names_raw = result.metadata.get("Sub Process Component Names", "")
            if sub_names_raw and sub_names_raw.lower() not in ("not applicable", "na", "none", ""):
                result.sub_process_names = [n.strip() for n in sub_names_raw.split(",") if n.strip()]

        if "Business Context" in sections:
            result.applications, result.business_context = self._parse_business_context(
                sections["Business Context"]
            )

        if "Process Steps and Functions" in sections:
            result.process_steps = self._parse_steps(sections["Process Steps and Functions"])

        if "Process Schedule" in sections:
            result.schedules = self._parse_schedule(sections["Process Schedule"])

        return result

    def parse_file(self, filepath: str) -> ParsedDescription:
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return self.parse(f.read())
        except Exception as e:
            print(f"  ⚠ Could not parse description file: {e}")
            return ParsedDescription()

    # ── Section splitting ─────────────────────────────────────────────────────
    def _split_sections(self, text: str) -> Dict[str, str]:
        """Split text into sections by known header names."""
        sections = {}
        lines = text.splitlines()

        current_section = None
        buffer = []

        for line in lines:
            stripped = line.strip()

            # Check if this line is a section header
            matched = None
            for header in self.SECTION_HEADERS:
                if stripped == header or stripped.startswith(header + "\n"):
                    matched = header
                    break

            if matched:
                # Save previous section
                if current_section is not None:
                    sections[current_section] = "\n".join(buffer).strip()
                current_section = matched
                buffer = []
            else:
                if current_section is not None:
                    buffer.append(line)

        # Flush last section
        if current_section is not None:
            sections[current_section] = "\n".join(buffer).strip()

        return sections

    # ── Metadata parser ───────────────────────────────────────────────────────
    def _parse_metadata(self, text: str) -> Dict[str, str]:
        """Parse key: value pairs from metadata section."""
        meta = {}
        # Pattern: "Key: Value" where key doesn't start with a bullet or number
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if ":" in line:
                key, _, val = line.partition(":")
                key = key.strip()
                val = val.strip()
                if key and len(key) < 60:  # skip long lines that aren't keys
                    meta[key] = val
        return meta

    # ── Business context parser ───────────────────────────────────────────────
    def _parse_business_context(self, text: str) -> tuple:
        """Extract applications list and per-app descriptions."""
        applications = []
        app_descriptions = {}

        lines = text.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i].strip()

            # Applications: Mail, HTTP, ...
            if line.startswith("Applications:"):
                apps_raw = line.replace("Applications:", "").strip()
                applications = [a.strip() for a in apps_raw.split(",") if a.strip()]

            # AppName: description paragraph
            elif line and ":" in line and not line.startswith("Application Info"):
                key, _, val = line.partition(":")
                key = key.strip()
                val = val.strip()
                if key and len(key) < 40 and val:
                    app_descriptions[key] = val

            i += 1

        return applications, app_descriptions

    # ── Process steps parser ──────────────────────────────────────────────────
    def _parse_steps(self, text: str) -> List[StepInfo]:
        """
        Parse steps like:
        Initialize Error Handler[stepname= "Document Properties"]: description...
        Process Call[stepname= "Process Call", sub_process_name= "Sub: Send To Disk"]: desc...
        """
        steps = []
        # Match: DisplayName[attrs]: description
        pattern = re.compile(
            r'^([^\[]+)\[([^\]]+)\]:\s*(.+)$',
            re.MULTILINE | re.DOTALL
        )

        # Split on double newlines to get each step block
        blocks = re.split(r'\n\s*\n', text.strip())

        for block in blocks:
            block = block.strip()
            if not block:
                continue

            m = pattern.match(block)
            if not m:
                continue

            display_name = m.group(1).strip()
            attrs_raw    = m.group(2).strip()
            description  = m.group(3).strip()

            # Parse attributes from stepname= "...", sub_process_name= "..."
            attrs = self._parse_attrs(attrs_raw)
            step_name   = attrs.get("stepname", display_name)
            sub_process = attrs.get("sub_process_name", "")

            # Derive step type from step_name
            step_type = self._infer_step_type(step_name, display_name)

            # Clean description — remove trailing metadata lines
            description = self._clean_step_description(description)

            if display_name.lower() not in ("object name", "operation type"):
                steps.append(StepInfo(
                    display_name=display_name,
                    step_name=step_name,
                    step_type=step_type,
                    description=description,
                    sub_process=sub_process,
                ))

        return steps

    def _parse_attrs(self, attrs_raw: str) -> Dict[str, str]:
        """Parse key= "value" pairs from bracket content."""
        result = {}
        pattern = re.compile(r'(\w+)\s*=\s*["\']([^"\']*)["\']')
        for m in pattern.finditer(attrs_raw):
            result[m.group(1)] = m.group(2)
        return result

    def _infer_step_type(self, step_name: str, display_name: str) -> str:
        """Map step_name to a normalized type."""
        mapping = {
            "Document Properties":  "documentproperties",
            "Process Call":         "processcall",
            "Branch":               "branch",
            "Try/Catch":            "trycatch",
            "Data Process":         "dataprocess",
            "Flow Control":         "flowcontrol",
            "Message":              "message",
            "Connector":            "connector",
            "Start":                "start",
            "Stop":                 "stop",
            "Decision":             "decision",
            "Map":                  "map",
            "Return Documents":     "returndocuments",
        }
        return mapping.get(step_name, step_name.lower().replace(" ", ""))

    def _clean_step_description(self, desc: str) -> str:
        """Remove trailing metadata lines like 'Object Name: Not Configured'."""
        lines = desc.splitlines()
        clean = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("Object Name:") or stripped.startswith("Operation Type:"):
                break
            clean.append(line)
        return " ".join(" ".join(clean).split())  # normalize whitespace

    # ── Schedule parser ───────────────────────────────────────────────────────
    def _parse_schedule(self, text: str) -> List[ScheduleInfo]:
        """
        Parse the concatenated schedule string:
        RuntimeID<uuid>Every 5 minutes12 AM to 11 PMSun, Mon...Every day...
        """
        schedules = []

        # UUID pattern to split schedule entries
        uuid_pattern = re.compile(
            r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})'
        )

        # Find all UUIDs and split on them
        parts = uuid_pattern.split(text)
        # parts = [prefix, uuid1, content1, uuid2, content2, ...]
        i = 1
        while i < len(parts) - 1:
            runtime_id = parts[i].strip()
            content    = parts[i + 1].strip() if i + 1 < len(parts) else ""
            i += 2

            sched = self._parse_single_schedule(runtime_id, content)
            if sched:
                schedules.append(sched)

        return schedules

    def _parse_single_schedule(self, runtime_id: str, content: str) -> Optional[ScheduleInfo]:
        """Parse a single schedule entry from its content string."""
        if not content:
            return None

        # Extract minutes pattern
        minutes = ""
        m = re.search(r'(Every \d+ minutes?|At \d+ minute mark[^,]*)', content, re.IGNORECASE)
        if m:
            minutes = m.group(1)

        # Extract hours pattern
        hours = ""
        m = re.search(r'(\d{1,2} AM to \d{1,2} PM(?:, every \d+ hour[s]?)?)', content, re.IGNORECASE)
        if m:
            hours = m.group(1).strip()

        # Extract days of week
        days_week = ""
        m = re.search(r'((?:Sun|Mon|Tue|Wed|Thu|Fri|Sat)(?:,\s*(?:Sun|Mon|Tue|Wed|Thu|Fri|Sat))*)', content)
        if m:
            days_week = m.group(1)

        # Extract days of month
        m = re.search(r'(Every day|Specific days)', content, re.IGNORECASE)
        days_month = m.group(1) if m else "Every day"

        # Extract months/years
        m = re.search(r'(Every month)', content, re.IGNORECASE)
        months = m.group(1) if m else "Every month"

        m = re.search(r'(Every year)', content, re.IGNORECASE)
        years = m.group(1) if m else "Every year"

        return ScheduleInfo(
            runtime_id=runtime_id,
            minutes=minutes or content[:30],
            hours=hours,
            days_week=days_week,
            days_month=days_month,
            months=months,
            years=years,
        )
