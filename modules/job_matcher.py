"""
TalentIQ job matching engine.

Scores a parsed resume against a job profile using
skill coverage, keyword coverage, TF-IDF semantic similarity,
experience fit and education fit.
"""

import re
from dataclasses import dataclass, field

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config import SCORE_WEIGHTS, SHORTLIST_THRESHOLD
from modules.skills import (
    canonical_skill,
    extract_skills,
    normalise,
    skill_in_text,
)

_DEGREE_LEVELS = [
    (r"\bph\.?\s?d\b|\bdoctorate\b|\bdoctoral\b", 5, "PhD"),
    (r"\bm\.?\s?tech\b|\bm\.e\.?\b|\bmaster(?:'s)?\b|\bmba\b|\bm\.?\s?sc\b|\bmca\b|\bm\.?\s?com\b", 4, "Master's"),
    (r"\bb\.?\s?tech\b|\bb\.e\.?\b|\bbachelor(?:'s)?\b|\bb\.?\s?sc\b|\bbca\b|\bb\.?\s?com\b", 3, "Bachelor's"),
    (r"\bdiploma\b", 2, "Diploma"),
    (r"\bhigh school\b|\b12th\b|\bhsc\b|\bintermediate\b", 1, "High school"),
]

RECOMMENDATION_BANDS = [
    (75, "Strong match"),
    (60, "Good match"),
    (45, "Potential"),
    (0, "Not suitable"),
]


@dataclass
class JobProfile:
    """A job description plus the requirements used for screening."""

    title: str
    description: str = ""
    required_skills: list = field(default_factory=list)
    min_experience: float = 0.0
    education: str = ""
    company: str = ""
    job_id: int | None = None

    def to_dict(self):
        return {
            "job_id": self.job_id,
            "title": self.title,
            "company": self.company,
            "description": self.description,
            "required_skills": list(self.required_skills),
            "min_experience": float(self.min_experience or 0),
            "education": self.education or "",
        }

    @classmethod
    def from_row(cls, row):
        """Build a profile from a database job row."""
        raw_skills = row.get("required_skills") or ""
        if isinstance(raw_skills, str):
            required = [part.strip() for part in raw_skills.split(",") if part.strip()]
        else:
            required = list(raw_skills)

        return cls(
            job_id=row.get("job_id"),
            title=row.get("title") or "",
            company=row.get("company") or "",
            description=row.get("description") or "",
            required_skills=required,
            min_experience=float(row.get("min_experience") or 0),
            education=row.get("education") or "",
        )


def degree_level(text):
    """Return (level, label) for the highest degree mentioned in text."""
    searchable = normalise(text)
    best_level, best_label = 0, ""

    for pattern, level, label in _DEGREE_LEVELS:
        if level > best_level and re.search(pattern, searchable, flags=re.IGNORECASE):
            best_level, best_label = level, label

    return best_level, best_label


def required_degree_level(profile):
    """Degree requirement taken from the structured field, else the JD text."""
    level, label = degree_level(profile.education)
    if level:
        return level, label

    return degree_level(profile.description)


def keyword_list(text, top_n=30):
    """Most informative keyword terms in the job description."""
    if not text or len(text.split()) < 3:
        return []

    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            min_df=1,
            sublinear_tf=True,
            lowercase=True,
        )
        matrix = vectorizer.fit_transform([text])
    except ValueError:
        return []

    scores = matrix.toarray()[0]
    names = vectorizer.get_feature_names_out()

    ranked = sorted(zip(names, scores), key=lambda item: item[1], reverse=True)

    keywords = []
    for term, _score in ranked:
        term = term.strip()
        if len(term) < 3 or term in ENGLISH_STOP_WORDS:
            continue
        if term.isdigit():
            continue
        keywords.append(term)
        if len(keywords) >= top_n:
            break

    return keywords


def _keyword_coverage(keywords, resume_text):
    """Share of job keywords that appear in the resume."""
    if not keywords or not resume_text:
        return None

    searchable = normalise(resume_text)
    hits = 0

    for keyword in keywords:
        pattern = r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])"
        if re.search(pattern, searchable):
            hits += 1

    return hits / len(keywords)


