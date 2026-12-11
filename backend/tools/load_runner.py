"""SCRUM-122: Synthetic fleet generator (100/1k/10k) and HTTP/DB load runner.

Strictly refuses to run against non-synthetic databases or remote/VPS hosts.
Generates repeatable synthetic vehicles with varied telemetry statuses and
missing measurements (with safe idempotent cleanup of synthetic-only rows),
executes multi-session HTTP probes against list/map/summary, counts SQL queries
per endpoint, and records parameters, versions, and git SHA.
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
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session

ALLOWED_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
SYNTHETIC_DB_PREFIXES = ("fleet_flow_test", "fleet_flow_synth", "fleet_flow_bench")
FORBIDDEN_QUERY_PARAMS = frozenset({"host", "hostaddr", "service", "passfile"})
SYNTHETIC_SOURCE_PREFIX = "synth-load-"
SUPPORTED_SIZES = (100, 1000, 10000)


class UnsafeTargetError(RuntimeError):
    """Raised when the runner is pointed at a non-synthetic DB or remote/VPS host."""


def assert_synthetic_database_url(database_url: str) -> None:
    """Refuse any database URL that is not an explicitly isolated local synthetic DB."""
    if not database_url:
        raise UnsafeTargetError("DATABASE_URL is empty; refusing to run.")
    if database_url.startswith("sqlite://"):
        if database_url in ("sqlite://", "sqlite:///:memory:"):
            return
        # Only allow temporary synthetic sqlite files under system temp directory.
        raw_path = database_url.removeprefix("sqlite:///")
        if not raw_path:
            raise UnsafeTargetError("Refusing ambiguous sqlite:// URL.")
        resolved = Path(raw_path).resolve()
        temp_root = Path(tempfile.gettempdir()).resolve()
        in_temp = resolved == temp_root or temp_root in resolved.parents
        if not in_temp or "synth" not in resolved.name.lower():
            raise UnsafeTargetError(
                f"Refusing sqlite file '{resolved}': only :memory: or temp *synth* files allowed."
            )
        return

    parsed = urlsplit(database_url)
    host = (parsed.hostname or "").lower()
    db_name = parsed.path.lstrip("/").lower()
    query_keys = {k.lower() for k in parse_qs(parsed.query).keys()}
    bad_params = query_keys & FORBIDDEN_QUERY_PARAMS
    if bad_params:
        raise UnsafeTargetError(
            f"Refusing database URL with disallowed query parameters: {sorted(bad_params)}"
        )
    if host not in ALLOWED_LOCAL_HOSTS:
        raise UnsafeTargetError(
            f"Refusing non-local database host '{host}'. "
            "SCRUM-122 load runner only runs on localhost/127.0.0.1."
        )
    if not any(db_name.startswith(prefix) for prefix in SYNTHETIC_DB_PREFIXES):
        raise UnsafeTargetError(
            f"Refusing database '{db_name}': name must start with one of {SYNTHETIC_DB_PREFIXES}."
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
    """Deterministically generate synthetic vehicle + measurement rows with realistic gaps."""
    if count <= 0:
        raise ValueError("count must be positive")
    ts = now or datetime.now(UTC)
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


def cleanup_synthetic_fleet(engine, *, source_account: str) -> int:
    """Remove previously seeded synthetic rows for ``source_account`` safely."""
    from app.core.models import Measurement, SyncState, Vehicle

    assert_synthetic_database_url(str(engine.url))
    with Session(engine) as session:
        synth_ids = list(
            session.scalars(
                select(Vehicle.id).where(
                    Vehicle.source_account == source_account,
                    Vehicle.external_uid.like("synth-load-%"),
                )
            ).all()
        )
        if synth_ids:
            session.query(Measurement).filter(Measurement.vehicle_id.in_(synth_ids)).delete(
                synchronize_session=False
            )
            session.query(Vehicle).filter(Vehicle.id.in_(synth_ids)).delete(
                synchronize_session=False
            )
        session.query(SyncState).filter(SyncState.source_account == source_account).delete()
        session.commit()
    return len(synth_ids)


def seed_synthetic_fleet(
    engine,
    *,
    count: int,
    source_account: str,
    now: datetime | None = None,
    clean_existing: bool = True,
) -> dict[str, int]:
    """Insert synthetic fleet vehicles and measurements into an isolated local DB."""
    from app.core.models import Measurement, SyncState, Vehicle

    assert_synthetic_database_url(str(engine.url))
    removed = (
        cleanup_synthetic_fleet(engine, source_account=source_account) if clean_existing else 0
    )
    ts = now or datetime.now(UTC)
    vehicles, measurements = generate_synthetic_fleet_rows(
        count, source_account=source_account, now=ts
    )
    with Session(engine) as session:
        session.bulk_insert_mappings(Vehicle, vehicles)
        if measurements:
            session.bulk_insert_mappings(Measurement, measurements)
        session.add(
            SyncState(
                source_account=source_account,
                last_attempt_at=ts,
                last_success_at=ts,
            )
        )
        session.commit()
    return {"removed": removed, "vehicles": len(vehicles), "measurements": len(measurements)}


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
    close_clients: bool = False,
) -> list[EndpointStats]:
    """Run multi-session HTTP probes against list/map/summary and collect latency + SQL stats."""
    if sessions < 1 or iterations < 1:
        raise ValueError("sessions and iterations must be >= 1")
    results: list[EndpointStats] = []
    for endpoint in endpoints:
        latencies: list[float] = []
        errors = 0

        def _worker(_idx: int, ep: str = endpoint) -> tuple[list[float], int]:
            local_lat: list[float] = []
            local_err = 0
            client = client_factory()
            try:
                for _ in range(iterations):
                    t0 = time.perf_counter()
                    resp = client.get(ep)
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    local_lat.append(elapsed_ms)
                    # Only 2xx is a valid benchmark success; 3xx/4xx/5xx count as errors.
                    if not (200 <= resp.status_code < 300):
                        local_err += 1
            finally:
                if close_clients and hasattr(client, "close"):
                    client.close()
            return local_lat, local_err

        with ThreadPoolExecutor(max_workers=sessions) as pool:
            for local_lat, local_err in pool.map(_worker, range(sessions)):
                latencies.extend(local_lat)
                errors += local_err

        avg_sql: float | None = None
        if engine is not None:
            client = client_factory()
            try:
                _, q_count = measure_sql_queries(engine, lambda ep=endpoint, c=client: c.get(ep))
                avg_sql = float(q_count)
            finally:
                if close_clients and hasattr(client, "close"):
                    client.close()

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


def _make_authenticated_httpx_client(
    base_url: str, username: str | None, password: str | None
) -> httpx.Client:
    client = httpx.Client(base_url=base_url, timeout=30.0, follow_redirects=False)
    if username and password:
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password},
            headers={"Origin": base_url.rstrip("/")},
        )
        if resp.status_code != 200:
            client.close()
            raise RuntimeError(f"Synthetic login failed with HTTP {resp.status_code}")
    return client


def collect_run_metadata(size: int, sessions: int, iterations: int, mode: str) -> dict[str, Any]:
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
        "mode": mode,
        "fleet_size": size,
        "sessions": sessions,
        "iterations": iterations,
        "recorded_at": datetime.now(UTC).isoformat(),
    }


def main(
    argv: list[str] | None = None,
    *,
    client_factory=None,
    engine=None,
) -> int:
    parser = argparse.ArgumentParser(description="SCRUM-122 synthetic fleet load runner")
    parser.add_argument("--mode", choices=("seed", "benchmark", "all"), default="all")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL", ""))
    parser.add_argument("--base-url", default="http://127.0.0.1:58000")
    parser.add_argument("--source-account", default=None)
    parser.add_argument("--username", default=os.environ.get("LOAD_RUNNER_USERNAME"))
    parser.add_argument("--password", default=os.environ.get("LOAD_RUNNER_PASSWORD"))
    parser.add_argument("--size", type=int, choices=SUPPORTED_SIZES, default=100)
    parser.add_argument("--sessions", type=int, default=4)
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.sessions < 1 or args.iterations < 1:
        print("BLOCKED: --sessions and --iterations must be >= 1", file=sys.stderr)
        return 2

    try:
        if args.mode in ("seed", "all"):
            assert_synthetic_database_url(
                str(engine.url) if engine is not None else args.database_url
            )
        if args.mode in ("benchmark", "all"):
            assert_synthetic_base_url(args.base_url)
    except UnsafeTargetError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2

    owns_engine = engine is None and args.mode in ("seed", "all")
    db_engine = engine
    if owns_engine:
        db_engine = create_engine(args.database_url)

    seeded: dict[str, int] | None = None
    endpoint_stats: list[dict[str, Any]] = []
    try:
        if args.mode in ("seed", "all") and db_engine is not None:
            with db_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            source = args.source_account or f"{SYNTHETIC_SOURCE_PREFIX}{args.size}"
            seeded = seed_synthetic_fleet(db_engine, count=args.size, source_account=source)

        if args.mode in ("benchmark", "all"):
            factory = client_factory or (
                lambda: _make_authenticated_httpx_client(
                    args.base_url, args.username, args.password
                )
            )
            stats = run_http_scenario(
                factory,
                sessions=args.sessions,
                iterations=args.iterations,
                engine=db_engine,
                close_clients=client_factory is None,
            )
            endpoint_stats = [asdict(s) for s in stats]
    finally:
        if owns_engine and db_engine is not None:
            db_engine.dispose()

    payload = {
        "metadata": collect_run_metadata(args.size, args.sessions, args.iterations, args.mode),
        "seeded": seeded,
        "endpoints": endpoint_stats,
    }
    text_out = json.dumps(payload, indent=2)
    if args.output:
        args.output.write_text(text_out + "\n", encoding="utf-8")
    else:
        print(text_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
