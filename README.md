# AI Job Search & Application Automation Workflow

[![CI](https://github.com/faris-abdullah/ai-job-search-workflow/actions/workflows/ci.yml/badge.svg)](https://github.com/faris-abdullah/ai-job-search-workflow/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)

An open-source, **worldwide, role-agnostic** AI-agent job search pipeline (works for **Full-Time, Graduate, Internship, Working Student, Contract, or Remote** roles in any country) that discovers new roles from **Multi-Portal Gmail Job Alerts** and direct company career pages, verifies live Apply buttons in parallel with **[Blood Browser](https://github.com/context-dot-dev/blood-browser)**, generates **Canva-ready copy-paste Word (`.docx`) application bundles** (tailored CV + Cover Letter in one document), and syncs everything in real time to **Google Sheets + Google Drive** (with an automatic local `job_tracker.xlsx` backup).

> **Pipeline Highlights:** Verifies live ATS career pages in **0.5s–3s per URL**, deduplicates across **7 global job portals** (EN + DE), guards against status downgrades with **dry-run-first reply analysis**, and enforces **zero-fabrication** CV/Cover Letter tailoring.

---

## Architecture

```mermaid
flowchart LR
    A[Gmail Job Alerts<br/>+ Rotating Direct ATS Search] --> B[scripts/gmail_job_alerts.py<br/>Extract & Deduplicate]
    B --> C[scripts/blood_scraper.py<br/>Parallel Live ATS Verification]
    C --> D{Match Score >= 7?}
    D -- Yes --> E[scripts/generate_combined_doc.py<br/>Combined CV + Cover Letter .docx]
    D -- 5-6 --> F[Log as Review Needed]
    E --> G[scripts/sync_google_workspace.py<br/>Live Drive Upload + Google Sheets Sync]
    F --> G
    G --> H[scripts/tracker.py<br/>Automatic Local Excel Mirror]
    I[Gmail Recruiter Replies<br/>Confirmations / Interviews / Rejections] --> J[scripts/gmail_application_analyzer.py<br/>Classify & Safely Advance Status]
    J --> G
```

---

## Key Features

- **Global Multi-Portal Gmail Job Alerts (`scripts/gmail_job_alerts.py`):** Reads daily job alert emails from **LinkedIn**, **Indeed** (all country domains), **Glassdoor**, **Wellfound**, **StepStone**, **Workwise**, and **Xing**, parses `(Portal, Title, Company, Location, URL)`, and deduplicates automatically against your live Google Sheet.
- **High-Volume Rotating ATS Discovery (`scripts/discover_jobs.py`):** Rotates cleanly through customizable direct-ATS queries (`templates/search_queries.json`) so consecutive runs never repeat the same top-5 search results, polls public ATS APIs (`Greenhouse`, `Lever`, `SmartRecruiters`, plus optional `Arbeitnow`), and pre-deduplicates candidate URLs against your live Google Sheet **before** scraping.
- **Gmail Application Reply & Status Analyzer (`scripts/gmail_application_analyzer.py`):** Scans Gmail (EN + DE) for application confirmations, interview invitations, assessments, offers, and rejections; matches them against tracked companies in your live Google Sheet; and safely advances `Status` & appends timestamped `Notes` (dry-run by default; pass `--apply` to write, never downgrading higher statuses).
- **Fast Parallel Live ATS Verification (`scripts/blood_scraper.py`):** Uses [Blood Browser](https://github.com/context-dot-dev/blood-browser) to check Workday, SmartRecruiters, Personio, Join.com, Greenhouse, Lever, Ashby, and direct corporate career sites in `0.5s–3s` per URL—filtering out expired postings and detecting remote/employment-type/language signals before you waste time applying.
- **Copy-Paste Canva-Ready `.docx` Generator (`scripts/generate_combined_doc.py`):** Outputs **one clean Word document** per qualifying role (`Match Score >= 7`) with a page break separating the **Tailored CV** and **Tailored Cover Letter**. Keep chosen sections (e.g., Projects) **static** via `templates/candidate_config.json` while tailoring Summary, Education, Experience, and Skills per JD.
- **Fixed Real-Time Google Sheets & Drive Sync (`scripts/sync_google_workspace.py`):** Automatically uploads every `.docx` to Google Drive and appends new rows to your live Google Sheet with **3-attempt exponential backoff auto-retry**—never overwriting your manual `Status` or `Notes` edits, while keeping `job_tracker.xlsx` updated as a local mirror.
- **Zero-Fabrication Guardrail & Agent Prompt (`AGENT_PROMPT.md`):** Drop `AGENT_PROMPT.md` into Antigravity, Claude Code, Codex, or Cursor and simply say `"run an update"` (or put it on a daily schedule).

---

## Sample Output Previews

### 1. Live Google Sheets Master Tracker *(Company Names, URLs & Personal Notes Redacted)*

**Columns A–K** — Date Found, Company *(redacted)*, Role Title, Location, Work Mode, Transit, Hours/Week, Start Date, Language, Match Score (`1–10`), and verified Job URL *(redacted)*:

![Live Google Sheets Job Tracker Overview (Columns A-K)](./docs/tracker_preview_overview.png)

**Columns L–Q** — Google Drive `.docx` link *(redacted)*, Combined CV + Cover Letter bundle status, Application Status (`Ready to Apply` / `Review Needed` / `Applied` / `Interview`), Verification Notes *(redacted)*, Company Size / Tier, and Source Verified (`Direct Company Site` vs. `Portal`):

![Live Google Sheets Job Tracker Verification and Status (Columns L-Q)](./docs/tracker_preview_verification.png)

### 2. Recruiter Reply Analyzer (`--dry-run` Preview)

```text
$ python3 scripts/gmail_application_analyzer.py --days 14 --source sheet
[DRY-RUN] Scanned 28 recruiter emails (EN + DE) | 3 matched tracked roles:

  Row 12 | Acme Cloud GmbH       | Applied -> Interview | "Einladung zum Kennenlerngespräch" (2026-12-27)
  Row 19 | Northwind Analytics   | Ready to Apply -> Applied | "Thank you for applying" (2026-12-26)
  Row  7 | Contoso Robotics AG   | Interview (UNCHANGED — blocked downgrade to Applied)

Run again with `--apply` to write safe status updates and timestamped notes.
```

### 3. Canva-Ready Combined `.docx` Structure

```text
applications/2026-12-28_Company_Role_Title/Combined_CV_CoverLetter.docx
├── Section 1: Tailored CV (table-free, clean headings for 1-click Canva copy-paste)
│   ├── Header & Contact
│   ├── Tailored Professional Summary (JD-aligned, zero fabrication)
│   ├── Education & Relevant Coursework
│   ├── Tailored Experience Bullets
│   ├── Static Projects & Additional Info (loaded from templates/candidate_config.json)
│   └── Skills & Languages
├── ─── Page Break ───
└── Section 2: Tailored Cover Letter (matched to your base letter tone & structure)
```

---

## What Documents Do You Need to Upload?

You only need **1 required file** (and 1 optional sample) — both `.pdf` and `.docx` are automatically **gitignored** inside `templates/` so your personal files are never committed.

| Document | Required? | Where to Put It | Why It's Used |
| :--- | :--- | :--- | :--- |
| **Base CV** (`.pdf` or `.docx`) | **Required** | Drop in `templates/` (e.g., `templates/base_cv.pdf`) or attach directly in your AI agent chat | Strict source of truth for your education, experience, projects, languages, and skills (**zero fabrication**). The agent extracts it into `templates/candidate_profile.md` & `templates/candidate_config.json`. |
| **Sample Cover Letter** (`.pdf` or `.docx`) | **Recommended** *(Optional)* | Drop in `templates/` (e.g., `templates/base_cover_letter.pdf`) or attach in chat | Lets the agent match your exact writing tone, structure, and persuasive style for every new role. |
| **Your Canva Templates** | **Not uploaded** *(Optional)* | Keep in your own Canva account | `generate_combined_doc.py` outputs a clean, table-free **combined Word `.docx`** (Tailored CV + Cover Letter) designed for fast copy-pasting directly into your own Canva layout. |

---

## 5-Minute Quick Start

### 1. Clone & Install Python Dependencies
```bash
git clone https://github.com/faris-abdullah/ai-job-search-workflow.git
cd ai-job-search-workflow
python3 -m pip install -r requirements.txt
```

### 2. Connect Google Workspace (Required — Gmail, Google Drive & Google Sheets)
This pipeline syncs live to **Google Drive** (for `.docx` uploads), **Google Sheets** (live master tracker), and **Gmail** (multi-portal job alerts + recruiter reply tracking):
- **In Antigravity:** Enable the **Gmail**, **Google Drive**, and **Google Sheets** plugins in Settings (`gmail`, `gdrive`, and `gsheets` CLIs are preinstalled).
- **In Claude Code / Codex / Local:** Connect your Google Workspace CLIs/MCP (`gmail`, `gdrive`, `gsheets`) before running `scripts/setup.py`.

### 3. Initialize Your Workspace (Includes Blood Browser Auto-Install)
```bash
python3 scripts/setup.py
```
This automatically:
- Copies the `.example` templates into your local (gitignored) config files
- Initializes your local backup `job_tracker.xlsx`
- **Automatically installs [Blood Browser](https://github.com/context-dot-dev/blood-browser)** for your OS/architecture (Linux x64/arm64 & macOS Apple Silicon)
- Verifies that `gmail`, `gdrive`, and `gsheets` are connected and checks `templates/workspace_config.json`

### 4. Upload Your Base CV & Open in Your AI Agent (Zero-Friction Auto-Onboarding)
This repo includes [`AGENTS.md`](./AGENTS.md) (for **Codex** & compatible agents) and [`CLAUDE.md`](./CLAUDE.md) (for **Claude Code**), both pointing to [`AGENT_PROMPT.md`](./AGENT_PROMPT.md).

> **Automatic Setup:** The moment you open this repo in **Antigravity**, **Claude Code**, or **Codex** and say *"hello"* or *"let's get started"*, the agent automatically runs `scripts/setup.py`, verifies your Google Workspace connection, creates your Google Drive folder + live Google Sheet (saving IDs into `templates/workspace_config.json`), and **prompts you to upload your Base CV, optional Cover Letter, and job filters**—no manual JSON editing required.

From then on, whenever you want a fresh run, just type:
```text
run an update
```

### 5. Run Automated Tests
```bash
python3 -m pip install pytest
python3 -m pytest -v
```

---

## Repository Layout

```text
ai-job-search-workflow/
├── AGENTS.md                            # Auto-loaded by Codex & compatible agents (triggers onboarding)
├── CLAUDE.md                            # Auto-loaded by Claude Code (triggers onboarding)
├── AGENT_PROMPT.md                      # Master workflow prompt & first-run auto-onboarding
├── README.md
├── LICENSE                              # MIT License
├── requirements.txt                     # openpyxl, python-docx
├── .gitignore                           # Protects all personal CVs, configs, and trackers
├── .github/workflows/ci.yml             # Automated pytest CI workflow
├── docs/
│   ├── tracker_preview_overview.png     # Redacted Google Sheets preview (Columns A-K)
│   └── tracker_preview_verification.png # Redacted Google Sheets preview (Columns L-Q)
├── applications/                        # Generated per-job folders (gitignored)
├── templates/
│   ├── candidate_profile.example.md     # Copy -> candidate_profile.md (gitignored)
│   ├── candidate_config.example.json    # Copy -> candidate_config.json (gitignored)
│   ├── search_queries.example.json      # Rotating direct-ATS search queries template
│   ├── target_employers.example.json    # Target employer watchlist template
│   ├── workspace_config.example.json    # Copy -> workspace_config.json (gitignored)
│   └── workflow_rules.md                # Portal cap, 3 company tiers, live check rules
├── scripts/
│   ├── setup.py                         # One-command workspace bootstrapper
│   ├── discover_jobs.py                 # Rotating direct-ATS & public API job discovery
│   ├── blood_scraper.py                 # Parallel Blood Browser ATS verifier
│   ├── gmail_job_alerts.py              # Multi-portal Gmail job alerts parser & deduplicator
│   ├── gmail_linkedin_alerts.py         # LinkedIn Job Alerts email parser & deduplicator
│   ├── gmail_application_analyzer.py    # Recruiter reply & status tracker (EN/DE, dry-run/apply)
│   ├── generate_combined_doc.py         # Copy-paste Canva-ready CV + Cover Letter .docx
│   ├── tracker.py                       # Styled local job_tracker.xlsx manager
│   ├── sync_google_workspace.py         # Google Drive + Sheets sync (3x auto-retry)
│   └── run_batch_example.py             # Runnable end-to-end demo script
└── tests/
    └── test_pipeline.py                 # Offline pytest suite (parsers, status safety, tracker dedup)
```

---

## Privacy & Safety
- All personal files (`job_tracker.xlsx`, `applications/*`, `templates/candidate_profile.md`, `templates/candidate_config.json`, `templates/workspace_config.json`, `templates/*.pdf`, `templates/*.docx`) are **gitignored by default**.
- **No auto-submitting:** The pipeline prepares verified links, tracker rows, and tailored copy-paste documents so you always review and submit manually.

---

## License
MIT — see [`LICENSE`](./LICENSE).
