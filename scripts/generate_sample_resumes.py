"""
Generate the TalentIQ sample resume pack.

Creates 5 job fields x 6 DOCX resumes (30 files) under data/sample_resumes/
and bundles the whole tree into sample_resumes.zip at the project root.

Usage:
    .venv/Scripts/python.exe scripts/generate_sample_resumes.py
"""

import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "data" / "sample_resumes"
ZIP_PATH = BASE_DIR / "sample_resumes.zip"

YEARS = [1, 2, 3, 5, 6, 9]
LEVELS = ["junior", "junior", "mid", "mid", "senior", "senior"]

CITIES = ["Bengaluru", "Pune", "Hyderabad", "Mumbai", "Chennai", "Gurugram"]

UNIVERSITIES = [
    ("B.Tech in Computer Science", "Savitribai Phule Pune University", 2021),
    ("B.Tech in Information Technology", "VIT Vellore", 2019),
    ("B.E. in Computer Engineering", "Mumbai University", 2018),
    ("M.Sc in Data Science", "Christ University", 2017),
    ("M.Tech in Computer Science", "IIT Hyderabad", 2015),
    ("B.Tech in Electronics", "NIT Trichy", 2016),
]

CERTIFICATIONS = {
    "AI / Machine Learning": [
        "TensorFlow Developer Certificate (2023)",
        "AWS Certified Machine Learning – Specialty (2022)",
        "Deep Learning Specialization, Coursera (2021)",
    ],
    "Data Science": [
        "Google Data Analytics Professional Certificate (2022)",
        "Microsoft Certified: Power BI Data Analyst (2023)",
        "Databricks Certified Data Analyst Associate (2022)",
    ],
    "Full Stack Development": [
        "Meta Front-End Developer Professional Certificate (2022)",
        "AWS Certified Developer – Associate (2023)",
        "MongoDB Associate Developer (2021)",
    ],
    "Python Backend": [
        "AWS Certified Developer – Associate (2023)",
        "Python Institute PCPP1 – Certified Professional in Python (2022)",
        "Docker Certified Associate (2021)",
    ],
    "DevOps & Cloud": [
        "AWS Certified Solutions Architect – Associate (2023)",
        "Certified Kubernetes Administrator (CKA, 2022)",
        "HashiCorp Certified: Terraform Associate (2023)",
    ],
}

