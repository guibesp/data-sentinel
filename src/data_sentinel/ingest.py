"""Strict file adapters, preserving malformed values for quality inspection."""

import csv
import io
import json

import duckdb

from data_sentinel.config import COLUMNS

FILES = ("source.csv", "target.json", "customers.json")


def _table(con: duckdb.DuckDBPyConnection, name: str, columns: list[str], rows: list) -> None:
    # Input keys never become executable SQL: identifiers are quoted, values bound.
    def quote(value: str) -> str:
        return '"' + value.replace('"', '""') + '"'

    if not columns or len(set(columns)) != len(columns) or any(not c for c in columns):
        raise ValueError("Input requires unique, non-empty column names")
    con.execute(f"CREATE TEMP TABLE {name} ({', '.join(quote(c) + ' VARCHAR' for c in columns)})")
    if rows:
        con.executemany(f"INSERT INTO {name} VALUES ({','.join('?' for _ in columns)})", rows)


def _json_rows(data: bytes, default_columns: list[str]) -> tuple[list[str], list[list]]:
    items = json.loads(data.decode("utf-8"))
    if not isinstance(items, list) or any(not isinstance(row, dict) for row in items):
        raise ValueError("JSON input must be an array of objects")
    columns = sorted({key for row in items for key in row}) if items else default_columns
    rows = []
    for item in items:
        row = []
        for key in columns:
            value = item.get(key)
            if value is not None and not isinstance(value, (str, int, float, bool)):
                raise ValueError("Nested JSON values are unsupported")
            row.append(None if value is None else str(value))
        rows.append(row)
    return columns, rows


def ingest(con: duckdb.DuckDBPyConnection, inputs: dict[str, bytes]) -> None:
    reader = csv.reader(io.StringIO(inputs["source.csv"].decode("utf-8")))
    columns = next(reader, [])
    if set(columns) != set(COLUMNS):
        raise ValueError("Source CSV must match the order contract")
    rows = list(reader)
    if any(len(row) != len(columns) for row in rows):
        raise ValueError("CSV row width differs from header")
    _table(con, "source_orders", columns, rows)
    invalid_keys = con.execute("""SELECT count(*) - count(DISTINCT order_id)
        + count(*) FILTER (WHERE order_id IS NULL OR trim(order_id) = '')
        FROM source_orders""").fetchone()[0]
    if invalid_keys:
        raise ValueError("Source order_id must be unique and non-blank within the batch")
    for filename, table, defaults in (
        ("target.json", "target_orders", COLUMNS),
        ("customers.json", "customers", ["customer_id"]),
    ):
        cols, values = _json_rows(inputs[filename], defaults)
        if table == "customers" and cols != ["customer_id"]:
            raise ValueError("Customer reference must have exactly customer_id")
        _table(con, table, cols, values)
        if table == "customers":
            invalid_reference = con.execute("""SELECT count(*) - count(DISTINCT customer_id)
                + count(*) FILTER (WHERE customer_id IS NULL OR trim(customer_id) = '')
                FROM customers""").fetchone()[0]
            if invalid_reference:
                raise ValueError("Customer reference keys must be unique and non-blank")
