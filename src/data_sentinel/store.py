"""Local audit storage and conservative single-writer coordination."""

import json
import os
from contextlib import contextmanager
from pathlib import Path

import duckdb

DDL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id VARCHAR PRIMARY KEY, batch VARCHAR NOT NULL, executed_at VARCHAR NOT NULL,
    as_of VARCHAR NOT NULL, status VARCHAR NOT NULL, source_count BIGINT,
    target_count BIGINT, baseline_run VARCHAR, quality_score DOUBLE,
    config_json VARCHAR NOT NULL, input_hashes_json VARCHAR NOT NULL, duration_ms DOUBLE,
    engine_version VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS check_results (
    run_id VARCHAR NOT NULL, name VARCHAR NOT NULL, severity VARCHAR NOT NULL,
    status VARCHAR NOT NULL, observed_json VARCHAR NOT NULL, threshold_json VARCHAR NOT NULL,
    details_json VARCHAR NOT NULL, PRIMARY KEY (run_id, name)
);
CREATE TABLE IF NOT EXISTS incidents (
    incident_id VARCHAR PRIMARY KEY, run_id VARCHAR NOT NULL, check_name VARCHAR NOT NULL,
    severity VARCHAR NOT NULL, classification VARCHAR NOT NULL, state VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
    attempt_id VARCHAR PRIMARY KEY, run_id VARCHAR NOT NULL, attempted_at VARCHAR NOT NULL,
    status VARCHAR NOT NULL, error_type VARCHAR NOT NULL
);
"""


@contextmanager
def writer_lock(database: Path):
    database.parent.mkdir(parents=True, exist_ok=True)
    lock = database.with_suffix(database.suffix + ".lock")
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise RuntimeError(
            "Database writer lock exists; check active writer before recovery"
        ) from exc
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(str(os.getpid()))
        yield
    finally:
        lock.unlink()


def connect(database: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(database), config={"threads": 2, "memory_limit": "512MB"})
    con.execute("SET TimeZone = 'UTC'")
    con.execute(DDL)
    return con


def fetch_run(con: duckdb.DuckDBPyConnection, run_id: str) -> dict | None:
    result = con.execute("SELECT * FROM runs WHERE run_id = ?", [run_id])
    columns = [column[0] for column in result.description]
    row = result.fetchone()
    if row is None:
        return None
    run = dict(zip(columns, row, strict=True))
    checks = con.execute(
        """SELECT name, severity, status, observed_json, threshold_json,
        details_json FROM check_results WHERE run_id = ? ORDER BY name""",
        [run_id],
    ).fetchall()
    run["checks"] = [
        dict(
            name=c[0],
            severity=c[1],
            status=c[2],
            observed=json.loads(c[3]),
            threshold=json.loads(c[4]),
            details=json.loads(c[5]),
        )
        for c in checks
    ]
    return run
