"""
TalentIQ skill extraction.

Detects technical and soft skills inside resume or job-description text
using a curated taxonomy and normalised alias matching.
"""

import re

# category -> {canonical skill name: [aliases]}
SKILL_TAXONOMY = {
    "Programming Languages": {
        "Python": ["python", "python3"],
        "Java": ["java"],
        "JavaScript": ["javascript", "js"],
        "TypeScript": ["typescript"],
        "C++": ["c++", "cpp"],
        "C#": ["c#", "c sharp"],
        "SQL": ["sql", "structured query language"],
        "R": ["r programming", "r language", "rstudio"],
        "Go": ["golang", "go language"],
        "PHP": ["php"],
        "Ruby": ["ruby", "ruby on rails"],
        "Swift": ["swift"],
        "Kotlin": ["kotlin"],
        "Scala": ["scala"],
        "MATLAB": ["matlab"],
        "Bash/Shell": ["bash", "shell scripting", "powershell"],
    },
    "Machine Learning & AI": {
        "Machine Learning": ["machine learning", "ml"],
        "Deep Learning": ["deep learning", "neural networks"],
        "Natural Language Processing": ["natural language processing", "nlp"],
        "Computer Vision": ["computer vision", "opencv"],
        "Scikit-learn": ["scikit-learn", "scikit learn", "sklearn"],
        "TensorFlow": ["tensorflow"],
        "PyTorch": ["pytorch"],
        "Keras": ["keras"],
        "XGBoost": ["xgboost"],
        "LightGBM": ["lightgbm"],
        "Transformers": ["transformers", "hugging face", "huggingface", "bert", "large language models", "llm", "llms"],
        "Generative AI": ["generative ai", "gen ai", "genai"],
        "Model Evaluation": ["model evaluation", "cross validation", "hyperparameter tuning", "model tuning"],
        "Feature Engineering": ["feature engineering", "data preprocessing", "data cleaning"],
        "Statistics": ["statistics", "statistical analysis", "statistical modeling"],
        "Recommendation Systems": ["recommendation systems", "recommender systems"],
    },
    "Data & Analytics": {
        "Pandas": ["pandas"],
        "NumPy": ["numpy"],
        "Matplotlib": ["matplotlib"],
        "Seaborn": ["seaborn"],
        "Plotly": ["plotly"],
        "Excel": ["excel", "advanced excel", "ms excel"],
        "Power BI": ["power bi", "powerbi"],
        "Tableau": ["tableau"],
        "Data Visualization": ["data visualization", "data visualisation", "dashboarding"],
        "ETL": ["etl", "extract transform load"],
        "Data Warehousing": ["data warehouse", "data warehousing"],
        "Apache Spark": ["apache spark", "spark"],
        "Hadoop": ["hadoop"],
        "Kafka": ["kafka"],
        "Airflow": ["airflow"],
        "A/B Testing": ["a/b testing", "ab testing"],
        "Big Data": ["big data"],
    },
    "Web & Backend": {
        "Flask": ["flask"],
        "Django": ["django"],
        "FastAPI": ["fastapi"],
        "REST API": ["rest api", "restful api", "rest apis", "restful services"],
        "GraphQL": ["graphql"],
        "Node.js": ["node.js", "nodejs", "node js"],
        "React": ["react", "react.js", "reactjs"],
        "Angular": ["angular"],
        "Vue": ["vue.js", "vuejs"],
        "Spring Boot": ["spring boot"],
        "Streamlit": ["streamlit"],
        "Microservices": ["microservices"],
        "HTML/CSS": ["html", "css", "html5", "css3"],
    },
    "Databases": {
        "MySQL": ["mysql"],
        "PostgreSQL": ["postgresql", "postgres"],
        "SQLite": ["sqlite"],
        "MongoDB": ["mongodb", "mongo db"],
        "Redis": ["redis"],
        "Oracle": ["oracle database", "oracle db"],
        "SQL Server": ["sql server", "mssql"],
        "NoSQL": ["nosql"],
    },
    "Cloud & DevOps": {
        "AWS": ["aws", "amazon web services"],
        "Azure": ["azure", "microsoft azure"],
        "GCP": ["gcp", "google cloud"],
        "Docker": ["docker"],
        "Kubernetes": ["kubernetes", "k8s"],
        "Jenkins": ["jenkins"],
        "CI/CD": ["ci/cd", "continuous integration", "continuous deployment"],
        "Git": ["git", "github", "gitlab", "version control"],
        "Linux": ["linux", "unix"],
        "Terraform": ["terraform"],
        "Ansible": ["ansible"],
        "Nginx": ["nginx"],
    },
    "Testing & Quality": {
        "Unit Testing": ["unit testing", "pytest", "unittest", "junit"],
        "Selenium": ["selenium"],
        "Automation Testing": ["automation testing", "test automation"],
        "Manual Testing": ["manual testing"],
        "Quality Assurance": ["quality assurance", "qa testing"],
    },
    "Business & Domain": {
        "Project Management": ["project management", "project planning"],
        "Agile": ["agile", "scrum", "kanban"],
        "Jira": ["jira"],
        "Salesforce": ["salesforce"],
        "SAP": ["sap"],
        "Accounting": ["accounting", "bookkeeping", "tally"],
        "Financial Analysis": ["financial analysis", "financial modeling"],
        "Recruitment": ["recruitment", "talent acquisition", "sourcing"],
        "Payroll": ["payroll"],
        "Digital Marketing": ["digital marketing"],
        "SEO": ["seo", "search engine optimization"],
        "Content Writing": ["content writing", "copywriting"],
        "Customer Service": ["customer service", "customer support"],
        "Supply Chain": ["supply chain"],
        "Business Development": ["business development"],
        "Market Research": ["market research"],
    },
    "Soft Skills": {
        "Communication": ["communication", "verbal communication", "written communication"],
        "Teamwork": ["teamwork", "team player", "team work"],
        "Leadership": ["leadership", "team lead", "team leadership"],
        "Problem Solving": ["problem solving", "problem-solving skills"],
        "Critical Thinking": ["critical thinking"],
        "Time Management": ["time management"],
        "Adaptability": ["adaptability", "adaptable", "flexible"],
        "Collaboration": ["collaboration", "cross-functional collaboration"],
        "Presentation": ["presentation skills", "public speaking"],
        "Negotiation": ["negotiation", "negotiation skills"],
        "Mentoring": ["mentoring", "mentorship", "coaching"],
        "Conflict Resolution": ["conflict resolution"],
        "Attention to Detail": ["attention to detail", "detail oriented", "detail-oriented"],
        "Creativity": ["creativity", "creative thinking"],
        "Analytical Thinking": ["analytical thinking", "analytical skills", "analytical"],
        "Stakeholder Management": ["stakeholder management", "stakeholder engagement"],
        "Decision Making": ["decision making"],
        "Ownership": ["ownership", "self-motivated", "self motivated"],
    },
}

