import json
import logging
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage

from .config import Settings

log = logging.getLogger("app.alerts")


def send_alert(settings: Settings, channel: str, message: str) -> None:
    """Envoie une alerte (section 6.4) sur le canal choisi en administration.

    Jamais d'exception propagée : une configuration incomplète ou une panne
    réseau ne doit pas interrompre la tâche de maintenance qui déclenche
    l'envoi, seulement le consigner.
    """
    if channel == "email":
        _send_email(settings, message)
    elif channel == "telegram":
        _send_telegram(settings, message)


def _send_email(settings: Settings, message: str) -> None:
    configured = (
        settings.smtp_host and settings.smtp_user and settings.smtp_password
        and settings.alert_email_to
    )
    if not configured:
        log.warning("event=alert_not_sent channel=email reason=configuration_incomplete")
        return
    email = EmailMessage()
    email["Subject"] = "Karaoké LTN : alerte"
    email["From"] = settings.smtp_user
    email["To"] = settings.alert_email_to
    email.set_content(message)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.starttls()
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(email)
    except (OSError, smtplib.SMTPException) as error:
        log.warning("event=alert_not_sent channel=email error=%s", error)


def _send_telegram(settings: Settings, message: str) -> None:
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        log.warning("event=alert_not_sent channel=telegram reason=configuration_incomplete")
        return
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    payload = json.dumps({"chat_id": settings.telegram_chat_id, "text": message}).encode("utf-8")
    request = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            pass
    except (urllib.error.URLError, OSError) as error:
        log.warning("event=alert_not_sent channel=telegram error=%s", error)
