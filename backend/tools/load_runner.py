"""SCRUM-122: Synthetic fleet generator (100/1k/10k) and HTTP/DB load runner.

Strictly refuses to run against non-synthetic databases or remote/VPS hosts.
Generates repeatable synthetic vehicles with varied telemetry statuses and
missing measurements, executes multi-session HTTP probes against list/map/summary,
counts SQL queries per endpoint, and records parameters, versions, and git SHA.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

ALLOWED_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
REQUIRED_DB_SUBSTRING = "test"
SUPPORTED_SIZES = (100, 1000, 10000)


class UnsafeTargetError(RuntimeError):
    """Raised when the runner is pointed at a non-synthetic DB or remote/VPS host."""


def assert_synthetic_database_url(database_url: str) -> None:
    """Refuse any database URL that is not an explicitly local synthetic test DB."""
    if not database_url:
        raise UnsafeTargetError("DATABASE_URL is empty; refusing to run.")
    if database_url.startswith("sqlite://"):
        return
    parsed = urlsplit(database_url)
    host = (parsed.hostname or "").lower()
    db_name = parsed.path.lstrip("/").lower()
    if host not in ALLOWED_LOCAL_HOSTS:
        raise UnsafeTargetError(
            f"Refusing non-local database host '{host}'. "
            "SCRUM-122 load runner only runs on localhost/127.0.0.1."
        )
    if REQUIRED_DB_SUBSTRING not in db_name and "synth" not in db_name and "bench" not in db_name:
        raise UnsafeTargetError(
            f"Refusing database '{db_name}': name must include 'test', 'synth', or 'bench'."
        )


def assert_synthetic_base_url(base_url: str) -> None:
    """Refuse any HTTP target that is not localhost/127.0.0.1 (blocks VPS/production)."""
    parsed = urlsplit(base_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or host not in ALLOWED_LOCAL_HOSTS:
        raise UnsafeTargetError(
            f"Refusing non-local HTTP target '{base_url}'. "
            "SCRUM-122 load runner never targets a VPS or remote host."
        )


def generate_synthetic_fleet_rows(
    count: int,
    *,
    source_account: str,
    now: datetime | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministically generate synthetic vehicle + measurement rows with realistic gaps.

    Distribution:
    - 15% vehicles have NO measurements at all (missing telemetry)
    - 15% vehicles have stale measurements (> 2 hours old)
    - 10% vehicles have missing GPS coordinates (lat/lon = None)
    - 10% vehicles are inactive (active = False)
    - Remaining vehicles mix driving (speed > 0) and stopped (speed = 0)
    """
    if count <= 0:
        raise ValueError("count must be positive")
    ts = now or datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    vehicles: list[dict[str, Any]] = []
    measurements: list[dict[str, Any]] = []
    for idx in range(count):
        vid = uuid4()
        active = (idx % 10) != 9
        vehicles.append(
            {
                "id": vid,
                "source_account": source_account,
                "external_uid": f"synth-load-{idx:05d}",
                "name": f"SYNTH {idx:05d}",
                "number": f"S-{idx:05d}",
                "license_plate": f"SY {idx:05d}",
                "vehicle_type": "dostawczy" if idx % 3 else "ciezarowy",
                "active": active,
            }
        )
        bucket = idx % 20
        if bucket in (0, 1, 2):
            # 15%: no measurement row at all
            continue
        is_stale = bucket in (3, 4, 5)
        missing_gps = bucket in (6, 7)
        recorded = ts - (
            timedelta(hours=4, minutes=idx % 60) if is_stale else timedelta(seconds=idx % 120)
        )
        lat = None if missing_gps else Decimal(f"{54.30 + (idx % 500) * 0.0005:.6f}")
        lon = None if missing_gps else Decimal(f"{18.50 + (idx % 500) * 0.0005:.6f}")
        speed = (
            Decimal("0.00") if (idx % 2 == 0 or missing_gps) else Decimal(f"{30 + (idx % 60)}.00")
        )
        measurements.append(
            {
                "id": uuid4(),
                "vehicle_id": vid,
                "received_at": recorded,
                "measured_at": recorded,
                "latitude": lat,
                "longitude": lon,
                "speed_kmh": speed,
                "odometer_km": Decimal(f"{10000 + idx * 17}.500"),
                "ignition_on": speed > 0,
                "address": None if missing_gps else f"Synthetic Street {idx}",
            }
        )
    return vehicles, measurements


