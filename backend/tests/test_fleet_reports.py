"""SCRUM-50: Fleet reports JSON & CSV export tests."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime
from decimal import Decimal

from app.core.models import Driver, Vehicle
from app.modules.analytics.reports import neutralize_csv_cell
from app.modules.auth.models import User
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripAnnotation, TripStop


def _seed_control_fleet(app):
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        user = session.query(User).first()
        v1 = Vehicle(
            source_account=source,
            external_uid="rep-v1",
            name="=CMD|' /C calc'!A0 Łódź",
            license_plate="GD 50001",
            active=True,
        )
        v2 = Vehicle(
            source_account=source,
            external_uid="rep-v2",
            name="Autobus Żółć",
            license_plate="+1+1",
            active=True,
        )
        v_other = Vehicle(
            source_account="other-source",
            external_uid="rep-other",
            name="Obcy pojazd",
            license_plate="WA 99999",
            active=True,
        )
        d1 = Driver(
            source_account=source,
            display_name="Jan Kowalski",
            active=True,
            identifier="jk-1",
            identifier_key="jk-1",
        )
        d2 = Driver(
            source_account=source,
            display_name="@Anna Nowak",
            active=True,
            identifier="an-2",
            identifier_key="an-2",
        )
        session.add_all([v1, v2, v_other, d1, d2])
        session.flush()

        t1 = Trip(
            vehicle_id=v1.id,
            external_uid="t1",
            start_at=datetime(2026, 12, 1, 8, 0, tzinfo=UTC),
            end_at=datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
            distance_km=Decimal("120.500"),
            driver_id=d1.id,
        )
        t2 = Trip(
            vehicle_id=v1.id,
            external_uid="t2",
            start_at=datetime(2026, 12, 2, 10, 0, tzinfo=UTC),
            end_at=datetime(2026, 12, 2, 11, 0, tzinfo=UTC),
            distance_km=None,
            driver_id=d1.id,
        )
        t_excluded = Trip(
            vehicle_id=v1.id,
            external_uid="t3-excl",
            start_at=datetime(2026, 12, 2, 12, 0, tzinfo=UTC),
            end_at=datetime(2026, 12, 2, 13, 0, tzinfo=UTC),
            distance_km=Decimal("999.000"),
            driver_id=d1.id,
        )
        t_v2 = Trip(
            vehicle_id=v2.id,
            external_uid="t4",
            start_at=datetime(2026, 12, 3, 7, 0, tzinfo=UTC),
            end_at=datetime(2026, 12, 3, 8, 0, tzinfo=UTC),
            distance_km=Decimal("50.250"),
            driver_id=d2.id,
        )
        t_other = Trip(
            vehicle_id=v_other.id,
            external_uid="t-other",
            start_at=datetime(2026, 12, 1, 8, 0, tzinfo=UTC),
            end_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
            distance_km=Decimal("500.000"),
        )
        session.add_all([t1, t2, t_excluded, t_v2, t_other])
        session.flush()

        session.add(
            TripAnnotation(
                trip_id=t_excluded.id,
                excluded_at=datetime(2026, 12, 2, 14, 0, tzinfo=UTC),
                excluded_by=user.id,
                excluded_reason="duplikat",
                version=2,
                updated_by=user.id,
                updated_at=datetime(2026, 12, 2, 14, 0, tzinfo=UTC),
            )
        )
        session.add(
            TripStop(
                vehicle_id=v1.id,
                start_at=datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
                end_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
                duration_seconds=1800,
            )
        )
        session.commit()
        return {
            "v1_id": str(v1.id),
            "v2_id": str(v2.id),
            "v_other_id": str(v_other.id),
            "d1_id": str(d1.id),
            "d2_id": str(d2.id),
        }


def test_neutralize_csv_cell_blocks_formula_prefixes():
    assert neutralize_csv_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert neutralize_csv_cell("+1+1") == "'+1+1"
    assert neutralize_csv_cell("-42") == "'-42"
    assert neutralize_csv_cell("@HYPERLINK") == "'@HYPERLINK"
    assert neutralize_csv_cell("\t=1") == "'\t=1"
    assert neutralize_csv_cell("  =1") == "'  =1"
    assert neutralize_csv_cell("Autobus 1") == "Autobus 1"
    assert neutralize_csv_cell(None) == ""


def test_fleet_report_math_filters_pagination_and_full_csv_export(logged_in):
    app, client = logged_in
    ids = _seed_control_fleet(app)

    # Paginated JSON (page_size=1) still reports full summary across both vehicles
    r = client.get(
        "/api/v1/analytics/reports/fleet",
        params={
            "from_day": "2026-12-01",
            "through": "2026-12-05",
            "sort": "distance_km",
            "order": "desc",
            "page": 1,
            "page_size": 1,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["timezone"] == "Europe/Warsaw"
    assert body["total"] == 2
    assert len(body["items"]) == 1
    assert body["summary"]["total_vehicles"] == 2
    assert body["summary"]["trip_count"] == 3  # excluded trip omitted, other source omitted
    assert body["summary"]["distance_km"] == 170.75
    assert body["summary"]["missing_distance"] == 1
    assert body["summary"]["driving_seconds"] == 5400 + 3600 + 3600
    assert body["summary"]["stop_seconds"] == 1800

    first = body["items"][0]
    assert first["vehicle_id"] == ids["v1_id"]
    assert first["distance_km"] == 120.5
    assert first["trip_count"] == 2
    assert first["missing_distance"] == 1
    assert first["stop_seconds"] == 1800

    # CSV export includes full filtered dataset, UTF-8 BOM, Polish headers & neutralized formulas
    rcsv = client.get(
        "/api/v1/analytics/reports/fleet/export.csv",
        params={
            "from_day": "2026-12-01",
            "through": "2026-12-05",
            "sort": "distance_km",
            "order": "desc",
        },
    )
    assert rcsv.status_code == 200
    assert rcsv.headers["cache-control"] == "no-store"
    assert rcsv.content.startswith(b"\xef\xbb\xbf")
    text = rcsv.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert len(rows) == 3  # header + 2 vehicles
    assert rows[0][0] == "Pojazd"
    assert rows[0][4] == "Dystans [km]"
    assert rows[1][0].startswith("'=CMD|")
    assert "Łódź" in rows[1][0]
    assert rows[2][0] == "Autobus Żółć"
    assert rows[2][1] == "'+1+1"
    assert rows[2][10] == "'@Anna Nowak"

    # Driver filter omits stop_seconds (stops have no driver attribution) and narrows CSV
    rdrv = client.get(
        "/api/v1/analytics/reports/fleet",
        params={
            "from_day": "2026-12-01",
            "through": "2026-12-05",
            "driver_id": ids["d2_id"],
        },
    )
    assert rdrv.status_code == 200
    drv_body = rdrv.json()
    assert drv_body["total"] == 1
    assert drv_body["items"][0]["vehicle_id"] == ids["v2_id"]
    assert drv_body["items"][0]["stop_seconds"] is None

    # Cross-source vehicle isolation -> 404
    rother = client.get(
        "/api/v1/analytics/reports/fleet",
        params={
            "from_day": "2026-12-01",
            "through": "2026-12-05",
            "vehicle_id": ids["v_other_id"],
        },
    )
    assert rother.status_code == 404

    # Invalid date range (> 93 days or inverted) -> 422
    rbad = client.get(
        "/api/v1/analytics/reports/fleet",
        params={"from_day": "2026-12-10", "through": "2026-12-01"},
    )
    assert rbad.status_code == 422
