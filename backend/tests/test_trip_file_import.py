from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.core.models import Driver, Vehicle
from app.modules.auth.models import User
from app.modules.fleet.sync import account_key
from app.modules.trips.file_import import commit, preview
from app.modules.trips.file_parser import HEADERS, ReportError, read_reports
from app.modules.trips.models import Trip, TripAnnotation, TripFileEntry, TripFileImport


def row(**overrides):
    values = dict(
        zip(
            HEADERS,
            [
                "P01 - SYN 12345",
                "pn. 5.01.2026",
                time(9),
                time(10),
                timedelta(hours=1),
                1000,
                1012.5,
                12.5,
                "Synthetic start",
                "Synthetic end",
                "Not imported person",
            ],
            strict=True,
        )
    )
    values.update(overrides)
    return [values[k] for k in HEADERS]


def workbook(rows, *, extra=False, headers=HEADERS):
    book = Workbook()
    sheet = book.active
    sheet.append(list(headers))
    for values in rows:
        sheet.append(values)
    if extra:
        book.create_sheet("Helper").append(["Synthetic metadata"])
    data = BytesIO()
    book.save(data)
    return data.getvalue()


def seed(app, *, plate="SYN12345"):
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        v = Vehicle(
            source_account=source,
            external_uid="synthetic-file-vehicle",
            name="Synthetic vehicle",
            license_plate=plate,
            active=True,
        )
        session.add(v)
        session.commit()
        return source, v.id


def execute(app, source, report, **kwargs):
    with app.state.sessions() as session:
        actor = session.scalar(select(User).where(User.username == "test-user"))
        plan = preview(session, source, report, **kwargs)
        result = commit(
            session, source, report, actor=actor, expected_plan=plan["plan_sha256"], **kwargs
        )
        session.commit()
        return result


def test_actual_column_types_year_cutoff_and_overnight():
    report = read_reports(
        [
            workbook(
                [
                    row(**{"Dzień": "śr. 31.12.2025"}),
                    row(
                        **{
                            "Dzień": "czw. 1.01.2026",
                            "Czas rozpoczęcia": time(23, 50),
                            "Czas zakończenia": time(0, 10),
                            "Czas jazdy [h]": timedelta(minutes=20),
                        }
                    ),
                    row(**{"Dzień": "pt. 1.01.2027"}),
                ]
            )
        ]
    )
    assert report.outside_year == 2 and not report.errors
    assert len(report.rows) == 1
    assert report.rows[0].start == datetime(2026, 1, 1, 22, 50, tzinfo=UTC)
    assert report.rows[0].end == datetime(2026, 1, 1, 23, 10, tzinfo=UTC)


@pytest.mark.parametrize(
    "value,code",
    [(None, "MISSING_DISTANCE"), (-1, "NEGATIVE_DISTANCE"), (9999, "DISTANCE_REQUIRES_REVIEW")],
)
def test_invalid_distance_is_unknown_and_original_value_survives(value, code):
    report = read_reports([workbook([row(**{"Odległość [km]": value})])])
    assert report.rows[0].distance is None
    assert report.rows[0].issues == (code,)
    assert report.rows[0].source_values["distance_km"] == (
        str(value) if value is not None else None
    )


@pytest.mark.parametrize(
    "day,expected",
    [("ndz. 29.03.2026", "NONEXISTENT_LOCAL_TIME"), ("ndz. 25.10.2026", "AMBIGUOUS_LOCAL_TIME")],
)
def test_dst_does_not_invent_an_instant(day, expected):
    r = read_reports(
        [
            workbook(
                [
                    row(
                        **{
                            "Dzień": day,
                            "Czas rozpoczęcia": time(2, 15),
                            "Czas zakończenia": time(2, 30),
                            "Czas jazdy [h]": timedelta(minutes=15),
                        }
                    )
                ]
            )
        ]
    )
    assert not r.rows and r.errors[0]["code"] == expected


def test_formula_and_headers_are_not_executed_or_guessed():
    r = read_reports(
        [workbook([row(**{"Pozycja rozpoczęcia": '=HYPERLINK("https://invalid.example", "x")'})])]
    )
    assert r.errors[0]["code"] == "FORMULA_NOT_ALLOWED"
    with pytest.raises(ReportError, match="HEADERS_MISMATCH"):
        read_reports([workbook([row()], headers=["wrong", *HEADERS[1:]])])
    with pytest.raises(ReportError, match="INVALID_WORKBOOK"):
        read_reports([b"not an xlsx"])