FIELDS = [
    {
        "folder": "01_AI_ML_Engineer",
        "domain": "AI / Machine Learning",
        "focus": "machine learning and applied AI",
        "roles": ["Machine Learning Intern", "Machine Learning Engineer",
                  "Senior Machine Learning Engineer"],
        "companies": ["Cognita AI", "NeuralEdge Labs", "VectorForge", "Byteloom Technologies"],
        "skills": [
            "Python", "Machine Learning", "Deep Learning", "Scikit-learn", "TensorFlow",
            "PyTorch", "Natural Language Processing", "Computer Vision", "Transformers",
            "Generative AI", "Pandas", "NumPy", "SQL", "Docker", "AWS",
            "Model Evaluation", "Feature Engineering", "Statistics",
        ],
        "bullets": {
            "Machine Learning Intern": [
                "Built and evaluated Scikit-learn classification models on tabular datasets, improving baseline F1 by 11%.",
                "Wrote Python data-preparation scripts with Pandas and NumPy, cutting manual cleaning time by 40%.",
                "Assisted senior engineers with TensorFlow training runs, logging metrics and error analysis.",
                "Documented experiments in notebooks and presented weekly findings to the ML team.",
            ],
            "Machine Learning Engineer": [
                "Trained and tuned TensorFlow and PyTorch models for text classification, reaching 0.91 macro F1 in production.",
                "Built feature-engineering pipelines with Pandas and Scikit-learn that cut training time by 30%.",
                "Packaged models in Docker containers and deployed them on AWS, reducing release time from days to hours.",
                "Ran A/B tests on ranking models and reported uplift to product stakeholders.",
            ],
            "Senior Machine Learning Engineer": [
                "Led a four-person team building an NLP pipeline with Transformers that processes 200k documents a day.",
                "Designed model-evaluation frameworks covering drift, bias and latency, adopted by three product teams.",
                "Cut inference cost 45% by distilling a large transformer into a lighter PyTorch model on Kubernetes.",
                "Mentored five engineers and set the MLOps standards for reproducible training and model registries.",
            ],
        },
    },
    {
        "folder": "02_Data_Scientist",
        "domain": "Data Science",
        "focus": "data science and analytics",
        "roles": ["Data Analyst Intern", "Data Scientist", "Senior Data Scientist"],
        "companies": ["Fathom Analytics", "Brightline Retail", "NorthPeak Financial", "Wavelength Media"],
        "skills": [
            "Python", "SQL", "Pandas", "NumPy", "Matplotlib", "Seaborn", "Plotly",
            "Tableau", "Power BI", "Excel", "Statistics", "A/B Testing",
            "Machine Learning", "Scikit-learn", "ETL", "Airflow", "Big Data",
            "Data Visualization",
        ],
        "bullets": {
            "Data Analyst Intern": [
                "Cleaned and joined sales datasets in SQL and Pandas, reducing reporting errors by 25%.",
                "Built Matplotlib and Seaborn charts that replaced three manual weekly spreadsheets.",
                "Wrote SQL queries to track customer cohorts for the growth team.",
                "Documented data definitions and dashboards for the analytics wiki.",
            ],
            "Data Scientist": [
                "Built churn-prediction models with Scikit-learn that flagged 18% of at-risk accounts before renewal.",
                "Designed and analysed A/B tests across 1.2M sessions, quantifying a 4.6% conversion lift.",
                "Automated ETL and reporting jobs with Airflow and Python, saving 12 analyst hours per week.",
                "Delivered Power BI and Tableau dashboards used by sales leadership for weekly reviews.",
            ],
            "Senior Data Scientist": [
                "Led the experimentation roadmap, raising test velocity from 4 to 22 experiments per quarter.",
                "Built a demand-forecasting model in Python and SQL that cut inventory overstock by 19%.",
                "Partnered with finance on pricing analysis, contributing $1.4M in margin improvement.",
                "Mentored three analysts and reviewed statistical methodology across the data team.",
            ],
        },
    },
    {
        "folder": "03_Full_Stack_Developer",
        "domain": "Full Stack Development",
        "focus": "full stack web development",
        "roles": ["Frontend Developer", "Full Stack Developer", "Senior Full Stack Developer"],
        "companies": ["Trellis Software", "Kite Commerce", "Bluebird Health Tech", "Orbit Studio"],
        "skills": [
            "JavaScript", "TypeScript", "React", "Node.js", "HTML/CSS", "REST API",
            "GraphQL", "PostgreSQL", "MongoDB", "Docker", "Git", "AWS",
            "Microservices", "Unit Testing", "Selenium",
        ],
        "bullets": {
            "Frontend Developer": [
                "Built responsive React and TypeScript interfaces that raised Lighthouse performance scores to 95.",
                "Converted Figma designs into reusable HTML/CSS components with accessibility checks.",
                "Integrated REST API endpoints and handled loading, error and empty states.",
                "Wrote unit tests with Jest, lifting coverage from 38% to 72%.",
            ],
            "Full Stack Developer": [
                "Delivered a React and Node.js SaaS dashboard with GraphQL APIs serving 8k daily users.",
                "Modelled PostgreSQL and MongoDB schemas and cut slow queries from 900ms to 120ms.",
                "Containerised services with Docker and set up CI/CD pipelines on AWS.",
                "Worked in an Agile team of six, owning features from specification to production release.",
            ],
            "Senior Full Stack Developer": [
                "Led migration of a legacy monolith to microservices, improving deploy frequency fivefold.",
                "Architected a TypeScript design system adopted by four product squads.",
                "Reduced cloud spend 28% by right-sizing AWS workloads and caching API responses.",
                "Mentored four developers and introduced code-review and automated testing standards.",
            ],
        },
    },
    {
        "folder": "04_Python_Backend_Developer",
        "domain": "Python Backend",
        "focus": "Python backend engineering",
        "roles": ["Junior Python Developer", "Backend Developer", "Senior Backend Engineer"],
        "companies": ["Ledgerly Fintech", "Metro Booking Systems", "Cobalt Payments", "Sundial Logistics"],
        "skills": [
            "Python", "Django", "Flask", "FastAPI", "REST API", "PostgreSQL",
            "MySQL", "Redis", "Docker", "Git", "Kubernetes", "Microservices",
            "Unit Testing", "AWS", "Linux",
        ],
        "bullets": {
            "Junior Python Developer": [
                "Maintained Django REST endpoints and fixed 40+ production bugs in the first six months.",
                "Wrote unit and integration tests with pytest, raising coverage to 68%.",
                "Optimised SQL queries in PostgreSQL, reducing page load time by 30%.",
                "Documented API contracts with OpenAPI for the mobile team.",
            ],
            "Backend Developer": [
                "Built FastAPI services handling 3M requests a day with p95 latency under 120ms.",
                "Designed PostgreSQL schemas and Redis caching layers for a booking platform.",
                "Containerised services with Docker and deployed them through CI pipelines.",
                "Refactored a legacy Flask application into modular services without downtime.",
            ],
            "Senior Backend Engineer": [
                "Led backend architecture for a payments platform processing $40M annually.",
                "Cut queue-processing time 60% by redesigning workers and database indexes.",
                "Ran Kubernetes migrations and set up observability with metrics, logs and alerts.",
                "Mentored six engineers and owned the Python coding standards and review process.",
            ],
        },
    },
    {
        "folder": "05_DevOps_Cloud_Engineer",
        "domain": "DevOps & Cloud",
        "focus": "cloud infrastructure and DevOps",
        "roles": ["DevOps Intern", "DevOps Engineer", "Senior DevOps Engineer"],
        "companies": ["Gridline Infrastructure", "Skyvault Cloud", "Pinehill Systems", "Nimbus Retail"],
        "skills": [
            "AWS", "Azure", "GCP", "Docker", "Kubernetes", "Jenkins", "CI/CD",
            "Terraform", "Ansible", "Linux", "Bash/Shell", "Git", "Nginx", "Python",
        ],
        "bullets": {
            "DevOps Intern": [
                "Wrote Bash scripts to automate routine Linux maintenance and nightly backups.",
                "Assisted with Docker image builds and maintenance of Jenkins jobs.",
                "Documented runbooks for deployment and rollback procedures.",
                "Monitored staging environments and triaged alerts with the on-call engineer.",
            ],
            "DevOps Engineer": [
                "Managed Kubernetes clusters on AWS with Terraform, supporting 40+ microservices.",
                "Built Jenkins CI/CD pipelines that cut release time from 45 to 8 minutes.",
                "Automated server configuration with Ansible across 120 Linux hosts.",
                "Introduced Nginx load balancing and centralised logging, improving uptime to 99.95%.",
            ],
            "Senior DevOps Engineer": [
                "Led a multi-account AWS landing zone with Terraform modules and least-privilege IAM.",
                "Cut infrastructure cost 32% through rightsizing, spot instances and autoscaling policies.",
                "Designed disaster-recovery drills that reduced mean time to recovery from 4h to 25m.",
                "Mentored the platform team and owned CI/CD and security-baseline standards.",
            ],
        },
    },
]

