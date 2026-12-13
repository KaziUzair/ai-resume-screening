"""
TalentIQ Automated Interview Invitation Sender.

Generates personalized interview invitation emails for candidates scoring
above the 60% threshold and sends them via SMTP (with STARTTLS 587 and
SSL 465 support) or builds a mailto: fallback link.
"""

import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv

# Ensure .env in project root is loaded
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

INVITE_THRESHOLD = 60.0


def build_interview_invite(
    candidate,
    job_title="",
    company_name="TalentIQ Hiring Team",
    interview_date="To be scheduled",
    interview_mode="Google Meet / Video Call",
):
    """Build subject and body for an interview invitation email."""
    name = candidate.get("name") or "Candidate"
    role = (
        job_title
        or candidate.get("job_title")
        or candidate.get("predicted_category")
        or "Open Position"
    )
    score = float(
        candidate.get("final_score")
        or candidate.get("match_score")
        or candidate.get("score")
        or 0
    )
    matched = candidate.get("matched_skills") or []
    skills_highlight = (
        ", ".join(matched[:4]) if matched else "your technical background"
    )

    subject = f"Interview Invitation: {role} — {company_name}"
    body = (
        f"Dear {name},\n\n"
        f"Thank you for applying for the {role} role at {company_name}.\n\n"
        f"We were impressed by your resume (Screening Match Score: {score:.1f}%), "
        f"particularly your experience with {skills_highlight}. "
        f"We would love to invite you to the next stage of our selection process.\n\n"
        f"Interview Details:\n"
        f"- Role: {role}\n"
        f"- Format: {interview_mode}\n"
        f"- Tentative Schedule: {interview_date}\n\n"
        f"Please reply to this email with your availability over the next 2–3 business days "
        f"so we can confirm your slot.\n\n"
        f"Best regards,\n"
        f"{company_name}"
    )
    return subject, body


def build_mailto_link(to_email, subject, body):
    """Create a browser mailto: fallback link when SMTP isn't configured."""
    return f"mailto:{quote(to_email or '')}?subject={quote(subject)}&body={quote(body)}"


def send_interview_invite_email(to_email, subject, body):
    """
    Send an interview invitation via SMTP using .env variables:
      SMTP_HOST (default: smtp.gmail.com)
      SMTP_PORT (default: 587)
      SMTP_USER (your Gmail address)
      SMTP_PASS (your 16-character Google App Password)
    """
    if not to_email or "@" not in to_email:
        return False, "No valid candidate email address found on resume."

    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").replace(" ", "").strip()
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))

    if not smtp_user or not smtp_pass:
        return (
            False,
            "SMTP_USER / SMTP_PASS not found in D:\\TalentIQ\\.env — add your Gmail and 16-digit App Password.",
        )

    msg = EmailMessage()
    msg["From"] = smtp_user
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    # Try STARTTLS (587) first, then SSL (465) if connection closes
    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, 465, timeout=15) as server:
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        return True, f"Interview invitation sent to {to_email}!"
    except Exception as first_err:
        try:
            with smtplib.SMTP_SSL(smtp_host, 465, timeout=15) as server:
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            return True, f"Interview invitation sent to {to_email}!"
        except Exception:
            return False, f"SMTP error: {first_err}"