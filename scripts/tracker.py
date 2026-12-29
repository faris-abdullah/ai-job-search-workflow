#!/usr/bin/env python3
"""
Master Excel tracker initializer and safe updater for the job search pipeline.
Preserves all existing rows and manual edits; deduplicates by Job URL and (Company, Role Title).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

BASE_DIR = Path(__file__).resolve().parent.parent
TRACKER_PATH = BASE_DIR / "job_tracker.xlsx"
CANDIDATE_CONFIG_PATH = BASE_DIR / "templates" / "candidate_config.json"
CANDIDATE_CONFIG_EXAMPLE_PATH = BASE_DIR / "templates" / "candidate_config.example.json"
SHEET_NAME = "Applications"


def _load_commute_label() -> str:
    for path in (CANDIDATE_CONFIG_PATH, CANDIDATE_CONFIG_EXAMPLE_PATH):
        if path.exists():
            try:
                cfg = json.loads(path.read_text(encoding="utf-8"))
                label = cfg.get("commute_column_label", "").strip()
                if label:
                    return label
            except Exception:
                pass
    return "Est. Commute / Transit"


def get_columns() -> list[tuple[str, int]]:
    return [
        ("Date Found", 13),
        ("Company", 24),
        ("Role Title", 38),
        ("Location", 22),
        ("Work Mode", 13),
        (_load_commute_label(), 30),
        ("Type / Hours", 16),
        ("Start Date", 18),
        ("Language", 11),
        ("Match Score (1-10)", 18),
        ("Job URL", 42),
        ("Tailored CV Path", 36),
        ("Tailored Cover Letter Path", 38),
        ("Status", 18),
        ("Notes / Key Requirements", 48),
        ("Company Size / Tier", 20),
        ("Source Verified", 22),
    ]


def get_headers() -> list[str]:
    return [col[0] for col in get_columns()]


HEADER_FILL = PatternFill(start_color="1F3864", end_color="1F3864", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Calibri", size=10, color="111111")
LINK_FONT = Font(name="Calibri", size=10, color="0563C1", underline="single")
THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)


def _normalize_url(url: str | None) -> str:
    if not url:
        return ""
    return url.strip().rstrip("/").lower()


def _normalize_pair(company: str | None, role: str | None) -> tuple[str, str]:
    return ((company or "").strip().lower(), (role or "").strip().lower())


def init_tracker(path: Path = TRACKER_PATH) -> Path:
    """Create job_tracker.xlsx with the 17-column schema if it does not already exist."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path

    columns = get_columns()
    headers = [c[0] for c in columns]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET_NAME

    ws.append(headers)
    ws.row_dimensions[1].height = 28

    for idx, (_, width) in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
        ws.column_dimensions[get_column_letter(idx)].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"

    status_dv = DataValidation(
        type="list",
        formula1='"Ready to Apply,Review Needed,Applied,Interview,Offer,Rejected,Withdrawn"',
        allow_blank=True,
    )
    status_dv.errorStyle = "information"
    status_dv.promptTitle = "Application Status"
    status_dv.prompt = "Select a status or enter your own."
    ws.add_data_validation(status_dv)
    status_dv.add("N2:N1000")

    wb.save(path)
    return path


def load_existing_keys(path: Path = TRACKER_PATH) -> tuple[set[str], set[tuple[str, str]]]:
    """Return existing normalized URLs and (company, role) pairs from the tracker."""
    if not path.exists():
        return set(), set()

    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET_NAME] if SHEET_NAME in wb.sheetnames else wb.active

    urls: set[str] = set()
    pairs: set[tuple[str, str]] = set()

    for row in ws.iter_rows(min_row=2, values_only=False):
        company = row[1].value if len(row) > 1 else None
        role = row[2].value if len(row) > 2 else None
        url_cell = row[10] if len(row) > 10 else None

        url_val = None
        if url_cell is not None:
            url_val = url_cell.hyperlink.target if url_cell.hyperlink else url_cell.value

        norm_url = _normalize_url(str(url_val) if url_val else "")
        if norm_url:
            urls.add(norm_url)

        pair = _normalize_pair(str(company) if company else "", str(role) if role else "")
        if any(pair):
            pairs.add(pair)

    return urls, pairs


def append_jobs(jobs: list[dict[str, Any]], path: Path = TRACKER_PATH) -> dict[str, int]:
    """
    Append new jobs to job_tracker.xlsx without modifying existing rows.
    Each job dict should use keys matching get_headers().
    Returns counts of added and skipped_duplicates.
    """
    init_tracker(path)
    existing_urls, existing_pairs = load_existing_keys(path)
    headers = get_headers()

    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET_NAME] if SHEET_NAME in wb.sheetnames else wb.active

    added = 0
    skipped = 0

    for job in jobs:
        norm_url = _normalize_url(job.get("Job URL", ""))
        pair = _normalize_pair(job.get("Company", ""), job.get("Role Title", ""))

        if (norm_url and norm_url in existing_urls) or (any(pair) and pair in existing_pairs):
            skipped += 1
            continue

        row_values = [job.get(h, "") for h in headers]
        ws.append(row_values)
        row_idx = ws.max_row

        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = Alignment(
                horizontal="center"
                if header in {"Date Found", "Work Mode", "Type / Hours", "Language", "Match Score (1-10)", "Status"}
                else "left",
                vertical="top",
                wrap_text=True,
            )

            if header == "Job URL" and cell.value:
                url_str = str(cell.value).strip()
                cell.hyperlink = url_str
                cell.font = LINK_FONT

        if norm_url:
            existing_urls.add(norm_url)
        if any(pair):
            existing_pairs.add(pair)
        added += 1

    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(ws.max_row, 1)}"
    wb.save(path)
    return {"added": added, "skipped_duplicates": skipped}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] == "init":
        created = init_tracker()
        print(f"Initialized tracker at {created}")
    elif sys.argv[1] == "append" and len(sys.argv) >= 3:
        payload_path = Path(sys.argv[2])
        jobs = json.loads(payload_path.read_text(encoding="utf-8"))
        result = append_jobs(jobs)
        print(json.dumps(result))
    else:
        print("Usage: tracker.py [init | append <jobs.json>]", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
