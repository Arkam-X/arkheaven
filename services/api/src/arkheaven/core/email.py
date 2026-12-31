import smtplib
import ssl
from email.message import EmailMessage

from arkheaven.core.settings import settings


def send_email(to: str, subject: str, body: str, reply_to: str | None = None) -> None:
    """Send a plain text email. This blocks, so call it in a thread."""
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = to
    message["Subject"] = " ".join(subject.split())  # a subject must be one line
    if reply_to:
        message["Reply-To"] = reply_to
    message.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
        if settings.smtp_username:
            server.starttls(context=ssl.create_default_context())
            server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        server.send_message(message)
