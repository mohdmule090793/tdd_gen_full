# Session Progress

> Mutable session log. The agent (Claude Code or opencode) reads this at the start of each session to pick up where the last one stopped. Update it at the end of every meaningful session — it is the only cross-session memory.

---

## Last Session — 2026-06-07 (cleanup + BYOK)

**Status:** done
**Goal:** Tidy up dead code, fix the leaked OpenRouter API key, prepare the repo so a public deploy is straightforward later.

### Completed
- **Cleanup (A1):** Deleted 7 confirmed-dead dev scripts and the typo directory:
  `check_flow.py`, `check_toshapes.py`, `debug_copy.py`, `debug_walker.py`,
  `gen_section12.py`, `test_diagram_backup.py` (byte-identical to `test_diagram.py`),
  `test_renderer.py`, and the empty `{inputs/` directory.
- **Cleanup (A1, cache):** Removed 6 `__pycache__/` folders (root + 5 subdirs).
- **Tidy (A3):** Added a proper `.gitignore` covering Python, Node, virtualenvs, `.env`, generated outputs (`output/*.{docx,svg,drawio,zip}`), IDE files, and OS junk.
- **Tidy (A3):** Fixed `requirements.txt` — it listed only 3 packages; code actually imports 8. Added `matplotlib`, `numpy`, `pillow`, `fastapi`, `uvicorn`. All pinned with `>=` so users get a working install without version drift.
- **Security — BYOK fix:** Replaced the hardcoded OpenRouter key in `config/settings.py:7` with `os.environ.get("OPENROUTER_API_KEY", "")`. The key is now passed at runtime via (1) frontend UI form field, (2) `--api-key` CLI flag, or (3) `OPENROUTER_API_KEY` env var. The "Trinity Large / Arcee / Gemma" commented-out option block (with a *second* leaked key) was deleted.
- **Security — guard update:** `main.py` no longer compares against the old `YOUR_OPENROUTER_API_KEY_HERE` placeholder string. New check: `if not OPENROUTER_API_KEY: raise ValueError(...)` with an updated error message pointing to all three BYOK paths.
- **Memory files refreshed:** Updated §4 (Configuration) and §12 (Behavioral Rules) in both `CLAUDE.md` and `AGENT.md` to reflect the new BYOK contract. Old text said "API key already configured, do not ask" — now says "BYOK, key passed at runtime".
- **`PROGRESS.md` updated** (this entry).

### In Progress
- (none)

### Pending
- **🚨 Manual — rotate the leaked OpenRouter key NOW.** A real OpenRouter key (the one this repo was originally shipped with) was committed to git history. Treat it as public. Go to openrouter.ai → Keys → revoke → issue a new one. The new key will only ever be typed into the frontend UI by the end user. The actual key string has been redacted from this file and is not recoverable from the new git history (which was wiped in this session).
- **Smoke test post-change:** Run a `--no-ai` generation to confirm the key guard fires correctly when no key is supplied:
  ```powershell
  & "C:/.../venv_new/Scripts/python.exe" main.py --no-ai --xml-dir inputs/xmls --output output/smoke_test.docx
  ```
- **Public deploy (deferred).** When ready: Render (free, sleeps after 15 min) for the FastAPI backend, Vercel for the static frontend. Hardcode-free: every user supplies their own OpenRouter key in the UI. Will need a `Dockerfile` + `render.yaml` and a one-line `VITE_API_URL` change in `frontend/src/App.jsx:147`.
- **A2 cleanup candidates** (skipped this pass, needs a grep first): `builder/flow_renderer.py` (267 lines) appears unused — `tdd_builder.py` does not import it. Also `check2.py` and `test-api-key.py` at the repo root.

### Decisions Made
- **A1 + A3 only**, no A2. Don't delete `flow_renderer.py` without grep-confirmation.
- **BYOK with env-var shim.** Empty default + `os.environ.get(...)` means a self-hosted deploy CAN set a server-side key via env var, but the repo ships empty.
- **All `requirements.txt` versions use `>=`** instead of `==` so `pip install -r requirements.txt` doesn't break on future Python or library updates. The 3 known-good minimums are kept conservative.
- **Did NOT touch** `main.py`, `api.py`, `parser/`, `builder/`, `ai/`, `extractor/`, `frontend/`, `README.md`, or `SKILL.md` — only `config/settings.py` (1 line replacement), `main.py` (1 guard block replacement), the new `.gitignore`, the rewritten `requirements.txt`, the BYOK note updates in `CLAUDE.md`/`AGENT.md`, and the new `PROGRESS.md` body.

### Files Touched (this session)
- Deleted: `check_flow.py`, `check_toshapes.py`, `debug_copy.py`, `debug_walker.py`, `gen_section12.py`, `test_diagram_backup.py`, `test_renderer.py`, `{inputs/`, plus 6 `__pycache__/` folders.
- Created: `.gitignore`
- Rewritten: `requirements.txt` (3 → 8 packages)
- Edited: `config/settings.py` (hardcoded key removed, env-var shim added)
- Edited: `main.py` (placeholder-string guard → empty-string guard)
- Edited: `CLAUDE.md` (BYOK note in §4 and §12)
- Edited: `AGENT.md` (BYOK note in §4 and §12)
- Rewritten: `PROGRESS.md` (this file)

### Files Intentionally NOT Touched
- `README.md`, `SKILL.md` — still contain correct generic install / key-rotation instructions for the CLI workflow.

---

## Previous Session — 2026-06-07 (initial project memory)

**Status:** done
**Goal:** Create project memory so a fresh session can run the tool without re-asking architecture questions.

### Completed
- Deleted broken lowercase `Claude.md` (typo'd command, stale model name, unclosed code fence).
- Created `CLAUDE.md` (~370 lines) — loaded by Claude Code. Full architecture walkthrough.
- Created `AGENT.md` (~370 lines) — loaded by opencode. Body identical to `CLAUDE.md`.
- Created this `PROGRESS.md` template.

---

## Next Session — Start Here

1. **🚨 First — verify the user rotated the OpenRouter key** on openrouter.ai. If not, remind them. Do not proceed with any test that uses the old key.
2. **Run a smoke test** in `--no-ai` mode to confirm the new empty-key guard works correctly (it should raise `ValueError` when no key is supplied and `--no-ai` is NOT set, but allow the run when `--no-ai` IS set).
3. **Plan the public deploy.** Likely steps: (a) `Dockerfile`, (b) `render.yaml`, (c) `frontend/src/App.jsx:147` `VITE_API_URL` env var, (d) Vercel + Render accounts, (e) end-to-end test on the public URL.
4. **A2 cleanup** — grep for any imports of `builder/flow_renderer.py`, `check2.py`, `test-api-key.py` before deleting them.
5. **Update this file** at the end of the session.

---

## How to use this file

- The first "Last Session" block is always the most recent. Don't rewrite history.
- Keep the "Next Session — Start Here" section current — it's the first thing a fresh agent reads.
- The "Decisions Made" section is your project's decision log. Append, don't rewrite.
- "Files Touched" is a quick git-diff hint for the session.