SOFT_CATEGORY = "Soft Skills"

DASHES = "\u2010\u2011\u2012\u2013\u2014\u2015"


def normalise(text):
    """Lowercase and flatten dashes / spacing so aliases match reliably."""
    if not text:
        return ""

    text = str(text).lower()
    text = re.sub(f"[{DASHES}]", " ", text)
    text = re.sub(r"\s*/\s*", "/", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


# Lookup table: normalised alias -> canonical skill name
ALIAS_TO_SKILL = {}
for _category, _skills in SKILL_TAXONOMY.items():
    for _canonical, _aliases in _skills.items():
        for _alias in [_canonical, *_aliases]:
            ALIAS_TO_SKILL[normalise(_alias)] = _canonical


def _alias_pattern(alias):
    """Compile a boundary-aware regex for a normalised alias."""
    escaped = re.escape(alias)

    prefix = r"(?<![a-z0-9+#])" if alias[0].isalnum() else r"(?<![a-z0-9])"
    suffix = r"(?![a-z0-9+#])" if alias[-1].isalnum() else r"(?![a-z0-9])"

    return re.compile(prefix + escaped + suffix, re.IGNORECASE)


_ALIAS_PATTERNS = []
for _category, _skills in SKILL_TAXONOMY.items():
    for _canonical, _aliases in _skills.items():
        for _alias in [_canonical, *_aliases]:
            normalised = normalise(_alias)
            if normalised:
                _ALIAS_PATTERNS.append(
                    (normalised, _canonical, _category, _alias_pattern(normalised))
                )

# Longest aliases first so "scikit learn" wins over shorter overlaps.
_ALIAS_PATTERNS.sort(key=lambda item: len(item[0]), reverse=True)


def canonical_skill(name):
    """Map a free-text skill name to its canonical taxonomy name."""
    cleaned = normalise(name)
    if not cleaned:
        return ""

    return ALIAS_TO_SKILL.get(cleaned, str(name).strip())


def skill_category(name):
    """Return the taxonomy category of a canonical skill, if known."""
    for category, skills in SKILL_TAXONOMY.items():
        if name in skills:
            return category

    return "Other"


def extract_skills(text, include_soft=True, max_results=None):
    """
    Extract skills from resume / job-description text.

    Returns a dictionary with the full list, technical and soft skills,
    and skills grouped by taxonomy category.
    """
    if not isinstance(text, str):
        text = "" if text is None else str(text)

    searchable = normalise(text)

    found = {}
    for _alias, canonical, category, pattern in _ALIAS_PATTERNS:
        if canonical in found:
            continue
        if pattern.search(searchable):
            found[canonical] = category

    by_category = {}
    for canonical, category in found.items():
        by_category.setdefault(category, []).append(canonical)

    for category in by_category:
        by_category[category] = sorted(by_category[category])

    technical = sorted(
        skill for skill, category in found.items() if category != SOFT_CATEGORY
    )
    soft = sorted(
        skill for skill, category in found.items() if category == SOFT_CATEGORY
    )

    if not include_soft:
        soft = []
        by_category.pop(SOFT_CATEGORY, None)

    all_skills = technical + soft
    if max_results:
        all_skills = all_skills[:max_results]

    return {
        "all": all_skills,
        "technical": technical,
        "soft": soft,
        "by_category": by_category,
    }


def skill_in_text(skill, text):
    """Check whether a (possibly unknown) skill name appears in text."""
    if not skill or not text:
        return False

    aliases = [skill]
    for category, skills in SKILL_TAXONOMY.items():
        if skill in skills:
            aliases.extend(skills[skill])
            break

    searchable = normalise(text)

    for alias in aliases:
        normalised = normalise(alias)
        if normalised and _alias_pattern(normalised).search(searchable):
            return True

    return False


def all_skill_names():
    """Every canonical skill name in the taxonomy."""
    return sorted(ALIAS_TO_SKILL.values())


def skill_aliases(name):
    """All aliases belonging to a canonical skill name."""
    aliases = [name]
    for skills in SKILL_TAXONOMY.values():
        if name in skills:
            aliases.extend(skills[name])
            break
    return aliases


def _highlight_pattern(alias):
    """Case-insensitive pattern that tolerates spaces/dashes between words."""
    words = [word for word in re.split(r"[\s\-_]+", str(alias).strip()) if word]
    if not words:
        return None

    body = r"[\s\-_]+".join(re.escape(word) for word in words)
    prefix = r"(?<![A-Za-z0-9+#])" if alias[0].isalnum() else r"(?<![A-Za-z0-9])"
    suffix = r"(?![A-Za-z0-9+#])" if alias[-1].isalnum() else r"(?![A-Za-z0-9])"

    return re.compile(prefix + body + suffix, re.IGNORECASE)


def find_skill_spans(text, skills):
    """
    Locate non-overlapping skill mentions in raw text.

    Returns a list of (start, end, canonical_skill) sorted by position.
    Indices refer to the original text so it can be highlighted.
    """
    if not isinstance(text, str) or not text:
        return []

    found = []
    for skill in skills:
        for alias in skill_aliases(skill):
            pattern = _highlight_pattern(alias)
            if pattern is None:
                continue
            for match in pattern.finditer(text):
                if match.end() > match.start():
                    found.append((match.start(), match.end(), skill))

    found.sort(key=lambda span: (span[0], -(span[1] - span[0])))

    spans = []
    cursor = 0
    for start, end, skill in found:
        if start < cursor:
            continue
        spans.append((start, end, skill))
        cursor = end

    return spans
