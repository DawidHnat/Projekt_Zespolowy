"""Authenticated driver images, reusing the fleet upload validator and scanner."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, Request, Response

from app.core.errors import ApiError
from app.modules.audit.service import record_audit_event
from app.modules.auth.models import User
from app.modules.auth.service import check_origin, current_user, editor
from app.modules.drivers.models import DriverPhoto
from app.modules.drivers.service import find_driver
from app.modules.fleet.documents import read_bounded_upload, validate_and_prepare_upload
from app.modules.fleet.sync import account_key

router = APIRouter(prefix="/api/v1/drivers", tags=["drivers"])
_limiter = anyio.CapacityLimiter(2)


def state(driver):
    return {"photo_version": driver.photo_version}


@router.put("/{driver_id}/photo", dependencies=[Depends(check_origin)])
async def put_photo(driver_id: UUID, request: Request, user: Annotated[User, Depends(editor)]):
    settings = request.app.state.settings
    source = account_key(settings.webfleet_account)
    with request.app.state.sessions() as session:
        find_driver(session, source, driver_id)
    name, mime, raw, _ = await read_bounded_upload(
        request, max_bytes=min(settings.upload_max_file_bytes, 10 * 1024 * 1024)
    )

    def prepare():
        image = validate_and_prepare_upload(
            kind="vehicle_photo",
            raw_filename=name,
            declared_mime=mime,
            raw_bytes=raw,
            max_bytes=min(settings.upload_max_file_bytes, 10 * 1024 * 1024),
            max_pixels=settings.upload_max_image_pixels,
            photo_max_edge_px=settings.upload_photo_max_edge_px,
        )
        store = request.app.state.attachment_store
        key, path = store.write_quarantine(image.payload)
        try:
            try:
                verdict = request.app.state.malware_scanner.scan(path, mime_type=image.mime_type)
            except Exception as exc:
                raise ApiError(
                    503, "SCANNER_UNAVAILABLE", "Kontrola zdjęcia jest niedostępna"
                ) from exc
            if verdict.status == "rejected":
                raise ApiError(422, "MALWARE_REJECTED", "Zdjęcie odrzucono")
            if verdict.status != "clean":
                raise ApiError(
                    503, "SCANNER_UNAVAILABLE", "Kontrola zdjęcia nie została zakończona"
                )
            return image
        finally:
            store.remove(key)

    async with _limiter:
        try:
            with anyio.fail_after(30):
                image = await anyio.to_thread.run_sync(prepare, abandon_on_cancel=True)
        except TimeoutError:
            raise ApiError(503, "SCANNER_UNAVAILABLE", "Kontrola zdjęcia trwa zbyt długo") from None

    def save():
        with request.app.state.sessions() as session:
            driver = find_driver(session, source, driver_id, lock=True)
            photo = session.get(DriverPhoto, driver.id)
            if photo is None:
                photo = DriverPhoto(driver_id=driver.id)
                session.add(photo)
            photo.content = image.payload
            photo.mime_type = image.mime_type
            photo.uploaded_by = user.id
            photo.updated_at = datetime.now(UTC)
            before = driver.photo_version
            driver.photo_version += 1
            record_audit_event(
                session,
                entity_type="driver",
                entity_id=driver.id,
                operation="driver.photo_updated",
                actor_id=user.id,
                source_account=source,
                changes={"photo_version": {"before": before, "after": driver.photo_version}},
                request=request,
            )
            session.commit()
            return state(driver)

    return await anyio.to_thread.run_sync(save)


@router.get("/{driver_id}/photo/content")
def content(driver_id: UUID, request: Request, _: Annotated[User, Depends(current_user)]):
    source = account_key(request.app.state.settings.webfleet_account)
    with request.app.state.sessions() as session:
        find_driver(session, source, driver_id)
        photo = session.get(DriverPhoto, driver_id)
        if photo is None:
            raise ApiError(404, "NOT_FOUND", "Nie dodano zdjęcia kierowcy")
        return Response(
            photo.content,
            media_type=photo.mime_type,
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": 'inline; filename="driver-photo"',
            },
        )


@router.delete("/{driver_id}/photo", dependencies=[Depends(check_origin)])
def delete_photo(driver_id: UUID, request: Request, user: Annotated[User, Depends(editor)]):
    source = account_key(request.app.state.settings.webfleet_account)
    with request.app.state.sessions() as session:
        driver = find_driver(session, source, driver_id, lock=True)
        photo = session.get(DriverPhoto, driver.id)
        if photo is None:
            raise ApiError(404, "NOT_FOUND", "Nie dodano zdjęcia kierowcy")
        session.delete(photo)
        before = driver.photo_version
        driver.photo_version += 1
        record_audit_event(
            session,
            entity_type="driver",
            entity_id=driver.id,
            operation="driver.photo_deleted",
            actor_id=user.id,
            source_account=source,
            changes={"photo_version": {"before": before, "after": driver.photo_version}},
            request=request,
        )
        session.commit()
        return state(driver)
