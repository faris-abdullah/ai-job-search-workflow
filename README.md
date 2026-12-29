# AI Job Search & Application Automation Workflow

An open-source, **worldwide, role-agnostic** AI-agent job search pipeline (works for **Full-Time, Graduate, Internship, Working Student, Contract, or Remote** roles in any country) that discovers new roles from **Multi-Portal Gmail Job Alerts** and direct company career pages, verifies live Apply buttons in parallel with **[Blood Browser](https://github.com/context-dot-dev/blood-browser)**, generates **Canva-ready copy-paste Word (`.docx`) application bundles** (tailored CV + Cover Letter in one document), and syncs everything in real time to **Google Sheets + Google Drive** (or a **local Excel tracker** with zero cloud setup).

---

## Architecture

```mermaid
flowchart LR
    A[Gmail Job Alerts<br/>+ Rotating Direct ATS Search] --> B[scripts/gmail_job_alerts.py<br/>Extract & Deduplicate]
    B --> C[scripts/blood_scraper.py<br/>Parallel Live ATS Verification]
    C --> D{Match Score >= 7?}
    D -- Yes --> E[scripts/generate_combined_doc.py<br/>Combined CV + Cover Letter .docx]
    D -- 5-6 --> F[Log as Review Needed]
    E --> G[scripts/sync_google_workspace.py<br/>3x Retry Drive Upload + Sheets Sync]
    E --> H[scripts/tracker.py<br/>Local job_tracker.xlsx Fallback]
    F --> G
    F --> H
    I[Gmail Recruiter Replies<br/>Confirmations / Interviews / Rejections] --> J[scripts/gmail_application_analyzer.py<br/>Classify & Safely Advance Status]
    J --> G
    J --> H
```

---

## Key Features

- **Global Multi-Portal Gmail Job Alerts (`scripts/gmail_job_alerts.py`):** Reads daily job alert emails from **LinkedIn**, **Indeed** (all country domains), **Glassdoor**, **Wellfound**, **StepStone**, **Workwise**, and **Xing**, parses `(Portal, Title, Company, Location, URL)`, and deduplicates automatically against your live Google Sheet or local `job_tracker.xlsx`.
- **High-Volume Rotating ATS Discovery (`scripts/discover_jobs.py`):** Rotates cleanly through customizable direct-ATS queries (`templates/search_queries.json`) so consecutive runs never repeat the same top-5 search results, polls public ATS APIs (`Greenhouse`, `Lever`, `SmartRecruiters`, plus optional `Arbeitnow`), and pre-deduplicates candidate URLs **before** scraping.
- **Gmail Application Reply & Status Analyzer (`scripts/gmail_application_analyzer.py`):** Scans Gmail (EN + DE) for application confirmations, interview invitations, assessments, offers, and rejections; matches them against tracked companies; and safely advances `Status` & appends timestamped `Notes` (dry-run by default; pass `--apply` to write, never downgrading higher statuses).
- **Fast Parallel Live ATS Verification (`scripts/blood_scraper.py`):** Uses [Blood Browser](https://github.com/context-dot-dev/blood-browser) to check Workday, SmartRecruiters, Personio, Join.com, Greenhouse, Lever, Ashby, and direct corporate career sites in `0.5s–3s` per URL—filtering out expired postings and detecting remote/hours/language signals before you waste time applying.
- **Copy-Paste Canva-Ready `.docx` Generator (`scripts/generate_combined_doc.py`):** Outputs **one clean Word document** per qualifying role (`Match Score >= 7`) with a page break separating the **Tailored CV** and **Tailored Cover Letter**. Keep chosen sections (e.g., Projects) **static** via `templates/candidate_config.json` while tailoring Summary, Education, Experience, and Skills per JD.
- **Real-Time Google Sheets & Drive Sync (`scripts/sync_google_workspace.py`):** Uploads `.docx` files to Google Drive and appends new rows to your live Google Sheet with **3-attempt exponential backoff auto-retry**—never overwriting your manual `Status` or `Notes` edits.
- **Zero-Cloud Local Excel Mode (`scripts/tracker.py`):** Don't want to connect Google Workspace? Everything works locally with a styled, filterable, deduplicated `job_tracker.xlsx`.
- **Zero-Fabrication Guardrail & Agent Prompt (`AGENT_PROMPT.md`):** Drop `AGENT_PROMPT.md` into Antigravity, Claude Code, Cursor, or any CLI-capable AI agent and simply say `"run an update"` (or put it on a daily schedule).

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

### 2. Initialize Your Local Workspace (Includes Blood Browser Auto-Install)
```bash
python3 scripts/setup.py
```
This automatically:
- Copies the `.example` templates into your local (gitignored) config files
- Initializes `job_tracker.xlsx`
- **Automatically installs [Blood Browser](https://github.com/context-dot-dev/blood-browser)** for your OS/architecture (Linux x64/arm64 & macOS Apple Silicon) so fast parallel live ATS verification works out of the box *(pass `--skip-blood-browser` if you prefer to skip it)*
- Checks which optional Google Workspace CLIs (`gmail`, `gdrive`, `gsheets`) are connected

### 3. Upload Your Base CV & Fill In Your Profile
- Drop your **Base CV** (and optional **Sample Cover Letter**) into `templates/` (or attach them directly to your AI agent).
- Populate your local (gitignored) config files in `templates/` (or ask the agent to fill them from your CV):
  - `templates/candidate_profile.md` — your real education, experience, hard filters (hours, start date, base city, commute limit, remote policy, language rules).
  - `templates/candidate_config.json` — your static CV sections (projects, languages, technical skills) and commute column label.
  - `templates/workspace_config.json` *(optional)* — your Google Drive folder IDs and Google Sheet ID if using Google Workspace sync.

### 4. Try the End-to-End Example Script
```bash
python3 scripts/run_batch_example.py
```
This generates a sample copy-paste `.docx` in `applications/` and logs a sample row in `job_tracker.xlsx` (running it twice verifies automatic deduplication).

### 5. Open in Your AI Agent (Zero-Friction Auto-Onboarding)
This repo includes [`AGENTS.md`](./AGENTS.md) (for **Codex** & compatible agents) and [`CLAUDE.md`](./CLAUDE.md) (for **Claude Code**), both pointing to [`AGENT_PROMPT.md`](./AGENT_PROMPT.md).

> **Automatic Setup:** The moment you open this repo in **Claude Code**, **Codex**, or **Antigravity** and say *"hello"* or *"let's get started"*, the agent automatically detects that your profile isn't configured yet, runs `scripts/setup.py`, and **prompts you to upload your Base CV, optional Cover Letter, and job filters**—no manual JSON editing required.

From then on, whenever you want a fresh run, just type:
```text
run an update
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
├── applications/                        # Generated per-job folders (gitignored)
├── templates/
│   ├── candidate_profile.example.md     # Copy -> candidate_profile.md (gitignored)
│   ├── candidate_config.example.json    # Copy -> candidate_config.json (gitignored)
│   ├── workspace_config.example.json    # Copy -> workspace_config.json (gitignored)
│   └── workflow_rules.md                # Portal cap, 3 company tiers, live check rules
└── scripts/
    ├── setup.py                         # One-command workspace bootstrapper
    ├── blood_scraper.py                 # Parallel Blood Browser ATS verifier
    ├── gmail_linkedin_alerts.py         # LinkedIn Job Alerts email parser & deduplicator
    ├── gmail_application_analyzer.py    # Recruiter reply & status tracker (EN/DE, dry-run/apply)
    ├── generate_combined_doc.py         # Copy-paste Canva-ready CV + Cover Letter .docx
    ├── tracker.py                       # Styled local job_tracker.xlsx manager
    ├── sync_google_workspace.py         # Google Drive + Sheets sync (3x auto-retry)
    └── run_batch_example.py             # Runnable end-to-end demo script
```

---

## Privacy & Safety
- All personal files (`job_tracker.xlsx`, `applications/*`, `templates/candidate_profile.md`, `templates/candidate_config.json`, `templates/workspace_config.json`, `templates/*.pdf`, `templates/*.docx`) are **gitignored by default**.
- **No auto-submitting:** The pipeline prepares verified links, tracker rows, and tailored copy-paste documents so you always review and submit manually.

---

## License
MIT — see [`LICENSE`](./LICENSE).
