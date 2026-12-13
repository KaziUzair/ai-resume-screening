"""
TalentIQ screening service.

Ties together parsing, skill extraction, classification,
job matching and candidate ranking.
"""

from config import SHORTLIST_THRESHOLD
from modules.classifier import classify_resume
from modules.interview_prep import generate_interview_questions
from modules.job_matcher import score_candidate
from modules.resume_parser import parse_resume
from modules.skills import extract_skills


def analyse_resume(file_path, job_profile, classify=True, shortlist_threshold=None):
    """Parse and screen a single PDF/DOCX resume against a job profile."""
    parsed = parse_resume(file_path)
    skill_data = extract_skills(parsed["resume_text"])

    predicted_category = None
    model_name = None
    if classify:
        try:
            prediction = classify_resume(
                parsed["resume_text"],
                ", ".join(skill_data["technical"]),
            )
            predicted_category = prediction["predicted_category"]
            model_name = prediction["model_name"]
        except (FileNotFoundError, ValueError):
            predicted_category = None

    candidate = {
        **parsed,
        "technical_skills": skill_data["technical"],
        "soft_skills": skill_data["soft"],
        "skills_by_category": skill_data["by_category"],
        "predicted_category": predicted_category,
        "model_name": model_name,
    }

    scored = score_candidate(
        job_profile,
        candidate,
        shortlist_threshold=shortlist_threshold,
    )

    combined = {**candidate, **scored}
    combined["interview_questions"] = generate_interview_questions(
        combined, job_title=getattr(job_profile, "title", "")
    )
    return combined


def rank_results(results, shortlist_threshold=None):
    """Sort candidates by score, assign ranks and the shortlist flag."""
    if shortlist_threshold is None:
        shortlist_threshold = SHORTLIST_THRESHOLD

    ordered = sorted(
        results,
        key=lambda item: (
            item.get("match_score", 0),
            item.get("experience_years") or 0,
            len(item.get("matched_skills") or []),
        ),
        reverse=True,
    )

    for position, candidate in enumerate(ordered, start=1):
        candidate["rank"] = position
        candidate["shortlisted"] = (
            candidate.get("match_score", 0) >= float(shortlist_threshold)
        )

    return ordered


def screen_resumes(
    file_paths,
    job_profile,
    shortlist_threshold=None,
    classify=True,
    progress_callback=None,
):
    """
    Screen multiple resumes.

    Returns (ranked_results, errors) where errors is a list of
    {"filename", "error"} dictionaries.
    """
    results = []
    errors = []
    total = len(file_paths)

    for index, file_path in enumerate(file_paths, start=1):
        try:
            results.append(
                analyse_resume(
                    file_path,
                    job_profile,
                    classify=classify,
                    shortlist_threshold=shortlist_threshold,
                )
            )
        except Exception as error:  # keep one bad file from stopping the batch
            errors.append(
                {
                    "filename": getattr(file_path, "name", str(file_path)),
                    "error": str(error),
                }
            )

        if progress_callback:
            progress_callback(index / total if total else 1.0, index, total)

    return rank_results(results, shortlist_threshold=shortlist_threshold), errors