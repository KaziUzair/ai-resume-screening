"""
Job description autofill.

Pulls a title, company, required skills, minimum experience and the
education requirement out of pasted job-description text.
"""

import re

from modules.skills import extract_skills

_TITLE_RE = re.compile(
    r"^\s*(?:job\s*title|position|role)\s*[:\-]\s*(.+)$", re.IGNORECASE | re.MULTILINE
)
_COMPANY_RE = re.compile(
    r"^\s*(?:company|organisation|organization|employer)\s*[:\-]\s*(.+)$",
    re.IGNORECASE | re.MULTILINE,
)

_EXPERIENCE_PATTERNS = [
    r"(\d+(?:\.\d+)?)\s*\+?\s*(?:-|–|to)\s*\d+(?:\.\d+)?\s*(?:years?|yrs?)",
    r"(?:minimum|min\.?|at least|over|more than)\s*(?:of\s*)?(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
    r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:relevant\s+)?(?:experience|exp)",
    r"(?:experience|exp)\s*[:\-]?\s*(?:minimum\s*)?(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
]

_DEGREE_RE = re.compile(
    r"[^.\n;]*(?:bachelor|master|ph\.?\s?d|b\.?\s?tech|m\.?\s?tech|b\.?\s?e\.?\b|"
    r"m\.?\s?sc|b\.?\s?sc|mca|bca|mba|degree|diploma)[^.\n;]*",
    re.IGNORECASE,
)


def _clean_line(value):
    line = value.strip().strip("-:•\t ")
    return line[:120].strip()


def _guess_title(text):
    match = _TITLE_RE.search(text)
    if match:
        return _clean_line(match.group(1))

    for line in text.splitlines():
        candidate = line.strip().strip("#*- ").strip()
        if not candidate:
            continue
        words = candidate.split()
        if (
            2 <= len(words) <= 7
            and 4 <= len(candidate) <= 70
            and not candidate.endswith((".", ","))
            and not re.search(r"\b(we are|we're|looking for|responsibilities)\b",
                              candidate, re.IGNORECASE)
        ):
            return candidate
        break

    return ""


def _guess_company(text):
    match = _COMPANY_RE.search(text)
    return _clean_line(match.group(1)) if match else ""


def _guess_experience(text):
    for pattern in _EXPERIENCE_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        try:
            value = float(match.group(1))
        except (TypeError, ValueError):
            continue
        if 0 <= value <= 40:
            return value
    return 0.0


def _guess_education(text):
    for match in _DEGREE_RE.finditer(text):
        fragment = _clean_line(match.group(0))
        if len(fragment) < 6:
            continue
        if re.fullmatch(r"(?i)(?:a\s+)?degree", fragment):
            continue
        return fragment
    return ""


def parse_job_description(text):
    """Return the structured fields detected in a job description."""
    text = text or ""
    skills = extract_skills(text)["technical"]
    return {
        "title": _guess_title(text),
        "company": _guess_company(text),
        "required_skills": skills[:15],
        "min_experience": _guess_experience(text),
        "education": _guess_education(text),
        "description": text.strip(),
    }