def test_autumn_fold_backwards_clock_uses_reported_duration_not_next_day():
    report = read_reports(
        [
            workbook(
                [
                    row(
                        **{
                            "Dzień": "ndz. 25.10.2026",
                            "Czas rozpoczęcia": time(2, 45),
                            "Czas zakończenia": time(2, 15),
                            "Czas jazdy [h]": timedelta(minutes=30),
                        }
                    )
                ]
            )
        ]
    )
    assert not report.errors
    assert report.rows[0].end - report.rows[0].start == timedelta(minutes=30)


def test_xml_entities_and_file_limits_are_rejected_without_cell_contents():
    from zipfile import ZipFile

    from app.modules.trips.file_parser import MAX_FILE_BYTES, MAX_FILES

    source = BytesIO(workbook([row()]))
    target = BytesIO()
    with ZipFile(source) as original, ZipFile(target, "w") as edited:
        for name in original.namelist():
            data = original.read(name)
            if name == "xl/worksheets/sheet1.xml":
                data = b'<!DOCTYPE worksheet [<!ENTITY x "synthetic-private-value">]>' + data
            edited.writestr(name, data)
    with pytest.raises(ReportError, match="INVALID_WORKBOOK"):
        read_reports([target.getvalue()])
    with pytest.raises(ReportError, match="IMPORT_LIMIT"):
        read_reports([b"x"] * (MAX_FILES + 1))
    with pytest.raises(ReportError, match="IMPORT_LIMIT"):
        read_reports([b"x" * (MAX_FILE_BYTES + 1)])


@pytest.mark.parametrize(
    "row_index,code", [("500000000", "IMPORT_LIMIT"), ("1", "INVALID_WORKBOOK")]
)
def test_sparse_or_repeated_row_indices_cannot_bypass_limits(row_index, code):
    from zipfile import ZipFile

    source, target = BytesIO(workbook([row()])), BytesIO()
    with ZipFile(source) as original, ZipFile(target, "w") as edited:
        for name in original.namelist():
            data = original.read(name)
            if name == "xl/worksheets/sheet1.xml":
                data = data.replace(b'<row r="2">', f'<row r="{row_index}">'.encode())
            edited.writestr(name, data)
    with pytest.raises(ReportError, match=code):
        read_reports([target.getvalue()])


def test_preview_is_read_only_then_commit_is_idempotent_and_overlaps(logged_in):
    app, _ = logged_in
    source, vehicle_id = seed(app)
    r = read_reports([workbook([row()])])
    with app.state.sessions() as session:
        plan = preview(session, source, r)
        assert plan["summary"]["new_trips"] == 1
        assert not session.scalar(select(func.count()).select_from(Trip))
    first = execute(app, source, r)
    assert first["new_trips"] == 1
    second = execute(app, source, r)
    assert second["already_imported"] and second["import_id"] == first["import_id"]
    overlap = read_reports([workbook([row(), row(**{"Dzień": "wt. 6.01.2026"})], extra=True)])
    assert execute(app, source, overlap)["new_trips"] == 1
    with app.state.sessions() as session:
        assert session.scalar(select(func.count()).select_from(Trip)) == 2
        assert session.scalar(select(func.count()).select_from(Driver)) == 0
        assert session.scalar(select(func.count()).select_from(TripFileEntry)) == 2
        assert session.get(Vehicle, vehicle_id).name == "Synthetic vehicle"


@pytest.mark.parametrize("start_shift,end_shift", [(-1, 0), (0, 1), (-60, 60), (1800, 1801)])
def test_nearby_api_interval_is_a_conflict_not_another_file_trip(logged_in, start_shift, end_shift):
    app, _ = logged_in
    source, vid = seed(app)
    report = read_reports([workbook([row()])])
    incoming = report.rows[0]
    with app.state.sessions() as session:
        session.add(
            Trip(
                vehicle_id=vid,
                external_uid="existing-api",
                distance_km=incoming.distance,
                start_at=incoming.start + timedelta(seconds=start_shift),
                end_at=incoming.end + timedelta(seconds=end_shift),
            )
        )
        session.commit()
        plan = preview(session, source, report, keep_existing=True)
        assert plan["summary"]["new_trips"] == 0
        assert plan["errors"][0]["code"] == "AMBIGUOUS_TRIP_OVERLAP"
        actor = session.scalar(select(User).where(User.username == "test-user"))
        with pytest.raises(ReportError, match="UNRESOLVED_IMPORT"):
            commit(
                session,
                source,
                report,
                actor=actor,
                expected_plan=plan["plan_sha256"],
                keep_existing=True,
            )
        assert session.scalar(select(func.count()).select_from(Trip)) == 1
        assert not session.scalar(select(func.count()).select_from(TripFileImport))


