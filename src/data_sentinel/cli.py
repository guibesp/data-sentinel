"""Explicit local commands; quality failures and runtime errors have distinct exits."""

import argparse
import json
import logging
import sys
from pathlib import Path

import duckdb

from data_sentinel.engine import parse_time, run_batch
from data_sentinel.export import export_run
from data_sentinel.synthetic import SCENARIOS, generate

REFERENCE = "2026-12-27T12:00:00Z"


def demo(workspace: Path) -> dict:
    if workspace.exists():
        raise FileExistsError("Demo workspace must be new; use run to replay existing input")
    workspace.mkdir(parents=True)
    database = workspace / "sentinel.duckdb"
    outcomes = {}
    baseline = None
    for scenario in SCENARIOS:
        directory = workspace / scenario
        generate(directory, scenario, parse_time(REFERENCE))
        result = run_batch(directory, database, parse_time(REFERENCE), baseline_run=baseline)
        outcomes[scenario] = {
            "run_id": result["run_id"],
            "status": result["status"],
            "source_count": result["source_count"],
            "target_count": result["target_count"],
            "failed_checks": {
                c["name"]: c["observed"] for c in result["checks"] if c["status"] == "failed"
            },
        }
        if scenario == "healthy":
            baseline = result["run_id"]
    export_run(database, outcomes["mixed"]["run_id"], workspace / "public")
    (workspace / "results.json").write_text(json.dumps(outcomes, indent=2) + "\n", encoding="utf-8")
    return outcomes


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Data Sentinel local batch quality evidence")
    commands = root.add_subparsers(dest="command", required=True)
    generator = commands.add_parser("generate")
    generator.add_argument("--output", type=Path, required=True)
    generator.add_argument("--scenario", choices=SCENARIOS, default="healthy")
    generator.add_argument("--as-of", type=parse_time, required=True)
    generator.add_argument("--seed", type=int, default=42)
    generator.add_argument("--count", type=int, default=100)
    runner = commands.add_parser("run")
    runner.add_argument("--input", type=Path, required=True)
    runner.add_argument("--database", type=Path, required=True)
    runner.add_argument("--as-of", type=parse_time, required=True)
    runner.add_argument("--config", type=Path)
    runner.add_argument("--batch", default="orders")
    runner.add_argument("--baseline-run")
    history = commands.add_parser("history")
    history.add_argument("--database", type=Path, required=True)
    exporter = commands.add_parser("export")
    exporter.add_argument("--database", type=Path, required=True)
    exporter.add_argument("--run-id", required=True)
    exporter.add_argument("--output", type=Path, required=True)
    demonstration = commands.add_parser("demo")
    demonstration.add_argument("--workspace", type=Path, required=True)
    return root


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parser().parse_args()
    try:
        if args.command == "generate":
            generate(args.output, args.scenario, args.as_of, args.seed, args.count)
            result = {"event": "generated", "scenario": args.scenario}
        elif args.command == "run":
            result = run_batch(
                args.input, args.database, args.as_of, args.config, args.batch, args.baseline_run
            )
        elif args.command == "history":
            with duckdb.connect(str(args.database), read_only=True) as con:
                rows = con.execute("""SELECT run_id, status, source_count, target_count,
                    quality_score FROM runs ORDER BY executed_at, run_id""").fetchall()
            result = [
                dict(
                    zip(
                        ("run_id", "status", "source_count", "target_count", "quality_score"),
                        row,
                        strict=True,
                    )
                )
                for row in rows
            ]
        elif args.command == "export":
            result = export_run(args.database, args.run_id, args.output)
        else:
            result = demo(args.workspace)
        print(json.dumps(result, indent=2))
        return 1 if args.command == "run" and result["status"] == "failed" else 0
    except Exception as exc:
        # Paths and raw input values are intentionally absent from structured error logs.
        diagnostic = (
            "input_not_found"
            if isinstance(exc, FileNotFoundError)
            else "evidence_destination_exists"
            if isinstance(exc, FileExistsError)
            else "malformed_json"
            if isinstance(exc, json.JSONDecodeError)
            else "invalid_contract_or_configuration"
            if isinstance(exc, ValueError)
            else "execution_error"
        )
        print(
            json.dumps(
                {
                    "event": "command_error",
                    "error_type": type(exc).__name__,
                    "diagnostic": diagnostic,
                }
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
