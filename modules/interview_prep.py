"""
TalentIQ Automated Interview Question Generator & HR Copilot.

Generates:
1. 4-5 tailored interview questions per candidate (using missing skills,
   matched skills, and extracted project/work highlights).
2. Role-specific interview guides directly from a Job Description.
3. Conversational HR Copilot responses for custom follow-up questions.
"""

import json
import os
import re
import urllib.error
import urllib.request

from modules.jd_parser import parse_job_description

_SKILL_QUESTIONS = {
    "Python": "Walk me through how you structure a Python project for maintainability, error handling, and performance.",
    "Machine Learning": "How do you diagnose and fix overfitting vs. underfitting when training a model on noisy real-world data?",
    "Deep Learning": "What techniques do you use to stabilize training and prevent vanishing gradients or overfitting in neural networks?",
    "Natural Language Processing": "How do you handle noisy, unstructured text and out-of-vocabulary terms in an NLP pipeline?",
    "Computer Vision": "How do you handle lighting variations, class imbalance, or real-time latency constraints in a Computer Vision pipeline?",
    "Scikit-learn": "Why is using a scikit-learn Pipeline important to prevent data leakage during cross-validation?",
    "PyTorch": "Explain the difference between `model.eval()` and `torch.no_grad()` during inference in PyTorch.",
    "TensorFlow": "How do you optimize a TensorFlow model for faster inference in production?",
    "Transformers": "How do you decide between fine-tuning a pre-trained Transformer versus using prompt engineering or RAG?",
    "Generative AI": "How do you evaluate output quality and reduce hallucinations in a Generative AI application?",
    "SQL": "How would you optimize a slow SQL query running across large joined tables?",
    "FastAPI": "How does FastAPI handle asynchronous requests, and when would you use `async def` vs standard `def`?",
    "Flask": "How do you structure a Flask API for production, including request validation and error handling?",
    "React": "How do you manage state and avoid unnecessary re-renders in a complex React interface?",
    "Docker": "How do you keep Docker images small and secure when containerizing an application?",
    "AWS": "Which AWS services would you choose to deploy and scale a stateless web service with a relational database?",
    "Git": "Describe your Git branching workflow when collaborating with a team and resolving merge conflicts.",
    "Pandas": "How do you handle memory bottlenecks when processing large datasets in Pandas?",
    "Streamlit": "How do you manage session state and caching in Streamlit so heavy models don't reload on every interaction?",
}


def extract_project_highlights(resume_text, max_items=2):
    """Pull project titles or key action lines from resume text."""
    if not resume_text:
        return []

    lines = [re.sub(r"\s+", " ", line).strip() for line in resume_text.splitlines()]
    lines = [line for line in lines if 12 <= len(line) <= 120]

    highlights = []
    in_projects = False

    for line in lines:
        lower = line.lower()
        if re.fullmatch(r"(?:academic\s+|personal\s+|key\s+)?projects?\s*:?", lower):
            in_projects = True
            continue
        if in_projects and re.fullmatch(
            r"(?:education|skills|technical skills|experience|work experience|certifications|achievements)\s*:?",
            lower,
        ):
            in_projects = False
            continue

        if in_projects and not line.startswith(("-", "•", "*")):
            highlights.append(line.rstrip(":- "))
        elif re.search(r"\b(built|developed|designed|implemented|created|deployed)\b", lower):
            highlights.append(line.lstrip("-•* "))

        if len(highlights) >= max_items:
            break

    return list(dict.fromkeys(highlights))[:max_items]


def generate_interview_questions(candidate, job_title="", max_questions=5):
    """
    Generate 4-5 tailored interview questions for a candidate.

    Returns a list of dicts: [{"type": ..., "topic": ..., "question": ...}]
    """
    questions = []
    missing = list(candidate.get("missing_skills") or [])
    matched = list(candidate.get("matched_skills") or [])
    resume_text = candidate.get("resume_text") or ""
    role_label = job_title or candidate.get("predicted_category") or "this role"

    # 1. Probe up to 2 missing skills (Gap & Learnability check)
    for skill in missing[:2]:
        base_q = _SKILL_QUESTIONS.get(
            skill,
            f"This role uses {skill}. Have you worked with similar tools, and how would you ramp up on {skill} quickly?",
        )
        questions.append(
            {
                "type": "Skill Gap Check",
                "topic": skill,
                "question": base_q,
            }
        )

    # 2. Probe 1-2 project/experience lines from their resume
    projects = extract_project_highlights(resume_text, max_items=2)
    for proj in projects:
        questions.append(
            {
                "type": "Project Deep-Dive",
                "topic": "Resume Project",
                "question": (
                    f'In your resume you mentioned: "{proj}". '
                    "What was the hardest technical bottleneck you faced, and how did you solve it?"
                ),
            }
        )

    # 3. Verify top matched skills
    for skill in matched:
        if len(questions) >= max_questions:
            break
        q_text = _SKILL_QUESTIONS.get(
            skill,
            f"Describe a real problem you solved using {skill} and how you measured the outcome.",
        )
        questions.append(
            {
                "type": "Core Skill Verification",
                "topic": skill,
                "question": q_text,
            }
        )

    # 4. Fallback role/experience question so every candidate gets at least 4 questions
    if len(questions) < 4:
        questions.append(
            {
                "type": "Role Fit",
                "topic": role_label,
                "question": (
                    f"What excites you most about {role_label}, and which part of the job description "
                    "matches your strongest hands-on experience?"
                ),
            }
        )

    return questions[:max_questions]


