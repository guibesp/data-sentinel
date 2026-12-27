# Local validation evidence

Validation date: 2026-12-27. Environment: Windows, Python 3.14.6, DuckDB 1.4.4,
pytest 9.0.2, Ruff 0.15.0. Dependencies are isolated in the project virtual environment.

## Commands and coverage

```console
python -m pytest -q --junitxml=workspace/test-results.xml
python -m ruff check .
python -m ruff format --check .
python -m pip check
docker compose config --quiet
data-sentinel demo --workspace workspace/final-demo
```

The final consolidated suite passed **70 tests in 110.77 seconds**. Ruff lint and
format checks passed (13 Python files), and `pip check` reported no broken requirements.
The complete thirteen-scenario demo succeeded and replaying the healthy batch reused
the original run without adding history. These are local results, not remote CI claims.

Tests exercise:

- Real CSV/JSON ingestion followed by SQL checks for every generated defect.
- Equal row counts with missing and unexpected keys; ambiguous duplicate matches.
- Null/blank values, foreign keys, added/missing/type-changed raw columns.
- Empty input, freshness boundary, future/invalid/infinite/extreme timestamps.
- Explicit missing/zero/valid baselines and tolerance boundaries.
- Repeated batch identity without duplicate incidents; changed input/rules/time.
- Injected evaluation failure, complete rollback, persisted error attempt and retry.
- Writer overlap rejection and lock cleanup after an exception.
- CLI exit codes, structured logs, history and the full multi-scenario demo.
- Editorial field/type/path/time checks, finite metrics and package preservation.

The review found and corrected an incorrect test expectation of twelve checks;
the implementation produces eleven. Timestamp tests exposed a hidden Python timezone
dependency; epoch values avoid fetching timezone-aware Python objects. An explicit
UTC setting must be applied after connection creation in this DuckDB version.

## Measured demonstration outcomes

The demo uses 100 source orders, seed 42 and reference time `2026-12-27T12:00:00Z`.
Each scenario after healthy uses its passed run as an explicit volume baseline.

| Scenario | Source / target rows | Primary observed failure |
| --- | --- | --- |
| healthy | 100 / 100 | None; baseline check skipped on first run |
| missing | 100 / 99 | 1 missing key |
| duplicate | 100 / 101 | 1 excess duplicate row |
| null | 100 / 100 | 1 null required cell |
| orphan | 100 / 100 | 1 orphan row |
| schema | 100 / 100 | 1 added column |
| stale | 100 / 100 | Latest event age 48 hours |
| volume | 100 / 50 | 50 missing keys; relative baseline deviation 0.5 |
| mismatch | 100 / 100 | 1 unique matched key has differing values |
| invalid_timestamp | 100 / 100 | 1 unparseable timestamp |
| empty | 100 / 0 | 100 missing keys; freshness unavailable |
| unexpected | 100 / 101 | 1 extra destination key |
| mixed | 100 / 100 | 7 failed checks despite equal counts |

The mixed case has one missing key, one excess duplicate, one null cell, one orphan,
one added column, 48-hour event age and 98 unique matched keys with different values.
The value count includes the deliberately changed timestamps; the duplicate key is
excluded from ambiguous value matching. All eleven checks execute with a baseline;
four pass, seven fail, none are skipped. The unweighted score is 36.36%.

[Machine-readable outcomes](../evidence/demo-results.json) and the
[public evidence](../evidence/public/evidence.json) are copied from real local
processing outputs. The [snapshot](../evidence/public/snapshot.json) contains the
actual measurement timestamp and derivation method for each metric. This is measured
synthetic execution evidence, with no inference about production reliability.

## Limits of validation

Docker Compose syntax was validated, but Docker build and execution were not run:
the local Docker daemon was unavailable. No existing containers were stopped.
The initial validation milestone preceded remote publication. After authorization,
[GitHub Actions run 52143395909](https://github.com/guibesp/data-sentinel/actions/runs/52143395909)
passed on Linux with Python 3.12 and 3.14 at commit `3d973e4`. Both jobs executed lint,
format checks, the full test suite, the thirteen-scenario demo and artifact upload.
The publication changes also passed 21 focused tests locally. No load test,
cross-process stress test, production dataset or remote data-source integration was executed.

No commit, push or publication was performed in another repository. Git commits in
this independent repository use the user's configured personal identity; there are
no AI authorship trailers. This describes the initial local validation milestone.
The owner subsequently authorized a public repository and incremental pushes;
see [publication decision](publication.md) and PROGRESS.md for the follow-up evidence.

## Technical references

- [DuckDB Python API](https://duckdb.org/docs/stable/clients/python/overview)
- [DuckDB transactions](https://duckdb.org/docs/stable/sql/statements/transactions)
- [DuckDB time zones](https://duckdb.org/2022/01/06/time-zones)
- [pytest fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html)
- [Docker Compose services](https://docs.docker.com/reference/compose-file/services/)
- [GitHub Actions Python testing](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)
