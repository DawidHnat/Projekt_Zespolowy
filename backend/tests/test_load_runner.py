"""SCRUM-122: unit and integration tests for synthetic fleet generator and HTTP/DB load runner."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.modules.fleet.sync import account_key
from tools.load_runner import (
    UnsafeTargetError,
    assert_synthetic_base_url,
    assert_synthetic_database_url,
    generate_synthetic_fleet_rows,
    main,
    run_http_scenario,
    seed_synthetic_fleet,
)


def test_load_runner_refuses_vps_query_overrides_and_non_synthetic_dbs():
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_base_url("https://fleet-flow.pl")
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_base_url("http://57.129.179.53")
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_database_url("postgresql+psycopg://u:p@57.129.179.53:5432/fleet_flow_test")
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_database_url("postgresql+psycopg://u:p@127.0.0.1:5432/fleet_flow_prod")
    # Disallow host/service query parameter tunneling
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_database_url(
            "postgresql+psycopg://u:p@127.0.0.1:5432/fleet_flow_test?host=57.129.179.53"
        )
    # Disallow arbitrary on-disk sqlite files
    with pytest.raises(UnsafeTargetError):
        assert_synthetic_database_url("sqlite:///./production.db")

    # Local synthetic targets are allowed
    assert_synthetic_base_url("http://127.0.0.1:58000")
    assert_synthetic_database_url("postgresql+psycopg://e2e:x@127.0.0.1:5432/fleet_flow_test_e2e")
    assert_synthetic_database_url("sqlite:///:memory:")


@pytest.mark.parametrize("size", [100, 1000, 10000])
def test_synthetic_fleet_generator_scales_and_includes_gaps(size: int):
    vehicles, measurements = generate_synthetic_fleet_rows(size, source_account="synth-src")
    assert len(vehicles) == size
    assert len(measurements) < size
    assert any(not v["active"] for v in vehicles)
    assert any(m["latitude"] is None for m in measurements)
    assert any(m["speed_kmh"] and m["speed_kmh"] > 0 for m in measurements)


def test_seed_is_repeatable_and_cli_executes_real_http_benchmark(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)

    # First seed + repeat seed of same size must NOT hit IntegrityError.
    first = seed_synthetic_fleet(app.state.engine, count=100, source_account=source)
    second = seed_synthetic_fleet(app.state.engine, count=100, source_account=source)
    assert first["vehicles"] == 100
    assert second["removed"] == 100
    assert second["vehicles"] == 100
    assert second["measurements"] == 85

    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "report.json"
        rc = main(
            [
                "--mode",
                "all",
                "--base-url",
                "http://127.0.0.1:58000",
                "--source-account",
                source,
                "--size",
                "100",
                "--sessions",
                "1",
                "--iterations",
                "2",
                "--output",
                str(out_path),
            ],
            client_factory=lambda: client,
            engine=app.state.engine,
        )
        assert rc == 0
        report = json.loads(out_path.read_text(encoding="utf-8"))
        assert report["metadata"]["mode"] == "all"
        assert report["seeded"]["vehicles"] == 100
        assert len(report["endpoints"]) == 3
        for row in report["endpoints"]:
            assert row["requests"] == 2
            assert row["errors"] == 0
            assert row["p50_ms"] >= 0
            assert row["p95_ms"] >= row["p50_ms"]
            assert row["avg_sql_queries"] is not None and row["avg_sql_queries"] > 0


def test_http_scenario_counts_3xx_as_errors_closes_clients_and_validates_args():
    closed = []

    class RedirectClient:
        def get(self, _ep):
            return SimpleNamespace(status_code=302)

        def close(self):
            closed.append(True)

    with pytest.raises(ValueError):
        run_http_scenario(RedirectClient, sessions=0, iterations=1)

    stats = run_http_scenario(
        RedirectClient,
        endpoints=("/api/v1/fleet/summary",),
        sessions=2,
        iterations=2,
        close_clients=True,
    )
    assert stats[0].requests == 4
    assert stats[0].errors == 4
    assert len(closed) == 2

    # CLI refuses remote target before any write
    assert main(["--mode", "all", "--base-url", "https://fleet-flow.pl"]) == 2
