"""Seeded synthetic orders; never derived from real customer records."""

import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from data_sentinel.config import COLUMNS

SCENARIOS = (
    "healthy",
    "missing",
    "duplicate",
    "null",
    "orphan",
    "schema",
    "stale",
    "volume",
    "mismatch",
    "invalid_timestamp",
    "empty",
    "unexpected",
    "mixed",
)


def generate(
    directory: Path, scenario: str, as_of: datetime, seed: int = 42, count: int = 100
) -> None:
    if scenario not in SCENARIOS or count < 10:
        raise ValueError("Select a known scenario and count >= 10")
    if directory.exists():
        raise FileExistsError("Input directory already exists; use a new path to preserve evidence")
    directory.mkdir(parents=True)
    rng = random.Random(seed)
    source = [
        dict(
            zip(
                COLUMNS,
                [
                    str(i),
                    str(i % 10),
                    f"{rng.randrange(100, 10000) / 100:.2f}",
                    (as_of - timedelta(hours=1)).isoformat(),
                ],
                strict=True,
            )
        )
        for i in range(count)
    ]
    target = [row.copy() for row in source]
    if scenario in {"missing", "mixed"}:
        target.pop()
    if scenario in {"duplicate", "mixed"}:
        target.append(target[0].copy())
    if scenario in {"null", "mixed"}:
        target[1]["amount"] = None
    if scenario in {"orphan", "mixed"}:
        target[2]["customer_id"] = "unknown"
    if scenario in {"schema", "mixed"}:
        for row in target:
            row["debug_column"] = "synthetic"
    if scenario in {"stale", "mixed"}:
        for row in target:
            row["updated_at"] = (as_of - timedelta(hours=48)).isoformat()
    if scenario == "volume":
        target = target[: count // 2]
    if scenario == "mismatch":
        target[3]["amount"] = "99999.00"
    if scenario == "invalid_timestamp":
        target[0]["updated_at"] = "not-a-date"
    if scenario == "empty":
        target = []
    if scenario == "unexpected":
        target.append({**target[0], "order_id": "extra"})
    with (directory / "source.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(source)
    (directory / "target.json").write_text(json.dumps(target, indent=2) + "\n", encoding="utf-8")
    (directory / "customers.json").write_text(
        json.dumps([{"customer_id": str(i)} for i in range(10)]) + "\n", encoding="utf-8"
    )
    (directory / "manifest.json").write_text(
        json.dumps(
            {
                "scenario": scenario,
                "seed": seed,
                "count": count,
                "as_of": as_of.isoformat(),
                "generator_version": 1,
                "source": "original synthetic data",
                "license": "CC0-1.0",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
