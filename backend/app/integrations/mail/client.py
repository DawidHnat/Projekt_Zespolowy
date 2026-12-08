"""TLS SMTP authentication diagnostics and account notifications."""

import smtplib
import ssl
from email.message import EmailMessage

import certifi

from app.core.config import SmtpSettings
from app.integrations.mail.templates import (
    ACTIVATION,
    EMAIL_CONFIRMATION,
    PASSWORD_CHANGED,
    PASSWORD_RESET,
    AccountEmail,
    render_account_email,
)


class SmtpError(Exception):
    pass


class SmtpAmbiguousError(SmtpError):
    """Raised when the transport fails after message submission and delivery is uncertain."""

    pass


def check_smtp(settings: SmtpSettings) -> None:
    try:
        with smtplib.SMTP_SSL(
            settings.host,
            settings.port,
            timeout=settings.timeout_seconds,
            context=ssl.create_default_context(cafile=certifi.where()),
        ) as client:
            # smtplib debug mode exposes credentials and must remain disabled.
            client.login(settings.username, settings.password)
            status, _ = client.noop()
            if status != 250:
                raise SmtpError("SMTP: serwer nie potwierdził gotowości")
    except smtplib.SMTPAuthenticationError:
        raise SmtpError("SMTP: odrzucone logowanie; sprawdź skrzynkę i SMTP_PASSWORD") from None
    except (OSError, smtplib.SMTPException):
        raise SmtpError("SMTP: błąd połączenia lub TLS") from None


def send_password_reset(settings: SmtpSettings, recipient: str, url: str) -> None:
    _send_account(settings, recipient, PASSWORD_RESET, url)


def send_password_changed(settings: SmtpSettings, recipient: str) -> None:
    _send_account(settings, recipient, PASSWORD_CHANGED)


def send_account_activation(settings: SmtpSettings, recipient: str, url: str) -> None:
    _send_account(settings, recipient, ACTIVATION, url)


def send_email_confirmation(settings: SmtpSettings, recipient: str, url: str) -> None:
    _send_account(settings, recipient, EMAIL_CONFIRMATION, url)


def _send_account(
    settings: SmtpSettings, recipient: str, content: AccountEmail, url: str | None = None
) -> None:
    plain, html = render_account_email(content, url)
    message = EmailMessage()
    message["From"] = settings.sender
    message["To"] = recipient
    message["Subject"] = content.subject
    message.set_content(plain)
    message.add_alternative(html, subtype="html")
    _send(settings, recipient, message)


def send_alert_email(
    settings: SmtpSettings,
    recipient: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> None:
    message = EmailMessage()
    message["From"] = settings.sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    _send(settings, recipient, message)


def _send(settings: SmtpSettings, recipient: str, message: EmailMessage) -> None:
    try:
        with smtplib.SMTP_SSL(
            settings.host,
            settings.port,
            timeout=settings.timeout_seconds,
            context=ssl.create_default_context(cafile=certifi.where()),
        ) as client:
            client.login(settings.username, settings.password)
            try:
                client.send_message(message, from_addr=settings.sender, to_addrs=[recipient])
            except (TimeoutError, ConnectionResetError, smtplib.SMTPServerDisconnected):
                raise SmtpAmbiguousError(
                    "SMTP: niejednoznaczny wynik po próbie przekazania wiadomości"
                ) from None
    except SmtpAmbiguousError:
        raise
    except (OSError, smtplib.SMTPException):
        raise SmtpError("SMTP: wiadomość nie została wysłana") from None
