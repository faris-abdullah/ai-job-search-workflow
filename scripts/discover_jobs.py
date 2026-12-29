#!/usr/bin/env python3
"""
High-volume, pre-deduplicated job discovery helper.
1. Rotates cleanly through `templates/search_queries.json` (saving cursor in `templates/discovery_state.json`)
   so consecutive runs never repeat the same top-5 Google results.
2. Optionally polls public ATS JSON APIs (`templates/target_employers.json`: SmartRecruiters, Greenhouse,
   Lever, Arbeitnow) in parallel for 100% live direct-company postings.
3. Pre-deduplicates candidate URLs & (Company, Role) pairs against the live Google Sheet or local
   `job_tracker.xlsx` BEFORE any page scraping or browsing.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
SCRIPTS_DIR = BASE_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import sync_google_workspace as gsync
import tracker

QUERIES_PATH = TEMPLATES_DIR / "search_queries.json"
QUERIES_EXAMPLE_PATH = TEMPLATES_DIR / "search_queries.example.json"
EMPLOYERS_PATH = TEMPLATES_DIR / "target_employers.json"
EMPLOYERS_EXAMPLE_PATH = TEMPLATES_DIR / "target_employers.example.json"
STATE_PATH = TEMPLATES_DIR / "discovery_state.json"


def _load_json(primary: Path, fallback: Path) -> dict[str, Any]:
    for p in (primary, fallback):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return {}


def _load_existing_keys(dedup: str) -> tuple[set[str], set[tuple[str, str]]]:
    if dedup == "none":
        return set(), set()
    if dedup == "sheet":
        cfg = gsync.load_config()
        urls, pairs, _ = gsync.load_existing_sheet_keys(cfg["google_sheet_id"], cfg.get("google_sheet_tab", "Applications"))
        return urls, pairs
    return tracker.load_existing_keys()


def get_next_rotated_queries(count: int = 8, advance: bool = True) -> dict[str, Any]:
    bank = _load_json(QUERIES_PATH, QUERIES_EXAMPLE_PATH)
    queries = bank.get("queries", [])
    if not queries:
        return {"cursor_start": 0, "cursor_next": 0, "total_bank": 0, "queries": []}

    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {}
    cursor = int(state.get("query_cursor", 0)) % len(queries)

    selected: list[dict[str, Any]] = []
    for i in range(min(count, len(queries))):
        selected.append(queries[(cursor + i) % len(queries)])

    next_cursor = (cursor + len(selected)) % len(queries)
    if advance:
        state["query_cursor"] = next_cursor
        STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")

    return {
        "cursor_start": cursor,
        "cursor_next": next_cursor,
        "total_bank": len(queries),
        "queries": selected,
    }


def _http_get_json(url: str, timeout: int = 12) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "ai-job-search-workflow/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _matches_filters(title: str, location: str, cfg: dict[str, Any]) -> bool:
    t_low = title.lower()
    l_low = location.lower()

    role_kws = [k.lower() for k in cfg.get("role_keywords", [])]
    if role_kws and not any(k in t_low for k in role_kws):
        return False

    excl_kws = [k.lower() for k in cfg.get("exclude_title_keywords", [])]
    if any(k in t_low for k in excl_kws):
        return False

    biz_kws = [k.lower() for k in cfg.get("business_keywords", [])]
    if biz_kws and not any(k in t_low for k in biz_kws):
        return False

    loc_kws = [k.lower() for k in cfg.get("location_keywords", [])]
    if loc_kws and not any(k in l_low or k in t_low for k in loc_kws):
        return False

    return True


def _poll_smartrecruiters(entry: dict[str, str], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    slug = entry["slug"]
    url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100"
    data = _http_get_json(url)
    out: list[dict[str, Any]] = []
    for item in data.get("content", []):
        title = item.get("name", "")
        loc_obj = item.get("location") or {}
        loc = f"{loc_obj.get('city', '')}, {loc_obj.get('country', '')}".strip(", ")
        if loc_obj.get("remote"):
            loc = f"{loc} (Remote)".strip()
        if not _matches_filters(title, loc, cfg):
            continue
        pid = item.get("id", "")
        job_url = f"https://jobs.smartrecruiters.com/{slug}/{pid}"
        out.append({"company": entry["company"], "tier": entry["tier"], "title": title, "location": loc, "url": job_url, "ats": "SmartRecruiters"})
    return out


def _poll_greenhouse(entry: dict[str, str], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    slug = entry["slug"]
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
    data = _http_get_json(url)
    out: list[dict[str, Any]] = []
    for item in data.get("jobs", []):
        title = item.get("title", "")
        loc = (item.get("location") or {}).get("name", "")
        if not _matches_filters(title, loc, cfg):
            continue
        out.append({"company": entry["company"], "tier": entry["tier"], "title": title, "location": loc, "url": item.get("absolute_url", ""), "ats": "Greenhouse"})
    return out


def _poll_lever(entry: dict[str, str], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    slug = entry["slug"]
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    data = _http_get_json(url)
    out: list[dict[str, Any]] = []
    for item in data if isinstance(data, list) else []:
        title = item.get("text", "")
        loc = (item.get("categories") or {}).get("location", "")
        if not _matches_filters(title, loc, cfg):
            continue
        out.append({"company": entry["company"], "tier": entry["tier"], "title": title, "location": loc, "url": item.get("hostedUrl", ""), "ats": "Lever"})
    return out


def _poll_arbeitnow(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    url = "https://www.arbeitnow.com/api/job-board-api"
    data = _http_get_json(url)
    out: list[dict[str, Any]] = []
    for item in data.get("data", []):
        title = item.get("title", "")
        loc = item.get("location", "")
        if item.get("remote"):
            loc = f"{loc} (Remote)".strip()
        if not _matches_filters(title, loc, cfg):
            continue
        out.append({"company": item.get("company_name", ""), "tier": "Startup", "title": title, "location": loc, "url": item.get("url", ""), "ats": "Arbeitnow"})
    return out


def poll_public_ats(dedup: str = "local", workers: int = 8) -> dict[str, Any]:
    cfg = _load_json(EMPLOYERS_PATH, EMPLOYERS_EXAMPLE_PATH)
    existing_urls, existing_pairs = _load_existing_keys(dedup)

    tasks: list[tuple[str, Any, tuple[Any, ...]]] = []
    for e in cfg.get("smartrecruiters", []):
        tasks.append((f"SmartRecruiters:{e['slug']}", _poll_smartrecruiters, (e, cfg)))
    for e in cfg.get("greenhouse", []):
        tasks.append((f"Greenhouse:{e['slug']}", _poll_greenhouse, (e, cfg)))
    for e in cfg.get("lever", []):
        tasks.append((f"Lever:{e['slug']}", _poll_lever, (e, cfg)))
    if cfg.get("arbeitnow_enabled"):
        tasks.append(("Arbeitnow", _poll_arbeitnow, (cfg,)))

    raw_found: list[dict[str, Any]] = []
    errors: list[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        fut_map = {ex.submit(fn, *args): label for label, fn, args in tasks}
        for fut in concurrent.futures.as_completed(fut_map):
            label = fut_map[fut]
            try:
                raw_found.extend(fut.result())
            except Exception as exc:
                errors.append(f"{label}: {str(exc)[:100]}")

    fresh: list[dict[str, Any]] = []
    skipped = 0
    seen_urls: set[str] = set()
    for item in raw_found:
        u_norm = item["url"].strip().rstrip("/").lower()
        pair = (item["company"].strip().lower(), item["title"].strip().lower())
        if u_norm in seen_urls or (u_norm and u_norm in existing_urls) or pair in existing_pairs:
            skipped += 1
            continue
        seen_urls.add(u_norm)
        fresh.append(item)

    return {
        "sources_polled": len(tasks),
        "errors_count": len(errors),
        "errors_sample": errors[:5],
        "total_matched": len(raw_found),
        "skipped_duplicates": skipped,
        "fresh_count": len(fresh),
        "fresh_candidates": fresh,
    }


def dedup_candidate_urls(urls: list[str], dedup: str = "local") -> dict[str, Any]:
    existing_urls, _ = _load_existing_keys(dedup)
    fresh: list[str] = []
    skipped: list[str] = []
    for u in urls:
        u_norm = u.strip().rstrip("/").lower()
        if u_norm in existing_urls:
            skipped.append(u)
        else:
            fresh.append(u)
    return {"fresh_count": len(fresh), "skipped_count": len(skipped), "fresh_urls": fresh, "skipped_urls": skipped}


def main() -> None:
    parser = argparse.ArgumentParser(description="High-volume pre-deduplicated job discovery engine")
    parser.add_argument("--next-queries", type=int, default=0, help="Return next N rotated direct-ATS search queries")
    parser.add_argument("--no-advance", action="store_true", help="Peek next queries without advancing rotation cursor")
    parser.add_argument("--poll-ats", action="store_true", help="Poll public ATS APIs from templates/target_employers.json")
    parser.add_argument("--dedup-urls", nargs="*", help="Filter a list of URLs against existing tracker before scraping")
    parser.add_argument("--dedup", choices=["local", "sheet", "none"], default="local")
    args = parser.parse_args()

    output: dict[str, Any] = {}
    if args.next_queries > 0:
        output["rotated_queries"] = get_next_rotated_queries(args.next_queries, advance=not args.no_advance)
    if args.poll_ats:
        output["ats_poll"] = poll_public_ats(dedup=args.dedup)
    if args.dedup_urls:
        output["url_dedup"] = dedup_candidate_urls(args.dedup_urls, dedup=args.dedup)
    if not output:
        output["rotated_queries"] = get_next_rotated_queries(8, advance=False)

    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
