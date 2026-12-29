#!/usr/bin/env python3
"""
One-command workspace bootstrapper for ai-job-search-workflow.
- Copies templates/*.example.* to active local (gitignored) config files if missing.
- Initializes an empty local job_tracker.xlsx.
- Automatically installs Blood Browser (for fast parallel live ATS verification) if not already installed.
- Checks availability of optional Google Workspace CLIs (gmail, gdrive, gsheets).
"""

from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
SCRIPTS_DIR = BASE_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import tracker

EXAMPLE_PAIRS = [
    ("candidate_profile.example.md", "candidate_profile.md"),
    ("candidate_config.example.json", "candidate_config.json"),
    ("workspace_config.example.json", "workspace_config.json"),
    ("search_queries.example.json", "search_queries.json"),
    ("target_employers.example.json", "target_employers.json"),
]

BLOOD_INSTALL_URL = "https://raw.githubusercontent.com/context-dot-dev/blood-browser/main/install.sh"


def find_blood_browser() -> str | None:
    found = shutil.which("blood-browser")
    if found:
        return found
    local_bin = Path.home() / ".local" / "bin" / "blood-browser"
    if local_bin.exists():
        return str(local_bin)
    return None


def ensure_blood_browser(skip: bool = False) -> str | None:
    existing = find_blood_browser()
    if existing:
        print(f"[READY]  Blood Browser already installed: {existing}")
        return existing
    if skip:
        print("[SKIP]   Blood Browser auto-install skipped (--skip-blood-browser)")
        return None

    system = platform.system().lower()
    if system not in {"linux", "darwin"}:
        print(
            "[WARN]   Automatic Blood Browser install supports Linux (x64/arm64) and macOS (Apple Silicon). "
            "On Windows, use WSL or Docker: `docker run --rm ghcr.io/context-dot-dev/blood-browser`."
        )
        return None

    print("[INSTALL] Installing Blood Browser (context-dot-dev/blood-browser)...")
    try:
        subprocess.run(
            ["sh", "-c", f"curl -fsSL {BLOOD_INSTALL_URL} | sh"],
            check=True,
        )
        installed = find_blood_browser()
        if installed:
            print(f"[READY]  Blood Browser installed: {installed}")
        else:
            print("[WARN]   Blood Browser installer finished, but binary was not found on PATH or ~/.local/bin.")
        return installed
    except Exception as exc:
        print(f"[WARN]   Could not auto-install Blood Browser ({exc}). You can retry manually or use browser fallback.")
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap ai-job-search-workflow workspace")
    parser.add_argument(
        "--skip-blood-browser",
        action="store_true",
        help="Skip automatic Blood Browser installation",
    )
    args = parser.parse_args()

    print(f"Bootstrapping workspace in: {BASE_DIR}\n")

    for src_name, dst_name in EXAMPLE_PAIRS:
        src = TEMPLATES_DIR / src_name
        dst = TEMPLATES_DIR / dst_name
        if dst.exists():
            print(f"[KEEP]   templates/{dst_name} (already exists)")
        elif src.exists():
            shutil.copy2(src, dst)
            print(f"[CREATE] templates/{dst_name} (copied from {src_name})")
        else:
            print(f"[WARN]   Missing example file: {src}")

    tracker_path = tracker.init_tracker()
    print(f"[READY]  Local Excel tracker: {tracker_path}")

    ensure_blood_browser(skip=args.skip_blood_browser)

    print("\nRequired Google Workspace CLI check (Gmail + Google Drive + Google Sheets):")
    missing_clis: list[str] = []
    for binary in ["gmail", "gdrive", "gsheets"]:
        found = shutil.which(binary)
        if found:
            print(f"  - {binary:10s}: OK ({found})")
        else:
            missing_clis.append(binary)
            print(f"  - {binary:10s}: [MISSING] Connect Google Workspace plugin/CLI before running updates")

    ws_cfg_path = TEMPLATES_DIR / "workspace_config.json"
    ws_ready = ws_cfg_path.exists() and "YOUR_GOOGLE_SHEET_ID" not in ws_cfg_path.read_text(encoding="utf-8")
    print(f"\nGoogle Workspace config (`templates/workspace_config.json`): {'READY' if ws_ready else 'NEEDS IDs (agent will auto-create Drive folders + Google Sheet on first run)'}")

    print("\nNext steps:")
    if missing_clis:
        print(f"  1. Connect missing Google Workspace CLIs/plugins: {', '.join(missing_clis)}.")
        print("  2. Upload your Base CV into templates/ (or attach it directly to your AI agent).")
    else:
        print("  1. Upload your Base CV into templates/ (or attach it directly to your AI agent).")
    print("  2. Open in Antigravity, Claude Code, or Codex — the agent will auto-create your Drive folders & live Google Sheet and configure your profile.")


if __name__ == "__main__":
    main()
