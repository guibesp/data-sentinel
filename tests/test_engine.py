import json
from datetime import timedelta

import duckdb
import pytest

from data_sentinel.config import load_config
from data_sentinel.engine import parse_time, run_batch
from data_sentinel.export import export_run, validate_snapshot
from data_sentinel.store import writer_lock
from data_sentinel.synthetic import generate

AS_OF = parse_time("2026-12-27T12:00:00Z")


def prepare(tmp_path, scenario="healthy"):
    directory = tmp_path / scenario
    generate(directory, scenario, AS_OF)
    return directory, tmp_path / "sentinel.duckdb"


def test_idempotent_replay_preserves_audit_and_incidents(tmp_path):
    directory, database = prepare(tmp_path, "mixed")
    first = run_batch(directory, database, AS_OF)
    replay = run_batch(directory, database, AS_OF)
    assert replay == first
    assert first["status"] == "failed"
    with duckdb.connect(str(database)) as con:
        assert con.execute("SELECT count(*) FROM runs").fetchone()[0] == 1
        failures = sum(c["status"] == "failed" for c in first["checks"])
        assert con.execute("SELECT count(*) FROM incidents").fetchone()[0] == failures
        assert con.execute("SELECT count(*) FROM check_results").fetchone()[0] == 11


def test_changed_input_configuration_and_time_create_new_evidence(tmp_path):
    directory, database = prepare(tmp_path)
    first = run_batch(directory, database, AS_OF)
    later = run_batch(directory, database, AS_OF + timedelta(hours=1))
    config = tmp_path / "rules.json"
    config.write_text('{"freshness_hours": 0}')
    changed = run_batch(directory, database, AS_OF, config)
    rows = json.loads((directory / "target.json").read_text())
    rows.pop()
    (directory / "target.json").write_text(json.dumps(rows))
    mutated = run_batch(directory, database, AS_OF)
    assert len({r["run_id"] for r in (first, later, changed, mutated)}) == 4
    assert first["status"] == "passed"
    assert changed["status"] == mutated["status"] == "failed"


def test_baseline_is_explicit_trusted_and_same_population(tmp_path):
    directory, database = prepare(tmp_path)
    healthy = run_batch(directory, database, AS_OF)
    volume, _ = prepare(tmp_path, "volume")
    result = run_batch(volume, database, AS_OF, baseline_run=healthy["run_id"])
    anomaly = next(c for c in result["checks"] if c["name"] == "volume_anomaly")
    assert anomaly["observed"] == 0.5
    assert anomaly["status"] == "failed"
    for baseline, batch in (
        ("missing", "orders"),
        (result["run_id"], "orders"),
        (healthy["run_id"], "different"),
    ):
        with pytest.raises(ValueError):
            run_batch(volume, database, AS_OF, batch=batch, baseline_run=baseline)


def test_execution_failure_rolls_back_and_recovers(tmp_path, monkeypatch):
    directory, database = prepare(tmp_path)
    import data_sentinel.engine as engine

    original = engine.evaluate

    def fail(*args):
        raise RuntimeError("injected after ingestion")

    monkeypatch.setattr(engine, "evaluate", fail)
    with pytest.raises(RuntimeError):
        run_batch(directory, database, AS_OF)
    with duckdb.connect(str(database)) as con:
        for table in ("runs", "check_results", "incidents"):
            assert con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        assert con.execute("SELECT error_type FROM attempts").fetchone()[0] == "RuntimeError"
    monkeypatch.setattr(engine, "evaluate", original)
    assert run_batch(directory, database, AS_OF)["status"] == "passed"


def test_malformed_input_is_error_not_rule_violation(tmp_path):
    directory, database = prepare(tmp_path)
    (directory / "target.json").write_text('{"wrong": "shape"}')
    with pytest.raises(ValueError):
        run_batch(directory, database, AS_OF)
    with duckdb.connect(str(database)) as con:
        assert con.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM attempts").fetchone()[0] == 1


def test_writer_lock_blocks_overlap_and_cleans_after_exception(tmp_path):
    database = tmp_path / "sentinel.duckdb"
    with pytest.raises(ValueError), writer_lock(database):
        with pytest.raises(RuntimeError), writer_lock(database):
            pass
        raise ValueError("simulate crash within context")
    with writer_lock(database):
        assert database.with_suffix(".duckdb.lock").exists()


