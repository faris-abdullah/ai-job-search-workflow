#!/usr/bin/env python3
"""
Multi-Portal Gmail Job Alerts Parser for the job search pipeline.
- Reads recent job alert emails from:
    * LinkedIn   (jobalerts-noreply@linkedin.com)
    * StepStone  (stepstone.de / jobagent.stepstone.de)
    * Indeed     (indeed.com / indeedemail.com)
    * Workwise   (workwise.io)
    * Xing       (xing.com)
- Extracts structured job leads (Portal, Title, Company, Location, URL, Email Date)
  from both plain-text and HTML email payloads.
- Deduplicates across emails AND against either the live Google Sheet (`--dedup sheet`)
  or local `job_tracker.xlsx` (`--dedup local`).
"""

from __future__ import annotations

import argparse
import base64
import html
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

MULTI_PORTAL_QUERY = (
    "(from:jobalerts-noreply@linkedin.com "
    "OR from:jobagent.stepstone.de OR from:stepstone.de "
    "OR from:jobalert.indeed.com OR from:alert@indeed.com OR from:indeedemail.com "
    "OR from:workwise.io OR from:xing.com)"
)


def _extract_part(payload: dict[str, Any], mime: str) -> str:
    if payload.get("mimeType") == mime and payload.get("body", {}).get("data"):
        data = payload["body"]["data"]
        return base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
    for part in payload.get("parts", []):
        txt = _extract_part(part, mime)
        if txt:
            return txt
    return ""


def _strip_tags(raw_html: str) -> str:
    txt = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw_html, flags=re.S | re.I)
    txt = re.sub(r"<br\s*/?>|</p>|</tr>|</div>|</li>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = html.unescape(txt)
    return re.sub(r"[ \t]+", " ", txt)


def _detect_portal(sender: str) -> str:
    s = sender.lower()
    if "linkedin" in s:
        return "LinkedIn"
    if "stepstone" in s:
        return "StepStone"
    if "indeed" in s:
        return "Indeed"
    if "workwise" in s:
        return "Workwise"
    if "xing" in s:
        return "Xing"
    return "Other"


def _parse_linkedin(text: str, email_date: str) -> list[dict[str, str]]:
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
                or "your job alert" in low
                or "you’ll receive notifications" in low
                or "you'll receive notifications" in low
                or "is hiring for a " in low
                or "this is based on your alert" in low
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
                "portal": "LinkedIn",
                "title": title,
                "company": company,
                "location": location,
                "url": clean_url,
                "email_date": email_date,
            }
        )
    return jobs


def _parse_generic_html_anchors(
    portal: str, raw_html: str, plain_text: str, email_date: str, url_pattern: str
) -> list[dict[str, str]]:
    """Extract job titles and URLs from HTML anchor tags (StepStone, Indeed, Workwise, Xing)."""
    jobs: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    # Match <a ... href="(url)" ...>(anchor text)</a>
    anchor_rx = re.compile(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.S | re.I)
    url_rx = re.compile(url_pattern, re.I)
    role_signal = re.compile(
        r"(werkstudent|working student|student|marketing|operations|strategy|business|finance|controlling|procurement|project|product|consulting|sales|ai)",
        re.I,
    )

    for m in anchor_rx.finditer(raw_html):
        href = html.unescape(m.group(1)).strip()
        if not url_rx.search(href):
            continue
        clean_href = href.split("?")[0] if portal in {"StepStone", "Workwise", "Xing"} else href
        if clean_href in seen_urls:
            continue

        title = re.sub(r"\s+", " ", _strip_tags(m.group(2))).strip()
        if len(title) < 8 or len(title) > 140:
            continue
        if any(
            skip in title.lower()
            for skip in (
                "jetzt bewerben",
                "apply now",
                "mehr anzeigen",
                "alle jobs ansehen",
                "view job",
                "job ansehen",
                "e-mail-einstellungen",
                "abbestellen",
                "unsubscribe",
            )
        ):
            continue
        if not role_signal.search(title):
            continue

        # Look slightly after the anchor in stripped HTML for Company / Location hints
        after_snippet = _strip_tags(raw_html[m.end() : m.end() + 500])
        after_lines = [
            ln.strip()
            for ln in after_snippet.splitlines()
            if ln.strip() and len(ln.strip()) < 90 and re.search(r"[A-Za-zÄÖÜäöüß0-9]{2,}", ln)
        ]
        company = after_lines[0] if len(after_lines) >= 1 else ""
        location = after_lines[1] if len(after_lines) >= 2 else ""

        seen_urls.add(clean_href)
        jobs.append(
            {
                "portal": portal,
                "title": title,
                "company": company,
                "location": location,
                "url": clean_href,
                "email_date": email_date,
            }
        )

    # Fallback: plain-text URL extraction for Indeed/StepStone if HTML had no matching anchors
    if not jobs and plain_text:
        for m in re.finditer(r"(https?://\S+)", plain_text):
            u = m.group(1).rstrip(").,>")
            if not url_rx.search(u) or u in seen_urls:
                continue
            before = plain_text[max(0, m.start() - 220) : m.start()]
            lines = [ln.strip() for ln in before.splitlines() if ln.strip()]
            title = lines[-1] if lines else ""
            if len(title) >= 8 and role_signal.search(title):
                seen_urls.add(u)
                jobs.append(
                    {
                        "portal": portal,
                        "title": title[:140],
                        "company": lines[-2] if len(lines) >= 2 else "",
                        "location": "",
                        "url": u,
                        "email_date": email_date,
                    }
                )
    return jobs


