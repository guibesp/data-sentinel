"""Immutable batch assessments with atomic run/check/incident publication."""

import hashlib
import json
import logging
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from data_sentinel import __version__
from data_sentinel.checks import evaluate
from data_sentinel.config import load_config
from data_sentinel.ingest import FILES, ingest
from data_sentinel.store import connect, fetch_run, writer_lock

LOG = logging.getLogger("data_sentinel")


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamp must include a UTC offset")
    return parsed.astimezone(UTC)


def run_batch(
    directory: Path,
    database: Path,
    as_of: datetime,
    config_path: Path | None = None,
    batch: str = "orders",
    baseline_run: str | None = None,
) -> dict:
    if as_of.tzinfo is None or not batch.strip():
        raise ValueError("An aware reference timestamp and non-empty batch are required")
    as_of = as_of.astimezone(UTC)
    config = load_config(config_path)
    # Snapshot each file once: checks and identity operate on the same captured bytes.
    inputs = {name: (directory / name).read_bytes() for name in FILES}
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in inputs.items()}
    identity = {
        "inputs": hashes,
        "config": config,
        "as_of": as_of.isoformat(),
        "batch": batch,
        "baseline": baseline_run,
        "version": __version__,
    }
    run_id = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    started = time.perf_counter()
    with writer_lock(database), connect(database) as con:
        previous = fetch_run(con, run_id)
        if previous:
            LOG.info(json.dumps({"event": "run_reused", "run_id": run_id}))
            return previous
        baseline = None
        if baseline_run:
            reference = fetch_run(con, baseline_run)
            if not reference or reference["status"] != "passed" or reference["batch"] != batch:
                raise ValueError("Baseline must be a passed run from the same batch population")
            if parse_time(reference["as_of"]) > as_of:
                raise ValueError("Baseline cannot be newer than the assessment reference")
            baseline = reference["target_count"]
        try:
            con.execute("BEGIN TRANSACTION")
            ingest(con, inputs)
            results = evaluate(con, config, as_of, baseline)
            counts = [
                con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("source_orders", "target_orders")
            ]
            failed = [r for r in results if r["status"] == "failed"]
            assessed = [r for r in results if r["status"] != "skipped"]
            score = 100 * sum(r["status"] == "passed" for r in assessed) / len(assessed)
            con.execute(
                "INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [
                    run_id,
                    batch,
                    datetime.now(UTC).isoformat(),
                    as_of.isoformat(),
                    "failed" if failed else "passed",
                    *counts,
                    baseline_run,
                    score,
                    json.dumps(config, sort_keys=True),
                    json.dumps(hashes, sort_keys=True),
                    (time.perf_counter() - started) * 1000,
                    __version__,
                ],
            )
            for result in results:
                con.execute(
                    "INSERT INTO check_results VALUES (?,?,?,?,?,?,?)",
                    [
                        run_id,
                        result["name"],
                        result["severity"],
                        result["status"],
                        json.dumps(result["observed"]),
                        json.dumps(result["threshold"]),
                        json.dumps(result["details"]),
                    ],
                )
            for result in failed:
                classification = (
                    "reconciliation"
                    if result["name"]
                    in {
                        "missing_records",
                        "unexpected_records",
                        "volume_difference",
                        "value_mismatch",
                    }
                    else "data_quality"
                )
                con.execute(
                    "INSERT INTO incidents VALUES (?,?,?,?,?,?)",
                    [
                        f"{run_id}:{result['name']}",
                        run_id,
                        result["name"],
                        result["severity"],
                        classification,
                        "open",
                    ],
                )
            con.execute("COMMIT")
        except Exception as exc:
            con.execute("ROLLBACK")
            con.execute(
                "INSERT INTO attempts VALUES (?,?,?,?,?)",
                [
                    uuid.uuid4().hex,
                    run_id,
                    datetime.now(UTC).isoformat(),
                    "error",
                    type(exc).__name__,
                ],
            )
            LOG.error(
                json.dumps(
                    {"event": "run_error", "run_id": run_id, "error_type": type(exc).__name__}
                )
            )
            raise
        LOG.info(
            json.dumps(
                {
                    "event": "run_completed",
                    "run_id": run_id,
                    "status": "failed" if failed else "passed",
                    "counts": counts,
                    "failed_checks": len(failed),
                    "duration_ms": (time.perf_counter() - started) * 1000,
                }
            )
        )
        return fetch_run(con, run_id)
