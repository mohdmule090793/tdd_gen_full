#!/usr/bin/env python3
# ─────────────────────────────────────────────────────────────────────────────
#  main.py  —  Boomi TDD Generator
#
#  Two entry points:
#    CLI:  python main.py --xml-dir inputs/xmls --reference inputs/ref.docx
#    API:  imported by api.py — calls run() directly
# ─────────────────────────────────────────────────────────────────────────────
import os
import sys
import glob
import argparse
import io
from datetime import date
from typing import List, Optional

# ── Always work relative to this file's location ─────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)
sys.path.insert(0, BASE_DIR)

# ── Force UTF-8 encoding for stdout on Windows ───────────────────────────────
if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace', line_buffering=True)


def run(
    xml_files:       List[str],
    description:     str  = "",
    reference_path:  Optional[str] = None,
    output_path:     Optional[str] = None,
    api_key:         str  = "",
    model_name:      str  = "",
    base_url:        str  = "",
) -> str:
    """
    Core TDD generation logic — callable from CLI or API.

    Args:
        xml_files:      Paths to Boomi XML files on disk (at least one required).
        description:    Raw text of description.txt (optional).
        reference_path: Path to reference TDD .docx on disk (optional).
        output_path:    Where to write the output .docx. Auto-named if not given.
        api_key:        OpenRouter API key override.
        model_name:     AI Model name override.
        base_url:       AI Base URL override.

    Returns:
        Absolute path to the generated .docx file.

    Raises:
        ValueError:  No XML files or API key missing.
        RuntimeError: XML parsing failed.
    """
    print("=" * 60)
    print("  Boomi TDD Generator")
    print("=" * 60)

    # ── AI Configuration Overrides ────────────────────────────────────────────
    import config.settings as s
    if api_key:
        s.OPENROUTER_API_KEY = api_key
        print("  API key set from parameter.")
    if model_name:
        s.MODEL_NAME = model_name
        print(f"  Model name set to: {model_name}")
    if base_url:
        s.OPENROUTER_BASE_URL = base_url
        print(f"  Base URL set to: {base_url}")

    # ── Validate ──────────────────────────────────────────────────────────────
    if not xml_files:
        raise ValueError("No XML files provided.")

    print(f"\n[1] Loading {len(xml_files)} XML file(s):")
    for f in xml_files:
        print(f"    - {os.path.basename(f)}")

    # ── Parse XMLs ────────────────────────────────────────────────────────────
    print("\n[2] Parsing Boomi XML files...")
    from parser.xml_parser import BoomiXMLParser
    parser = BoomiXMLParser()
    parsed_processes = parser.parse_multiple(xml_files)
    if not parsed_processes:
        raise RuntimeError("No processes parsed. Check XML files.")

    # ── Parse process route XMLs ──────────────────────────────────────────────
    print("\n[2b] Parsing process route XMLs...")
    process_routes = parser.parse_process_routes(xml_files)
    if process_routes:
        print(f"    Found {len(process_routes)} process route(s)")
    else:
        print("    No process routes found")

    # ── Parse description ─────────────────────────────────────────────────────
    from parser.description_parser import DescriptionParser, ParsedDescription
    parsed_desc = ParsedDescription()

    if description and description.strip():
        parsed_desc = DescriptionParser().parse(description)
        print(f"\n[3] Parsed description ({len(description)} chars)")
        print(f"    Overview: {len(parsed_desc.overview)} chars")
        print(f"    Process steps: {len(parsed_desc.process_steps)}")
        print(f"    Schedules: {len(parsed_desc.schedules)}")
        if parsed_desc.sub_process_names:
            print(f"    Sub-processes: {parsed_desc.sub_process_names}")
    else:
        print("\n[3] No description provided — using XML only.")

    # ── Link hierarchy ────────────────────────────────────────────────────────
    print("\n[4] Linking process hierarchy...")
    from parser.process_linker import ProcessLinker
    hierarchy = ProcessLinker().link(parsed_processes, parsed_desc, process_routes)

    # ── Extract preserved sections from reference TDD ─────────────────────────
    print("\n[5] Extracting preserved sections from reference TDD...")
    from extractor.docx_extractor import DocxExtractor
    extractor = DocxExtractor()
    if reference_path and os.path.exists(reference_path):
        preserved = extractor.extract(reference_path)
    else:
        if reference_path:
            print(f"    Reference TDD not found at '{reference_path}'. Using defaults.")
        else:
            print("    No reference TDD provided. Using defaults.")
        preserved = extractor._get_defaults()

    # ── Generate AI content ───────────────────────────────────────────────────
    print("\n[6] Generating AI content...")
    from config.settings import OPENROUTER_API_KEY, MODEL_NAME

    if not OPENROUTER_API_KEY:
        raise ValueError(
            "API key not configured. "
            "Set OPENROUTER_API_KEY env var, pass --api-key, "
            "or supply api_key in the API /generate form field."
        )

    print(f"  Model: {MODEL_NAME}")
    from ai.openrouter_client import OpenRouterClient
    from ai.content_generator import ContentGenerator
    client     = OpenRouterClient()
    ai_content = ContentGenerator(client).generate_all(hierarchy, description, parsed_desc)

    # ── Build TDD ─────────────────────────────────────────────────────────────
    proc_name = hierarchy.main_process.name if hierarchy.main_process else "integration"
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in proc_name)
    timestamp = date.today().strftime("%Y%m%d")

    if not output_path:
        os.makedirs(os.path.join(BASE_DIR, "output"), exist_ok=True)
        output_path = os.path.join(BASE_DIR, "output",
                                   f"TDD_{safe_name}_{timestamp}.docx")

    print(f"\n[7] Building TDD document...")
    from builder.tdd_builder import TDDBuilder
    ai_content["description"] = description
    ai_content["parsed_desc"] = parsed_desc
    generated_path = TDDBuilder(hierarchy, preserved, ai_content).build(output_path)

    print(f"\n{'='*60}")
    print(f"  TDD Generated: {generated_path}")
    print(f"{'='*60}\n")

    return os.path.abspath(generated_path)


# ── CLI entry point ───────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Boomi TDD Generator")
    parser.add_argument("--xml-dir",     default="inputs/xmls",               help="Directory of Boomi XML files")
    parser.add_argument("--reference",   default="inputs/reference_tdd.docx",  help="Reference TDD .docx path")
    parser.add_argument("--description", default="",                            help="Description text")
    parser.add_argument("--output",      default="",                            help="Output .docx path")
    parser.add_argument("--api-key",     default="",                            help="API key override")
    args = parser.parse_args()

    xml_files = sorted(glob.glob(os.path.join(args.xml_dir, "*.xml")))
    if not xml_files:
        print(f"\n  No XML files found in '{args.xml_dir}'")
        print(f"  Tip: cd into tdd_generator/ and run: python main.py")
        sys.exit(1)

    description = args.description
    if not description:
        desc_file = os.path.join(BASE_DIR, "inputs", "description.txt")
        if os.path.exists(desc_file):
            with open(desc_file, "r", encoding="utf-8") as f:
                description = f.read()

    try:
        run(
            xml_files      = xml_files,
            description    = description,
            reference_path = args.reference or None,
            output_path    = args.output    or None,
            api_key        = args.api_key,
        )
    except (ValueError, RuntimeError) as e:
        print(f"\n  ERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
