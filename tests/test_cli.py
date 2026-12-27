import json
import subprocess
import sys

from data_sentinel.cli import demo


def invoke(*arguments):
    return subprocess.run(
        [sys.executable, "-m", "data_sentinel.cli", *map(str, arguments)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_exit_codes_json_logs_and_history(tmp_path):
    directory = tmp_path / "input"
    database = tmp_path / "sentinel.duckdb"
    generated = invoke(
        "generate",
        "--output",
        directory,
        "--scenario",
        "missing",
        "--as-of",
        "2026-12-27T12:00:00Z",
    )
    assert generated.returncode == 0
    result = invoke(
        "run", "--input", directory, "--database", database, "--as-of", "2026-12-27T12:00:00Z"
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["status"] == "failed"
    assert json.loads(result.stderr)["event"] == "run_completed"
    history = invoke("history", "--database", database)
    assert history.returncode == 0
    assert len(json.loads(history.stdout)) == 1
    invalid = invoke(
        "run",
        "--input",
        tmp_path / "absent",
        "--database",
        database,
        "--as-of",
        "2026-12-27T12:00:00Z",
    )
    assert invalid.returncode == 2
    assert json.loads(invalid.stderr)["error_type"] == "FileNotFoundError"


def test_demo_runs_all_scenarios_with_real_export(tmp_path):
    result = demo(tmp_path / "demo")
    assert result["healthy"]["status"] == "passed"
    assert all(r["status"] == "failed" for name, r in result.items() if name != "healthy")
    assert result["mixed"]["source_count"] == result["mixed"]["target_count"] == 100
    assert result["mixed"]["failed_checks"]["missing_records"] == 1
    snapshot = json.loads((tmp_path / "demo/public/snapshot.json").read_text())
    assert next(m for m in snapshot["metrics"] if m["name"] == "failed_checks")["value"] > 0
