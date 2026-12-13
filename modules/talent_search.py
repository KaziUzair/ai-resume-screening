"""
TalentIQ talent-pool search.

Ranks stored candidates against a free-text query such as
"python nlp with flask experience".
"""

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from modules.skills import extract_skills, skill_in_text


def _candidate_text(candidate):
    return " ".join(
        part
        for part in [
            candidate.get("resume_text") or "",
            " ".join(candidate.get("technical_skills") or []),
            " ".join(candidate.get("soft_skills") or []),
            candidate.get("predicted_category") or "",
        ]
        if part
    )


def search_candidates(query, candidates, limit=20, min_score=0.0):
    """
    Rank candidates against a free-text query.

    Score = 55% skill overlap + 45% TF-IDF relevance, so both explicit
    skills and broader wording ("built dashboards for hiring teams") count.
    """
    query = (query or "").strip()
    if not query or not candidates:
        return []

    query_skills = extract_skills(query)["technical"]
    documents = [_candidate_text(candidate) for candidate in candidates]

    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=1,
        )
        matrix = vectorizer.fit_transform([query] + documents)
        similarities = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
    except ValueError:
        similarities = [0.0] * len(documents)

    results = []
    for candidate, similarity in zip(candidates, similarities):
        resume_text = candidate.get("resume_text") or ""
        detected = {
            str(skill).lower() for skill in candidate.get("technical_skills") or []
        }

        matched = []
        for skill in query_skills:
            if skill.lower() in detected or skill_in_text(skill, resume_text):
                matched.append(skill)

        coverage = len(matched) / len(query_skills) if query_skills else 0.0
        relevance = min(1.0, float(similarity) * 2.0)

        if query_skills:
            score = (0.55 * coverage) + (0.45 * relevance)
        else:
            score = relevance

        results.append(
            {
                **candidate,
                "search_score": round(score * 100, 1),
                "skill_coverage": round(coverage * 100, 1),
                "semantic_similarity": round(float(similarity) * 100, 1),
                "matched_skills": matched,
                "missing_skills": [
                    skill for skill in query_skills if skill not in matched
                ],
                "query_skills": query_skills,
            }
        )

    results.sort(key=lambda item: item["search_score"], reverse=True)
    results = [item for item in results if item["search_score"] >= min_score]

    for position, item in enumerate(results[:limit], start=1):
        item["rank"] = position

    return results[:limit]
