# Job Search Workflow Rules

## 1. Direct Company Pages & Live Verification (No Stale Portal Links)
- **Portal Cap:** Cap generic job aggregators (StepStone, Indeed, etc.) at **maximum 30%** of jobs added in any run.
- **Direct-to-Source Rule:** Whenever a role is discovered via LinkedIn Alerts or an aggregator, **always locate the official posting on the company's own career page or ATS** (Workday, SAP SuccessFactors, Personio, Greenhouse, Lever, SmartRecruiters, Softgarden, Ashby, Join.com).
- **Live Status Check:** Verify that the direct company URL is **currently active and accepting applications** (active "Apply" button, not "Position filled" or expired). Discard immediately if closed.
- **URL Rule:** Always save the **direct company career page / ATS link** in the tracker rather than a portal redirect whenever possible.

## 2. Company Size & Tier Diversity
Every update run should cover **all three company tiers** within your commute limit OR 100% Remote:
1. **Tier 1 — Enterprise (`Enterprise`):** Direct career portals of large corporations and international firms in your target region.
2. **Tier 2 — Mittelstand / SME (`Mittelstand / SME`):** Direct career pages of mid-sized companies (B2B, tech, industrial, consulting, agencies, medtech, e-commerce).
3. **Tier 3 — Startups & Scale-ups (`Startup`):** Local startups AND 100% remote startups/scale-ups nationwide.

### Recommended Direct-ATS Search Patterns
- `site:boards.greenhouse.io "<YourRole>" "<YourField>" ("<YourCity>" OR "Remote")`
- `site:jobs.lever.co "<YourRole>" "<YourField>" ("<YourCity>" OR "Remote")`
- `site:jobs.ashbyhq.com "<YourRole>" "<YourField>" ("<YourCity>" OR "Remote")`
- `site:myworkdayjobs.com "<YourRole>" "<YourField>" ("<YourCity>" OR "Remote")`
- `site:jobs.smartrecruiters.com "<YourRole>" "<YourField>" ("<YourCity>" OR "Remote")`
- Regional EU/DACH optional boards: `site:jobs.personio.de`, `site:join.com`, `site:softgarden.io`

## 3. Language & Working Environment Filter
- Follow the language preferences defined in `templates/candidate_profile.md`.
- Label the `Language` column clearly (e.g., `EN`, `EN + DE`, `EN + FR`, `ES`).

## 4. Zero-Fabrication Guardrail
- Never invent job titles, employers, grades, degrees, metrics, or skills not present in `templates/candidate_profile.md`.
- Only reframe, prioritize, and align verified experience to the job description.

## 5. Output Format & Static vs. Dynamic CV Tailoring (Match Score >= 7)
- Generate **ONE single copy-paste-ready Word file** (`Application_CompanyName_Role.docx`) per qualifying role (`Match Score >= 7`) via `scripts/generate_combined_doc.py`.
- **Dynamic CV sections (tailor per JD):** `Summary`, `Education` (relevant modules/coursework), `Professional Experience`, `Skills`, and `Cover Letter`.
- **Static CV sections (locked via `templates/candidate_config.json`):** `Projects` and `Additional Information` remain unchanged across applications.

## 6. Tracker Schema (17 Columns)
1. `Date Found`
2. `Company`
3. `Role Title`
4. `Location`
5. `Work Mode`
6. `Est. Commute / Transit` *(customizable via `candidate_config.json`)*
7. `Type / Hours` *(e.g., `Full-time`, `Internship`, `15–20h`, `Contract`)*
8. `Start Date`
9. `Language`
10. `Match Score (1-10)`
11. `Job URL` (direct company career page / ATS URL)
12. `Tailored CV Path` (local path or Google Drive `.docx` link)
13. `Tailored Cover Letter Path` (`Combined in Application .docx (same link)`)
14. `Status` (`Ready to Apply` / `Review Needed` / manual statuses preserved)
15. `Notes / Key Requirements`
16. `Company Size / Tier` (`Enterprise` / `Mittelstand / SME` / `Startup`)
17. `Source Verified` (`Direct Company Site` / `Portal`)

## 7. Blood Browser Fast-Scraping & Live Verification Protocol
- **Primary Live-Verification Engine:** Use `scripts/blood_scraper.py inspect <urls...>` to batch-scrape direct ATS pages in parallel (`0.5s–3s` per page).
- **Automatic Fallback:** For heavy JavaScript SPAs where Blood Browser returns empty output, fall back to a full browser tool.
- **Security Scope:** Restrict scraping strictly to trusted public company career pages and ATS domains.

## 8. Gmail Intelligence Pipeline (Multi-Portal Alerts + Application Replies)
- **Multi-Portal Job Alert Ingestion (`scripts/gmail_job_alerts.py`):** Query recent job alert emails from **LinkedIn**, **Indeed** (global), **Glassdoor**, **Wellfound**, **StepStone**, **Workwise**, and **Xing**, extract `(Portal, Title, Company, Location, URL)`, auto-deduplicate against your tracker, resolve every promising candidate to its official direct ATS URL, and verify live status with `scripts/blood_scraper.py`.
- **Application Reply & Status Analyzer (`scripts/gmail_application_analyzer.py`):** Scan Gmail for application confirmations, interview invites, assessments, offers, and rejections (EN + DE). Match against tracked companies and safely advance `Status` (never downgrading higher statuses) while appending timestamped email notes.

## 9. High-Volume Rotating Discovery & Pre-Fetch Deduplication
- **Rotating Query Bank (`scripts/discover_jobs.py --next-queries 8`):** Rotate through `templates/search_queries.json` so consecutive runs never repeat the same top-5 search results.
- **Direct Public ATS Polling (`scripts/discover_jobs.py --poll-ats`):** Poll `templates/target_employers.json` (SmartRecruiters, Greenhouse, Lever, and optional Arbeitnow) for 100% live direct-company postings.
- **Pre-Fetch Deduplication:** Filter candidate URLs against existing tracker keys before scraping/browsing.
- **Full `.docx` Generation Mode:** Generate a combined copy-paste Word `.docx` for **every** newly discovered qualifying role scoring **>= 7/10**.
