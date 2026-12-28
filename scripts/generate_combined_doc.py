#!/usr/bin/env python3
"""
Copy-paste-friendly combined Word (.docx) generator for the job search pipeline.
Outputs ONE single .docx per qualifying role (Match Score >= 7) containing:
  - Section 1: Tailored CV (Dynamic: Summary, Education, Professional Experience, Skills; Static: Projects & Additional Info)
  - Page Break
  - Section 2: Tailored Cover Letter
Designed specifically for clean copy-pasting into your own Canva templates (no complex tables).
Static projects and additional info are loaded from templates/candidate_config.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

BASE_DIR = Path(__file__).resolve().parent.parent
CANDIDATE_CONFIG_PATH = BASE_DIR / "templates" / "candidate_config.json"
CANDIDATE_CONFIG_EXAMPLE_PATH = BASE_DIR / "templates" / "candidate_config.example.json"


def load_candidate_config() -> dict[str, Any]:
    for path in (CANDIDATE_CONFIG_PATH, CANDIDATE_CONFIG_EXAMPLE_PATH):
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _set_bottom_border(paragraph, color: str = "1F3864", size: str = "8") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), "3")
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _add_banner(doc: Document, title: str, subtitle: str | None = None) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(title)
    r.bold = True
    r.font.name = "Calibri"
    r.font.size = Pt(14)
    r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
    if subtitle:
        p2 = doc.add_paragraph()
        p2.paragraph_format.space_before = Pt(0)
        p2.paragraph_format.space_after = Pt(6)
        r2 = p2.add_run(subtitle)
        r2.italic = True
        r2.font.name = "Calibri"
        r2.font.size = Pt(9.5)
        r2.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        _set_bottom_border(p2, color="1F3864", size="10")
    else:
        _set_bottom_border(p, color="1F3864", size="10")


def _add_heading(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(text.upper())
    r.bold = True
    r.font.name = "Calibri"
    r.font.size = Pt(10.5)
    r.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
    _set_bottom_border(p, color="BFBFBF", size="4")


def _add_bullet(doc: Document, text: str, bold_prefix: str | None = None) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        rp = p.add_run(bold_prefix)
        rp.bold = True
        rp.font.name = "Calibri"
        rp.font.size = Pt(10)
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(10)
    r.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)


def build_combined_docx(data: dict[str, Any], out_path: Path) -> Path:
    """
    Build a single copy-paste-friendly .docx containing both the tailored CV and Cover Letter.
    Static projects and additional info are loaded from templates/candidate_config.json.
    """
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Mm(210)
    sec.page_height = Mm(297)
    sec.top_margin = Mm(15)
    sec.bottom_margin = Mm(15)
    sec.left_margin = Mm(18)
    sec.right_margin = Mm(18)

    lang = data.get("lang", "en").lower()
    is_de = lang == "de"

    cfg = load_candidate_config()
    cv = data["cv"]
    cl = data["cover_letter"]
    meta = data.get("meta", {})

    # ================= PART 1: TAILORED CV =================
    _add_banner(
        doc,
        f"PART 1: TAILORED CV — {meta.get('company', '')} ({meta.get('role', '')})",
        f"Copy-paste sections directly into your Canva CV template | Match Score: {meta.get('score', '')}/10 | URL: {meta.get('url', '')}",
    )

    # Summary (Dynamic)
    _add_heading(doc, "PROFIL (Dynamisch)" if is_de else "SUMMARY (Tailored)")
    ps = doc.add_paragraph()
    ps.paragraph_format.space_before = Pt(0)
    ps.paragraph_format.space_after = Pt(4)
    ps.paragraph_format.line_spacing = 1.2
    rs = ps.add_run(cv["summary"])
    rs.font.name = "Calibri"
    rs.font.size = Pt(10)

    # Education (Dynamic)
    _add_heading(doc, "AUSBILDUNG (Dynamisch)" if is_de else "EDUCATION (Tailored)")
    for edu in cv["education"]:
        pe = doc.add_paragraph()
        pe.paragraph_format.space_before = Pt(2)
        pe.paragraph_format.space_after = Pt(1)
        rt = pe.add_run(f"{edu['title']}   |   {edu['date']}")
        rt.bold = True
        rt.font.name = "Calibri"
        rt.font.size = Pt(10)
        psub = doc.add_paragraph()
        psub.paragraph_format.space_before = Pt(0)
        psub.paragraph_format.space_after = Pt(2)
        rsub = psub.add_run(edu["subtitle"])
        rsub.italic = True
        rsub.font.name = "Calibri"
        rsub.font.size = Pt(9.5)
        for b in edu["bullets"]:
            _add_bullet(doc, b)

    # Professional Experience (Dynamic)
    _add_heading(doc, "BERUFSERFAHRUNG (Dynamisch)" if is_de else "PROFESSIONAL EXPERIENCE (Tailored)")
    for exp in cv["experience"]:
        px = doc.add_paragraph()
        px.paragraph_format.space_before = Pt(4)
        px.paragraph_format.space_after = Pt(2)
        rx = px.add_run(f"{exp['title']}   |   {exp['date']}")
        rx.bold = True
        rx.font.name = "Calibri"
        rx.font.size = Pt(10)
        for b in exp["bullets"]:
            _add_bullet(doc, b)

    # Projects (STATIC — loaded from candidate_config.json, never altered per job)
    static_projects = cfg.get("static_projects", {}).get(lang) or cv.get("projects", [])
    if static_projects:
        _add_heading(doc, "PROJEKTE (Statisch — unverändert)" if is_de else "PROJECTS (Static — Unchanged)")
        for proj in static_projects:
            pp = doc.add_paragraph()
            pp.paragraph_format.space_before = Pt(3)
            pp.paragraph_format.space_after = Pt(1)
            rp = pp.add_run(proj["title"])
            rp.bold = True
            rp.font.name = "Calibri"
            rp.font.size = Pt(10)
            pr = doc.add_paragraph()
            pr.paragraph_format.space_before = Pt(0)
            pr.paragraph_format.space_after = Pt(2)
            rr = pr.add_run(proj["role"])
            rr.italic = True
            rr.font.name = "Calibri"
            rr.font.size = Pt(9.5)
            for b in proj["bullets"]:
                _add_bullet(doc, b)

    # Skills (Dynamic)
    _add_heading(doc, "KOMPETENZEN (Dynamisch)" if is_de else "SKILLS (Tailored)")
    for s in cv["skills"]:
        _add_bullet(doc, s)

    # Additional Info (Static — loaded from candidate_config.json)
    additional_info = cv.get("additional_info") or cfg.get("additional_info", {}).get(lang, [])
    if additional_info:
        _add_heading(doc, "WEITERE INFORMATIONEN (Statisch)" if is_de else "ADDITIONAL INFORMATION (Static)")
        for item in additional_info:
            _add_bullet(doc, item["value"], bold_prefix=f"{item['label']}: ")

    # ================= PAGE BREAK =================
    doc.add_page_break()

    # ================= PART 2: TAILORED COVER LETTER =================
    _add_banner(
        doc,
        f"PART 2: TAILORED COVER LETTER — {meta.get('company', '')} ({meta.get('role', '')})",
        "Copy-paste directly into your Canva Cover Letter template",
    )

    p_date = doc.add_paragraph()
    p_date.paragraph_format.space_before = Pt(4)
    p_date.paragraph_format.space_after = Pt(4)
    rd = p_date.add_run(f"Date: {cl['date']}" if not is_de else f"Datum: {cl['date']}")
    rd.bold = True
    rd.font.name = "Calibri"
    rd.font.size = Pt(10)

    for line in cl["recipient_lines"]:
        pr = doc.add_paragraph()
        pr.paragraph_format.space_before = Pt(0)
        pr.paragraph_format.space_after = Pt(1)
        rr = pr.add_run(line)
        rr.font.name = "Calibri"
        rr.font.size = Pt(10)

    p_subj = doc.add_paragraph()
    p_subj.paragraph_format.space_before = Pt(8)
    p_subj.paragraph_format.space_after = Pt(8)
    rsubj = p_subj.add_run(cl["subject"])
    rsubj.bold = True
    rsubj.font.name = "Calibri"
    rsubj.font.size = Pt(10.5)

    p_sal = doc.add_paragraph()
    p_sal.paragraph_format.space_before = Pt(0)
    p_sal.paragraph_format.space_after = Pt(8)
    rsal = p_sal.add_run(cl["salutation"])
    rsal.font.name = "Calibri"
    rsal.font.size = Pt(10)

    for para in cl["paragraphs"]:
        pb = doc.add_paragraph()
        pb.paragraph_format.space_before = Pt(0)
        pb.paragraph_format.space_after = Pt(8)
        pb.paragraph_format.line_spacing = 1.25
        rb = pb.add_run(para)
        rb.font.name = "Calibri"
        rb.font.size = Pt(10)
        rb.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)

    for idx, line in enumerate(cl["signoff_lines"]):
        psg = doc.add_paragraph()
        psg.paragraph_format.space_before = Pt(6 if idx == 0 else 0)
        psg.paragraph_format.space_after = Pt(1)
        rsg = psg.add_run(line)
        rsg.font.name = "Calibri"
        rsg.font.size = Pt(10)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    return out_path


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: generate_combined_doc.py <data.json> <output.docx>", file=sys.stderr)
        sys.exit(1)
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = build_combined_docx(data, Path(sys.argv[2]))
    print(f"Generated combined copy-paste DOCX: {out}")


if __name__ == "__main__":
    main()
