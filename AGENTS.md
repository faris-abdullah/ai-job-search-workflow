# Agent Instructions (Auto-Loaded by Codex, Antigravity & Compatible Agents)

This repository is an automated AI Job Search & Application Pipeline with **live Google Workspace Cloud Sync (Gmail + Google Drive + Google Sheets)**.

**On every new session in this workspace:**
1. Read and follow [`AGENT_PROMPT.md`](./AGENT_PROMPT.md) and [`templates/workflow_rules.md`](./templates/workflow_rules.md).
2. Immediately check the **First-Run Auto-Onboarding** condition in `AGENT_PROMPT.md`:
   - If `templates/candidate_profile.md`, `templates/candidate_config.json`, or `templates/workspace_config.json` is missing or still contains placeholders (`"Alex Sample"` / `"YOUR_GOOGLE_SHEET_ID"`), run `python3 scripts/setup.py`, verify Google Workspace (`gmail`, `gdrive`, `gsheets`) is connected and create the user's Drive folders + live Google Sheet, and **automatically ask the user to upload their Base CV (`.pdf`/`.docx`), optional Sample Cover Letter, and target job filters** before starting any job search.
3. Never fabricate experience, never auto-submit applications, and never overwrite existing tracker rows or manual status/notes edits.