PORTAL_URL_PATTERNS = {
    "StepStone": r"(?:click\.)?stepstone\.de/(?:f/a/|stellenangebote|jobs|cmp|click|job)",
    "Indeed": r"(?:[a-z]{2}\.)?(?:indeed\.com|indeed\.de)/(?:rc/clk|viewjob|pagead/clk|clk)",
    "Workwise": r"workwise\.io/(?:jobs|stellenangebote)",
    "Xing": r"xing\.com/jobs/",
}


def fetch_multi_portal_alerts(days: int = 7, max_emails: int = 25, dedup_mode: str = "local") -> dict[str, Any]:
    query = f"{MULTI_PORTAL_QUERY} newer_than:{days}d"
    out = subprocess.check_output(
        ["gmail", "readonly", "read", query, "--max", str(max_emails), "--json"],
        text=True,
    )
    msgs = json.loads(out) if out.strip() else []
    if not isinstance(msgs, list):
        msgs = []

    extracted: list[dict[str, str]] = []
    seen_keys: set[tuple[str, str]] = set()
    by_portal: dict[str, int] = {}

    for msg in msgs:
        hdrs = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
        sender = hdrs.get("from", "")
        email_date = hdrs.get("date", "")
        portal = _detect_portal(sender)

        plain_text = _extract_part(msg.get("payload", {}), "text/plain")
        raw_html = _extract_part(msg.get("payload", {}), "text/html")

        if portal == "LinkedIn":
            parsed = _parse_linkedin(plain_text, email_date)
        elif portal in PORTAL_URL_PATTERNS:
            parsed = _parse_generic_html_anchors(portal, raw_html, plain_text, email_date, PORTAL_URL_PATTERNS[portal])
        else:
            parsed = []

        for j in parsed:
            key = (j["title"].strip().lower(), j["company"].strip().lower())
            if key in seen_keys:
                continue
            seen_keys.add(key)
            extracted.append(j)
            by_portal[portal] = by_portal.get(portal, 0) + 1

    skipped_existing = 0
    new_jobs = extracted
    if dedup_mode in {"sheet", "local"} and extracted:
        if dedup_mode == "sheet":
            cfg = gsync.load_config()
            existing_urls, existing_pairs, _ = gsync.load_existing_sheet_keys(
                cfg["google_sheet_id"], cfg.get("google_sheet_tab", "Applications")
            )
        else:
            existing_urls, existing_pairs = tracker.load_existing_keys()

        new_jobs = []
        for j in extracted:
            pair = (j["company"].strip().lower(), j["title"].strip().lower())
            u_norm = j["url"].strip().rstrip("/").lower()
            if (u_norm and u_norm in existing_urls) or (any(pair) and pair in existing_pairs):
                skipped_existing += 1
                continue
            new_jobs.append(j)

    return {
        "emails_scanned": len(msgs),
        "extracted_by_portal": by_portal,
        "total_jobs_extracted": len(extracted),
        "skipped_already_tracked": skipped_existing,
        "new_candidates_count": len(new_jobs),
        "new_candidates": new_jobs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract multi-portal job alert candidates from Gmail")
    parser.add_argument("--days", type=int, default=7, help="Lookback window in days")
    parser.add_argument("--max-emails", type=int, default=25, help="Maximum alert emails to scan")
    parser.add_argument("--dedup", choices=["local", "sheet", "none"], default="sheet")
    args = parser.parse_args()

    res = fetch_multi_portal_alerts(days=args.days, max_emails=args.max_emails, dedup_mode=args.dedup)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