def generate_jd_questions(jd_text, round_type="All Rounds", difficulty="Mid-Level", count=6):
    """
    Generate structured interview questions directly from a Job Description.
    Uses local Ollama if running, with a fast built-in JD parser fallback.
    """
    parsed = parse_job_description(jd_text)
    title = parsed.get("title") or "the target role"
    skills = parsed.get("required_skills") or []
    exp = parsed.get("min_experience") or 0

    system_prompt = (
        f"You are an expert HR & Technical Recruiter.\n"
        f"Role: {title} | Min Experience: {exp:g} yrs | Round: {round_type} | Level: {difficulty}\n"
        f"Detected Skills: {', '.join(skills) if skills else 'General'}\n"
        f"Job Description:\n{jd_text[:2500]}\n\n"
        f"Generate {count} high-signal interview questions tailored to this exact JD. "
        "For each question, provide: 1) Question, 2) What to Look For in a Strong Answer."
    )

    ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
    ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2")

    try:
        req = urllib.request.Request(
            ollama_url,
            data=json.dumps({
                "model": ollama_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Generate {count} {round_type} questions for {title} ({difficulty})."},
                ],
                "stream": False,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            reply = (data.get("message") or {}).get("content", "").strip()
            if reply:
                return {"parsed": parsed, "markdown": reply}
    except Exception:
        pass

    # Built-in smart JD fallback (works offline immediately)
    lines = [f"### Tailored {round_type} Questions for **{title}** ({difficulty})\n"]
    q_num = 1

    if round_type in ("All Rounds", "Technical"):
        for skill in skills[: max(2, count - 2)]:
            prompt = _SKILL_QUESTIONS.get(
                skill,
                f"Walk through a production scenario where you used **{skill}** to solve a bottleneck or deliver a key feature.",
            )
            lines.append(
                f"**Q{q_num}. [{skill} — Technical]**\n"
                f"> *\"{prompt}\"*\n"
                f"- **What to look for:** Concrete architecture trade-offs, edge-case handling, and measurable impact.\n"
            )
            q_num += 1
            if q_num > count:
                break

    if q_num <= count and round_type in ("All Rounds", "Behavioral & HR"):
        lines.append(
            f"**Q{q_num}. [Ownership & Delivery — Behavioral]**\n"
            f"> *\"This {title} role requires delivering reliable solutions end-to-end. Tell me about a project that went off-track and how you recovered it.\"*\n"
            f"- **What to look for:** Clear accountability, proactive communication, and structured problem-solving.\n"
        )
        q_num += 1

    if q_num <= count:
        exp_note = f"{exp:g}+ years of experience" if exp else "hands-on background"
        lines.append(
            f"**Q{q_num}. [Role Alignment & Scenario]**\n"
            f"> *\"Based on your {exp_note}, what would be your top technical priority during your first 30 days in this {title} role?\"*\n"
            f"- **What to look for:** Understanding of the job responsibilities and practical onboarding mindset.\n"
        )

    return {"parsed": parsed, "markdown": "\n".join(lines)}


def chat_jd_copilot(jd_text, user_prompt, chat_history=None):
    """Conversational HR Copilot grounded on the pasted Job Description."""
    chat_history = chat_history or []
    parsed = parse_job_description(jd_text)
    title = parsed.get("title") or "this role"
    skills = parsed.get("required_skills") or []

    system_prompt = (
        f"You are TalentIQ HR Copilot helping a recruiter prepare interview questions for '{title}'.\n"
        f"Key Skills in JD: {', '.join(skills)}\n"
        f"Job Description:\n{jd_text[:2500]}\n\n"
        "Respond with clear, ready-to-ask interview questions and brief evaluation criteria."
    )

    ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
    ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2")

    messages = [{"role": "system", "content": system_prompt}]
    for msg in chat_history[-6:]:
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": user_prompt})

    try:
        req = urllib.request.Request(
            ollama_url,
            data=json.dumps({"model": ollama_model, "messages": messages, "stream": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            reply = (data.get("message") or {}).get("content", "").strip()
            if reply:
                return reply
    except Exception:
        pass

    skill_focus = ", ".join(skills[:3]) if skills else "the core requirements"
    return (
        f"Here are custom follow-up questions for **{title}** based on your request:\n\n"
        f"1. **Scenario Check ({skill_focus}):** *\"Suppose you need to build a core deliverable for this {title} role from scratch. How would you design the workflow and validate quality?\"*\n"
        f"2. **Trade-off & Debugging:** *\"Describe a difficult failure or performance bottleneck you faced with {skills[0] if skills else 'your primary stack'} and how you diagnosed it.\"*\n"
        f"3. **Team & Stakeholder Fit:** *\"How do you explain complex technical trade-offs to non-technical stakeholders when timelines are tight?\"*"
    )