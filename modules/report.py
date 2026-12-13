"""
Excel shortlist report.

Builds a styled .xlsx workbook with a summary sheet, the ranked
shortlist, a skill-gap sheet, and an interview questions sheet.
"""

import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from modules.interview_prep import generate_interview_questions

INK = "0B1220"
ACCENT = "4F46E5"
HEADER_TEXT = "FFFFFF"
ZEBRA = "F3F5FB"
GREEN = "047857"
AMBER = "B45309"
RED = "B91C1C"

_thin = Side(style="thin", color="D7DCEA")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)


def _score_colour(score):
    if score >= 75:
        return GREEN
    if score >= 50:
        return AMBER
    return RED


def _style_header(sheet, row=1):
    for cell in sheet[row]:
        cell.font = Font(bold=True, color=HEADER_TEXT, size=10)
        cell.fill = PatternFill("solid", fgColor=ACCENT)
        cell.alignment = Alignment(vertical="center")
        cell.border = BORDER
    sheet.row_dimensions[row].height = 22


def _widths(sheet, widths):
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def build_excel_report(job, results, threshold=60):
    """Return the workbook bytes for a job's ranked screening results."""
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"

    job = job or {}
    results = sorted(
        results or [], key=lambda item: float(item.get("match_score") or 0), reverse=True
    )
    scores = [float(item.get("match_score") or 0) for item in results]
    shortlisted = [item for item in results if item.get("shortlisted")]

    summary["A1"] = "TalentIQ shortlist report"
    summary["A1"].font = Font(bold=True, size=16, color=INK)
    summary["A2"] = (
        f"{job.get('title') or 'Job profile'}"
        f"{' · ' + job['company'] if job.get('company') else ''}"
    )
    summary["A2"].font = Font(size=12, color=ACCENT, bold=True)
    summary["A3"] = f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    summary["A3"].font = Font(size=9, color="6B7280")

    summary["A5"] = "Requirement"
    summary["B5"] = "Value"
    _style_header(summary, 5)
    rows = [
        ("Candidates screened", len(results)),
        ("Shortlisted", len(shortlisted)),
        ("Shortlist threshold", f"{threshold}%"),
        ("Average match", f"{sum(scores) / len(scores):.1f}%" if scores else "0%"),
        ("Top score", f"{max(scores):.1f}%" if scores else "0%"),
        ("Required skills", ", ".join(job.get("required_skills") or []) or "—"),
        ("Minimum experience", f"{float(job.get('min_experience') or 0):g} yrs"),
        ("Education", job.get("education") or "—"),
    ]
    for offset, (label, value) in enumerate(rows, start=6):
        summary.cell(row=offset, column=1, value=label).font = Font(bold=True, size=10)
        summary.cell(row=offset, column=2, value=value).font = Font(size=10)
    _widths(summary, [24, 90])

    sheet = workbook.create_sheet("Shortlist")
    headers = [
        "Rank", "Candidate", "Email", "Phone", "Match %", "Verdict",
        "Shortlisted", "Experience (yrs)", "Degree", "Matched skills",
        "Missing skills",
    ]
    sheet.append(headers)
    _style_header(sheet)

    for rank, candidate in enumerate(results, start=1):
        score = float(candidate.get("match_score") or 0)
        row = [
            rank,
            candidate.get("name") or candidate.get("filename") or "Candidate",
            candidate.get("email") or "",
            candidate.get("phone") or "",
            score,
            candidate.get("recommendation") or "",
            "Yes" if candidate.get("shortlisted") else "No",
            float(candidate.get("experience_years") or 0),
            candidate.get("candidate_degree") or "",
            ", ".join(candidate.get("matched_skills") or []),
            ", ".join(candidate.get("missing_skills") or []),
        ]
        sheet.append(row)
        row_index = sheet.max_row

        for cell in sheet[row_index]:
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=cell.column >= 10)
            cell.font = Font(size=10)
            if row_index % 2 == 0:
                cell.fill = PatternFill("solid", fgColor=ZEBRA)

        score_cell = sheet.cell(row=row_index, column=5)
        score_cell.font = Font(size=10, bold=True, color=_score_colour(score))
        score_cell.number_format = "0.0"
        sheet.cell(row=row_index, column=1).alignment = Alignment(horizontal="center")

    sheet.freeze_panes = "A2"
    _widths(sheet, [6, 24, 28, 16, 9, 14, 11, 16, 20, 42, 42])

    gaps = {}
    for candidate in results:
        for skill in candidate.get("missing_skills") or []:
            gaps[skill] = gaps.get(skill, 0) + 1

    gaps_sheet = workbook.create_sheet("Skill gaps")
    gaps_sheet.append(["Missing skill", "Candidates missing it"])
    _style_header(gaps_sheet)
    for skill, count in sorted(gaps.items(), key=lambda item: item[1], reverse=True):
        gaps_sheet.append([skill, count])
        for cell in gaps_sheet[gaps_sheet.max_row]:
            cell.border = BORDER
            cell.font = Font(size=10)
    _widths(gaps_sheet, [48, 22])
    gaps_sheet.freeze_panes = "A2"

    q_sheet = workbook.create_sheet("Interview Questions")
    q_sheet.append(["Rank", "Candidate", "Focus Area", "Topic", "Suggested Interview Question"])
    _style_header(q_sheet)

    for rank, candidate in enumerate(results, start=1):
        cand_name = candidate.get("name") or candidate.get("filename") or "Candidate"
        questions = candidate.get("interview_questions") or generate_interview_questions(
            candidate, job_title=job.get("title") or ""
        )
        for item in questions:
            q_sheet.append([
                rank,
                cand_name,
                item.get("type") or "",
                item.get("topic") or "",
                item.get("question") or "",
            ])
            row_idx = q_sheet.max_row
            for cell in q_sheet[row_idx]:
                cell.border = BORDER
                cell.font = Font(size=10)
                cell.alignment = Alignment(vertical="top", wrap_text=cell.column == 5)
                if rank % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor=ZEBRA)

    q_sheet.freeze_panes = "A2"
    _widths(q_sheet, [6, 24, 22, 20, 75])

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()