CANDIDATES = {
    "01_AI_ML_Engineer": ["Aditya Kulkarni", "Meera Iyer", "Zoya Khan",
                          "Nikhil Chandra", "Ritika Bansal", "Harish Menon"],
    "02_Data_Scientist": ["Sameera Qureshi", "Devansh Trivedi", "Anjali Nambiar",
                          "Karan Malhotra", "Tanya Sethi", "Pravin Deshmukh"],
    "03_Full_Stack_Developer": ["Ishaan Kapoor", "Neha Raut", "Farhan Ali",
                                "Simran Gill", "Manav Shetty", "Divya Ramachandran"],
    "04_Python_Backend_Developer": ["Aniket Joshi", "Shreya Pillai", "Yash Agarwal",
                                    "Fatima Sheikh", "Gaurav Bhatt", "Lakshmi Narayan"],
    "05_DevOps_Cloud_Engineer": ["Siddharth Rane", "Ayesha Siddiqui", "Vivek Wagle",
                                 "Pooja Hegde", "Rahul Chatterjee", "Nandini Reddy"],
}


def add_section(document, title):
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(12)
    paragraph.paragraph_format.space_after = Pt(4)
    run = paragraph.add_run(title.upper())
    run.bold = True
    run.font.size = Pt(10.5)
    run.font.color.rgb = RGBColor(0x0F, 0x3D, 0x63)
    return paragraph


