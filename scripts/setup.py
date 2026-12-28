#!/usr/bin/env python3
"""
One-command workspace bootstrapper for ai-job-search-workflow.
- Copies templates/*.example.* to active local (gitignored) config files if missing.
- Initializes an empty local job_tracker.xlsx.
- Checks availability of optional CLIs (blood-browser, gmail, gdrive, gsheets).
"""

from __future__ import annotations

import shutil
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
]


def main() -> None:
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

    print("\nOptional CLI availability:")
    for binary in ["blood-browser", "gmail", "gdrive", "gsheets"]:
        found = shutil.which(binary)
        if not found and binary == "blood-browser":
            local_bin = Path.home() / ".local" / "bin" / "blood-browser"
            if local_bin.exists():
                found = str(local_bin)
        status = f"OK ({found})" if found else "Not installed (optional)"
        print(f"  - {binary:14s}: {status}")

    print("\nNext steps:")
    print("  1. Edit templates/candidate_profile.md with your real profile & hard filters.")
    print("  2. Edit templates/candidate_config.json with your static projects & skills.")
    print("  3. (Optional) Add your Google Drive/Sheet IDs to templates/workspace_config.json.")
    print("  4. Run `python3 scripts/run_batch_example.py` to test doc generation & deduplication.")


if __name__ == "__main__":
    main()
