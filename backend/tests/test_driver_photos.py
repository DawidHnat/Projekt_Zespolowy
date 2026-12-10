import io
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy import select

from app.core.models import Driver
from app.modules.auth.models import User
from app.modules.drivers.models import DriverPhoto
from app.modules.fleet.documents import (
    PrivateAttachmentStore,
    SyntheticMalwareScanner,
    UnconfiguredMalwareScanner,
)
from app.modules.fleet.sync import account_key

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def test_private_driver_photo_survives_failed_replacement(logged_in, tmp_path):
    app, client = logged_in
    app.state.attachment_store = PrivateAttachmentStore(tmp_path)
    app.state.malware_scanner = SyntheticMalwareScanner()
    created = client.post(
        "/api/v1/drivers",
        headers=ORIGIN,
        json={
            "first_name": "Jan",
            "last_name": "Synthetic",
            "identifier": "photo-test",
            "phone": "+48 435 322 245",
        },
    ).json()
    path = f"/api/v1/drivers/{created['id']}/photo"
    image = io.BytesIO()
    Image.new("RGB", (40, 60), (30, 80, 120)).save(image, format="PNG")
    headers = {**ORIGIN, "Content-Type": "image/png", "X-Upload-Filename": "portrait.png"}
    assert client.put(path, content=b"invalid", headers=headers).status_code == 422
    assert client.get(path + "/content").status_code == 404
    saved = client.put(path, content=image.getvalue(), headers=headers)
    assert saved.status_code == 200 and saved.json()["photo_version"] == 1
    profile = client.get(f"/api/v1/drivers/{created['id']}").json()
    assert profile["has_photo"] and profile["photo_version"] == 1
    content = client.get(path + "/content")
    assert content.status_code == 200 and content.headers["cache-control"] == "no-store"
    assert Image.open(io.BytesIO(content.content)).size == (40, 60)
    app.state.malware_scanner = UnconfiguredMalwareScanner()
    assert client.put(path, content=image.getvalue(), headers=headers).status_code == 503
    assert client.get(path + "/content").content == content.content
    with app.state.sessions() as session:
        assert session.get(DriverPhoto, UUID(created["id"])).content == content.content
        other = Driver(display_name="Different source", source_account=account_key("other-source"))
        session.add(other)
        session.commit()
        other_id = other.id
    assert client.get(f"/api/v1/drivers/{other_id}/photo/content").status_code == 404
    assert (
        client.put(
            f"/api/v1/drivers/{other_id}/photo", content=image.getvalue(), headers=headers
        ).status_code
        == 404
    )
    assert (
        client.put(
            path, content=image.getvalue(), headers={**headers, "Origin": "https://evil.invalid"}
        ).status_code
        == 403
    )
    with app.state.sessions() as session:
        user = session.scalar(select(User).where(User.username == "test-user"))
        user.role = "viewer"
        session.commit()
    assert client.get(path + "/content").status_code == 200
    assert client.put(path, content=image.getvalue(), headers=headers).status_code == 403
    assert client.delete(path, headers=ORIGIN).status_code == 403
    with app.state.sessions() as session:
        user = session.scalar(select(User).where(User.username == "test-user"))
        user.role = "admin"
        session.commit()
    deleted = client.delete(path, headers=ORIGIN)
    assert deleted.status_code == 200 and deleted.json()["photo_version"] == 2
    assert client.get(path + "/content").status_code == 404
    assert not client.get(f"/api/v1/drivers/{created['id']}").json()["has_photo"]
    assert client.delete(path, headers=ORIGIN).status_code == 404
    assert client.get(f"/api/v1/drivers/{created['id']}").json()["photo_version"] == 2
    client.post("/api/v1/auth/logout", headers=ORIGIN)
    assert client.get(path + "/content").status_code == 401
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


def test_new_phone_is_required_but_legacy_records_remain_readable(logged_in):
    app, client = logged_in
    fields = {"first_name": "Jan", "last_name": "Synthetic", "identifier": "required-phone"}
    assert client.post("/api/v1/drivers", headers=ORIGIN, json=fields).status_code == 422
    for phone in (None, "", "435322245", "+0 123 456 789", "+48 123456789012345"):
        assert (
            client.post(
                "/api/v1/drivers", headers=ORIGIN, json={**fields, "phone": phone}
            ).status_code
            == 422
        )
    with app.state.sessions() as session:
        legacy = Driver(
            id=uuid4(),
            display_name="Legacy",
            source_account=account_key(app.state.settings.webfleet_account),
        )
        session.add(legacy)
        session.commit()
        identity = legacy.id
    path = f"/api/v1/drivers/{identity}"
    assert client.get(path).json()["phone"] is None
    assert client.patch(path, headers=ORIGIN, json={"version": 1, "phone": None}).status_code == 422
    assert (
        client.patch(
            path, headers=ORIGIN, json={"version": 1, "phone": "+44 123 456 789"}
        ).status_code
        == 200
    )
