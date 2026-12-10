from copy import deepcopy

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
DRIVERS = "/api/v1/drivers"


def test_driver_rejected_edits_preserve_profile_identity_and_version(logged_in):
    _, client = logged_in
    first_name = "Ż" * 100
    identifier = "SYNTHETIC-" + "X" * 90
    created = client.post(
        DRIVERS,
        headers=ORIGIN,
        json={
            "phone": "+48 435 322 245",
            "first_name": first_name,
            "last_name": "Synthetic",
            "identifier": identifier,
            "categories": ["C+E", "B"],
        },
    )
    assert created.status_code == 201
    driver = created.json()
    path = f"{DRIVERS}/{driver['id']}"
    baseline = client.get(path)
    assert baseline.status_code == 200
    before = deepcopy(baseline.json())
    assert before["first_name"] == first_name
    assert before["identifier"] == identifier
    assert before["categories"] == ["B", "C+E"]

    rejected = [
        {"first_name": "Ż" * 101},
        {"last_name": "Ł" * 101},
        {"identifier": identifier + "X"},
        {"first_name": None},
        {"categories": None},
        {"categories": ["B", "B"]},
        {"categories": ["unknown"]},
        {"phone": "abc"},
        {"email": "invalid"},
        {},
    ]
    for changes in rejected:
        response = client.patch(
            path,
            headers=ORIGIN,
            json={"version": before["version"], **changes},
        )
        assert response.status_code == 422, changes
        current = client.get(path)
        assert current.status_code == 200
        assert current.json() == before, changes

    valid = client.patch(
        path,
        headers=ORIGIN,
        json={
            "version": before["version"],
            "last_name": "Ł" * 100,
            "categories": ["D", "B"],
        },
    )
    assert valid.status_code == 200
    updated = valid.json()
    assert updated["id"] == before["id"]
    assert updated["identifier"] == identifier
    assert updated["first_name"] == first_name
    assert updated["last_name"] == "Ł" * 100
    assert updated["categories"] == ["B", "D"]
    assert updated["version"] == before["version"] + 1
    assert client.get(path).json() == updated
