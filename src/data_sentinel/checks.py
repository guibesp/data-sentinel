"""Aggregate-only data contract checks; input rows never enter incident evidence."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import duckdb

ORDER_COLUMNS = ("order_id", "customer_id", "amount", "updated_at")


def evaluate(
    con: duckdb.DuckDBPyConnection,
    config: dict[str, Any],
    as_of: datetime,
    baseline: int | None,
) -> list[dict[str, Any]]:
    """Evaluate a complete batch against the source, contract and prior baseline.

    Missing columns are schema violations, not ingestion crashes. Checks which
    require those columns are explicitly skipped, avoiding misleading passes.
    """
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must include a timezone")
    results: list[dict[str, Any]] = []
    schemas = {
        table: {row[0]: row[1] for row in con.execute(f"DESCRIBE {table}").fetchall()}
        for table in ("source_orders", "target_orders", "customers")
    }

    def scalar(sql: str) -> Any:
        return con.execute(sql).fetchone()[0]

    def record(
        name: str,
        observed: int | float | None,
        threshold: int | float,
        details: dict[str, Any] | None = None,
        *,
        failed: bool | None = None,
        skipped: bool = False,
    ) -> None:
        violation = observed is None or observed > threshold
        is_failed = violation if failed is None else failed
        status = "skipped" if skipped else "failed" if is_failed else "passed"
        results.append(
            {
                "name": name,
                "severity": config.get("severities", {}).get(name, "error"),
                "status": status,
                "observed": observed,
                "threshold": threshold,
                "details": details or {},
            }
        )

    def available(name: str, requirements: dict[str, tuple[str, ...]]) -> bool:
        missing = {
            table: sorted(set(columns) - schemas[table].keys())
            for table, columns in requirements.items()
            if set(columns) - schemas[table].keys()
        }
        incompatible = {
            table: {
                column: schemas[table][column]
                for column in columns
                if column in schemas[table] and schemas[table][column] != "VARCHAR"
            }
            for table, columns in requirements.items()
        }
        incompatible = {table: columns for table, columns in incompatible.items() if columns}
        if missing or incompatible:
            record(
                name,
                None,
                0,
                {"missing_columns": missing, "incompatible_columns": incompatible},
                skipped=True,
            )
            return False
        return True

    source_count = scalar("SELECT count(*) FROM source_orders")
    target_count = scalar("SELECT count(*) FROM target_orders")
    record(
        "volume_difference",
        abs(source_count - target_count),
        0,
        {"source_count": source_count, "target_count": target_count},
    )

    expected = config.get("expected_schema", dict.fromkeys(ORDER_COLUMNS, "VARCHAR"))
    actual = schemas["target_orders"]
    schema_changes = {
        "missing": sorted(expected.keys() - actual.keys()),
        "unexpected": sorted(actual.keys() - expected.keys()),
        "type_changes": {
            name: {"expected": dtype, "actual": actual[name]}
            for name, dtype in expected.items()
            if name in actual and actual[name] != dtype
        },
    }
    record("schema_drift", sum(len(value) for value in schema_changes.values()), 0, schema_changes)

    key_requirements = {"source_orders": ("order_id",), "target_orders": ("order_id",)}
    for name, left, right in (
        ("missing_records", "source_orders", "target_orders"),
        ("unexpected_records", "target_orders", "source_orders"),
    ):
        if available(name, key_requirements):
            count = scalar(f"""
                SELECT count(*) FROM (
                    SELECT DISTINCT order_id FROM {left} a
                    WHERE a.order_id IS NOT NULL AND trim(a.order_id) <> ''
                    AND NOT EXISTS (SELECT 1 FROM {right} b WHERE b.order_id = a.order_id)
                )
            """)
            record(name, count, 0, {"unit": "distinct_keys"})

    if available("duplicate_keys", {"target_orders": ("order_id",)}):
        count = scalar("""
            SELECT coalesce(sum(n - 1), 0) FROM (
                SELECT count(*) n FROM target_orders
                WHERE order_id IS NOT NULL AND trim(order_id) <> ''
                GROUP BY order_id HAVING count(*) > 1
            )
        """)
        record("duplicate_keys", int(count), 0, {"unit": "excess_rows"})

    required = tuple(config.get("required_columns", ORDER_COLUMNS))
    if any(name not in ORDER_COLUMNS for name in required):
        raise ValueError("required_columns must contain supported order columns")
    if available("null_required", {"target_orders": required}):
        counts = {
            column: scalar(
                f'SELECT count(*) FROM target_orders WHERE "{column}" IS NULL '
                f"OR trim(CAST(\"{column}\" AS VARCHAR)) = ''"
            )
            for column in required
        }
        record(
            "null_required",
            sum(counts.values()),
            0,
            {"unit": "null_or_blank_cells", "columns": counts},
        )

    relationship_columns = {"target_orders": ("customer_id",), "customers": ("customer_id",)}
    if available("referential_integrity", relationship_columns):
        count = scalar("""
            SELECT count(*) FROM target_orders t
            WHERE t.customer_id IS NOT NULL AND trim(t.customer_id) <> ''
            AND NOT EXISTS (SELECT 1 FROM customers c WHERE c.customer_id = t.customer_id)
        """)
        record("referential_integrity", count, 0, {"unit": "orphan_rows"})

    timestamp_requirements = {"target_orders": ("updated_at",)}
    if available("timestamp_validity", timestamp_requirements):
        count = scalar("""
            SELECT count(*) FROM target_orders
            WHERE updated_at IS NOT NULL AND trim(updated_at) <> ''
            AND (TRY_CAST(updated_at AS TIMESTAMPTZ) IS NULL
                 OR NOT isfinite(TRY_CAST(updated_at AS TIMESTAMPTZ)))
        """)
        record("timestamp_validity", count, 0)
    if available("freshness", timestamp_requirements):
        latest_epoch, latest_text = con.execute("""
            SELECT epoch(max(event_at)), CAST(max(event_at) AS VARCHAR)
            FROM (SELECT TRY_CAST(updated_at AS TIMESTAMPTZ) event_at FROM target_orders)
            WHERE isfinite(event_at)
        """).fetchone()
        future_rows = con.execute(
            "SELECT count(*) FROM target_orders WHERE TRY_CAST(updated_at AS TIMESTAMPTZ) > ?",
            [as_of],
        ).fetchone()[0]
        age_hours = (as_of.timestamp() - latest_epoch) / 3600 if latest_epoch is not None else None
        threshold = config.get("freshness_hours", 24)
        record(
            "freshness",
            age_hours,
            threshold,
            {
                "latest_event_at": latest_text,
                "future_rows": future_rows,
                "reference_at": as_of.isoformat(),
            },
            failed=latest_epoch is None or age_hours > threshold or future_rows > 0,
        )

    tolerance = config.get("volume_tolerance", 0.2)
    if baseline is None:
        record("volume_anomaly", None, tolerance, {"reason": "no_eligible_baseline"}, skipped=True)
    else:
        deviation = (
            abs(target_count - baseline) / baseline
            if baseline
            else (0.0 if not target_count else 1.0)
        )
        record(
            "volume_anomaly",
            deviation,
            tolerance,
            {
                "baseline_count": baseline,
                "target_count": target_count,
                "method": "absolute_relative_change; zero baseline uses 0 or 1",
            },
        )

    value_columns = {"source_orders": ORDER_COLUMNS, "target_orders": ORDER_COLUMNS}
    if available("value_mismatch", value_columns):
        count = scalar("""
            WITH s AS (
                SELECT * FROM source_orders QUALIFY count(*) OVER (PARTITION BY order_id) = 1
            ), t AS (
                SELECT * FROM target_orders QUALIFY count(*) OVER (PARTITION BY order_id) = 1
            )
            SELECT count(*) FROM s JOIN t USING (order_id)
            WHERE s.customer_id IS DISTINCT FROM t.customer_id
               OR s.amount IS DISTINCT FROM t.amount
               OR s.updated_at IS DISTINCT FROM t.updated_at
        """)
        record(
            "value_mismatch",
            count,
            0,
            {"unit": "unique_matched_keys", "comparison": "exact_raw_values"},
        )
    return results
