
import re
from pathlib import Path

from pypdf import PdfReader
from docx import Document


# ==========================================
# TALENTIQ RESUME PARSER
# Supports PDF and DOCX files
# ==========================================

def extract_pdf_text(file_path):
    """Extract text from a PDF resume."""

    reader = PdfReader(str(file_path))

    if reader.is_encrypted:
        raise ValueError("Password-protected PDF files are not supported.")

    pages = []

    for page in reader.pages:
        pages.append(page.extract_text() or "")

    return "\n".join(pages)


def extract_docx_text(file_path):
    """Extract text from a DOCX resume."""

    document = Document(str(file_path))

    paragraphs = [
        paragraph.text.strip()
        for paragraph in document.paragraphs
        if paragraph.text.strip()
    ]

    # Also extract text from tables.
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    paragraphs.append(cell.text.strip())

    return "\n".join(paragraphs)


def extract_email(text):
    """Find the first email address."""

    pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"

    match = re.search(pattern, text)

    return match.group(0) if match else None


def extract_phone(text):
    """Find a likely phone number."""

    pattern = r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\d[\s.-]?){9,12}\d(?!\w)"

    matches = re.findall(pattern, text)

    for number in matches:
        digits = re.sub(r"\D", "", number)

        if 10 <= len(digits) <= 13:
            return number.strip()

    return None


def extract_name(text):
    """
    Estimate the candidate name from the beginning
    of the resume. This is a heuristic, not guaranteed.
    """

    ignored_words = {
        "resume",
        "curriculum vitae",
        "cv",
        "profile",
        "contact",
        "career objective",
        "professional summary"
    }

    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in text.splitlines()
        if line.strip()
    ]

    for line in lines[:8]:

        if line.lower() in ignored_words:
            continue

        if "@" in line or re.search(r"\d", line):
            continue

        if len(line) > 60:
            continue

        words = line.split()

        if 2 <= len(words) <= 4:
            if all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", word) for word in words):
                return line

    return None


def extract_education(text):
    """Identify education-related lines."""

    keywords = [
        "bachelor",
        "master",
        "b.tech",
        "b.e.",
        "b.e ",
        "m.tech",
        "m.e.",
        "b.sc",
        "m.sc",
        "bca",
        "mca",
        "ph.d",
        "diploma",
        "degree",
        "university",
        "college",
        "education"
    ]

    education_lines = []

    for line in text.splitlines():

        cleaned = re.sub(r"\s+", " ", line).strip()

        if not cleaned:
            continue

        if any(keyword in cleaned.lower() for keyword in keywords):
            education_lines.append(cleaned)

    return list(dict.fromkeys(education_lines))[:15]


def extract_experience(text):
    """
    Extract explicitly mentioned years of experience.
    Returns None if no clear value is found.
    """

    patterns = [
        r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+of\s+(?:experience|expertise)",
        r"experience\s*[:\-]\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)",
        r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+(?:experience|working experience)",
        r"over\s+(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)"
    ]

    for pattern in patterns:
        matches = re.findall(pattern, text, flags=re.IGNORECASE)

        if matches:
            try:
                return max(float(value) for value in matches)
            except ValueError:
                pass

    return None


def parse_resume(file_path):
    """
    Main resume parser.

    Input:
        PDF or DOCX file path.

    Output:
        Dictionary containing extracted candidate details.
    """

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Resume file not found: {file_path}"
        )

    extension = file_path.suffix.lower()

    if extension == ".pdf":
        resume_text = extract_pdf_text(file_path)

    elif extension == ".docx":
        resume_text = extract_docx_text(file_path)

    else:
        raise ValueError(
            "Unsupported file format. Upload PDF or DOCX."
        )

    resume_text = resume_text.strip()

    if len(resume_text) < 30:
        raise ValueError(
            "Could not extract enough text. "
            "The resume may be scanned or image-based."
        )

    result = {
        "filename": file_path.name,
        "name": extract_name(resume_text),
        "email": extract_email(resume_text),
        "phone": extract_phone(resume_text),
        "education": extract_education(resume_text),
        "experience_years": extract_experience(resume_text),
        "resume_text": resume_text,
        "character_count": len(resume_text)
    }

    return result
