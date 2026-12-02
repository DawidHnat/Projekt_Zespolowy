"""TLS SMTP authentication diagnostics and account notifications."""

import smtplib
import ssl
from email.message import EmailMessage

import certifi

from app.core.config import SmtpSettings


class SmtpError(Exception):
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
    message = EmailMessage()
    message["From"] = settings.sender
    message["To"] = recipient
    message["Subject"] = "Fleet-Flow — reset hasła"
    message.set_content(
        "Aby ustawić nowe hasło Fleet-Flow, otwórz poniższy link. "
        "Jest ważny 20 minut i działa jeden raz.\n\n"
        + url
        + "\n\nJeśli nie prosisz o zmianę hasła, zignoruj tę wiadomość."
    )
    _send(settings, recipient, message)


def send_password_changed(settings: SmtpSettings, recipient: str) -> None:
    message = EmailMessage()
    message["From"] = settings.sender
    message["To"] = recipient
    message["Subject"] = "Fleet-Flow — zmieniono hasło"
    message.set_content(
        "Hasło Twojego konta Fleet-Flow zostało zmienione. "
        "Poprzednie sesje zostały wylogowane. "
        "Jeżeli nie wykonujesz tej zmiany, skontaktuj się z administratorem zespołu."
    )
    _send(settings, recipient, message)


def send_account_activation(settings: SmtpSettings, recipient: str, url: str) -> None:
    message = EmailMessage()
    message["From"] = settings.sender
    message["To"] = recipient
    message["Subject"] = "Fleet-Flow — aktywuj konto"
    message.set_content(
        "Otwórz link, aby aktywować konto Fleet-Flow i ustawić swoje hasło. "
        "Link jest ważny przez 24 godziny i działa jeden raz.\n\n"
        + url
        + "\n\nJeśli nie spodziewasz się zaproszenia, skontaktuj się z administratorem zespołu."
    )
    _send(settings, recipient, message)


def send_email_confirmation(settings: SmtpSettings, recipient: str, url: str) -> None:
    message = EmailMessage()
    message["From"] = settings.sender
    message["To"] = recipient
    message["Subject"] = "Fleet-Flow — potwierdź nowy adres e-mail"
    message.set_content(
        "Potwierdź w Profilu, że ten adres ma być powiązany z Twoim kontem Fleet-Flow. "
        "Zaloguj się używanym dotychczas loginem lub adresem. Link jest ważny przez 20 minut.\n\n"
        + url
        + "\n\nJeśli nie zlecasz tej zmiany, zignoruj tę wiadomość."
    )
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
            client.send_message(message, from_addr=settings.sender, to_addrs=[recipient])
    except (OSError, smtplib.SMTPException):
        raise SmtpError("SMTP: wiadomość nie została wysłana") from None
