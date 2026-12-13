# 🎯 TalentIQ — AI-Based Resume Screening & Candidate Ranking System

TalentIQ is an end-to-end AI recruitment and candidate ranking platform built with **Python**, **Streamlit**, **scikit-learn**, **spaCy**, and **MySQL**. It automates resume parsing, multi-factor job matching, candidate shortlisting, tailored interview question generation, and automated interview invitation emails.

---

## ✨ Key Features

### 1. Intelligent Resume Screening & Ranking
- **Multi-Format Intake:** Upload individual `.pdf` or `.docx` resumes, bulk `.zip` archives, or structured `.csv` candidate sheets.
- **NLP & Skill Taxonomy Extraction:** Detects technical and soft skills using alias normalization, highlights matched skills directly inside resume text, and extracts experience years, education, and contact metadata.
- **Weighted Multi-Component Scoring:** Evaluates candidates across skill match, keyword overlap, TF-IDF semantic similarity, experience fit, and education fit, with an optional ML role category classifier.
- **Interactive Analytics & Comparison:** Visualizes score distributions, top skill gaps, radar comparisons across up to 4 candidates, and natural-language **Talent Search**.

### 2. Automated Interview Prep & HR Question Studio
- **Candidate-Specific Interview Prep:** Automatically generates tailored technical, behavioral, and project-based interview questions from each candidate's skill gaps and resume highlights.
- **HR Question Studio (`💬 HR Question Studio`):** Paste any Job Description (or load a saved role) to generate structured interview guides by round type and seniority level, download guides as `.md`, and refine rubrics using the built-in **HR Copilot Chat** (supports local Ollama LLMs with an offline rule-based fallback).

### 3. Automated >60% Interview Invitations & Reporting
- **Threshold-Triggered Invitations:** Automatically surfaces a personalized interview invitation composer for candidates scoring **above 60%**, supporting both **1-click individual sends** and **bulk auto-invites** via Gmail SMTP (with a browser `mailto:` fallback).
- **Multi-Tab Excel & CSV Exports:** Export ranked shortlists to `.csv` or formatted `.xlsx` workbooks featuring a dedicated **Interview Questions** worksheet.

---

## 🛠️ Tech Stack

- **Frontend & Dashboard:** Streamlit, Plotly, Custom CSS
- **NLP & Machine Learning:** Python, scikit-learn (TF-IDF & Cosine Similarity), spaCy, Pandas, NumPy
- **Database:** MySQL (`talentiq_db`)
- **Reporting & Automation:** OpenPyXL (`.xlsx`), `smtplib` / `EmailMessage` (Gmail SMTP), `python-dotenv`

---

## 📁 Project Structure

```text
TalentIQ/
├── app.py                     # Main Streamlit application & multi-page router
├── config.py                  # Thresholds, weights, and environment configuration
├── database/
│   └── repository.py          # MySQL schema initialization & CRUD queries
├── modules/
│   ├── bulk_intake.py         # ZIP archive & CSV candidate batch ingestion
│   ├── email_invite.py        # >60% interview invitation builder & Gmail SMTP sender
│   ├── interview_prep.py      # Candidate & JD interview question generator + HR Copilot
│   ├── jd_parser.py           # Job description parser (title, skills, experience, degree)
│   ├── job_matcher.py         # Weighted multi-factor candidate scoring engine
│   ├── report.py              # Multi-tab Excel (.xlsx) shortlist & interview report builder
│   ├── screening.py           # Batch screening & ranking pipeline
│   ├── skills.py              # Curated skill taxonomy, alias matching & span highlighter
│   └── talent_search.py       # Natural-language candidate pool search
├── assets/
│   └── style.css              # Custom dark-theme UI styling
├── .env.example               # Environment variable template
├── requirements.txt           # Python dependencies
└── README.md
