# Data Sentinel

[Public repository](https://github.com/guibesp/data-sentinel) · [MIT license](LICENSE)

A local batch reliability tool: ingest a CSV source and JSON destination, reconcile
orders, assess quality contracts, and retain immutable execution and incident history
in DuckDB. All demo data is generated from a seed; no external account is required.

The useful failure case is an equal-volume mismatch: the mixed scenario has 100 rows
on each side while a missing key and a duplicate cancel out in the row count. The key,
value, null, reference, schema and time checks expose the problems independently.

## Run locally

Requires Python 3.12 or newer. The validated local environment is Python 3.14 on
Windows; the configured CI matrix also targets Python 3.12 on Linux.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.lock
data-sentinel demo --workspace workspace/my-demo
```

On macOS/Linux, activate with `source .venv/bin/activate`. If PowerShell activation
is restricted, invoke `.\.venv\Scripts\data-sentinel.exe` directly. Runtime-only
installation is `python -m pip install .`.

The demo creates thirteen input directories, `sentinel.duckdb`, `results.json`, and
`public/{snapshot.json,evidence.json,case-study.md}`. Choose a new workspace for each
demo invocation: existing evidence is preserved. Run commands below to replay an
existing batch. Expected quality failures in the demo do not make the demo command fail.

```console
data-sentinel generate --output workspace/orders --scenario missing --as-of 2026-12-27T12:00:00Z
data-sentinel run --input workspace/orders --database workspace/history.duckdb --as-of 2026-12-27T12:00:00Z --config config/default.json
data-sentinel history --database workspace/history.duckdb
```

`run` exits **0** for passed checks, **1** for a completed assessment with failed
checks, and **2** for an operational/configuration error. Structured JSON logs go to
stderr; JSON results go to stdout. Repeating the same run request returns the original
run ID, timestamp, checks and incidents. Changing captured file bytes, rules, batch,
reference time, baseline or engine version creates a new assessment.

## Implemented checks

| Check | Evidence / policy |
| --- | --- |
| Volume reconciliation | Absolute source/destination row difference; zero allowed |
| Missing and unexpected keys | Distinct nonblank keys absent from the other side |
| Duplicates | Destination excess rows per nonblank key |
| Required values | Null or blank cells in configured destination columns |
| Referential integrity | Destination customer IDs absent from customer reference |
| Schema drift | Missing/added columns or incompatible raw column types |
| Timestamp validity | Unparseable or infinite event timestamps |
| Freshness | Latest finite event within configured hours of an explicit UTC reference; future events fail |
| Volume anomaly | Absolute relative change against an explicitly supplied healthy run |
| Value reconciliation | Exact raw values on unique keys matched between source and destination |

These are **11 check results** because missing and unexpected keys are separate checks.
An absent baseline or unavailable required column yields a visible `skipped` result.
The score is the unweighted percentage of passed checks among assessed checks, not
an SLA or an estimate of row-level correctness. Skipped checks are reported separately.

JSON configuration supports required columns, freshness hours, volume tolerance and
per-check severities. The four-column order schema is fixed in version 1; arbitrary
SQL execution and arbitrary dataset definitions are intentionally outside the CLI.

Use `--baseline-run RUN_ID` on `run` to compare against a passed assessment from the
same batch. The baseline may not have a later reference time. There is no implicit
"last good run" selection or statistical learning. Full examples and rule semantics:
[data contract](docs/data-contract.md) and [operations](docs/operations.md).

## Storage and reliability

- `runs`: batch identity, source/destination counts, score, duration, timestamps,
  input hashes, rules, baseline and evaluator version.
- `check_results`: observed values, thresholds, status, severity and aggregate evidence.
- `incidents`: one open classified occurrence for each failed check in a run.
- `attempts`: exception class and timestamp for ingestion/evaluation failures.

Run/check/incident writes commit in one transaction. Errors roll back that transaction
before recording an attempt. Missing files, invalid configuration and rejected baselines
are preflight errors recorded in CLI logs, not persisted attempts. A lock file prevents
overlapping application writers; no automatic lock stealing occurs after a process crash.
Input files are read once per invocation so the hash and checks use identical bytes;
the producer must deliver a coherent, closed set of files before invoking the runner.

Reprocessing assesses corrected input as a new immutable run. It does not repair source
data, delete prior incidents or mutate a warehouse. Recovery behavior is exercised with
an injected failure after ingestion and a successful retry.

## Architecture and evidence

[Architecture and ADR](docs/architecture.md) contains a Mermaid diagram and explains why
Airflow, dbt and PostgreSQL are unnecessary for this local full-batch scope. There is no
UI or runtime API; the portfolio site will consume static results only.

[Validation evidence](docs/validation.md) records actual local checks and demo outcomes.
[Known limitations](docs/limitations.md) distinguishes the implemented demonstration
from a production monitoring service. No production throughput or reliability claim
is inferred from synthetic fixtures.

```console
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
```

The GitHub Actions workflow runs lint, formatting, tests and the demonstration, then
archives validation outputs. Remote run status is available in the repository's Actions tab.
Repository publication and incremental pushes are authorized; application deployment
is a separate activity. See the [publication decision and push procedure](docs/publication.md).

## Optional container

```console
docker compose config --quiet
docker compose run --build --rm sentinel
```

The Compose project is `guibesp-data-sentinel`, publishes no ports, disables runtime
networking, and bounds the container to one CPU and 1 GB RAM. Results persist in
`workspace/docker`. DuckDB itself uses two threads and a 512 MB query-memory limit;
this does not cap Python's file parsing memory. No daemon is started by these instructions.
Container configuration was validated locally; build/run was not exercised because
the Docker daemon was unavailable. Use a fresh demo path on subsequent container runs.

## Portfolio integration

```console
data-sentinel export --database workspace/my-demo/sentinel.duckdb --run-id RUN_ID --output workspace/review-package
```

The UTF-8 package follows the fields proposed in the shared editorial contract 0.1.
It includes the public repository URL and omits raw records, local paths and credentials.
Metrics are derived from persisted results. Validation occurs in a staging directory
before publishing a new local package; existing packages are never overwritten.
The shared contract is still a draft: consumer review and acceptance are pending.
No files are copied automatically to the site or to the other data project.

Software: [MIT](LICENSE). Generated synthetic data: [CC0-1.0](DATA_LICENSE.md).
