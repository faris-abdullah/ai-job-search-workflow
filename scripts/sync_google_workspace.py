#!/usr/bin/env python3
"""
Real-time Google Drive + Google Sheets sync for the job search pipeline.
- Uploads combined copy-paste Word (.docx) application docs to Google Drive.
- Reads/deduplicates/appends rows directly to the live Google Sheet without touching manual edits.
- Includes 3-attempt exponential backoff auto-retry for transient network/CLI failures.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = BASE_DIR / "scripts"
CONFIG_PATH = BASE_DIR / "templates" / "workspace_config.json"

sys.path.insert(0, str(SCRIPTS_DIR))
import tracker


def load_config() -> dict[str, str]:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Missing {CONFIG_PATH}. Run `python3 scripts/setup.py` and populate your Google Drive/Sheet IDs."
        )
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def run_cmd(cmd: list[str], retries: int = 3, backoff_s: float = 2.0) -> str:
    """Run a CLI command with automatic retries and exponential backoff on transient failures."""
    last_err: subprocess.CalledProcessError | None = None
    for attempt in range(1, retries + 1):
        try:
            res = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            return res.stdout.strip()
        except subprocess.CalledProcessError as exc:
            last_err = exc
            if attempt < retries:
                wait = backoff_s * (2 ** (attempt - 1))
                err_msg = (exc.stderr or exc.stdout or "").strip().splitlines()[-1:] or ["unknown error"]
                print(
                    f"[RETRY {attempt}/{retries}] {cmd[0]} failed ({err_msg[0][:120]}). Retrying in {wait:.1f}s...",
                    file=sys.stderr,
                )
                time.sleep(wait)
    assert last_err is not None
    raise RuntimeError(
        f"Command failed after {retries} attempts: {' '.join(cmd)}\nstderr: {(last_err.stderr or '').strip()}"
    ) from last_err


def upload_to_drive(local_path: Path, parent_folder_id: str) -> tuple[str, str]:
    """Upload a local file to Google Drive and return (file_id, view_url)."""
    out = run_cmd(["gdrive", "mutate", "upload", str(local_path), "--parent", parent_folder_id])
    m = re.search(r"\(ID:\s*([A-Za-z0-9_-]+)\)", out)
    if not m:
        try:
            data = json.loads(out)
            fid = data.get("id") or data.get("file", {}).get("id", "")
        except Exception:
            fid = ""
    else:
        fid = m.group(1)
    if not fid:
        raise RuntimeError(f"Could not parse Drive file ID from output: {out}")
    url = f"https://drive.google.com/file/d/{fid}/view"
    return fid, url


def _normalize_url(url: str | None) -> str:
    return (url or "").strip().rstrip("/").lower()


def _normalize_pair(company: str | None, role: str | None) -> tuple[str, str]:
    return ((company or "").strip().lower(), (role or "").strip().lower())


def load_existing_sheet_keys(sheet_id: str, tab: str = "Applications") -> tuple[set[str], set[tuple[str, str]], int]:
    """Read existing rows from the live Google Sheet for deduplication."""
    out = run_cmd(["gsheets", "readonly", "read", sheet_id, f"{tab}!A1:Q1000", "--json"])
    rows: list[list[Any]] = []
    try:
        parsed = json.loads(out)
        if isinstance(parsed, dict):
            rows = parsed.get("values", [])
        elif isinstance(parsed, list):
            rows = parsed
    except Exception:
        rows = []

    urls: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    for r in rows[1:]:
        company = str(r[1]) if len(r) > 1 else ""
        role = str(r[2]) if len(r) > 2 else ""
        url = str(r[10]) if len(r) > 10 else ""
        if _normalize_url(url):
            urls.add(_normalize_url(url))
        pair = _normalize_pair(company, role)
        if any(pair):
            pairs.add(pair)
    return urls, pairs, len(rows)


def append_jobs_to_sheet(jobs: list[dict[str, Any]]) -> dict[str, int]:
    """Deduplicate against live Google Sheet and append only new rows."""
    cfg = load_config()
    sheet_id = cfg["google_sheet_id"]
    tab = cfg.get("google_sheet_tab", "Applications")
    headers = tracker.get_headers()

    existing_urls, existing_pairs, row_count = load_existing_sheet_keys(sheet_id, tab)

    if row_count == 0:
        header_json = json.dumps([headers])
        run_cmd(["gsheets", "mutate", "write", sheet_id, f"{tab}!A1:Q1", header_json])
        run_cmd(["gsheets", "mutate", "freeze", sheet_id, "--rows", "1", "--sheet-id", "0"])
        run_cmd(
            [
                "gsheets",
                "mutate",
                "format",
                sheet_id,
                "--sheet-id",
                "0",
                "--start-row",
                "0",
                "--end-row",
                "1",
                "--start-col",
                "0",
                "--end-col",
                "17",
                "--bold",
                "--bg-color",
                "#1F3864",
                "--fg-color",
                "#FFFFFF",
            ]
        )
        row_count = 1

    rows_to_write: list[list[Any]] = []
    skipped = 0
    for job in jobs:
        norm_url = _normalize_url(job.get("Job URL", ""))
        pair = _normalize_pair(job.get("Company", ""), job.get("Role Title", ""))
        if (norm_url and norm_url in existing_urls) or (any(pair) and pair in existing_pairs):
            skipped += 1
            continue
        rows_to_write.append([str(job.get(h, "")) for h in headers])
        if norm_url:
            existing_urls.add(norm_url)
        if any(pair):
            existing_pairs.add(pair)

    if rows_to_write:
        start_row = row_count + 1
        end_row = start_row + len(rows_to_write) - 1
        run_cmd(
            [
                "gsheets",
                "mutate",
                "write",
                sheet_id,
                f"{tab}!A{start_row}:Q{end_row}",
                json.dumps(rows_to_write),
            ]
        )
        run_cmd(["gsheets", "mutate", "autosize", sheet_id, "--sheet-id", "0"])

    return {"added": len(rows_to_write), "skipped_duplicates": skipped}


def main() -> None:
    parser = argparse.ArgumentParser(description="Google Drive & Sheets sync with 3x auto-retry")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_up = sub.add_parser("upload", help="Upload a file to your configured Drive Applications folder")
    p_up.add_argument("file", type=Path)

    p_app = sub.add_parser("append", help="Append deduplicated job rows JSON to your live Google Sheet")
    p_app.add_argument("jobs_json", type=Path)

    args = parser.parse_args()
    if args.cmd == "upload":
        cfg = load_config()
        fid, url = upload_to_drive(args.file, cfg["drive_applications_folder_id"])
        print(json.dumps({"file_id": fid, "url": url}))
    elif args.cmd == "append":
        payload = json.loads(args.jobs_json.read_text(encoding="utf-8"))
        print(json.dumps(append_jobs_to_sheet(payload)))


if __name__ == "__main__":
    main()