def seed_synthetic_fleet(
    engine,
    *,
    count: int,
    source_account: str,
    now: datetime | None = None,
) -> dict[str, int]:
    """Insert synthetic fleet vehicles and measurements into an isolated local DB."""
    from app.core.models import Measurement, SyncState, Vehicle

    assert_synthetic_database_url(str(engine.url))
    ts = now or datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    vehicles, measurements = generate_synthetic_fleet_rows(
        count, source_account=source_account, now=ts
    )
    with Session(engine) as session:
        session.bulk_insert_mappings(Vehicle, vehicles)
        if measurements:
            session.bulk_insert_mappings(Measurement, measurements)
        if session.get(SyncState, source_account) is None:
            session.add(
                SyncState(
                    source_account=source_account,
                    last_attempt_at=ts,
                    last_success_at=ts,
                )
            )
        session.commit()
    return {"vehicles": len(vehicles), "measurements": len(measurements)}


@dataclass
class EndpointStats:
    endpoint: str
    requests: int
    errors: int
    p50_ms: float
    p95_ms: float
    max_ms: float
    avg_sql_queries: float | None = None


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, math.ceil((p / 100.0) * len(ordered)) - 1))
    return round(ordered[k], 2)


def measure_sql_queries(engine, fn) -> tuple[Any, int]:
    """Execute ``fn()`` while counting SQL statements issued on ``engine``."""
    counter = {"queries": 0}

    def _before_cursor_execute(*_args, **_kwargs):
        counter["queries"] += 1

    event.listen(engine, "before_cursor_execute", _before_cursor_execute)
    try:
        result = fn()
    finally:
        event.remove(engine, "before_cursor_execute", _before_cursor_execute)
    return result, counter["queries"]


def run_http_scenario(
    client_factory,
    *,
    endpoints: tuple[str, ...] = (
        "/api/v1/fleet/vehicles?page=1&page_size=50",
        "/api/v1/fleet/map",
        "/api/v1/fleet/summary",
    ),
    sessions: int = 4,
    iterations: int = 3,
    engine=None,
) -> list[EndpointStats]:
    """Run multi-session HTTP probes against list/map/summary and collect latency + SQL stats."""
    results: list[EndpointStats] = []
    for endpoint in endpoints:
        latencies: list[float] = []
        errors = 0

        def _worker(_idx: int, ep: str = endpoint) -> tuple[list[float], int]:
            local_lat: list[float] = []
            local_err = 0
            client = client_factory()
            for _ in range(iterations):
                t0 = time.perf_counter()
                resp = client.get(ep)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                local_lat.append(elapsed_ms)
                if resp.status_code >= 400:
                    local_err += 1
            return local_lat, local_err

        with ThreadPoolExecutor(max_workers=max(1, sessions)) as pool:
            for local_lat, local_err in pool.map(_worker, range(sessions)):
                latencies.extend(local_lat)
                errors += local_err

        avg_sql: float | None = None
        if engine is not None:
            client = client_factory()
            _, q_count = measure_sql_queries(engine, lambda ep=endpoint, c=client: c.get(ep))
            avg_sql = float(q_count)

        results.append(
            EndpointStats(
                endpoint=endpoint,
                requests=len(latencies),
                errors=errors,
                p50_ms=round(statistics.median(latencies), 2) if latencies else 0.0,
                p95_ms=percentile(latencies, 95),
                max_ms=round(max(latencies), 2) if latencies else 0.0,
                avg_sql_queries=avg_sql,
            )
        )
    return results


def collect_run_metadata(size: int, sessions: int, iterations: int) -> dict[str, Any]:
    sha = "unknown"
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        pass
    return {
        "git_sha": sha,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "fleet_size": size,
        "sessions": sessions,
        "iterations": iterations,
        "recorded_at": datetime.now(UTC).isoformat(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SCRUM-122 synthetic fleet load runner")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL", ""))
    parser.add_argument("--base-url", default="http://127.0.0.1:58000")
    parser.add_argument("--size", type=int, choices=SUPPORTED_SIZES, default=100)
    parser.add_argument("--sessions", type=int, default=4)
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)

    try:
        assert_synthetic_database_url(args.database_url)
        assert_synthetic_base_url(args.base_url)
    except UnsafeTargetError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2

    engine = create_engine(args.database_url)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        source = f"synth-load-{args.size}"
        seeded = seed_synthetic_fleet(engine, count=args.size, source_account=source)
    finally:
        engine.dispose()

    payload = {
        "metadata": collect_run_metadata(args.size, args.sessions, args.iterations),
        "seeded": seeded,
        "note": (
            "Seed completed on isolated synthetic DB; run against local authenticated HTTP server."
        ),
    }
    text_out = json.dumps(payload, indent=2)
    if args.output:
        args.output.write_text(text_out + "\n", encoding="utf-8")
    else:
        print(text_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