def skill_slice(skills, level, offset):
    """Rotate the field's skill list so every candidate covers different tools."""
    size = {"junior": 7, "mid": 10, "senior": 13}[level]
    rotated = skills[offset % len(skills):] + skills[:offset % len(skills)]
    return rotated[:size]


def build_resume(field, name, index):
    level = LEVELS[index]
    years = YEARS[index]
    offset = index * 3
    city = CITIES[index]
    email = name.lower().replace(" ", ".") + "@example.com"
    phone = f"+91 9{870000000 + index * 1371 + hash(field['folder']) % 97:09d}"
    skills = skill_slice(field["skills"], level, offset)
    role_index = {"junior": 0, "mid": 1, "senior": 2}[level]
    title = field["roles"][role_index]
    degree, university, grad_year = UNIVERSITIES[index]

    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = heading.add_run(name)
    run.bold = True
    run.font.size = Pt(20)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run(title)
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = RGBColor(0x0F, 0x3D, 0x63)

    contact = document.add_paragraph()
    contact.alignment = WD_ALIGN_PARAGRAPH.CENTER
    contact_run = contact.add_run(f"{email} | {phone} | {city}, India")
    contact_run.font.size = Pt(9.5)

    add_section(document, "Professional Summary")
    summary = document.add_paragraph()
    summary.add_run(
        f"{title} with {years} year{'s' if years != 1 else ''} of experience in "
        f"{field['focus']}. "
        f"Strong background in {', '.join(skills[:4])}, with a track record of shipping "
        f"production work in Agile teams and collaborating across engineering and product."
    )

    add_section(document, "Core Skills")
    document.add_paragraph(", ".join(skills))

    add_section(document, "Professional Experience")
    start_year = 2026 - int(years) if years >= 1 else 2024
    jobs = []
    if level == "junior":
        jobs = [(title, field["companies"][index % 4], start_year, None)]
    elif level == "mid":
        jobs = [
            (title, field["companies"][index % 4], start_year + 2, None),
            (field["roles"][0], field["companies"][(index + 2) % 4], start_year, start_year + 1),
        ]
    else:
        jobs = [
            (title, field["companies"][index % 4], start_year + 4, None),
            (field["roles"][1], field["companies"][(index + 1) % 4], start_year + 1, start_year + 3),
            (field["roles"][0], field["companies"][(index + 3) % 4], start_year, start_year),
        ]

    for job_title, company, from_year, to_year in jobs:
        role_paragraph = document.add_paragraph()
        role_paragraph.paragraph_format.space_before = Pt(6)
        role_run = role_paragraph.add_run(f"{job_title} — {company}")
        role_run.bold = True
        period = f"{from_year} – {'Present' if to_year is None else to_year}"
        period_run = role_paragraph.add_run(f"  ({period})")
        period_run.italic = True
        period_run.font.size = Pt(9.5)

        bullets = field["bullets"][job_title][:4 if to_year is None else 2]
        for bullet in bullets:
            document.add_paragraph(bullet, style="List Bullet")

    add_section(document, "Education")
    document.add_paragraph(f"{degree}, {university} — {grad_year}")

    if index % 2 == 0:
        add_section(document, "Certifications")
        for certificate in CERTIFICATIONS[field["domain"]][: 2 if level == "senior" else 1]:
            document.add_paragraph(certificate, style="List Bullet")

    filename = f"{name.replace(' ', '_')}_{field['folder'][3:]}.docx"
    return document, filename


def main():
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    written = []
    for field in FIELDS:
        folder = OUTPUT_DIR / field["folder"]
        folder.mkdir(parents=True, exist_ok=True)
        for index, name in enumerate(CANDIDATES[field["folder"]]):
            document, filename = build_resume(field, name, index)
            path = folder / filename
            document.save(path)
            written.append(path)

    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in written:
            archive.write(path, path.relative_to(OUTPUT_DIR).as_posix())

    print(f"Created {len(written)} resumes in {OUTPUT_DIR}")
    print(f"ZIP: {ZIP_PATH} ({ZIP_PATH.stat().st_size // 1024} KB)")
    print(f"Generated {datetime.now():%Y-%m-%d %H:%M}")


if __name__ == "__main__":
    main()