def test_file_intervals_must_not_overlap_but_can_touch(logged_in):
    app, _ = logged_in
    source, _ = seed(app)
    overlap = read_reports(
        [
            workbook(
                [row(), row(**{"Czas rozpoczęcia": time(9, 30), "Czas zakończenia": time(10, 30)})]
            )
        ]
    )
    with app.state.sessions() as session:
        plan = preview(session, source, overlap)
        assert plan["summary"]["conflicts"] == 2 and plan["summary"]["new_trips"] == 0
    adjacent = read_reports(
        [workbook([row(), row(**{"Czas rozpoczęcia": time(10), "Czas zakończenia": time(11)})])]
    )
    assert execute(app, source, adjacent)["new_trips"] == 2


def test_changed_plan_source_isolation_and_admin_permission(logged_in):
    app, _ = logged_in
    source, vehicle_id = seed(app)
    r = read_reports([workbook([row()])])
    with app.state.sessions() as session:
        actor = session.scalar(select(User))
        with pytest.raises(ReportError, match="MAPPING_OUTSIDE_SOURCE"):
            preview(session, "other-source", r, mapping={r.rows[0].label: str(vehicle_id)})
        with pytest.raises(ReportError, match="PREVIEW_CHANGED"):
            commit(session, source, r, actor=actor, expected_plan="stale")
        actor.role = "viewer"
        with pytest.raises(ReportError, match="EDITOR_REQUIRED"):
            commit(session, source, r, actor=actor, expected_plan="stale")


@pytest.mark.parametrize(
    "role,active,allowed",
    [
        ("admin", True, True),
        ("editor", True, True),
        ("viewer", True, False),
        ("editor", False, False),
    ],
)
def test_operator_roles_match_fleet_write_permissions(logged_in, role, active, allowed):
    app, _ = logged_in
    source, _ = seed(app)
    report = read_reports([workbook([row()])])
    with app.state.sessions() as session:
        actor = session.scalar(select(User).where(User.username == "test-user"))
        actor.role, actor.active = role, active
        session.commit()
        plan = preview(session, source, report)
        if allowed:
            assert (
                commit(session, source, report, actor=actor, expected_plan=plan["plan_sha256"])[
                    "new_trips"
                ]
                == 1
            )
        else:
            with pytest.raises(ReportError, match="EDITOR_REQUIRED"):
                commit(session, source, report, actor=actor, expected_plan=plan["plan_sha256"])


def test_operator_permission_is_refetched_under_lock(logged_in):
    app, _ = logged_in
    source, _ = seed(app)
    report = read_reports([workbook([row()])])
    with app.state.sessions() as session:
        actor = session.scalar(select(User).where(User.username == "test-user"))
        session.expunge(actor)
    with app.state.sessions() as session:
        stored = session.get(User, actor.id)
        stored.role = "viewer"
        session.commit()
    with app.state.sessions() as session:
        plan = preview(session, source, report)
        with pytest.raises(ReportError, match="EDITOR_REQUIRED"):
            commit(session, source, report, actor=actor, expected_plan=plan["plan_sha256"])
        assert session.scalar(select(func.count()).select_from(Trip)) == 0


def test_receipts_require_a_session_and_allow_viewer_read(logged_in):
    app, client = logged_in
    source, _ = seed(app)
    execute(app, source, read_reports([workbook([row()])]))
    with app.state.sessions() as session:
        session.scalar(select(User).where(User.username == "test-user")).role = "viewer"
        session.commit()
    assert client.get("/api/v1/trips/file-imports").json()["total_trips"] == 1
    client.cookies.clear()
    assert client.get("/api/v1/trips/file-imports").status_code == 401


def test_explicit_historical_vehicle_is_archived_without_gps_or_driver(logged_in):
    app, _ = logged_in
    source = account_key(app.state.settings.webfleet_account)
    r = read_reports([workbook([row()])])
    assert preview_in_new_session(app, source, r)["summary"]["unmatched_labels"] == 1
    result = execute(app, source, r, historical_labels=[r.rows[0].label])
    assert result["new_historical_vehicles"] == 1
    with app.state.sessions() as session:
        v = session.scalar(select(Vehicle))
        assert v.archived and not v.active and v.is_manual
        assert v.external_uid is None and v.license_plate is None
        assert session.scalar(select(func.count()).select_from(Driver)) == 0


def preview_in_new_session(app, source, report):
    with app.state.sessions() as session:
        return preview(session, source, report)


