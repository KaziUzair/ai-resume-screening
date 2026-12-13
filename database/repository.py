"""
TalentIQ MySQL repository.

Creates the database / tables on first use and stores jobs,
candidates and screening results in the existing talentiq_db
structure (UUID primary keys, JSON skill columns).
"""

import json
import re
import uuid

import mysql.connector
from mysql.connector import Error

from config import BASE_DIR, DB_CONFIG, SHORTLIST_THRESHOLD

SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"

# Columns added to jobs so matching has structured requirements.
JOB_REQUIREMENT_COLUMNS = {
    "company": "VARCHAR(200) DEFAULT ''",
    "min_experience": "DECIMAL(4,1) DEFAULT 0",
    "education": "VARCHAR(200) DEFAULT ''",
}


def _connect(include_database=True):
    config = dict(DB_CONFIG)
    if not include_database:
        config.pop("database", None)

    return mysql.connector.connect(**config)


def _schema_statements():
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    lines = [
        line for line in sql.splitlines() if not line.strip().startswith("--")
    ]
    return [stmt.strip() for stmt in "\n".join(lines).split(";") if stmt.strip()]


def _ensure_job_columns(cursor):
    """Add missing requirement columns to jobs tables from earlier versions."""
    cursor.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = %s AND table_name = 'jobs'
        """,
        (DB_CONFIG["database"],),
    )
    existing = {row[0].lower() for row in cursor.fetchall()}

    for column, definition in JOB_REQUIREMENT_COLUMNS.items():
        if column not in existing:
            cursor.execute(f"ALTER TABLE jobs ADD COLUMN `{column}` {definition}")


def initialise_database():
    """Create the database / tables if needed. Returns (ok, message)."""
    try:
        with _connect(include_database=False) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{DB_CONFIG['database']}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )

        with _connect() as connection:
            connection.autocommit = True
            with connection.cursor() as cursor:
                for statement in _schema_statements():
                    cursor.execute(statement)
                _ensure_job_columns(cursor)

        return True, f"Connected to MySQL database '{DB_CONFIG['database']}'."

    except Error as error:
        return False, f"MySQL unavailable: {error}"


def _rows(query, params=()):
    try:
        with _connect() as connection:
            with connection.cursor(dictionary=True) as cursor:
                cursor.execute(query, params)
                return cursor.fetchall()
    except Error as error:
        print(f"TalentIQ DB read error: {error}")
        return []


def _write(query, params=()):
    try:
        with _connect() as connection:
            connection.autocommit = True
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                return cursor.lastrowid or (True if cursor.rowcount else False)
    except Error as error:
        print(f"TalentIQ DB write error: {error}")
        return None


def _json_list(value):
    """Normalise a JSON / comma separated / list value into a list."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", errors="ignore")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                return _json_list(json.loads(text))
            except (ValueError, TypeError):
                pass
        return [part.strip() for part in text.split(",") if part.strip()]
    return []


def _clean_job(row):
    row = dict(row)
    row["min_experience"] = float(row.get("min_experience") or 0)
    row["company"] = row.get("company") or ""
    row["education"] = row.get("education") or ""
    row["required_skills"] = _json_list(row.get("required_skills"))
    if row.get("created_at") is not None:
        row["created_at"] = row["created_at"].strftime("%Y-%m-%d %H:%M")
    return row


def _clean_candidate(row):
    row = dict(row)
    row.setdefault("filename", row.get("resume_filename"))
    row.setdefault("predicted_category", row.get("job_category"))
    row.setdefault("experience_years", row.get("experience"))

    row["match_score"] = float(row.get("match_score") or 0)
    row["shortlisted"] = bool(row.get("shortlisted"))
    row["experience_years"] = (
        float(row["experience_years"])
        if row.get("experience_years") is not None
        else None
    )
    for key in ("skill_score", "keyword_score", "experience_score", "education_score"):
        if row.get(key) is not None:
            row[key] = float(row[key])

    row["matched_skills"] = _json_list(row.get("matched_skills"))
    row["missing_skills"] = _json_list(row.get("missing_skills"))
    row["technical_skills"] = _json_list(row.get("technical_skills"))
    row["soft_skills"] = _json_list(row.get("soft_skills"))
    row["education"] = _json_list(row.get("education"))

    breakdown = row.get("breakdown")
    if isinstance(breakdown, (str, bytes)):
        try:
            row["breakdown"] = json.loads(breakdown)
        except (ValueError, TypeError):
            row["breakdown"] = {}
    elif not isinstance(breakdown, dict):
        row["breakdown"] = {}

    if row.get("created_at") is not None:
        row["created_at"] = row["created_at"].strftime("%Y-%m-%d %H:%M")

    return row


def _job_id_for(title):
    slug = re.sub(r"[^a-z0-9]+", "_", (title or "job").lower()).strip("_")[:60]
    return f"{slug or 'job'}_{uuid.uuid4().hex[:6]}"


