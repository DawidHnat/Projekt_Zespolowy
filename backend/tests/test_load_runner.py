"""SCRUM-122: unit and integration tests for synthetic fleet generator and HTTP/DB load runner."""

from __future__ import annotations

import pytest

from app.modules.fleet.sync import account_key
from tools.load_runner import (
    UnsafeTargetError,
    assert_synthetic_base_url,
    assert_synthetic_database_url,
    generate_synthetic_fleet_rows,
    run_http_scenario,
    seed_synthetic_fleet,
)


def test_load_runner_refuses_vps_and_non_synthetic_targets():
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_base_url("https://fleet-flow.pl")
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_base_url("http://57.129.179.53")
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_database_url("postgresql+psycopg://u:p@57.129.179.53:5432/fleet_flow_test")
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_database_url("postgresql+psycopg://u:p@127.0.0.1:5432/fleet_flow_prod")

    # Local synthetic targets are allowed
    assert_synthetic_base_url("http://127.0.0.1:58000")
    assert_synthetic_database_url("postgresql+psycopg://e2e:x@127.0.0.1:5432/fleet_flow_test_e2e")


@pytest.mark.parametrize("size", [100, 1000, 10000])
def test_synthetic_fleet_generator_scales_and_includes_gaps(size: int):
    vehicles, measurements = generate_synthetic_fleet_rows(size, source_account="synth-src")
    assert len(vehicles) == size
    # 15% of vehicles intentionally have no measurement rows
    assert len(measurements) < size
    assert any(not v["active"] for v in vehicles)
    assert any(m["latitude"] is None for m in measurements)
    assert any(m["speed_kmh"] and m["speed_kmh"] > 0 for m in measurements)


def test_seed_and_http_load_scenario_counts_sql_and_latencies(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    seeded = seed_synthetic_fleet(app.state.engine, count=100, source_account=source)
    assert seeded["vehicles"] == 100
    assert seeded["measurements"] == 85

    stats = run_http_scenario(
        lambda: client,
        sessions=1,
        iterations=3,
        engine=app.state.engine,
    )
    assert len(stats) == 3
    for row in stats:
        assert row.requests == 3
        assert row.errors == 0
        assert row.p50_ms >= 0
        assert row.p95_ms >= row.p50_ms
        assert row.avg_sql_queries is not None and row.avg_sql_queries > 0
