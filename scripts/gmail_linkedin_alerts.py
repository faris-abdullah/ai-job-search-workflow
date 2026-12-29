#!/usr/bin/env python3
"""
Gmail LinkedIn Job Alerts parser for the job search pipeline.
- Reads recent emails from `jobalerts-noreply@linkedin.com` using `gmail readonly read`.
- Extracts structured job cards (Title, Company, Location, clean LinkedIn URL, Email Date).
- Deduplicates across emails AND against either the live Google Sheet (`--dedup sheet`)
  or local job_tracker.xlsx (`--dedup local`).
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "scripts"))

import sync_google_workspace as gsync
import tracker


def _extract_plain_text(payload: dict[str, Any]) -> str:
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        data = payload["body"]["data"]
        return base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
    for part in payload.get("parts", []):
        txt = _extract_plain_text(part)
        if txt:
            return txt
    return ""


def parse_linkedin_alert_text(text: str, email_date: str) -> list[dict[str, str]]:
    jobs: list[dict[str, str]] = []
    blocks = re.split(r"-{20,}", text)
    for block in blocks:
        m_url = re.search(r"View job:\s*(https://www\.linkedin\.com/(?:comm/)?jobs/view/(\d+)/?)", block)
        if not m_url:
            continue
        job_id = m_url.group(2)
        clean_url = f"https://www.linkedin.com/jobs/view/{job_id}/"

        before = block[: m_url.start()]
        raw_lines = [ln.strip() for ln in before.splitlines() if ln.strip()]

        filtered: list[str] = []
        for ln in raw_lines:
            low = ln.lower()
            if (
                low.startswith("hi ")
                or "is hiring for a " in low
                or "this is based on your alert" in low
                or "your job alert for" in low
                or low.startswith("apply with ")
                or low.startswith("actively recruiting")
                or low.startswith("fast growing")
                or low.startswith("this company is")
                or re.match(r"^\d+\s+(?:company alumni|connection|connections|school alumni|alumni)", low)
            ):
                continue
            filtered.append(ln)

        if len(filtered) >= 3:
            title, company, location = filtered[0], filtered[1], filtered[2]
        elif len(filtered) == 2:
            title, company, location = filtered[0], filtered[1], ""
        else:
            continue

        jobs.append(
            {
                "job_id": job_id,
                "title": title,
                "company": company,
                "location": location,
                "linkedin_url": clean_url,
                "email_date": email_date,
            }
        )
    return jobs


def fetch_linkedin_alerts(days: int = 14, max_emails: int = 10, dedup_mode: str = "local") -> dict[str, Any]:
    query = f"from:jobalerts-noreply@linkedin.com newer_than:{days}d"
    out = subprocess.check_output(
        ["gmail", "readonly", "read", query, "--max", str(max_emails), "--json"],
        text=True,
    )
    msgs = json.loads(out) if out.strip() else []
    if not isinstance(msgs, list):
        msgs = []

    seen_ids: set[str] = set()
    extracted: list[dict[str, str]] = []
    for msg in msgs:
        hdrs = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
        email_date = hdrs.get("Date", "")
        text = _extract_plain_text(msg.get("payload", {}))
        for job in parse_linkedin_alert_text(text, email_date):
            if job["job_id"] not in seen_ids:
                seen_ids.add(job["job_id"])
                extracted.append(job)

    skipped_existing = 0
    new_jobs = extracted

    if dedup_mode in {"sheet", "local"} and extracted:
        if dedup_mode == "sheet":
            cfg = gsync.load_config()
            existing_urls, existing_pairs, _ = gsync.load_existing_sheet_keys(
                cfg["google_sheet_id"], cfg["google_sheet_tab"]
            )
        else:
            existing_urls, existing_pairs = tracker.load_existing_keys()

        new_jobs = []
        for j in extracted:
            pair = (j["company"].strip().lower(), j["title"].strip().lower())
            url_norm = j["linkedin_url"].strip().rstrip("/").lower()
            if pair in existing_pairs or url_norm in existing_urls:
                skipped_existing += 1
                continue
            new_jobs.append(j)

    return {
        "emails_scanned": len(msgs),
        "total_jobs_extracted": len(extracted),
        "skipped_already_tracked": skipped_existing,
        "new_candidates_count": len(new_jobs),
        "new_candidates": new_jobs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract LinkedIn Job Alert candidates from Gmail")
    parser.add_argument("--days", type=int, default=14, help="Lookback window in days")
    parser.add_argument("--max-emails", type=int, default=10, help="Maximum emails to fetch")
    parser.add_argument(
        "--dedup",
        choices=["sheet", "local", "none"],
        default="sheet",
        help="Deduplicate against live Google Sheet (default), local job_tracker.xlsx, or none",
    )
    args = parser.parse_args()

    res = fetch_linkedin_alerts(days=args.days, max_emails=args.max_emails, dedup_mode=args.dedup)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
