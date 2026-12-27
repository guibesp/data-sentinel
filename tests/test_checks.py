from datetime import UTC, datetime

import duckdb
import pytest

from data_sentinel.checks import evaluate

AS_OF = datetime(2026, 1, 2, 12, tzinfo=UTC)
VALID = ("1", "10", "12.50", "2026-01-02T11:00:00Z")


@pytest.fixture
def connection():
    con = duckdb.connect(":memory:")
    for table in ("source_orders", "target_orders"):
        con.execute(
            f"CREATE TABLE {table} (order_id VARCHAR, customer_id VARCHAR, "
            "amount VARCHAR, updated_at VARCHAR)"
        )
        con.execute(f"INSERT INTO {table} VALUES (?, ?, ?, ?)", list(VALID))
    con.execute("CREATE TABLE customers (customer_id VARCHAR)")
    con.execute("INSERT INTO customers VALUES ('10')")
    yield con
    con.close()


def checks(con, config=None, baseline=1):
    return {item["name"]: item for item in evaluate(con, config or {}, AS_OF, baseline)}


def test_clean_batch_passes(connection):
    result = checks(connection)
    assert len(result) == 11
    assert all(item["status"] == "passed" for item in result.values())


def test_equal_counts_do_not_hide_missing_and_extra_keys(connection):
    connection.execute("UPDATE target_orders SET order_id = '2'")
    result = checks(connection)
    assert result["volume_difference"]["status"] == "passed"
    assert result["missing_records"]["observed"] == 1
    assert result["unexpected_records"]["observed"] == 1


def test_duplicate_excess_count_and_ambiguous_values(connection):
    connection.execute("INSERT INTO target_orders SELECT * FROM target_orders")
    result = checks(connection)
    assert result["duplicate_keys"]["observed"] == 1
    assert result["volume_difference"]["observed"] == 1
    assert result["value_mismatch"]["observed"] == 0


def test_null_blank_and_orphan_have_distinct_evidence(connection):
    connection.execute(
        "UPDATE target_orders SET order_id = NULL, customer_id = '999', amount = ' '"
    )
    result = checks(connection)
    assert result["null_required"]["observed"] == 2
    assert result["null_required"]["details"]["columns"]["amount"] == 1
    assert result["referential_integrity"]["observed"] == 1


def test_raw_value_reconciliation(connection):
    connection.execute("UPDATE target_orders SET amount = '99.00'")
    result = checks(connection)
    assert result["value_mismatch"]["observed"] == 1
    assert result["volume_difference"]["observed"] == 0


@pytest.mark.parametrize(
    "timestamp,status",
    [
        ("2026-01-01T12:00:00Z", "passed"),
        ("2026-01-01T11:59:59Z", "failed"),
        ("2026-01-02T12:00:01Z", "failed"),
        ("not-a-timestamp", "failed"),
    ],
)
def test_freshness_boundary_and_invalid_values(connection, timestamp, status):
    connection.execute("UPDATE target_orders SET updated_at = ?", [timestamp])
    result = checks(connection)
    assert result["freshness"]["status"] == status
    assert result["timestamp_validity"]["observed"] == int(timestamp == "not-a-timestamp")


def test_invalid_timestamp_not_hidden_by_valid_latest(connection):
    connection.execute("INSERT INTO target_orders VALUES ('2', '10', '1', 'invalid')")
    result = checks(connection)
    assert result["freshness"]["status"] == "passed"
    assert result["timestamp_validity"]["status"] == "failed"


@pytest.mark.parametrize("timestamp", ["infinity", "-infinity"])
def test_infinite_timestamps_are_rejected(connection, timestamp):
    connection.execute("UPDATE target_orders SET updated_at = ?", [timestamp])
    result = checks(connection)
    assert result["timestamp_validity"]["status"] == "failed"
    assert result["freshness"]["status"] == "failed"
    assert result["freshness"]["observed"] is None


def test_extreme_finite_timestamp_does_not_overflow_python_datetime(connection):
    connection.execute("UPDATE target_orders SET updated_at = '10000-01-01T00:00:00Z'")
    result = checks(connection)
    assert result["freshness"]["status"] == "failed"
    assert result["freshness"]["details"]["future_rows"] == 1


def test_empty_batch_is_not_fresh(connection):
    connection.execute("DELETE FROM source_orders")
    connection.execute("DELETE FROM target_orders")
    result = checks(connection)
    assert result["volume_difference"]["status"] == "passed"
    assert result["freshness"]["status"] == "failed"
    assert result["volume_anomaly"]["observed"] == 1.0


def test_added_column_and_type_change_are_schema_drift(connection):
    connection.execute("ALTER TABLE target_orders ADD COLUMN extra VARCHAR")
    connection.execute("ALTER TABLE target_orders ALTER amount TYPE DOUBLE")
    result = checks(connection)
    assert result["schema_drift"]["observed"] == 2
    assert result["schema_drift"]["details"]["unexpected"] == ["extra"]


def test_missing_column_records_drift_and_skips_dependent_checks(connection):
    connection.execute("ALTER TABLE target_orders DROP COLUMN amount")
    result = checks(connection)
    assert result["schema_drift"]["status"] == "failed"
    assert result["null_required"]["status"] == "skipped"
    assert result["value_mismatch"]["status"] == "skipped"
    assert result["freshness"]["status"] == "passed"


def test_baseline_not_available_is_explicit(connection):
    result = checks(connection, baseline=None)
    assert result["volume_anomaly"]["status"] == "skipped"


def test_configurable_thresholds_and_severity(connection):
    result = checks(connection, {"freshness_hours": 0.5, "severities": {"freshness": "warning"}})
    assert result["freshness"]["status"] == "failed"
    assert result["freshness"]["severity"] == "warning"


def test_volume_tolerance_boundary(connection):
    connection.execute("INSERT INTO target_orders VALUES ('2', '10', '1', '2026-01-02T11:00:00Z')")
    assert checks(connection, {"volume_tolerance": 1})["volume_anomaly"]["status"] == "passed"
    assert checks(connection, {"volume_tolerance": 0.9})["volume_anomaly"]["status"] == "failed"


def test_zero_baseline_explicitly_handles_empty_and_nonempty(connection):
    assert checks(connection, baseline=0)["volume_anomaly"]["observed"] == 1
    connection.execute("DELETE FROM target_orders")
    assert checks(connection, baseline=0)["volume_anomaly"]["observed"] == 0


def test_naive_reference_is_rejected(connection):
    with pytest.raises(ValueError, match="timezone"):
        evaluate(connection, {}, AS_OF.replace(tzinfo=None), 1)


def test_untrusted_required_column_is_rejected(connection):
    with pytest.raises(ValueError, match="supported"):
        checks(connection, {"required_columns": ["amount; DROP TABLE customers"]})
