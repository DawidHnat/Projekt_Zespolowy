"""Offline synthetic previews: python -m app.integrations.mail.preview --output-dir PATH."""

import argparse
from email import policy
from pathlib import Path
from unittest.mock import patch

from app.core.config import SmtpSettings
from app.integrations.mail import client


def main() -> None:
    parser = argparse.ArgumentParser(description="Podgląd czterech maili; bez połączenia z SMTP.")
    parser.add_argument("--output-dir", type=Path, required=True)
    arguments = parser.parse_args()
    arguments.output_dir.mkdir(parents=True, exist_ok=True)
    settings = SmtpSettings("preview@example.invalid", "synthetic-preview-only")
    variants = [
        ("activation", client.send_account_activation, "activate-account"),
        ("password-reset", client.send_password_reset, "reset-password"),
        ("email-confirmation", client.send_email_confirmation, "confirm-email"),
        ("password-changed", client.send_password_changed, None),
    ]
    for name, send, route in variants:
        with patch.object(client, "_send") as delivery:
            args = [settings, "recipient@example.invalid"]
            if route:
                args.append(f"https://app.example.invalid/#{route}?token=synthetic-preview-only")
            send(*args)
        message = delivery.call_args.args[2]
        (arguments.output_dir / f"{name}.eml").write_bytes(message.as_bytes(policy=policy.SMTP))
        for extension, subtype in [("html", "html"), ("txt", "plain")]:
            (arguments.output_dir / f"{name}.{extension}").write_text(
                message.get_body(preferencelist=(subtype,)).get_content(), encoding="utf-8"
            )
    print(f"Zapisano 4 zestawy HTML/TXT/EML w {arguments.output_dir}. Nie wysłano wiadomości.")


if __name__ == "__main__":
    main()
