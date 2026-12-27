"""Publish a local, validated editorial package from an actual stored run."""

import json
import math
import re
import shutil
import tempfile
from pathlib import Path

import duckdb

from data_sentinel.engine import parse_time
from data_sentinel.store import fetch_run


def validate_snapshot(snapshot: dict, directory: Path) -> None:
    required = {
        "schema_version",
        "id",
        "title",
        "summary",
        "status",
        "updated_at",
        "tags",
        "source",
        "case_study",
    }
    if required - snapshot.keys() or snapshot["schema_version"] != "0.1":
        raise ValueError("Invalid draft editorial contract")
    for field in ("id", "title", "summary", "updated_at", "case_study"):
        if not isinstance(snapshot[field], str) or not snapshot[field].strip():
            raise ValueError("Editorial strings must be non-empty")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", snapshot["id"]):
        raise ValueError("Invalid project slug")
    if not snapshot["updated_at"].endswith(("Z", "+00:00")):
        raise ValueError("Editorial timestamp must be UTC")
    parse_time(snapshot["updated_at"])
    tags = snapshot["tags"]
    if not isinstance(tags, list) or any(not isinstance(t, str) or not t.strip() for t in tags):
        raise ValueError("Tags must be an array of strings")
    source = snapshot["source"]
    if (
        not isinstance(source, dict)
        or any(
            not isinstance(source.get(key), str) or not source[key].strip()
            for key in ("name", "url", "license")
        )
        or not source["url"].startswith("https://")
    ):
        raise ValueError("Source requires public name, HTTPS URL and license")
    for field in ("case_study",):
        path = Path(snapshot[field])
        resolved = (directory / path).resolve()
        if (
            path.is_absolute()
            or ".." in path.parts
            or "\\" in snapshot[field]
            or not resolved.is_relative_to(directory.resolve())
            or not resolved.is_file()
        ):
            raise ValueError("Editorial paths must resolve inside the package")
    if snapshot["status"] not in {"planned", "in-progress", "completed"}:
        raise ValueError("Invalid editorial status")
    metrics = snapshot.get("metrics", [])
    if not isinstance(metrics, list):
        raise ValueError("Metrics must be an array")
    for metric in metrics:
        if not isinstance(metric, dict):
            raise ValueError("Metric must be an object")
        if set(metric) != {"name", "value", "unit", "measured_at", "method"}:
            raise ValueError("Metrics require provenance")
        if (
            isinstance(metric["value"], bool)
            or not isinstance(metric["value"], (int, float))
            or not math.isfinite(metric["value"])
        ):
            raise ValueError("Metric value must be numeric")
        for field in ("name", "unit", "measured_at", "method"):
            if not isinstance(metric[field], str) or not metric[field].strip():
                raise ValueError("Metric metadata must be non-empty strings")
        if not metric["measured_at"].endswith(("Z", "+00:00")):
            raise ValueError("Metric timestamp must be UTC")
        parse_time(metric["measured_at"])


def export_run(database: Path, run_id: str, output: Path) -> dict:
    if output.exists():
        raise FileExistsError("Export destination must be new; preserve the last valid package")
    with duckdb.connect(str(database), read_only=True) as con:
        run = fetch_run(con, run_id)
    if run is None:
        raise ValueError("Run not found")
    failed = sum(c["status"] == "failed" for c in run["checks"])
    skipped = sum(c["status"] == "skipped" for c in run["checks"])
    snapshot = {
        "schema_version": "0.1",
        "id": "data-sentinel",
        "repository_url": "https://github.com/guibesp/data-sentinel",
        "title": "Data Sentinel",
        "summary": "Local batch reconciliation and data quality evidence from synthetic orders.",
        "status": "completed",
        "updated_at": run["executed_at"],
        "tags": ["Python", "SQL", "DuckDB"],
        "source": {
            "name": "Original seeded synthetic order data",
            "url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "license": "CC0-1.0",
        },
        "case_study": "case-study.md",
        "metrics": [
            {
                "name": name,
                "value": value,
                "unit": unit,
                "measured_at": run["executed_at"],
                "method": method,
            }
            for name, value, unit, method in (
                ("source_rows", run["source_count"], "rows", "SQL count(*) on captured CSV source"),
                (
                    "target_rows",
                    run["target_count"],
                    "rows",
                    "SQL count(*) on captured JSON target",
                ),
                ("failed_checks", failed, "checks", "Count persisted failed check results"),
                ("skipped_checks", skipped, "checks", "Count persisted skipped check results"),
                (
                    "quality_score",
                    run["quality_score"],
                    "percent",
                    "100 * passed / (passed + failed); unweighted; skipped excluded",
                ),
            )
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".sentinel-export-", dir=output.parent))
    try:
        (stage / "case-study.md").write_text(
            f"# Data Sentinel\n\nSynthetic batch assessment `{run_id}`.\n\n"
            f"Result: **{run['status']}**. Reference time: {run['as_of']}.\n\n"
            "This package contains measured synthetic processing evidence, not production SLAs.\n"
            "The editorial contract 0.1 is a proposal awaiting consumer acceptance.\n",
            encoding="utf-8",
        )
        # Aggregate-only evidence; no local paths, input records or database configuration.
        (stage / "evidence.json").write_text(
            json.dumps(
                {
                    "run_id": run_id,
                    "as_of": run["as_of"],
                    "status": run["status"],
                    "engine_version": run["engine_version"],
                    "input_hashes": json.loads(run["input_hashes_json"]),
                    "checks": run["checks"],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        validate_snapshot(snapshot, stage)
        (stage / "snapshot.json").write_text(
            json.dumps(snapshot, indent=2) + "\n", encoding="utf-8"
        )
        stage.rename(output)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return snapshot