@pytest.mark.parametrize(
    "scenario,check,observed",
    [
        ("missing", "missing_records", 1),
        ("duplicate", "duplicate_keys", 1),
        ("null", "null_required", 1),
        ("orphan", "referential_integrity", 1),
        ("schema", "schema_drift", 1),
        ("stale", "freshness", 48),
        ("volume", "volume_difference", 50),
        ("mismatch", "value_mismatch", 1),
        ("invalid_timestamp", "timestamp_validity", 1),
        ("empty", "missing_records", 100),
        ("unexpected", "unexpected_records", 1),
    ],
)
def test_injected_scenarios_detect_real_violations(tmp_path, scenario, check, observed):
    directory, database = prepare(tmp_path, scenario)
    result = run_batch(directory, database, AS_OF)
    evidence = next(c for c in result["checks"] if c["name"] == check)
    assert result["status"] == "failed"
    assert evidence["status"] == "failed"
    assert evidence["observed"] == observed


def test_export_uses_measured_results_and_preserves_existing_package(tmp_path):
    directory, database = prepare(tmp_path, "missing")
    result = run_batch(directory, database, AS_OF)
    output = tmp_path / "public"
    snapshot = export_run(database, result["run_id"], output)
    validate_snapshot(snapshot, output)
    metrics = {m["name"]: m["value"] for m in snapshot["metrics"]}
    assert metrics["source_rows"] == 100
    assert metrics["target_rows"] == 99
    assert metrics["failed_checks"] == 2
    assert snapshot["repository_url"] == "https://github.com/guibesp/data-sentinel"
    evidence = json.loads((output / "evidence.json").read_text())
    assert evidence["run_id"] == result["run_id"]
    assert evidence["checks"] == result["checks"]
    with pytest.raises(FileExistsError):
        export_run(database, result["run_id"], output)
    snapshot["case_study"] = "../outside.md"
    with pytest.raises(ValueError):
        validate_snapshot(snapshot, output)


@pytest.mark.parametrize(
    "rules",
    [
        {"volume_tolerance": -1},
        {"volume_tolerance": 2},
        {"freshness_hours": True},
        {"freshness_hours": float("nan")},
        {"required_columns": ["sql injection"]},
        {"severities": {"unknown": "warning"}},
        {"severities": {"freshness": "urgent"}},
        {"unsupported": 1},
        {"expected_schema": {}},
        {"required_columns": ["amount", "amount"]},
    ],
)
def test_invalid_configuration_rejected(tmp_path, rules):
    config = tmp_path / "rules.json"
    config.write_text(json.dumps(rules))
    with pytest.raises(ValueError):
        load_config(config)


def test_generator_is_seeded_and_preserves_existing_evidence(tmp_path):
    left = tmp_path / "left"
    right = tmp_path / "right"
    generate(left, "mixed", AS_OF)
    generate(right, "mixed", AS_OF)
    assert {p.name: p.read_bytes() for p in left.iterdir()} == {
        p.name: p.read_bytes() for p in right.iterdir()
    }
    with pytest.raises(FileExistsError):
        generate(left, "mixed", AS_OF)


def test_reference_requires_timezone():
    with pytest.raises(ValueError):
        parse_time("2026-12-27T12:00:00")


@pytest.mark.parametrize("filename", ["source.csv", "customers.json"])
def test_invalid_trusted_reference_keys_are_ingestion_errors(tmp_path, filename):
    directory, database = prepare(tmp_path)
    path = directory / filename
    if filename == "source.csv":
        lines = path.read_text().splitlines()
        lines.append(lines[1])
        path.write_text("\n".join(lines) + "\n")
    else:
        path.write_text('[{"customer_id":"0"},{"customer_id":"0"}]')
    with pytest.raises(ValueError):
        run_batch(directory, database, AS_OF)
    with duckdb.connect(str(database)) as con:
        assert con.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
        assert con.execute("SELECT count(*) FROM attempts").fetchone()[0] == 1


def test_explicit_utc_session_and_persisted_engine_version(tmp_path):
    from data_sentinel import __version__
    from data_sentinel.store import connect

    directory, database = prepare(tmp_path)
    with connect(database) as con:
        assert con.execute("SELECT current_setting('TimeZone')").fetchone()[0] == "UTC"
    result = run_batch(directory, database, AS_OF)
    assert result["engine_version"] == __version__