def test_failed_transaction_leaves_no_partial_import(logged_in):
    app, _ = logged_in
    source, _ = seed(app)
    r = read_reports([workbook([row()])])
    with app.state.sessions() as session:
        actor = session.scalar(select(User))
        plan = preview(session, source, r)
        commit(session, source, r, actor=actor, expected_plan=plan["plan_sha256"])
        session.rollback()
    with app.state.sessions() as session:
        assert not session.scalar(select(func.count()).select_from(Trip))
        assert not session.scalar(select(func.count()).select_from(TripFileImport))


def test_existing_api_conflict_is_explicit_and_never_overwrites_annotation(logged_in):
    app, _ = logged_in
    source, vid = seed(app)
    r = read_reports([workbook([row()])])
    with app.state.sessions() as session:
        trip = Trip(
            vehicle_id=vid,
            external_uid="api-trip",
            start_at=r.rows[0].start,
            end_at=r.rows[0].end,
            distance_km=Decimal("20"),
        )
        session.add(trip)
        session.flush()
        session.add(
            TripAnnotation(
                trip_id=trip.id,
                purpose="Manual purpose",
                description="Keep this",
                version=2,
                updated_by=session.scalar(select(User.id)),
                updated_at=datetime.now(UTC),
            )
        )
        session.commit()
        tid = trip.id
    assert preview_in_new_session(app, source, r)["summary"]["conflicts"] == 1
    assert execute(app, source, r, keep_existing=True)["kept_existing"] == 1
    with app.state.sessions() as session:
        assert session.get(Trip, tid).distance_km == 20
        assert session.get(TripAnnotation, tid).purpose == "Manual purpose"


def test_import_receipts_and_partial_coverage_are_scoped_and_have_no_raw_cells(logged_in):
    from tests.test_contracts import validate_response

    app, client = logged_in
    source, vid = seed(app)
    report = read_reports([workbook([row()])])
    execute(app, source, report)
    response = client.get("/api/v1/trips/file-imports")
    validate_response("GET", "/trips/file-imports", response)
    data = response.json()
    assert data["total_trips"] == 1 and data["suggested"]["vehicle_id"] == str(vid)
    assert data["vehicles"][0]["trips"] == 1
    assert "Synthetic start" not in response.text and "Not imported person" not in response.text
    mileage = client.get(
        "/api/v1/trips/mileage",
        params={"vehicle_id": str(vid), "from_day": "2026-01-05", "through": "2026-01-05"},
    ).json()
    assert mileage["coverage"]["file_trips"] == 1
    assert mileage["coverage"]["state"] == "partial"
    assert mileage["summary"]["known_km"] == 12.5
    from dataclasses import replace

    app.state.settings = replace(app.state.settings, webfleet_account="another-synthetic-account")
    assert client.get("/api/v1/trips/file-imports").json()["total_trips"] == 0


def test_postgres_api_adopts_file_trip_and_keeps_annotation(postgres_logged_in):
    from uuid import UUID

    from app.modules.trips.importer import save_day
    from app.modules.trips.service import polish_day

    app, client = postgres_logged_in
    actor_id = UUID(client.get("/api/v1/auth/me").json()["user"]["id"])
    source = account_key(app.state.settings.webfleet_account)
    report = read_reports([workbook([row()])])
    with app.state.sessions() as session:
        actor = session.get(User, actor_id)
        vehicle = Vehicle(
            source_account=source,
            external_uid="synthetic-adopt-file",
            name="Synthetic vehicle",
            license_plate="SYN12345",
            active=True,
        )
        session.add(vehicle)
        session.flush()
        plan = preview(session, source, report)
        commit(session, source, report, actor=actor, expected_plan=plan["plan_sha256"])
        trip = session.scalar(select(Trip).where(Trip.vehicle_id == vehicle.id))
        tid = trip.id
        session.add(
            TripAnnotation(
                trip_id=tid,
                purpose="Keep manual purpose",
                version=2,
                updated_by=actor.id,
                updated_at=datetime.now(UTC),
            )
        )
        session.flush()
        lower, upper = polish_day(report.rows[0].start.date())
        save_day(session, vehicle, lower, upper, [], [], datetime.now(UTC))
        assert session.get(Trip, tid).withdrawn_at is None
        save_day(
            session,
            vehicle,
            lower,
            upper,
            [
                {
                    "tripid": "991212",
                    "objectuid": vehicle.external_uid,
                    "start_time": report.rows[0].start.isoformat(),
                    "end_time": report.rows[0].end.isoformat(),
                    "distance": 15000,
                }
            ],
            [],
            datetime.now(UTC),
        )
        session.flush()
        session.expire_all()
        assert (
            session.scalar(
                select(func.count()).select_from(Trip).where(Trip.vehicle_id == vehicle.id)
            )
            == 1
        )
        assert session.get(Trip, tid).distance_km == 15
        assert not session.get(Trip, tid).external_uid.startswith("xlsx:")
        assert session.get(TripAnnotation, tid).purpose == "Keep manual purpose"
        assert session.get(TripFileEntry, tid) is not None


