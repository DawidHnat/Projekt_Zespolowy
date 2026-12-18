"""SCRUM-86: global search across vehicles, drivers, and cards with bounds and auth."""

from app.core.models import Driver, Vehicle
from app.modules.fleet.sync import account_key


def test_global_search_groups_vehicles_and_drivers_with_bounds(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)

    with app.state.sessions() as session:
        session.add_all(
            [
                Vehicle(
                    source_account=source,
                    external_uid="gs-v1",
                    name="Transporter Alpha",
                    search_name="transporter alpha",
                    license_plate="GD 86001",
                    active=True,
                ),
                Vehicle(
                    source_account=source,
                    external_uid="gs-v2",
                    name="Transporter Beta",
                    search_name="transporter beta",
                    license_plate="GD 86002",
                    active=True,
                ),
                Vehicle(
                    source_account=account_key("other-account"),
                    external_uid="gs-other",
                    name="Transporter Foreign",
                    search_name="transporter foreign",
                    license_plate="WA 99999",
                    active=True,
                ),
                Driver(
                    source_account=source,
                    display_name="Jan Kowalski",
                    first_name="Jan",
                    last_name="Kowalski",
                    active=True,
                ),
                Driver(
                    source_account=source,
                    display_name="Janina Kowalczyk",
                    first_name="Janina",
                    last_name="Kowalczyk",
                    active=True,
                ),
                Driver(
                    source_account=account_key("other-account"),
                    display_name="Obcy Kowalski",
                    first_name="Obcy",
                    last_name="Kowalski",
                    active=True,
                ),
            ]
        )
        session.commit()

    by_name = client.get("/api/v1/search?q=Transporter&limit=1")
    assert by_name.status_code == 200
    body = by_name.json()
    assert len(body["vehicles"]) == 1
    assert body["vehicles"][0]["name"] == "Transporter Alpha"
    assert all("Foreign" not in v["name"] for v in body["vehicles"])

    by_plate = client.get("/api/v1/search?q=86002")
    assert by_plate.status_code == 200
    assert [v["license_plate"] for v in by_plate.json()["vehicles"]] == ["GD 86002"]

    by_driver = client.get("/api/v1/search?q=Kowal")
    assert by_driver.status_code == 200
    names = [f"{d['first_name']} {d['last_name']}" for d in by_driver.json()["drivers"]]
    assert names == ["Janina Kowalczyk", "Jan Kowalski"]


def test_global_search_requires_authentication(application):
    _, client = application
    assert client.get("/api/v1/search?q=GD").status_code == 401


def test_card_search_is_scoped_masked_and_bounded(logged_in):
    from uuid import UUID, uuid4

    from app.modules.fuel_cards.models import FuelCard

    app, client = logged_in

    def add(name, ending="0012", archived=False):
        result = client.post(
            "/api/v1/fuel-cards",
            headers={"Origin": "http://127.0.0.1:5173"},
            json={
                "request_id": str(uuid4()),
                "identifier": "private-ref-" + uuid4().hex,
                "operator": "MOL",
                "last_four": ending,
                "name": name,
                "archived": archived,
            },
        )
        assert result.status_code == 201
        return result.json()["id"]

    first, second = add("Flota A"), add("Flota B")
    no_number = add("Flota 10%_test", None)
    add("Flota archiwum", archived=True)
    foreign = add("Flota obca")
    with app.state.sessions() as session:
        session.get(FuelCard, UUID(foreign)).source_account = account_key("another-source")
        session.commit()

    def find(q, limit=5):
        response = client.get("/api/v1/search", params={"q": q, "limit": limit})
        assert response.status_code == 200 and response.json()["cards_available"]
        return response.json()["cards"]

    assert find("fLoTa a") == [
        {"id": first, "label": "Flota A", "operator": "MOL", "last4": "0012"}
    ]
    assert [row["id"] for row in find("0012")] == [first, second]
    assert find("0012", 1) == find("Flota A")
    assert find("%_") == [
        {"id": no_number, "label": "Flota 10%_test", "operator": "MOL", "last4": None}
    ]
    assert find("private-ref") == []
