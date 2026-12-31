"""Offline unit tests for the AI Job Search & Application Automation Workflow.

Tests cover:
- Multi-portal Gmail alert detection, HTML stripping, and LinkedIn block parsing
- EN + DE recruiter reply classification, company matching, and monotonic status safety
- Local Excel tracker initialization and URL / (Company, Role) deduplication
"""

from __future__ import annotations

import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import gmail_application_analyzer as analyzer
import gmail_job_alerts as alerts
import tracker


# --- 1. Multi-Portal Gmail Alerts Parser ---


@pytest.mark.parametrize(
    "sender,expected",
    [
        ("LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>", "LinkedIn"),
        ("Indeed <alert@indeed.com>", "Indeed"),
        ("Glassdoor Jobs <noreply@glassdoor.com>", "Glassdoor"),
        ("Wellfound <jobs@wellfound.com>", "Wellfound"),
        ("StepStone JobAgent <info@jobagent.stepstone.de>", "StepStone"),
        ("Workwise <alerts@workwise.io>", "Workwise"),
        ("XING Jobs <noreply@xing.com>", "Xing"),
        ("Unknown <jobs@example.org>", "Other"),
    ],
)
def test_detect_portal_all_supported_sources(sender: str, expected: str):
    assert alerts._detect_portal(sender) == expected


def test_strip_tags_removes_scripts_and_unescapes_html():
    raw = (
        "<style>.x{color:red}</style>"
        "<script>alert(1)</script>"
        "<p>Finance &amp; Operations</p><br/><div>Berlin</div>"
    )
    cleaned = alerts._strip_tags(raw)
    assert "alert(1)" not in cleaned
    assert "color:red" not in cleaned
    assert "Finance & Operations" in cleaned
    assert "Berlin" in cleaned


def test_parse_linkedin_extracts_clean_url_and_filters_noise():
    sample_email = """
    Hi Candidate,
    Your job alert for Working Student
    ----------------------------------------
    Actively recruiting
    2 company alumni
    Working Student Business Analytics (m/f/d)
    Northwind Analytics GmbH
    Munich, Bavaria, Germany (Hybrid)
    Apply with resume & profile
    View job: https://www.linkedin.com/comm/jobs/view/4123456789/?trackingId=abc123
    ----------------------------------------
    """
    jobs = alerts._parse_linkedin(sample_email, "2026-12-28")
    assert len(jobs) == 1
    job = jobs[0]
    assert job["portal"] == "LinkedIn"
    assert job["title"] == "Working Student Business Analytics (m/f/d)"
    assert job["company"] == "Northwind Analytics GmbH"
    assert job["location"] == "Munich, Bavaria, Germany (Hybrid)"
    assert job["url"] == "https://www.linkedin.com/jobs/view/4123456789/"


# --- 2. Recruiter Reply Classifier & Monotonic Status Safety ---


@pytest.mark.parametrize(
    "subject,body,expected",
    [
        ("Formal Offer — Business Analyst", "We are pleased to offer you the position.", "Offer"),
        ("Ihr Vertragsangebot", "Anbei senden wir Ihnen den Arbeitsvertrag.", "Offer"),
        ("Interview Invitation", "We would like to invite you to an interview next week.", "Interview"),
        ("Einladung zum Kennenlerngespräch", "Wir laden Sie herzlich zum Vorstellungsgespräch ein.", "Interview"),
        ("Online Assessment", "Please complete this coding challenge via our portal.", "Interview"),
        ("Update on your application", "Unfortunately, we will not be moving forward with your candidacy.", "Rejected"),
        ("Ihre Bewerbung", "Leider können wir Ihre Bewerbung nicht berücksichtigen.", "Rejected"),
        ("Application Received", "Thank you for applying to our team.", "Applied"),
        ("Eingangsbestätigung", "Vielen Dank für deine Bewerbung bei uns.", "Applied"),
        ("Weekly Tech Newsletter", "Top 5 cloud architecture articles this week.", None),
    ],
)
def test_classify_email_en_and_de(subject: str, body: str, expected: str | None):
    assert analyzer.classify_email(subject, body) == expected


def test_company_tokens_strip_legal_suffixes():
    tokens = analyzer._company_tokens("Northwind Analytics GmbH")
    assert "northwind analytics" in tokens
    assert "northwind" in tokens


def test_match_company_finds_best_tracked_row():
    tracked = [
        {"row": 2, "company": "Northwind Analytics GmbH", "role": "Working Student Finance", "status": "Applied", "notes": ""},
        {"row": 3, "company": "Contoso Cloud AG", "role": "Product Operations Intern", "status": "Applied", "notes": ""},
    ]
    matched = analyzer._match_company(
        sender="recruiting@northwind-analytics.de",
        subject="Interview Invitation — Working Student Finance",
        body="Hi, Northwind Analytics would love to schedule an interview.",
        tracked_rows=tracked,
    )
    assert matched is not None
    assert matched["row"] == 2


@pytest.mark.parametrize(
    "current_status,new_status,allowed",
    [
        ("Ready to Apply", "Applied", True),
        ("Applied", "Interview", True),
        ("Interview", "Offer", True),
        ("Interview", "Rejected", True),
        ("Interview", "Applied", False),     # Never downgrade
        ("Offer", "Interview", False),       # Never downgrade
        ("Rejected", "Applied", False),      # Never downgrade
        ("Withdrawn", "Offer", False),       # Never overwrite Withdrawn
        ("Applied", "Applied", False),       # No-op same rank
    ],
)
def test_can_advance_status_is_strictly_monotonic(current_status: str, new_status: str, allowed: bool):
    assert analyzer._can_advance_status(current_status, new_status) is allowed


# --- 3. Excel Tracker Initialization & Deduplication ---


def test_tracker_init_and_deduplication(tmp_path: Path):
    xlsx_path = tmp_path / "job_tracker.xlsx"
    tracker.init_tracker(xlsx_path)
    assert xlsx_path.exists()
    assert len(tracker.get_headers()) == 17

    batch_1 = [
        {
            "Date Found": "2026-12-28",
            "Company": "Northwind Analytics",
            "Role Title": "Working Student Finance & Ops",
            "Location": "Remote",
            "Work Mode": "Remote",
            "Match Score (1-10)": 9,
            "Job URL": "https://careers.northwind.example/jobs/101/",
            "Status": "Ready to Apply",
        }
    ]
    res1 = tracker.append_jobs(batch_1, path=xlsx_path)
    assert res1 == {"added": 1, "skipped_duplicates": 0}

    # Same URL (different case, no trailing slash) AND same (Company, Role Title) must be skipped
    batch_2 = [
        {
            "Date Found": "2026-12-29",
            "Company": "Northwind Different Name",
            "Role Title": "Different Title",
            "Job URL": "HTTPS://CAREERS.NORTHWIND.EXAMPLE/jobs/101",
            "Status": "Ready to Apply",
        },
        {
            "Date Found": "2026-12-29",
            "Company": "northwind analytics",
            "Role Title": "working student finance & ops",
            "Job URL": "https://careers.northwind.example/jobs/999",
            "Status": "Ready to Apply",
        },
        {
            "Date Found": "2026-12-29",
            "Company": "Acme Cloud",
            "Role Title": "AI Operations Working Student",
            "Job URL": "https://careers.acme.example/jobs/202",
            "Status": "Ready to Apply",
        },
    ]
    res2 = tracker.append_jobs(batch_2, path=xlsx_path)
    assert res2 == {"added": 1, "skipped_duplicates": 2}
