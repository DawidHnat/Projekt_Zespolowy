import json
import secrets
from dataclasses import replace
from uuid import uuid4

from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.models import Vehicle
from app.modules.auth.models import User
from app.modules.fleet.sync import account_key
from app.modules.fuel_cards.models import CardMutation, FuelCard

BASE = "/api/v1/fuel-cards"
ORIGIN = {"Origin": "http://127.0.0.1:5173"}
FIELDS = {
    "identifier",
    "name",
    "operator",
    "last_four",
    "status",
    "kind",
    "expires_on",
    "vehicle_id",
    "archived",
}


def body(**changes):
    return {
        "request_id": str(uuid4()),
        "identifier": uuid4().hex,
        "name": "Karta paliwowa",
        "operator": "MOL",
        "last_four": "0012",
        "status": "active",
        "kind": "vehicle",
        "expires_on": None,
        "vehicle_id": None,
        "archived": False,
        **changes,
    }


def create(client, **changes):
    response = client.post(BASE, headers=ORIGIN, json=body(**changes))
    assert response.status_code == 201
    return response.json()["id"]


def update(client, identity, **changes):
    current = client.get(f"{BASE}/{identity}").json()
    payload = {key: current[key] for key in FIELDS}
    return client.put(
        f"{BASE}/{identity}",
        headers=ORIGIN,
        json={**payload, "version": current["version"], "request_id": str(uuid4()), **changes},
    )


def vehicle(app, source=None):
    with app.state.sessions() as session:
        row = Vehicle(
            source_account=source or account_key(app.state.settings.webfleet_account),
            external_uid=uuid4().hex,
            name="Pojazd kart testowych",
            license_plate="TEST-FUEL",
        )
        session.add(row)
        session.commit()
        return str(row.id)


def configure(app):
    app.state.settings = replace(
        app.state.settings, fuel_pin_keys=(Fernet.generate_key().decode(),)
    )


def test_registry_retry_unique_identifier_duplicate_endings_and_history(logged_in):
    app, client = logged_in
    first, second = vehicle(app), vehicle(app)
    request = body(vehicle_id=first)
    created = client.post(BASE, headers=ORIGIN, json=request)
    assert created.status_code == 201
    assert client.post(BASE, headers=ORIGIN, json=request).json() == created.json()
    identity = created.json()["id"]
    assert (
        client.post(BASE, headers=ORIGIN, json={**request, "request_id": str(uuid4())}).status_code
        == 409
    )
    other = create(client, vehicle_id=first)
    assert other != identity
    assert update(client, identity, vehicle_id=second).status_code == 200
    history = client.get(f"{BASE}/{identity}/assignments").json()
    assert history["total"] == 2 and sum(item["ended_at"] is None for item in history["items"]) == 1
    assert update(client, identity, vehicle_id=None, archived=True).status_code == 200
    assert client.get(BASE).json()["total"] == 1
    assert client.get(BASE, params={"archived": True}).json()["total"] == 1
    assert client.get(f"{BASE}/{identity}/assignments").json()["total"] == 2
    assert update(client, identity, archived=False).status_code == 200
    assert client.get(f"{BASE}/{identity}").json()["vehicle_id"] is None


def test_filters_sort_pagination_expiry_and_kind(logged_in):
    app, client = logged_in
    car = vehicle(app)
    first = create(client, vehicle_id=car, expires_on="2000-01-01")
    create(client, operator="ORLEN", kind="canister", status="blocked")
    assert client.get(BASE, params={"q": "TEST-FUEL"}).json()["items"][0]["id"] == first
    assert (
        client.get(
            BASE, params={"operator": "mol", "assigned": True, "expired": True, "status": "active"}
        ).json()["total"]
        == 1
    )
    assert client.get(BASE, params={"kind": "canister", "assigned": False}).json()["total"] == 1
    for order in ("expiry-asc", "expiry-desc"):
        data = client.get(BASE, params={"sort": order, "page_size": 1}).json()
        assert data["total"] == 2 and data["items"][0]["id"] == first
    assert client.get(BASE, params={"q": "%"}).json()["total"] == 0
    assert update(client, first, kind="canister").status_code == 422


def test_roles_origin_and_source_boundaries(application):
    app, client = application
    assert client.get(BASE).status_code == 401
    client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"username": "test-user", "password": "synthetic-test-password"},
    )
    assert client.post(BASE, json=body()).status_code == 403
    assert (
        client.post(
            BASE, headers=ORIGIN, json=body(vehicle_id=vehicle(app, "other-source"))
        ).status_code
        == 404
    )
    identity = create(client)
    for key in ("full_number", "cvv", "pin", "portal_password"):
        assert client.post(BASE, headers=ORIGIN, json=body(**{key: "REDACTED"})).status_code == 422
    with app.state.sessions() as session:
        user = session.scalar(select(User))
        user.role = "viewer"
        session.commit()
    assert client.get(BASE).status_code == 200
    assert client.post(BASE, headers=ORIGIN, json=body()).status_code == 403
    assert client.post(f"{BASE}/{identity}/pin/reveal", headers=ORIGIN).status_code == 403
    assert client.get(f"{BASE}/{identity}/access-log").status_code == 403
    assert client.get(f"{BASE}/{uuid4()}").status_code == 404


