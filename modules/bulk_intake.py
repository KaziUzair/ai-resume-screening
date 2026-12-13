"""
Bulk intake helpers.

- extract_zip: pull PDF/DOCX resumes out of an uploaded ZIP archive.
- results_from_csv: score candidates described in a CSV file without
  needing a resume document per row.
"""

import io
import re
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd

from modules.job_matcher import score_candidate
from modules.skills import canonical_skill, extract_skills

RESUME_EXTENSIONS = {".pdf", ".docx"}
MAX_ZIP_ENTRIES = 200

_NAME_COLUMNS = ("name", "candidate", "candidate name", "full name", "fullname")
_EMAIL_COLUMNS = ("email", "e-mail", "mail")
_PHONE_COLUMNS = ("phone", "mobile", "phone number", "contact")
_SKILL_COLUMNS = ("skills", "technical skills", "key skills", "skill set", "technologies")
_EXPERIENCE_COLUMNS = ("experience", "experience_years", "years of experience",
                       "experience (years)", "years")
_EDUCATION_COLUMNS = ("education", "degree", "qualification")
_TEXT_COLUMNS = ("resume_text", "summary", "profile", "about", "notes",
                 "description", "resume")


def _bytes(uploaded_file):
    """Uploaded-file bytes across Streamlit and plain file-like objects."""
    raw = uploaded_file.getbuffer()
    if isinstance(raw, (bytes, bytearray, memoryview)):
        return bytes(raw)
    return raw.getvalue()


def _safe_stem(name):
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(name).stem)[:70].strip("_")
    return stem or "resume"


def extract_zip(uploaded_file, destination, max_bytes):
    """Extract supported resumes from a ZIP upload into `destination`.

    Returns (paths, errors). Entries are written under generated names so
    archive paths can never escape the upload folder.
    """
    errors = []
    paths = []
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)

    try:
        archive = zipfile.ZipFile(io.BytesIO(_bytes(uploaded_file)))
    except zipfile.BadZipFile:
        return [], [{"filename": uploaded_file.name,
                     "error": "Not a valid ZIP archive."}]

    entries = [info for info in archive.infolist() if not info.is_dir()]
    if len(entries) > MAX_ZIP_ENTRIES:
        return [], [{"filename": uploaded_file.name,
                     "error": f"ZIP contains more than {MAX_ZIP_ENTRIES} files."}]

    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    for index, info in enumerate(entries, start=1):
        name = Path(info.filename)
        if name.name.startswith(".") or "__MACOSX" in info.filename:
            continue
        if name.suffix.lower() not in RESUME_EXTENSIONS:
            continue
        if info.file_size > max_bytes:
            errors.append({"filename": info.filename,
                           "error": f"File exceeds the {max_bytes // (1024 * 1024)} MB limit."})
            continue

        try:
            data = archive.read(info)
        except (RuntimeError, zipfile.BadZipFile) as error:
            errors.append({"filename": info.filename, "error": str(error)})
            continue

        target = destination / f"{_safe_stem(name.name)}_{stamp}_{index}{name.suffix.lower()}"
        target.write_bytes(data)
        paths.append(target)

    if not paths and not errors:
        errors.append({"filename": uploaded_file.name,
                       "error": "No PDF or DOCX files found in the archive."})

    return paths, errors


def _read_csv(uploaded_file):
    raw = _bytes(uploaded_file)
    last_error = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            frame = pd.read_csv(io.BytesIO(raw), encoding=encoding)
            frame.columns = [str(column).strip() for column in frame.columns]
            return frame, None
        except (UnicodeDecodeError, pd.errors.ParserError) as error:
            last_error = error
    return None, str(last_error or "Could not read the CSV file.")


def _pick(row, names):
    lowered = {str(key).strip().lower(): key for key in row.index}
    for name in names:
        if name in lowered:
            value = row[lowered[name]]
            if pd.notna(value) and str(value).strip():
                return str(value).strip()
    return ""


def _split_skills(value):
    if not value:
        return []
    parts = re.split(r"[,;|/]", value)
    skills = []
    for part in parts:
        cleaned = canonical_skill(part) or part.strip()
        if cleaned and cleaned.lower() not in {skill.lower() for skill in skills}:
            skills.append(cleaned)
    return skills


def _years(value):
    try:
        return float(str(value).replace("+", "").strip()) if value else None
    except ValueError:
        return None


def results_from_csv(uploaded_file, profile, shortlist_threshold=None):
    """Score every row of a candidate CSV against a job profile.

    Returns (results, errors). Only the `name` column is required; any
    skills/summary/experience columns are used when present.
    """
    frame, error = _read_csv(uploaded_file)
    if frame is None:
        return [], [{"filename": uploaded_file.name, "error": error}]
    if frame.empty:
        return [], [{"filename": uploaded_file.name, "error": "CSV has no rows."}]

    has_name = any(column.strip().lower() in _NAME_COLUMNS for column in frame.columns)
    if not has_name:
        return [], [{
            "filename": uploaded_file.name,
            "error": "CSV needs a 'name' column (email, skills, experience, "
                     "education and summary are optional).",
        }]

    results = []
    errors = []
    for position, (_, row) in enumerate(frame.iterrows(), start=2):
        name = _pick(row, _NAME_COLUMNS)
        if not name:
            errors.append({"filename": f"row {position}", "error": "Missing name."})
            continue

        skills = _split_skills(_pick(row, _SKILL_COLUMNS))
        education = _pick(row, _EDUCATION_COLUMNS)
        text = _pick(row, _TEXT_COLUMNS)
        years = _years(_pick(row, _EXPERIENCE_COLUMNS))

        if not text:
            text = " ".join(
                part for part in [
                    name,
                    _pick(row, _SKILL_COLUMNS),
                    education,
                    f"{years:g} years of experience" if years else "",
                ] if part
            )
        elif not skills:
            skills = extract_skills(text)["technical"]

        candidate = {
            "filename": f"{_safe_stem(name)}.csv",
            "name": name,
            "email": _pick(row, _EMAIL_COLUMNS),
            "phone": _pick(row, _PHONE_COLUMNS),
            "education": [education] if education else [],
            "experience_years": years,
            "resume_text": text,
            "technical_skills": skills or extract_skills(text)["technical"],
            "soft_skills": [],
            "predicted_category": None,
        }

        try:
            scored = score_candidate(
                profile, candidate, shortlist_threshold=shortlist_threshold
            )
        except Exception as exception:  # one bad row must not stop the import
            errors.append({"filename": f"row {position} ({name})",
                           "error": str(exception)})
            continue

        results.append({**candidate, **scored, "source": "csv"})

    return results, errors
