"""Authenticated encryption with external keys; no plaintext or unkeyed PIN hashes at rest."""

import hashlib
import hmac
import json

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.errors import ApiError


def keys(settings):
    if not settings.fuel_pin_keys:
        raise ApiError(503, "PIN_UNAVAILABLE", "Magazyn PIN wymaga konfiguracji")
    return settings.fuel_pin_keys


def cipher(settings):
    return MultiFernet([Fernet(key) for key in keys(settings)])


def encrypt(settings, card, pin):
    value = json.dumps({"card": str(card.id), "source": card.source_account, "pin": pin})
    return cipher(settings).encrypt(value.encode()).decode()


def decrypt(settings, card):
    try:
        data = json.loads(cipher(settings).decrypt(card.pin_ciphertext.encode()))
        if data["card"] != str(card.id) or data["source"] != card.source_account:
            raise InvalidToken
        return data["pin"]
    except (InvalidToken, ValueError, KeyError, TypeError, AttributeError):
        raise ApiError(503, "PIN_UNAVAILABLE", "PIN jest chwilowo niedostępny") from None


def fingerprints(value, secret_keys=()):
    # PIN is low entropy: never persist SHA(PIN). Use an externally keyed MAC.
    raw = json.dumps(value, sort_keys=True, default=str).encode()
    if secret_keys:
        return [hmac.new(key.encode(), raw, hashlib.sha256).hexdigest() for key in secret_keys]
    return [hashlib.sha256(raw).hexdigest()]
