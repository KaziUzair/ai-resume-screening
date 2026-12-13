"""
TalentIQ Flask REST API.

Exposes the existing screening engine (parsing, NLP skills, job matching,
ranking) and the MySQL repository over HTTP.

Run:
    python -m api.app
or:
    flask --app api.app run --port 5000
"""

import re
import uuid
from pathlib import Path

from flask import Flask, jsonify, request

from config import (
    ALLOWED_EXTENSIONS,
    API_HOST,
    API_PORT,
    DB_CONFIG,
    MAX_FILE_SIZE_MB,
    SHORTLIST_THRESHOLD,
    UPLOAD_FOLDER,
)
from database import repository as repo
from modules.job_matcher import JobProfile
from modules.screening import screen_resumes
from modules.skills import extract_skills
from modules.talent_search import search_candidates

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE_MB * 1024 * 1024 * 5
app.config["JSON_SORT_KEYS"] = False


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def error(message, status=400, **extra):
    payload = {"error": message}
    payload.update(extra)
    return jsonify(payload), status


def payload():
    return request.get_json(silent=True) or request.form


def parse_float(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def parse_bool(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def public(row):
    """Drop bulky resume text from list responses."""
    row = dict(row)
    row.pop("resume_text", None)
    return row


def save_upload(storage):
    filename = storage.filename or ""
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported format. Upload a PDF or DOCX file.")

    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(filename).stem)[:60] or "resume"
    target = UPLOAD_FOLDER / f"{stem}_{uuid.uuid4().hex[:8]}{extension}"
    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    storage.save(target)

    size = target.stat().st_size
    if size == 0:
        target.unlink(missing_ok=True)
        raise ValueError("The uploaded file is empty.")
    if size > MAX_FILE_SIZE_MB * 1024 * 1024:
        target.unlink(missing_ok=True)
        raise ValueError(f"File exceeds the {MAX_FILE_SIZE_MB} MB limit.")

    return target


def filter_rankings(rows):
    min_score = parse_float(request.args.get("min_score"), 0.0) or 0.0
    shortlisted = request.args.get("shortlisted")

    filtered = [row for row in rows if float(row["match_score"]) >= min_score]
    if shortlisted is not None:
        flag = parse_bool(shortlisted)
        filtered = [row for row in filtered if bool(row["shortlisted"]) == flag]

    return filtered


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------

@app.errorhandler(404)
def handle_not_found(_):
    return jsonify({"error": "Resource not found"}), 404


@app.errorhandler(405)
def handle_method_not_allowed(_):
    return jsonify({"error": "Method not allowed"}), 405


@app.errorhandler(413)
def handle_too_large(_):
    return jsonify({
        "error": f"Upload exceeds the {MAX_FILE_SIZE_MB * 5} MB request limit."
    }), 413


# --------------------------------------------------------------------------
# API index + health
# --------------------------------------------------------------------------

@app.get("/")
def index():
    return jsonify({
        "name": "TalentIQ API",
        "version": "1.0.0",
        "endpoints": [
            "GET    /api/health",
            "GET    /api/jobs",
            "POST   /api/jobs",
            "GET    /api/jobs/<job_id>",
            "DELETE /api/jobs/<job_id>",
            "POST   /api/screen",
            "GET    /api/jobs/<job_id>/rankings",
            "GET    /api/rankings",
            "PATCH  /api/screenings/<screening_id>/shortlist",
            "GET    /api/candidates/<candidate_id>",
            "GET    /api/search?q=<query>",
        ],
    })


@app.get("/api/health")
def health():
    ok, message = repo.initialise_database()
    body = {
        "status": "ok" if ok else "degraded",
        "database": DB_CONFIG.get("database"),
        "message": message,
    }
    if ok:
        body["stats"] = repo.dashboard_stats()
    return jsonify(body), (200 if ok else 503)


# --------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------

@app.get("/api/jobs")
def list_jobs():
    jobs = repo.list_jobs()
    return jsonify({"count": len(jobs), "jobs": jobs})


@app.post("/api/jobs")
def create_job():
    data = payload()
    title = str(data.get("title") or "").strip()
    description = str(data.get("description") or "").strip()

    if not title or not description:
        return error("'title' and 'description' are required.", 400)

    skills_value = data.get("required_skills") or data.get("skills") or ""
    if isinstance(skills_value, (list, tuple)):
        skills_value = ", ".join(str(skill) for skill in skills_value)
    if not str(skills_value).strip():
        skills_value = ", ".join(extract_skills(description)["technical"][:15])

    experience = parse_float(data.get("min_experience"), 0.0) or 0.0
    if experience < 0:
        return error("'min_experience' cannot be negative.", 400)

    job_id = repo.add_job(
        title=title,
        company=str(data.get("company") or "").strip(),
        description=description,
        required_skills=str(skills_value),
        min_experience=experience,
        education=str(data.get("education") or "").strip(),
    )

    if not job_id:
        return error("Could not save the job. Check the MySQL connection.", 503)

    return jsonify({"job": repo.get_job(job_id)}), 201


@app.get("/api/jobs/<job_id>")
def get_job(job_id):
    job = repo.get_job(job_id)
    if not job:
        return error("Job not found.", 404)
    return jsonify({"job": job})


@app.delete("/api/jobs/<job_id>")
def delete_job(job_id):
    if not repo.get_job(job_id):
        return error("Job not found.", 404)
    if not repo.delete_job(job_id):
        return error("Could not delete the job.", 503)
    return jsonify({"deleted": job_id})


# --------------------------------------------------------------------------
# Screening + rankings
# --------------------------------------------------------------------------

@app.post("/api/screen")
def screen():
    data = payload()
    job_id = data.get("job_id") or request.args.get("job_id")

    if not job_id:
        return error("'job_id' is required.", 400)

    job = repo.get_job(job_id)
    if not job:
        return error("Job not found.", 404)

    files = request.files.getlist("files") or request.files.getlist("file")
    files = [upload for upload in files if upload and upload.filename]

    if not files:
        return error("No resumes uploaded. Use multipart field 'files'.", 400)

    threshold = parse_float(data.get("threshold"), SHORTLIST_THRESHOLD)
    if threshold is None:
        threshold = SHORTLIST_THRESHOLD
    threshold = max(0.0, min(100.0, threshold))

    classify = parse_bool(data.get("classify"), True)
    profile = JobProfile.from_row(job)

    paths, errors = [], []
    for upload in files:
        try:
            paths.append(save_upload(upload))
        except ValueError as exc:
            errors.append({"filename": upload.filename, "error": str(exc)})

    if not paths:
        return error("No valid resume files were uploaded.", 400, errors=errors)

    results, screen_errors = screen_resumes(
        paths, profile, shortlist_threshold=threshold, classify=classify
    )
    errors.extend(screen_errors)

    saved = 0
    for result in results:
        screening_id = repo.save_screening_result(job_id, result)
        result["screening_id"] = screening_id
        if screening_id:
            saved += 1
        result.pop("resume_text", None)

    return jsonify({
        "job": job,
        "threshold": threshold,
        "count": len(results),
        "shortlisted": sum(1 for item in results if item["shortlisted"]),
        "saved": saved,
        "results": results,
        "errors": errors,
    })


@app.get("/api/jobs/<job_id>/rankings")
def job_rankings(job_id):
    job = repo.get_job(job_id)
    if not job:
        return error("Job not found.", 404)

    rows = filter_rankings(repo.get_rankings(job_id))

    return jsonify({
        "job": job,
        "count": len(rows),
        "shortlisted": sum(1 for row in rows if row["shortlisted"]),
        "rankings": [public(row) for row in rows],
    })


@app.get("/api/rankings")
def all_rankings():
    job_id = request.args.get("job_id")
    rows = repo.get_rankings(job_id) if job_id else repo.get_all_rankings()
    rows = filter_rankings(rows)

    return jsonify({
        "count": len(rows),
        "shortlisted": sum(1 for row in rows if row["shortlisted"]),
        "rankings": [public(row) for row in rows],
    })


@app.patch("/api/screenings/<int:screening_id>/shortlist")
def update_shortlist(screening_id):
    data = request.get_json(silent=True) or request.form

    if "shortlisted" not in data:
        return error("Field 'shortlisted' is required.", 400)

    value = data.get("shortlisted")
    if isinstance(value, bool):
        shortlisted = value
    elif isinstance(value, int) and value in (0, 1):
        shortlisted = bool(value)
    elif isinstance(value, str) and value.strip().lower() in {
        "true", "false", "1", "0", "yes", "no"
    }:
        shortlisted = value.strip().lower() in {"true", "1", "yes"}
    else:
        return error("'shortlisted' must be a boolean.", 400)
    if not repo.set_shortlisted(screening_id, shortlisted):
        return error("Screening not found.", 404)

    return jsonify({"screening_id": screening_id, "shortlisted": shortlisted})


@app.get("/api/candidates/<candidate_id>")
def get_candidate(candidate_id):
    candidate = repo.get_candidate(candidate_id)
    if not candidate:
        return error("Candidate not found.", 404)
    return jsonify({"candidate": candidate})


@app.get("/api/search")
def search_talent_pool():
    query = (request.args.get("q") or "").strip()
    if not query:
        return error("Query parameter 'q' is required.", 400)

    limit = request.args.get("limit", default=20, type=int) or 20
    min_score = parse_float(request.args.get("min_score"), 0.0) or 0.0

    results = search_candidates(
        query,
        repo.list_candidates(500),
        limit=max(1, min(limit, 50)),
        min_score=min_score,
    )

    return jsonify({
        "query": query,
        "count": len(results),
        "results": [public(item) for item in results],
    })


if __name__ == "__main__":
    import os

    app.run(
        host=API_HOST,
        port=API_PORT,
        debug=os.getenv("API_DEBUG", "0") == "1",
    )
