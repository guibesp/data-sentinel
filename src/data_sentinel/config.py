"""Validate the small, explicit rule contract before touching input data."""

import json
import math
from pathlib import Path

COLUMNS = ["order_id", "customer_id", "amount", "updated_at"]
CHECKS = {
    "volume_difference",
    "missing_records",
    "unexpected_records",
    "duplicate_keys",
    "null_required",
    "referential_integrity",
    "schema_drift",
    "freshness",
    "timestamp_validity",
    "volume_anomaly",
    "value_mismatch",
}
DEFAULT = {
    "freshness_hours": 24,
    "volume_tolerance": 0.2,
    "required_columns": COLUMNS,
    "expected_schema": dict.fromkeys(COLUMNS, "VARCHAR"),
    "severities": {},
}


def load_config(path: Path | None = None) -> dict:
    config = json.loads(json.dumps(DEFAULT))
    if path:
        supplied = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(supplied, dict) or set(supplied) - set(DEFAULT):
            raise ValueError("Configuration must be an object with supported rule names")
        config.update(supplied)
    for name in ("freshness_hours", "volume_tolerance"):
        value = config[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be numeric")
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and non-negative")
    if config["volume_tolerance"] > 1:
        raise ValueError("volume_tolerance must be between zero and one")
    required = config["required_columns"]
    if not isinstance(required, list) or not required or any(c not in COLUMNS for c in required):
        raise ValueError("required_columns must contain known order columns")
    if len(set(required)) != len(required):
        raise ValueError("required_columns must be unique")
    if config["expected_schema"] != DEFAULT["expected_schema"]:
        raise ValueError("Version 1 supports the four-column VARCHAR order contract only")
    severities = config["severities"]
    if not isinstance(severities, dict) or set(severities) - CHECKS:
        raise ValueError("Unknown check in severities")
    if any(s not in {"warning", "error", "critical"} for s in severities.values()):
        raise ValueError("Unsupported severity")
    return config
