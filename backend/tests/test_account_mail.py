from dataclasses import replace
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from unittest.mock import patch

import pytest

from app.core.config import SmtpSettings
from app.integrations.mail import client as mail
from app.integrations.mail.templates import (
    ACTIVATION,
    EMAIL_CONFIRMATION,
    FOOTER,
    PASSWORD_CHANGED,
    PASSWORD_RESET,
    render_account_email,
)


class ParsedMail(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.tags = []
        self.text = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == "a":
            self.links.append(dict(attrs)["href"])

    def handle_data(self, data):
        self.text.append(data)


@pytest.mark.parametrize(
    ("send", "content"),
    [
        (mail.send_account_activation, ACTIVATION),
        (mail.send_password_reset, PASSWORD_RESET),
        (mail.send_email_confirmation, EMAIL_CONFIRMATION),
        (mail.send_password_changed, PASSWORD_CHANGED),
    ],
)
def test_wire_message_keeps_plain_html_meaning_links_and_envelope(send, content):
    settings = SmtpSettings("technical@example.invalid", "synthetic-not-a-secret")
    recipient = "recipient@example.invalid"
    # Hash routing, quotes, ampersands and a long token must survive MIME + HTML parsing.
    url = "https://app.example.invalid/#action?token=" + "a" * 1024 + '&value="<>&żółć"'
    args = (settings, recipient, url) if content.action else (settings, recipient)
    with patch.object(mail, "_send") as delivery:
        send(*args)
    actual_settings, actual_recipient, message = delivery.call_args.args
    assert actual_settings is settings and actual_recipient == recipient
    # Round-trip the exact SMTP wire representation, rather than only the Python object.
    parsed = BytesParser(policy=policy.default).parsebytes(message.as_bytes(policy=policy.SMTP))
    assert parsed.get_content_type() == "multipart/alternative"
    assert [part.get_content_type() for part in parsed.iter_parts()] == ["text/plain", "text/html"]
    assert parsed["Subject"] == content.subject
    assert parsed["From"] == settings.sender and parsed["To"] == recipient
    plain = parsed.get_body(preferencelist=("plain",)).get_content()
    html = parsed.get_body(preferencelist=("html",)).get_content()
    document = ParsedMail(html)
    text = " ".join(" ".join(document.text).split())
    for paragraph in [content.title, content.introduction, content.detail, content.notice, FOOTER]:
        assert " ".join(paragraph.split()) in " ".join(plain.split())
        assert " ".join(paragraph.split()) in text
    assert "synthetic-not-a-secret" not in html + plain
    assert len(html.encode()) < 20_000
    if content.action:
        assert document.links == [url, url]
        assert url in plain
    else:
        assert not document.links and "token=" not in html + plain
    # Text branding and inline styling remain usable with remote resources disabled.
    assert not {"script", "img", "svg", "iframe", "form", "link"}.intersection(document.tags)
    assert not parsed.defects


def test_dynamic_copy_is_escaped_in_every_html_context():
    dangerous = '<img src=x onerror="alert(1)"> & "test"'
    content = replace(
        ACTIVATION,
        subject=dangerous,
        title=dangerous,
        introduction=dangerous,
        detail=dangerous,
        notice=dangerous,
        action=dangerous,
    )
    plain, html = render_account_email(content, "https://example.invalid/#token=synthetic")
    assert dangerous in plain
    assert dangerous not in html
    assert "img" not in ParsedMail(html).tags
    assert dangerous in " ".join(ParsedMail(html).text)


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "javascript:alert(1)",
        "data:text/html,test",
        "//example.invalid",
        "https:///a",
        "https://example.invalid/\nsecret",
        "https://example.invalid/\x00",
        "ftp://example.invalid",
    ],
)
def test_invalid_action_link_fails_before_smtp_without_echoing_input(url):
    with patch.object(mail, "_send") as delivery:
        with pytest.raises(ValueError, match="^Nieprawidłowy link wiadomości konta$"):
            mail.send_password_reset(
                SmtpSettings("mail@example.invalid", "synthetic"), "a@b.pl", url
            )
    delivery.assert_not_called()


def test_informational_message_cannot_accidentally_gain_an_action():
    with pytest.raises(ValueError, match="Wiadomość informacyjna"):
        render_account_email(PASSWORD_CHANGED, "https://example.invalid/#token=synthetic")


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:5173/#reset-password?token=synthetic",
        "https://app.example.invalid/#confirm-email?token=synthetic",
    ],
)
def test_existing_local_and_https_routes_are_preserved(url):
    plain, html = render_account_email(PASSWORD_RESET, url)
    assert url in plain
    assert ParsedMail(html).links == [url, url]
