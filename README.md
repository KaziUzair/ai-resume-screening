# TalentIQ — AI-Based Resume Screening & Candidate Ranking

Screens PDF/DOCX resumes with NLP, matches them against job descriptions and
ranks/shortlists candidates. Ships with a Streamlit dashboard and a Flask REST API
over the same Python modules and MySQL database.

Dashboard highlights:

- Job-based screening with explainable scores (skills, keywords, TF-IDF, experience, education)
- Candidate cards or ranked table, profile dialogs and side-by-side comparison
- Resume match explainer that highlights matched skills in the original text
- Rule-based fit insights (coverage, skill gaps, experience and degree checks)
- Talent search across the stored candidate pool using TF-IDF + skill overlap
- Side-by-side comparison of 2–4 candidates (scores, radar, requirement matrix)
- Screening history with per-run score summaries and one-click re-runs
- Bulk intake: a ZIP of resumes or a CSV of candidates (name, email, skills,
  experience, education, summary)
- Styled Excel shortlist report (summary, shortlist and skill-gap sheets)
- Job-description autofill that detects title, company, skills, experience and education
- MySQL persistence, CSV exports and automatic shortlisting

## Requirements

- Python 3.10+
- MySQL 8 running locally
- `.env` with `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`
  (optional: `SHORTLIST_THRESHOLD`, `API_HOST`, `API_PORT`)

## Setup

```bash
python -m venv .venv
# Windows
.venv/Scripts/activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

The database and tables are created automatically on first run.
The trained classifier is `models/talentiq_resume_classifier.pkl`.

## Run the Streamlit dashboard

```bash
# Windows
.venv/Scripts/python.exe -m streamlit run app.py
# macOS / Linux
python -m streamlit run app.py
```

Opens on <http://localhost:8501>.

## Run the Flask API

```bash
# Windows
.venv/Scripts/python.exe -m api.app
# macOS / Linux
python -m api.app
```

Listens on <http://127.0.0.1:5000>. Override with `API_HOST` / `API_PORT`
(or `flask --app api.app run --port 5000`).

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Service + MySQL status |
| GET | `/api/jobs` | List job profiles |
| POST | `/api/jobs` | Create a job profile |
| GET | `/api/jobs/<job_id>` | One job profile |
| DELETE | `/api/jobs/<job_id>` | Delete a job (and its screenings) |
| POST | `/api/screen` | Upload resumes and screen them |
| GET | `/api/jobs/<job_id>/rankings` | Ranked candidates for a job |
| GET | `/api/rankings` | All rankings (`?job_id=`) |
| PATCH | `/api/screenings/<id>/shortlist` | Shortlist / unshortlist |
| GET | `/api/candidates/<candidate_id>` | Full candidate record |
| GET | `/api/search?q=` | Free-text search across the candidate pool |

Rankings support `?min_score=50&shortlisted=true`.

### Examples

```bash
curl http://127.0.0.1:5000/api/health

curl -X POST http://127.0.0.1:5000/api/jobs \
  -H "Content-Type: application/json" \
  -d '{"title":"AI/ML Engineer","company":"Acme","description":"Python, machine learning, NLP, SQL","required_skills":["Python","Machine Learning","NLP","SQL"],"min_experience":1,"education":"Bachelor"}' 

curl -X POST http://127.0.0.1:5000/api/screen \
  -F "job_id=<job_id>" -F "threshold=60" -F "files=@uploads/resume.pdf"

curl "http://127.0.0.1:5000/api/jobs/<job_id>/rankings?min_score=60"

curl -X PATCH http://127.0.0.1:5000/api/screenings/1/shortlist \
  -H "Content-Type: application/json" -d '{"shortlisted": true}'

curl "http://127.0.0.1:5000/api/search?q=python%20nlp&limit=10"
```

## Project layout

```
app.py                  Streamlit dashboard
api/app.py              Flask REST API
config.py               Environment + scoring configuration
modules/                Parser, skill NLP, matcher, screening, classifier
database/               MySQL repository + schema
models/                 Trained classifier (.pkl)
reports/                Model evaluation output
data/                   Resume/job datasets
assets/                 Stylesheet + UI screenshots
```