def test_postgres_import_lock_is_shared_with_history_worker(postgres_logged_in):
    from hashlib import sha256
    from uuid import UUID

    from sqlalchemy import create_engine, text

    from app.modules.fleet.sync import source_lock_id

    app, client = postgres_logged_in
    actor_id = UUID(client.get("/api/v1/auth/me").json()["user"]["id"])
    source = account_key(app.state.settings.webfleet_account)
    engine = create_engine(app.state.settings.database_url)
    lock = source_lock_id(sha256(("trip-history:" + source).encode()).hexdigest())
    with engine.connect() as owner, app.state.sessions() as fixture:
        owner.execute(text("SELECT pg_advisory_lock(:key)"), {"key": lock})
        actor = fixture.get(User, actor_id)
        try:
            with engine.connect() as connection:
                from sqlalchemy.orm import Session

                with Session(connection) as session:
                    with pytest.raises(ReportError, match="IMPORT_BUSY"):
                        commit(
                            session,
                            source,
                            read_reports([workbook([row()])]),
                            actor=actor,
                            expected_plan="not-used-while-locked",
                        )
        finally:
            owner.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": lock})
    engine.dispose()


@pytest.mark.parametrize(
    "start_shift,end_shift,existing_api", [(-1, 0, False), (0, 1, False), (0, 1, True)]
)
def test_postgres_api_refuses_ambiguous_file_overlap_without_touching_annotation(
    postgres_logged_in, start_shift, end_shift, existing_api
):
    from uuid import UUID

    from app.integrations.webfleet.client import WebfleetError
    from app.modules.trips.importer import save_day
    from app.modules.trips.service import polish_day

    app, client = postgres_logged_in
    source = account_key(app.state.settings.webfleet_account)
    report = read_reports([workbook([row()])])
    incoming = report.rows[0]
    with app.state.sessions() as session:
        actor = session.get(User, UUID(client.get("/api/v1/auth/me").json()["user"]["id"]))
        vehicle = Vehicle(
            source_account=source,
            external_uid="synthetic-overlap-file",
            name="Synthetic vehicle",
            license_plate="SYN12345",
            active=True,
        )
        session.add(vehicle)
        session.flush()
        plan = preview(session, source, report)
        commit(session, source, report, actor=actor, expected_plan=plan["plan_sha256"])
        original = session.scalar(select(Trip).where(Trip.vehicle_id == vehicle.id))
        original_id = original.id
        session.add(
            TripAnnotation(
                trip_id=original.id,
                purpose="Keep manual purpose",
                version=2,
                updated_by=actor.id,
                updated_at=datetime.now(UTC),
            )
        )
        start = incoming.start + timedelta(seconds=start_shift)
        end = incoming.end + timedelta(seconds=end_shift)
        if existing_api:
            # Legacy ambiguous state must also block refresh of a known API UID.
            session.add(
                Trip(
                    vehicle_id=vehicle.id,
                    external_uid="991299",
                    start_at=start,
                    end_at=end,
                    distance_km=13,
                )
            )
        session.flush()
        lower, upper = polish_day(incoming.start.date())
        with pytest.raises(WebfleetError, match="AMBIGUOUS_FILE_HISTORY"):
            with session.begin_nested():
                save_day(
                    session,
                    vehicle,
                    lower,
                    upper,
                    [
                        {
                            "tripid": "991299",
                            "objectuid": vehicle.external_uid,
                            "start_time": start.isoformat(),
                            "end_time": end.isoformat(),
                            "distance": 15000,
                        }
                    ],
                    [],
                    datetime.now(UTC),
                )
        assert session.get(Trip, original_id).external_uid.startswith("xlsx:")
        assert session.get(Trip, original_id).distance_km == incoming.distance
        assert session.get(TripAnnotation, original_id).purpose == "Keep manual purpose"
        assert session.scalar(
            select(func.count()).select_from(Trip).where(Trip.vehicle_id == vehicle.id)
        ) == (2 if existing_api else 1)
