#!/usr/bin/env python3
"""
Reusable Blood Browser scraper & live-verification engine for the job search pipeline.

Capabilities:
- Batch-fetches JS-rendered direct company/ATS pages via `blood-browser markdown` and `blood-browser links`.
- Verifies live status (active Apply button vs. expired/closed/talent-pool notices).
- Extracts quick filter signals (remote/hybrid/on-site, hours/week, English vs. C1/C2 German requirement).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

BLOOD_BIN = shutil.which("blood-browser") or str(Path.home() / ".local" / "bin" / "blood-browser")

CLOSED_PATTERNS = [
    r"no longer available",
    r"no longer accepting applications",
    r"position (?:has been )?filled",
    r"vacancy has now expired",
    r"job has expired",
    r"keine offene stelle zu besetzen",
    r"stelle ist nicht mehr verfügbar",
]

APPLY_PATTERNS = [
    r"\bapply\b",
    r"\bapply now\b",
    r"apply for this job",
    r"i['’]m interested",
    r"jetzt bewerben",
    r"\bbewerben\b",
    r"submit application",
]

NATIVE_GERMAN_PATTERNS = [
    r"muttersprach",
    r"native[- ]level german",
    r"german\s*\(c2\)",
    r"deutsch\s*\(?(?:mindestens\s*)?c[12]",
    r"c2\s*(?:/|oder)?\s*muttersprach",
    r"verhandlungssicheres deutsch",
]

ENGLISH_FRIENDLY_PATTERNS = [
    r"german is a plus",
    r"german is not required",
    r"german is a bonus",
    r"additional european language is a plus",
    r"please apply (?:online )?in english",
    r"english as (?:our )?(?:company|working) language",
    r"fluent in english",
    r"very good english",
]


def run_blood(cmd: str, url: str, timeout: int = 25) -> dict[str, Any]:
    t0 = time.time()
    try:
        proc = subprocess.run(
            [BLOOD_BIN, cmd, url],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        elapsed = round(time.time() - t0, 2)
        return {
            "ok": proc.returncode == 0 and len(proc.stdout.strip()) > 0,
            "returncode": proc.returncode,
            "elapsed_s": elapsed,
            "stdout": proc.stdout,
            "stderr": proc.stderr.strip(),
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "returncode": -1,
            "elapsed_s": round(time.time() - t0, 2),
            "stdout": "",
            "stderr": f"timeout after {timeout}s",
        }
    except Exception as exc:
        return {
            "ok": False,
            "returncode": -2,
            "elapsed_s": round(time.time() - t0, 2),
            "stdout": "",
            "stderr": str(exc),
        }


def inspect_job_url(url: str, timeout: int = 25) -> dict[str, Any]:
    res = run_blood("markdown", url, timeout=timeout)
    text = res["stdout"]
    low = text.lower()

    is_closed = any(re.search(p, low) for p in CLOSED_PATTERNS)
    has_apply = any(re.search(p, low) for p in APPLY_PATTERNS)
    requires_native_de = any(re.search(p, low) for p in NATIVE_GERMAN_PATTERNS)
    english_friendly = any(re.search(p, low) for p in ENGLISH_FRIENDLY_PATTERNS)
    mentions_remote = bool(re.search(r"\b(remote|homeoffice|home office|mobiles arbeiten)\b", low))

    hours_match = re.findall(
        r"\b(?:1[0-9]|20)\s*(?:[-–tobis]+\s*(?:1[5-9]|20))?\s*(?:h|hours|stunden|std\.?)\s*(?:/|per|pro)?\s*(?:week|woche|wk)?\b",
        low,
    )
    hours_sample = sorted(set(h.strip() for h in hours_match))[:4]
    emp_types = sorted(
        set(
            re.findall(
                r"\b(full[- ]time|part[- ]time|working student|werkstudent|internship|contract|hybrid|remote)\b",
                low,
            )
        )
    )

    title_line = ""
    for line in text.splitlines():
        s = line.strip().lstrip("#").strip()
        if s and not s.startswith("![") and not s.startswith("[![") and len(s) > 8:
            title_line = s[:120]
            break

    return {
        "url": url,
        "ok": res["ok"],
        "elapsed_s": res["elapsed_s"],
        "chars": len(text),
        "live": bool(res["ok"] and has_apply and not is_closed),
        "is_closed": is_closed,
        "has_apply": has_apply,
        "mentions_remote": mentions_remote,
        "english_friendly": english_friendly,
        "requires_native_de": requires_native_de,
        "employment_type_hints": emp_types,
        "hours_hints": hours_sample,
        "title_hint": title_line,
        "error": res["stderr"][:140] if not res["ok"] else "",
        "markdown": text,
    }


def fetch_links(url: str, filter_regex: str | None = None, timeout: int = 25) -> dict[str, Any]:
    res = run_blood("links", url, timeout=timeout)
    links = [ln.strip() for ln in res["stdout"].splitlines() if ln.strip().startswith("http")]
    if filter_regex:
        rx = re.compile(filter_regex, re.I)
        links = [u for u in links if rx.search(u)]
    deduped = list(dict.fromkeys(links))
    return {
        "url": url,
        "ok": res["ok"],
        "elapsed_s": res["elapsed_s"],
        "count": len(deduped),
        "links": deduped,
        "error": res["stderr"][:140] if not res["ok"] else "",
    }


def batch_inspect(urls: list[str], workers: int = 4, timeout: int = 25) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(inspect_job_url, u, timeout) for u in urls]
        for fut in futs:
            results.append(fut.result())
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Blood Browser ATS job scraper & live verifier")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect one or more job URLs")
    p_ins.add_argument("urls", nargs="+")
    p_ins.add_argument("--workers", type=int, default=4)
    p_ins.add_argument("--save-dir", type=str, default="")
    p_ins.add_argument("--print-md", action="store_true")

    p_lnk = sub.add_parser("links", help="Extract links from a career portal")
    p_lnk.add_argument("url")
    p_lnk.add_argument("--filter", type=str, default="")

    args = parser.parse_args()

    if args.mode == "links":
        out = fetch_links(args.url, args.filter or None)
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return

    res = batch_inspect(args.urls, workers=args.workers)
    if args.save_dir:
        sdir = Path(args.save_dir)
        sdir.mkdir(parents=True, exist_ok=True)
        for idx, item in enumerate(res, 1):
            (sdir / f"job_{idx}.md").write_text(item["markdown"], encoding="utf-8")

    summary = []
    for item in res:
        s = {k: v for k, v in item.items() if k != "markdown"}
        summary.append(s)
        if args.print_md:
            print(f"\n===== {item['url']} =====\n{item['markdown'][:3500]}\n")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