def _semantic_similarity(job_text, resume_text):
    """TF-IDF cosine similarity between the JD and the resume."""
    if not job_text or not resume_text:
        return None

    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            min_df=1,
            sublinear_tf=True,
        )
        matrix = vectorizer.fit_transform([job_text, resume_text])
    except ValueError:
        return None

    return float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])


def _experience_score(profile, candidate_years):
    """0-1 fit against the minimum experience requirement (None if unstated)."""
    required = float(profile.min_experience or 0)
    if required <= 0:
        return None

    years = float(candidate_years or 0)
    return max(0.0, min(1.0, years / required))


def _education_score(profile, candidate):
    """0-1 fit against the degree requirement (None if unstated)."""
    required_level, _label = required_degree_level(profile)
    if not required_level:
        return None

    resume_text = candidate.get("resume_text") or ""
    education_text = " ".join(candidate.get("education") or [])
    candidate_level, _ = degree_level(f"{resume_text} {education_text}")

    if candidate_level >= required_level:
        return 1.0
    if candidate_level == required_level - 1:
        return 0.7

    return 0.35


def _combine(components, weights):
    """Weighted average that ignores unavailable components."""
    total_weight = 0.0
    total = 0.0

    for key, score in components.items():
        if score is None:
            continue
        weight = weights.get(key, 0)
        total += score * weight
        total_weight += weight

    if not total_weight:
        return 0.0

    return total / total_weight


def _required_skills(profile):
    """Explicit requirements, else skills inferred from the JD."""
    explicit = [canonical_skill(skill) for skill in profile.required_skills if str(skill).strip()]
    explicit = list(dict.fromkeys(explicit))

    if explicit:
        return explicit

    inferred = extract_skills(profile.description)["technical"]
    return inferred[:15]


def _pick_recommendation(score):
    for threshold, label in RECOMMENDATION_BANDS:
        if score >= threshold:
            return label

    return "Not suitable"


def score_candidate(profile, candidate, shortlist_threshold=None):
    """
    Score one parsed candidate against a job profile.

    `candidate` needs resume_text and may include technical_skills,
    experience_years, education, predicted_category.
    """
    if shortlist_threshold is None:
        shortlist_threshold = SHORTLIST_THRESHOLD

    resume_text = candidate.get("resume_text") or ""
    job_text = " ".join(
        part for part in [profile.title, profile.description] if part
    ).strip()

    required = _required_skills(profile)
    candidate_skills = list(candidate.get("technical_skills") or [])
    detected_lower = {skill.lower() for skill in candidate_skills}

    matched, missing = [], []
    for skill in required:
        if skill.lower() in detected_lower or skill_in_text(skill, resume_text):
            matched.append(skill)
        else:
            missing.append(skill)

    skill_score = (len(matched) / len(required)) if required else None
    keyword_score = _keyword_coverage(keyword_list(profile.description), resume_text)
    semantic = _semantic_similarity(job_text, resume_text)
    semantic_score = min(1.0, semantic * 2.5) if semantic is not None else None
    experience_score = _experience_score(profile, candidate.get("experience_years"))
    education_score = _education_score(profile, candidate)

    components = {
        "skills": skill_score,
        "keywords": keyword_score,
        "semantic": semantic_score,
        "experience": experience_score,
        "education": education_score,
    }

    combined = _combine(components, SCORE_WEIGHTS)
    match_score = round(combined * 100, 1)

    breakdown = {}
    component_scores = {}
    for key, value in components.items():
        if value is None:
            continue
        component_scores[key] = round(value * 100, 1)
        breakdown[key] = {
            "score": round(value * 100, 1),
            "weight": round(SCORE_WEIGHTS.get(key, 0) * 100, 1),
        }

    result = {
        "match_score": match_score,
        "component_scores": component_scores,
        "score_breakdown": breakdown,
        "matched_skills": matched,
        "missing_skills": missing,
        "required_skills": required,
        "recommendation": _pick_recommendation(match_score),
        "shortlisted": match_score >= float(shortlist_threshold),
        "semantic_similarity": round((semantic or 0) * 100, 1),
        "experience_required": float(profile.min_experience or 0),
        "degree_required": required_degree_level(profile)[1],
        "candidate_degree": degree_level(
            f"{resume_text} {' '.join(candidate.get('education') or [])}"
        )[1],
    }

    return result
