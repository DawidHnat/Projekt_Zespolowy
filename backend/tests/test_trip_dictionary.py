"""SCRUM-90: manual dictionary of places and trip purposes, permissions and immutability."""

from datetime import UTC, datetime
from decimal import Decimal

from app.core.models import Vehicle
from app.modules.auth.models import User
from app.modules.auth.service import password_hasher
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def _seed_trip(app) -> str:
    with app.state.sessions() as session:
        vehicle = Vehicle(
            source_account=account_key(app.state.settings.webfleet_account),
            external_uid="dict-veh-1",
            name="Auto Słownikowe",
            license_plate="GD 90001",
            active=True,
        )
        session.add(vehicle)
        session.flush()
        trip = Trip(
            vehicle_id=vehicle.id,
            external_uid="dict-trip-1",
            start_at=datetime(2026, 11, 20, 8, 0, tzinfo=UTC),
            end_at=datetime(2026, 11, 20, 8, 30, tzinfo=UTC),
            distance_km=Decimal("18.500"),
            start_address="Baza",
            end_address="Klient",
        )
        session.add(trip)
        session.commit()
        return str(trip.id)


def test_editor_can_crud_archive_and_validate_duplicates(logged_in):
    _, client = logged_in

    purpose = client.post(
        "/api/v1/trips/dictionary",
        headers=ORIGIN,
        json={"kind": "purpose", "name": "Dostawa do klienta"},
    )
    assert purpose.status_code == 201
    purpose_data = purpose.json()
    assert purpose_data["kind"] == "purpose"
    assert purpose_data["name"] == "Dostawa do klienta"
    assert purpose_data["archived"] is False
    assert purpose_data["version"] == 1

    place = client.post(
        "/api/v1/trips/dictionary",
        headers=ORIGIN,
        json={"kind": "place", "name": "Magazyn Północ", "address": "ul. Portowa 12, Gdańsk"},
    )
    assert place.status_code == 201
    assert place.json()["address"] == "ul. Portowa 12, Gdańsk"

    dup = client.post(
        "/api/v1/trips/dictionary",
        headers=ORIGIN,
        json={"kind": "purpose", "name": "  dostawa   do klienta "},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "DUPLICATE_ENTRY"

    same_name_place = client.post(
        "/api/v1/trips/dictionary",
        headers=ORIGIN,
        json={"kind": "place", "name": "Dostawa do klienta"},
    )
    assert same_name_place.status_code == 201

    empty = client.post(
        "/api/v1/trips/dictionary",
        headers=ORIGIN,
        json={"kind": "purpose", "name": "   "},
    )
    assert empty.status_code == 422

    archived = client.patch(
        f"/api/v1/trips/dictionary/{purpose_data['id']}",
        headers=ORIGIN,
        json={"archived": True, "version": 1},
    )
    assert archived.status_code == 200
    assert archived.json()["archived"] is True
    assert archived.json()["archived_at"] is not None
    assert archived.json()["version"] == 2

    active_purposes = client.get("/api/v1/trips/dictionary?kind=purpose").json()["items"]
    assert active_purposes == []

    all_purposes = client.get("/api/v1/trips/dictionary?kind=purpose&include_archived=true").json()[
        "items"
    ]
    assert len(all_purposes) == 1
    assert all_purposes[0]["archived"] is True

    stale = client.patch(
        f"/api/v1/trips/dictionary/{purpose_data['id']}",
        headers=ORIGIN,
        json={"name": "Nowa nazwa", "version": 1},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"


def test_rename_or_archive_does_not_mutate_saved_trip_annotation(logged_in):
    app, client = logged_in
    trip_id = _seed_trip(app)

    entry = client.post(
        "/api/v1/trips/dictionary",
        headers=ORIGIN,
        json={"kind": "purpose", "name": "Serwis okresowy"},
    ).json()

    saved = client.patch(
        f"/api/v1/trips/{trip_id}/annotation",
        headers=ORIGIN,
        json={"purpose": entry["name"], "description": "Wymiana oleju", "version": 1},
    )
    assert saved.status_code == 200
    assert saved.json()["purpose"] == "Serwis okresowy"

    renamed = client.patch(
        f"/api/v1/trips/dictionary/{entry['id']}",
        headers=ORIGIN,
        json={"name": "Przegląd techniczny", "archived": True, "version": 1},
    )
    assert renamed.status_code == 200

    trip = client.get(f"/api/v1/trips/{trip_id}").json()
    assert trip["annotation"]["purpose"] == "Serwis okresowy"
    assert trip["annotation"]["description"] == "Wymiana oleju"


def test_viewer_can_read_dictionary_but_cannot_mutate(application):
    app, client = application
    with app.state.sessions() as session:
        session.add(
            User(
                username="viewer-user",
                display_name="Podgląd",
                role="viewer",
                password_hash=password_hasher.hash("synthetic-viewer-password"),
            )
        )
        session.commit()

    login = client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"username": "viewer-user", "password": "synthetic-viewer-password"},
    )
    assert login.status_code == 200

    listed = client.get("/api/v1/trips/dictionary")
    assert listed.status_code == 200
    assert listed.json() == {"items": [], "page": 1, "page_size": 200, "total": 0}

    created = client.post(
        "/api/v1/trips/dictionary",
        headers=ORIGIN,
        json={"kind": "purpose", "name": "Próba viewer"},
    )
    assert created.status_code == 403


def test_dictionary_pagination_and_kind_isolation(logged_in):
    _, client = logged_in
    for idx in range(5):
        res = client.post(
            "/api/v1/trips/dictionary",
            headers=ORIGIN,
            json={"kind": "place", "name": f"A-Miejsce-{idx:02d}"},
        )
        assert res.status_code == 201

    purpose = client.post(
        "/api/v1/trips/dictionary",
        headers=ORIGIN,
        json={"kind": "purpose", "name": "Z-Cel-Ostatni"},
    )
    assert purpose.status_code == 201

    page1 = client.get("/api/v1/trips/dictionary?kind=place&page=1&page_size=2").json()
    assert page1["total"] == 5
    assert page1["page"] == 1
    assert page1["page_size"] == 2
    assert [item["name"] for item in page1["items"]] == ["A-Miejsce-00", "A-Miejsce-01"]

    page3 = client.get("/api/v1/trips/dictionary?kind=place&page=3&page_size=2").json()
    assert page3["total"] == 5
    assert [item["name"] for item in page3["items"]] == ["A-Miejsce-04"]

    purposes = client.get("/api/v1/trips/dictionary?kind=purpose&page=1&page_size=2").json()
    assert purposes["total"] == 1
    assert [item["name"] for item in purposes["items"]] == ["Z-Cel-Ostatni"]