# --------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------

def add_job(title, description, required_skills="", company="", min_experience=0,
            education=""):
    skills = _json_list(required_skills)
    job_id = _job_id_for(title)

    try:
        with _connect() as connection:
            connection.autocommit = True
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO jobs (job_id, title, company, description,
                                      required_skills, min_experience, education)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        job_id,
                        title,
                        company or "",
                        description,
                        json.dumps(skills),
                        float(min_experience or 0),
                        education or "",
                    ),
                )
                return job_id
    except Error as error:
        print(f"TalentIQ DB write error: {error}")
        return None


def list_jobs():
    return [_clean_job(row) for row in _rows(
        "SELECT * FROM jobs ORDER BY created_at DESC, title"
    )]


def get_job(job_id):
    rows = _rows("SELECT * FROM jobs WHERE job_id = %s", (job_id,))
    return _clean_job(rows[0]) if rows else None


def delete_job(job_id):
    """Delete a job profile; its screenings are removed by the foreign key."""
    return _write("DELETE FROM jobs WHERE job_id = %s", (job_id,))


# --------------------------------------------------------------------------
# Candidates + screenings
# --------------------------------------------------------------------------

def save_screening_result(job_id, result):
    """Store a screened candidate and their score for the given job."""
    email = (result.get("email") or "").strip()
    filename = result.get("filename") or ""

    existing = _rows(
        """
        SELECT candidate_id FROM candidates
        WHERE (%s <> '' AND email = %s) OR (%s <> '' AND resume_filename = %s)
        ORDER BY created_at LIMIT 1
        """,
        (email, email, filename, filename),
    )

    experience = (
        float(result["experience_years"])
        if result.get("experience_years") is not None
        else 0.0
    )
    technical = json.dumps(result.get("technical_skills") or [])
    soft = json.dumps(result.get("soft_skills") or [])
    education = json.dumps(result.get("education") or [])
    category = result.get("predicted_category")

    try:
        with _connect() as connection:
            connection.autocommit = True
            with connection.cursor() as cursor:
                if existing:
                    candidate_id = existing[0]["candidate_id"]
                    cursor.execute(
                        """
                        UPDATE candidates SET name = %s, email = %s, phone = %s,
                            education = %s, experience = %s, technical_skills = %s,
                            soft_skills = %s, job_category = %s,
                            classification_status = %s, resume_filename = %s,
                            resume_path = %s, resume_text = %s
                        WHERE candidate_id = %s
                        """,
                        (
                            result.get("name"), email, result.get("phone"),
                            education, experience, technical, soft, category,
                            "classified" if category else "unclassified",
                            filename, filename, result.get("resume_text") or "",
                            candidate_id,
                        ),
                    )
                else:
                    candidate_id = str(uuid.uuid4())
                    cursor.execute(
                        """
                        INSERT INTO candidates (candidate_id, name, email, phone,
                            education, experience, technical_skills, soft_skills,
                            job_category, classification_status, resume_filename,
                            resume_path, resume_text)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            candidate_id, result.get("name"), email,
                            result.get("phone"), education, experience, technical,
                            soft, category,
                            "classified" if category else "unclassified",
                            filename, filename, result.get("resume_text") or "",
                        ),
                    )

                components = result.get("component_scores") or {}
                score_values = (
                    float(result.get("match_score") or 0),
                    components.get("skills"),
                    components.get("keywords"),
                    components.get("experience"),
                    components.get("education"),
                    ", ".join(result.get("matched_skills") or []),
                    ", ".join(result.get("missing_skills") or []),
                    json.dumps(result.get("score_breakdown") or {}),
                    1 if result.get("shortlisted") else 0,
                )

                cursor.execute(
                    """
                    INSERT INTO screenings (job_id, candidate_id, match_score,
                        skill_score, keyword_score, experience_score,
                        education_score, matched_skills, missing_skills,
                        breakdown, shortlisted)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        match_score = VALUES(match_score),
                        skill_score = VALUES(skill_score),
                        keyword_score = VALUES(keyword_score),
                        experience_score = VALUES(experience_score),
                        education_score = VALUES(education_score),
                        matched_skills = VALUES(matched_skills),
                        missing_skills = VALUES(missing_skills),
                        breakdown = VALUES(breakdown),
                        shortlisted = VALUES(shortlisted)
                    """,
                    (job_id, candidate_id, *score_values),
                )
                cursor.execute(
                    "SELECT screening_id FROM screenings "
                    "WHERE job_id = %s AND candidate_id = %s",
                    (job_id, candidate_id),
                )
                row = cursor.fetchone()
                return row[0] if row else True
    except Error as error:
        print(f"TalentIQ DB write error: {error}")
        return None


_RANKING_QUERY = """
    SELECT s.screening_id, s.job_id, j.title AS job_title, c.candidate_id,
           c.name, c.email, c.phone, c.resume_filename AS filename,
           c.job_category AS predicted_category, c.experience AS experience_years,
           c.technical_skills, c.soft_skills, c.education, c.resume_text,
           s.match_score, s.skill_score, s.keyword_score, s.experience_score,
           s.education_score, s.matched_skills, s.missing_skills, s.breakdown,
           s.shortlisted, s.created_at
    FROM screenings s
    JOIN candidates c ON c.candidate_id = s.candidate_id
    JOIN jobs j ON j.job_id = s.job_id
"""


def get_rankings(job_id):
    rows = _rows(
        _RANKING_QUERY + " WHERE s.job_id = %s ORDER BY s.match_score DESC, c.name",
        (job_id,),
    )
    cleaned = [_clean_candidate(row) for row in rows]

    for position, row in enumerate(cleaned, start=1):
        row["rank"] = position

    return cleaned


def get_all_rankings():
    rows = _rows(_RANKING_QUERY + " ORDER BY s.created_at DESC, s.match_score DESC")
    return [_clean_candidate(row) for row in rows]


def get_candidate(candidate_id):
    rows = _rows("SELECT * FROM candidates WHERE candidate_id = %s", (candidate_id,))
    return _clean_candidate(rows[0]) if rows else None


def list_candidates(limit=500):
    """Candidate pool for talent search, deduplicated by email/file."""
    rows = _rows(
        "SELECT * FROM candidates ORDER BY created_at DESC LIMIT %s", (int(limit),)
    )

    candidates = []
    seen = set()
    for row in rows:
        candidate = _clean_candidate(row)
        key = (candidate.get("email") or "").strip().lower()
        key = key or candidate.get("filename")
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        candidates.append(candidate)

    return candidates


def set_shortlisted(screening_id, shortlisted):
    existing = _rows(
        "SELECT screening_id FROM screenings WHERE screening_id = %s",
        (screening_id,),
    )
    if not existing:
        return False

    _write(
        "UPDATE screenings SET shortlisted = %s WHERE screening_id = %s",
        (1 if shortlisted else 0, screening_id),
    )
    return True


def dashboard_stats():
    rows = _rows(
        """
        SELECT
            (SELECT COUNT(*) FROM jobs) AS jobs,
            (SELECT COUNT(*) FROM candidates) AS candidates,
            (SELECT COUNT(*) FROM screenings) AS screenings,
            (SELECT COUNT(*) FROM screenings WHERE shortlisted = 1) AS shortlisted,
            (SELECT ROUND(AVG(match_score), 1) FROM screenings) AS avg_score
        """
    )

    stats = rows[0] if rows else {}
    return {
        "jobs": int(stats.get("jobs") or 0),
        "candidates": int(stats.get("candidates") or 0),
        "screenings": int(stats.get("screenings") or 0),
        "shortlisted": int(stats.get("shortlisted") or 0),
        "avg_score": float(stats["avg_score"]) if stats.get("avg_score") is not None else 0.0,
        "threshold": SHORTLIST_THRESHOLD,
    }


# --------------------------------------------------------------------------
# Screening batches
# --------------------------------------------------------------------------

def record_screening_batch(job_id, results):
    """Store one screening run (count + score summary) for history."""
    results = results or []
    if not job_id or not results:
        return None

    scores = [float(item.get("match_score") or 0) for item in results]
    average = sum(scores) / len(scores)
    top = max(scores)
    shortlisted = sum(1 for item in results if item.get("shortlisted"))

    return _write(
        """
        INSERT INTO screening_batches
            (job_id, file_count, avg_score, top_score, shortlisted)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (job_id, len(results), round(average, 2), round(top, 2), shortlisted),
    )


