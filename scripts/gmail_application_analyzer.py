#!/usr/bin/env python3
"""
Gmail Application Reply & Status Analyzer for the job search pipeline.
- Scans Gmail for application confirmations, interview invitations, assessments,
  offers, and rejections (English + German).
- Matches emails against tracked companies in your live Google Sheet or local job_tracker.xlsx.
- Runs in safe DRY-RUN preview mode by default; pass `--apply` to safely advance Status
  (never downgrading higher statuses) and append timestamped email notes without overwriting manual edits.
"""

from __future__ import annotations

import argparse
import base64
import email.utils
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import openpyxl

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "scripts"))

import sync_google_workspace as gsync
import tracker

GMAIL_QUERY_BASE = (
    '(application OR bewerbung OR "interview invitation" OR vorstellungsgespräch OR kennenlerngespräch '
    'OR "online assessment" OR "coding challenge" OR "case study" OR "next steps" '
    'OR unfortunately OR "not moving forward" OR absage OR "leider können wir" '
    'OR "thank you for applying" OR "application received" OR eingangsbestätigung '
    'OR "vielen dank für deine bewerbung" OR "vielen dank für ihre bewerbung") '
    '-from:jobalerts-noreply@linkedin.com -from:jobs-listings@linkedin.com '
    '-from:newsletters-noreply@linkedin.com -from:jobagent.stepstone.de '
    '-from:googlenews-noreply@google.com -category:promotions -category:forums'
)

STATUS_RANK = {
    "": 0,
    "ready to apply": 0,
    "review needed": 0,
    "applied": 1,
    "interview": 2,
    "offer": 3,
    "rejected": 3,
    "withdrawn": 4,
}

CATEGORY_RULES: list[tuple[str, list[str]]] = [
    (
        "Offer",
        [
            r"\bjob offer\b",
            r"\bformal offer\b",
            r"pleased to offer you",
            r"vertragsangebot",
            r"arbeitsvertrag",
            r"wir freuen uns.*angebot",
        ],
    ),
    (
        "Interview",
        [
            r"interview invitation",
            r"invitation to (?:an? )?interview",
            r"invite you to (?:an? )?(?:interview|call|chat)",
            r"schedule (?:an? )?(?:interview|recruiter call|intro call)",
            r"next (?:round|stage|step).*(?:interview|call)",
            r"vorstellungsgespräch",
            r"kennenlerngespräch",
            r"einladung zum (?:gespräch|interview)",
            r"online[- ]assessment",
            r"online[- ]test",
            r"coding challenge",
            r"assessment center",
            r"calendly\.com",
        ],
    ),
    (
        "Rejected",
        [
            r"\bunfortunately\b.*(?:application|position|role|candidat|move forward)",
            r"regret to inform",
            r"not moving forward",
            r"will not be moving forward",
            r"decided to pursue other candidates",
            r"other candidates whose",
            r"cannot offer you",
            r"\babsage\b",
            r"leider können wir",
            r"leider müssen wir",
            r"nicht berücksichtigen",
            r"anderweitig entschieden",
            r"keine zusage",
        ],
    ),
    (
        "Applied",
        [
            r"thank you for applying",
            r"thanks for applying",
            r"application (?:has been )?received",
            r"we (?:have )?received your application",
            r"eingangsbestätigung",
            r"vielen dank für deine bewerbung",
            r"vielen dank für ihre bewerbung",
            r"bewerbung (?:ist )?(?:bei uns )?eingegangen",
            r"your application (?:to|for) ",
        ],
    ),
]

COMPANY_STOP_SUFFIXES = re.compile(
    r"\b(gmbh|ag|se|inc|ltd|corp|corporation|group|holding|solutions|systems|services|germany|deutschland|co\.?\s*kg)\b",
    re.I,
)


def _extract_plain_text(payload: dict[str, Any]) -> str:
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        data = payload["body"]["data"]
        return base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
    for part in payload.get("parts", []):
        txt = _extract_plain_text(part)
        if txt:
            return txt
    return ""


def _parse_iso_date(date_header: str) -> str:
    try:
        dt = email.utils.parsedate_to_datetime(date_header)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return date_header[:16]


