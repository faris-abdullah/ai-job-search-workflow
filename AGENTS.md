# Agent Instructions (Auto-Loaded by Codex, Antigravity & Compatible Agents)

This repository is an automated AI Job Search & Application Pipeline.

**On every new session in this workspace:**
1. Read and follow [`AGENT_PROMPT.md`](./AGENT_PROMPT.md) and [`templates/workflow_rules.md`](./templates/workflow_rules.md).
2. Immediately check the **First-Run Auto-Onboarding** condition in `AGENT_PROMPT.md`:
   - If `templates/candidate_profile.md` or `templates/candidate_config.json` is missing or still contains the example placeholder `"Alex Sample"`, run `python3 scripts/setup.py` and **automatically ask the user to upload their Base CV (`.pdf`/`.docx`), optional Sample Cover Letter, target job filters, and local-vs-Google-Workspace preference** before starting any job search.
3. Never fabricate experience, never auto-submit applications, and never overwrite existing tracker rows or manual status/notes edits.
