from datetime import date, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.core.models import Vehicle
from app.modules.auth.models import User
from app.modules.fleet.sync import account_key
from app.modules.fuel_cards.models import CardAssignment, FuelCard, FuelPurchase
from app.modules.trips.service import polish_day


def test_usage_counts_historical_fuel_stops_and_keeps_currencies_and_bases_separate(logged_in):
    app, client = logged_in
    day = date(2026, 10, 25)  # 25-hour Warsaw day
    start, end = polish_day(day)
    handover = start + timedelta(hours=5)
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        user = session.scalar(select(User.id))
        vehicles = [Vehicle(source_account=source, external_uid=name, name=name) for name in "ABC"]
        session.add_all(vehicles)
        session.flush()
        a, b, empty = [v.id for v in vehicles]
        card = FuelCard(
            source_account=source,
            name="Test",
            identifier="test",
            identifier_key="test",
            operator="MOL",
            operator_key="mol",
            status="active",
            kind="vehicle",
            vehicle_id=b,
            created_at=start,
            updated_at=start,
            search_text="test",
        )
        session.add(card)
        session.flush()
        session.add_all(
            [
                CardAssignment(
                    card_id=card.id,
                    vehicle_id=a,
                    started_at=start,
                    ended_at=handover,
                    started_by=user,
                    ended_by=user,
                ),
                CardAssignment(card_id=card.id, vehicle_id=b, started_at=handover, started_by=user),
            ]
        )

        def add(at, litres="10.1", amount="55.55", account=source, **changes):
            session.add(
                FuelPurchase(
                    card_id=card.id,
                    source_account=account,
                    occurred_at=at,
                    source_key=uuid4().hex,
                    source_file_hash="a" * 64,
                    source_row=2,
                    imported_by=user,
                    imported_at=end,
                    facts=dict(
                        {
                            "category": "fuel",
                            "unit": "L",
                            "quantity": litres,
                            "amount": amount,
                            "currency": "PLN",
                            "amount_basis": "source_unspecified",
                            "billed_amount": "51.00",
                        },
                        **changes,
                    ),
                )
            )

        add(start)
        add(start, "1.2", "6.10")
        add(start + timedelta(hours=1), "-0.2", "-1.05")
        add(handover, amount_basis="gross")
        add(end - timedelta(seconds=1), currency="EUR")
        add(end)
        add(start - timedelta(seconds=1))
        add(handover, category="adblue")
        add(handover, category="other")
        add(handover, unit="KG")
        add(handover, account="foreign")
        session.commit()
    params = {"vehicle_ids": [str(v) for v in (a, b, empty, a)], "from_day": day, "through": day}
    result = client.get("/api/v1/analytics/usage", params=params).json()
    first, second, missing = result["items"]
    assert first["fuel"] == {
        "refuelings": 1,
        "litres": "11.1",
        "corrections": 1,
        "expenses": [{"currency": "PLN", "basis": "source_unspecified", "amount": "60.60"}],
    }
    assert second["fuel"]["refuelings"] == 2
    assert missing["fuel"] is None
    assert result["summary"]["fuel"] == {
        "refuelings": 3,
        "litres": "31.3",
        "corrections": 1,
        "expenses": [
            {"currency": "EUR", "basis": "source_unspecified", "amount": "55.55"},
            {"currency": "PLN", "basis": "gross", "amount": "55.55"},
            {"currency": "PLN", "basis": "source_unspecified", "amount": "60.60"},
        ],
    }
