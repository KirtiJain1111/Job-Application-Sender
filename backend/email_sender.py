import csv
import os
import smtplib
import re
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders
from pathlib import Path

from email.utils import formataddr

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _smtp_client():
    sender_email = os.getenv("SENDER_EMAIL")
    password = os.getenv("EMAIL_PASSWORD") or os.getenv("APP_PASSWORD")

    smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))

    if not sender_email or not password:
        raise RuntimeError("Missing SENDER_EMAIL or EMAIL_PASSWORD/APP_PASSWORD in .env")

    if smtp_port == 465:
        smtp = smtplib.SMTP_SSL(smtp_server, smtp_port)
        smtp.login(sender_email, password)
        return smtp, sender_email

    smtp = smtplib.SMTP(smtp_server, smtp_port)
    smtp.starttls()
    smtp.login(sender_email, password)
    return smtp, sender_email


def _validate_email(email: str) -> bool:
    if not email:
        return False
    return bool(_EMAIL_RE.match(email.strip()))


def send_bulk_emails(*, subject: str, body: str, resume_path: str, csv_path: str):
    resume_file = Path(resume_path)
    csv_file = Path(csv_path)

    if not resume_file.exists():
        raise RuntimeError("Resume file not found")
    if not csv_file.exists():
        raise RuntimeError("Recipients CSV not found")

    resume_bytes = resume_file.read_bytes()

    smtp, sender_email = _smtp_client()

    total = 0
    sent = 0
    failed = 0
    failures = []

    with open(csv_file, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader):
            total += 1
            name = (row.get("name") or "").strip()
            to_email = (row.get("email") or "").strip()

            if not to_email or not _validate_email(to_email):
                failed += 1
                failures.append({"row": idx, "email": to_email, "error": "Invalid or missing email"})
                continue

            msg = MIMEMultipart()
            msg["From"] = formataddr(("", sender_email))
            msg["To"] = to_email
            msg["Subject"] = subject

            personalized_body = body.replace("{name}", name)
            msg.attach(MIMEText(personalized_body, "plain"))

            part = MIMEBase("application", "octet-stream")
            part.set_payload(resume_bytes)
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", "attachment; filename=resume.pdf")
            msg.attach(part)

            try:
                smtp.send_message(msg)
                sent += 1
            except Exception as e:
                failed += 1
                failures.append({"row": idx, "email": to_email, "error": str(e)})

    smtp.quit()

    return {
        "total": total,
        "sent": sent,
        "failed": failed,
        "failures": failures,
    }