def test_pin_encrypted_key_rotation_context_bound_and_no_leaks(logged_in, caplog):
    app, client = logged_in
    configure(app)
    identity = create(client, operator="SYNTHETIC")
    value = "".join(str(secrets.randbelow(10)) for _ in range(16))
    request = {"version": 1, "request_id": str(uuid4()), "pin": value}
    path = f"{BASE}/{identity}/pin"
    result = client.put(path, headers=ORIGIN, json=request)
    assert result.status_code == 200
    assert client.put(path, headers=ORIGIN, json=request).json() == result.json()
    from uuid import UUID

    with app.state.sessions() as session:
        card = session.get(FuelCard, UUID(identity))
        assert card.pin_ciphertext is not None
        assert value.encode() not in card.pin_ciphertext.encode()
        assert value not in str(session.scalars(select(CardMutation.fingerprint)).all())
    ordinary = json.dumps(client.get(BASE).json()) + json.dumps(
        client.get(f"{BASE}/{identity}").json()
    )
    assert '"pin"' not in ordinary and "ciphertext" not in ordinary
    # Compare as booleans so assertion output never includes the generated secret.
    exposed = client.post(path + "/reveal", headers=ORIGIN)
    assert exposed.status_code == 200
    assert secrets.compare_digest(exposed.json()["pin"], value)
    assert exposed.headers["cache-control"] == "no-store"
    old = app.state.settings.fuel_pin_keys
    app.state.settings = replace(
        app.state.settings, fuel_pin_keys=(Fernet.generate_key().decode(), *old)
    )
    assert client.put(path, headers=ORIGIN, json=request).status_code == 200
    assert client.post(path + "/reveal", headers=ORIGIN).status_code == 200
    # Swapping ciphertext between cards must not reveal it under a different identity.
    other = create(client)
    with app.state.sessions() as session:
        original = session.get(FuelCard, UUID(identity))
        target = session.get(FuelCard, UUID(other))
        target.pin_ciphertext = original.pin_ciphertext
        session.commit()
    assert client.post(f"{BASE}/{other}/pin/reveal", headers=ORIGIN).status_code == 503
    audit = client.get(f"{BASE}/{identity}/access-log").json()
    assert any(item["action"] == "pin_revealed" for item in audit["items"])
    assert value not in json.dumps(audit) and value not in caplog.text
    assert (
        client.request(
            "DELETE", path, headers=ORIGIN, json={"version": 2, "request_id": str(uuid4())}
        ).status_code
        == 200
    )
    assert client.post(path + "/reveal", headers=ORIGIN).status_code == 404


def test_missing_key_pin_failure_is_atomic_and_key_repr_is_hidden(logged_in):
    app, client = logged_in
    identity = create(client)
    value = "".join(str(secrets.randbelow(10)) for _ in range(4))
    assert (
        client.put(
            f"{BASE}/{identity}/pin",
            headers=ORIGIN,
            json={"version": 1, "request_id": str(uuid4()), "pin": value},
        ).status_code
        == 503
    )
    assert client.get(f"{BASE}/{identity}").json()["version"] == 1
    configure(app)
    assert app.state.settings.fuel_pin_keys[0] not in repr(app.state.settings)
    for invalid in ("not-numeric", "123", "12345"):
        assert (
            client.put(
                f"{BASE}/{identity}/pin",
                headers=ORIGIN,
                json={"version": 1, "request_id": str(uuid4()), "pin": invalid},
            ).status_code
            == 422
        )


def layout(order=None):
    return {
        profile: {
            "view": "tiles",
            "columns": 2 if profile == "desktop" else 1,
            "defaultSize": "medium",
            "sizes": {},
            "order": order or [],
        }
        for profile in ("desktop", "compact")
    }


def test_private_layout_custom_order_and_conflicts(logged_in):
    app, client = logged_in
    first, second = create(client), create(client)
    pref = "/api/v1/preferences/fuel-cards"
    assert (
        client.put(
            pref, headers=ORIGIN, json={"version": 0, "value": layout([first, second])}
        ).status_code
        == 200
    )
    assert (
        client.get(BASE, params={"sort": "custom", "page_size": 1}).json()["items"][0]["id"]
        == first
    )
    assert (
        client.put(pref, headers=ORIGIN, json={"version": 0, "value": layout()}).status_code == 409
    )
    assert (
        client.put(
            pref, headers=ORIGIN, json={"version": 1, "value": layout(["invalid"])}
        ).status_code
        == 422
    )
    assert client.get("/api/v1/preferences/vehicles").json()["version"] == 0


def test_card_order_rejects_case_variant_duplicates_without_replacing_saved_layout(logged_in):
    _, client = logged_in
    identity = create(client)
    path = "/api/v1/preferences/fuel-cards"
    saved = client.put(path, headers=ORIGIN, json={"version": 0, "value": layout([identity])})
    assert saved.status_code == 200
    before = client.get(path).json()
    invalid = client.put(
        path,
        headers=ORIGIN,
        json={
            "version": before["version"],
            "value": layout([identity, identity.upper()]),
        },
    )
    assert invalid.status_code == 422
    assert client.get(path).json() == before


def test_pin_configuration_accepts_blank_and_rejects_invalid_keys():
    import pytest

    from app.core.settings import ConfigurationError, _fuel_pin_keys

    assert _fuel_pin_keys({}) == ()
    assert _fuel_pin_keys({"FUEL_CARD_PIN_KEYS": "  \t "}) == ()
    key = Fernet.generate_key().decode()
    assert _fuel_pin_keys({"FUEL_CARD_PIN_KEYS": json.dumps([key])}) == (key,)
    with pytest.raises(ConfigurationError):
        _fuel_pin_keys({"FUEL_CARD_PIN_KEYS": '["invalid"]'})