def list_screening_batches(limit=40):
    """Recent screening runs with their job details, newest first."""
    rows = _rows(
        """
        SELECT b.batch_id, b.job_id, j.title, j.company, b.file_count,
               b.avg_score, b.top_score, b.shortlisted, b.created_at
        FROM screening_batches b
        JOIN jobs j ON j.job_id = b.job_id
        ORDER BY b.created_at DESC, b.batch_id DESC
        LIMIT %s
        """,
        (int(limit),),
    )

    batches = []
    for row in rows:
        batch = dict(row)
        batch["avg_score"] = float(batch.get("avg_score") or 0)
        batch["top_score"] = float(batch.get("top_score") or 0)
        batch["file_count"] = int(batch.get("file_count") or 0)
        batch["shortlisted"] = int(batch.get("shortlisted") or 0)
        if batch.get("created_at") is not None:
            batch["created_at"] = batch["created_at"].strftime("%Y-%m-%d %H:%M")
        batches.append(batch)

    return batches


def resume_files_for_job(job_id):
    """Stored resume file names previously screened for a job."""
    rows = _rows(
        """
        SELECT DISTINCT c.resume_path, c.resume_filename
        FROM screenings s
        JOIN candidates c ON c.candidate_id = s.candidate_id
        WHERE s.job_id = %s
        """,
        (job_id,),
    )
    return rows
