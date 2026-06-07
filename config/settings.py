# ─────────────────────────────────────────────────────────────────────────────
#  config/settings.py  — BYOK: API key is passed at runtime, not stored here.
# ─────────────────────────────────────────────────────────────────────────────
import os

# ── OpenRouter config ───────────────────────────────────────────────────────
# BYOK (Bring Your Own Key) — the API key is intentionally NOT hardcoded.
# Provide it via one of these (highest priority first):
#   1. Frontend UI form field  — api_key, recommended for end users
#   2. CLI flag                — python main.py --api-key sk-or-...
#   3. Server env var          — OPENROUTER_API_KEY=sk-or-... (self-hosted)
# If left empty here and none of the above is provided, the tool raises
# ValueError("API key not configured...") at the moment a key is needed.
OPENROUTER_API_KEY  = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = os.environ.get(
    "OPENROUTER_BASE_URL",
    "https://openrouter.ai/api/v1/chat/completions",
)
MODEL_NAME          = os.environ.get("OPENROUTER_MODEL_NAME", "openrouter/free")

MAX_TOKENS  = 4096
TEMPERATURE = 0.3

# ── Document Styling ──────────────────────────────────────────────────────────
COLORS = {
    "blue_dark":   "1F3864",
    "blue_med":    "2E75B6",
    "blue_light":  "D6E4F0",
    "blue_header": "BDD7EE",
    "white":       "FFFFFF",
    "grey_light":  "F2F2F2",
    "green_light": "E2EFDA",
    "red_light":   "FCE4D6",
    "amber_light": "FFF2CC",
    "teal_header": "1F7A8C",
}
FONT_NAME = "Arial"

# ── Preserved Sections ────────────────────────────────────────────────────────
PRESERVED_SECTIONS = {
    "intended_audience":        "Intended Audience",
    "assumptions_dependencies": "1.3",
    "references":               "1.4",
    "retry_mechanism":          "3.1",
    "process_scheduling":       "3.2",
}

FWK_PATTERNS = ["[FWK]_"]

# Revision date auto-filled from today; author/approver filled from process metadata or left blank
import datetime as _dt
DEFAULT_REVISION = {
    "date":     _dt.date.today().strftime("%d-%m-%Y"),  # auto today's date
    "desc":     "TDD",
    "version":  "1.0",
    "details":  "Initial Draft",
    "author":   "",   # filled dynamically from process created_by in tdd_builder
    "approver": "",
}