def classify_email(subject: str, body: str) -> str | None:
    haystack = f"{subject}\n{body[:3000]}".lower()
    for category, patterns in CATEGORY_RULES:
        if any(re.search(p, haystack, re.S) for p in patterns):
            return category
    return None


def _company_tokens(company: str) -> list[str]:
    cleaned = COMPANY_STOP_SUFFIXES.sub("", company).strip()
    cleaned = re.sub(r"[^a-zA-Z0-9äöüÄÖÜß\s&-]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    tokens: list[str] = []
    if len(cleaned) >= 3:
        tokens.append(cleaned)
    # Also add first significant word if >= 4 chars (e.g. "Acme", "Contoso", "Northwind")
    for part in cleaned.split():
        if len(part) >= 4 and part not in {"team", "tech", "auto", "blue", "data"}:
            if part not in tokens:
                tokens.append(part)
            break
    return tokens


def _load_tracked_rows(source: str) -> list[dict[str, Any]]:
    rows_out: list[dict[str, Any]] = []
    if source == "sheet":
        cfg = gsync.load_config()
        sheet_id = cfg["google_sheet_id"]
        tab = cfg.get("google_sheet_tab", "Applications")
        out = gsync.run_cmd(["gsheets", "readonly", "read", sheet_id, f"{tab}!A1:Q1000", "--json"])
        parsed = json.loads(out) if out.strip() else []
        raw_rows = parsed.get("values", []) if isinstance(parsed, dict) else parsed
        for idx, r in enumerate(raw_rows[1:], start=2):
            company = str(r[1]) if len(r) > 1 else ""
            role = str(r[2]) if len(r) > 2 else ""
            status = str(r[13]) if len(r) > 13 else ""
            notes = str(r[14]) if len(r) > 14 else ""
            if company.strip():
                rows_out.append({"row": idx, "company": company, "role": role, "status": status, "notes": notes})
    else:
        if not tracker.TRACKER_PATH.exists():
            return []
        wb = openpyxl.load_workbook(tracker.TRACKER_PATH)
        ws = wb[tracker.SHEET_NAME] if tracker.SHEET_NAME in wb.sheetnames else wb.active
        for idx, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            company = str(r[1] or "") if len(r) > 1 else ""
            role = str(r[2] or "") if len(r) > 2 else ""
            status = str(r[13] or "") if len(r) > 13 else ""
            notes = str(r[14] or "") if len(r) > 14 else ""
            if company.strip():
                rows_out.append({"row": idx, "company": company, "role": role, "status": status, "notes": notes})
    return rows_out


def _match_company(sender: str, subject: str, body: str, tracked_rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    haystack = f"{sender}\n{subject}\n{body[:1500]}".lower()
    best: dict[str, Any] | None = None
    best_score = 0
    for item in tracked_rows:
        tokens = _company_tokens(item["company"])
        score = 0
        for tok in tokens:
            if re.search(rf"\b{re.escape(tok)}\b", haystack):
                score += 2 if tok == tokens[0] else 1
        # Bonus if role keywords also appear in subject/body
        if score > 0:
            role_words = [w.lower() for w in re.findall(r"[A-Za-zÄÖÜäöüß]{5,}", item["role"])]
            for rw in role_words[:5]:
                if rw in haystack:
                    score += 1
        if score > best_score:
            best_score = score
            best = item
    return best if best_score >= 2 else None


def _can_advance_status(current_status: str, new_status: str) -> bool:
    cur_rank = STATUS_RANK.get(current_status.strip().lower(), 0)
    new_rank = STATUS_RANK.get(new_status.strip().lower(), 0)
    if cur_rank >= 4:  # Never overwrite Withdrawn
        return False
    return new_rank > cur_rank


def _apply_updates(updates: list[dict[str, Any]], source: str) -> int:
    if not updates:
        return 0
    applied = 0
    if source == "sheet":
        cfg = gsync.load_config()
        sheet_id = cfg["google_sheet_id"]
        tab = cfg.get("google_sheet_tab", "Applications")
        for u in updates:
            row_num = u["row"]
            gsync.run_cmd(
                [
                    "gsheets",
                    "mutate",
                    "write",
                    sheet_id,
                    f"{tab}!N{row_num}:O{row_num}",
                    json.dumps([[u["new_status"], u["new_notes"]]]),
                ]
            )
            applied += 1
    else:
        wb = openpyxl.load_workbook(tracker.TRACKER_PATH)
        ws = wb[tracker.SHEET_NAME] if tracker.SHEET_NAME in wb.sheetnames else wb.active
        for u in updates:
            row_num = u["row"]
            ws.cell(row=row_num, column=14, value=u["new_status"])
            ws.cell(row=row_num, column=15, value=u["new_notes"])
            applied += 1
        wb.save(tracker.TRACKER_PATH)
    return applied


def analyze_gmail_applications(
    days: int = 30,
    max_emails: int = 40,
    source: str = "local",
    apply_changes: bool = False,
) -> dict[str, Any]:
    query = f"{GMAIL_QUERY_BASE} newer_than:{days}d"
    out = subprocess.check_output(
        ["gmail", "readonly", "read", query, "--max", str(max_emails), "--json"],
        text=True,
    )
    msgs = json.loads(out) if out.strip() else []
    if not isinstance(msgs, list):
        msgs = []

    tracked_rows = _load_tracked_rows(source)
    matched_events: list[dict[str, Any]] = []
    unmatched_events: list[dict[str, Any]] = []
    planned_updates_by_row: dict[int, dict[str, Any]] = {}

    for msg in msgs:
        hdrs = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
        sender = hdrs.get("from", "")
        subject = hdrs.get("subject", "")
        date_iso = _parse_iso_date(hdrs.get("date", ""))
        body = _extract_plain_text(msg.get("payload", {})) or msg.get("snippet", "")

        category = classify_email(subject, body)
        if not category:
            continue

        match = _match_company(sender, subject, body, tracked_rows)
        event = {
            "date": date_iso,
            "category": category,
            "from": sender,
            "subject": subject,
        }
        if not match:
            unmatched_events.append(event)
            continue

        row_num = match["row"]
        event.update({"row": row_num, "company": match["company"], "role": match["role"], "current_status": match["status"]})
        matched_events.append(event)

        existing = planned_updates_by_row.get(row_num)
        cur_status = existing["new_status"] if existing else match["status"]
        cur_notes = existing["new_notes"] if existing else match["notes"]

        next_status = category if _can_advance_status(cur_status, category) else cur_status
        note_tag = f"[Gmail {date_iso}] {category}: {subject[:80]}"
        if note_tag not in cur_notes:
            next_notes = f"{cur_notes} | {note_tag}".strip(" |") if cur_notes else note_tag
        else:
            next_notes = cur_notes

        if next_status != match["status"] or next_notes != match["notes"]:
            planned_updates_by_row[row_num] = {
                "row": row_num,
                "company": match["company"],
                "role": match["role"],
                "old_status": match["status"],
                "new_status": next_status,
                "new_notes": next_notes,
            }

    updates_list = list(planned_updates_by_row.values())
    applied_count = _apply_updates(updates_list, source) if apply_changes else 0

    return {
        "emails_scanned": len(msgs),
        "source": source,
        "mode": "apply" if apply_changes else "dry_run",
        "matched_count": len(matched_events),
        "unmatched_count": len(unmatched_events),
        "planned_updates_count": len(updates_list),
        "applied_updates_count": applied_count,
        "planned_updates": updates_list,
        "matched_events": matched_events,
        "unmatched_events": unmatched_events[:15],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze Gmail for application replies and update tracker Status/Notes")
    parser.add_argument("--days", type=int, default=30, help="Lookback window in days")
    parser.add_argument("--max-emails", type=int, default=40, help="Maximum emails to inspect")
    parser.add_argument("--source", choices=["sheet", "local"], default="sheet", help="Tracker source to match & update (default: live Google Sheet)")
    parser.add_argument("--apply", action="store_true", help="Apply safe status/note updates (default is dry-run)")
    args = parser.parse_args()

    res = analyze_gmail_applications(
        days=args.days,
        max_emails=args.max_emails,
        source=args.source,
        apply_changes=args.apply,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
