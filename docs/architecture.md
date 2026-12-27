# Architecture and decision record

Data Sentinel evaluates a bounded batch of synthetic orders against a source of
record and a customer reference dataset. It stores the resulting evidence locally.
It does not update the source or destination records.

```mermaid
flowchart LR
    G[Seeded fixture generator] --> S[Source orders: CSV]
    G --> T[Destination orders: JSON]
    G --> C[Customer reference: JSON]
    R[Validated JSON rules] --> P
    S --> P[Python batch runner]
    T --> P
    C --> P
    B[Explicit healthy baseline run] --> P
    P --> Q[DuckDB temporary tables and SQL checks]
    Q --> H[(Transactional local audit history)]
    H --> V[CLI history and run results]
    H --> E[Static public snapshot proposal]
    E -. consumer review .-> W[Future portfolio website]
```

The website has no connection to the database and receives no runtime credentials.
The export is an artifact for review, not an automatic publication mechanism.

## ADR-001: a local batch evaluator

**Context.** The portfolio needs reproducible reconciliation, meaningful failure
scenarios, persistent evidence, and safe reruns. It must run without cloud costs or
services competing with another project on the same computer.

**Decision.** Use Python for input validation, orchestration, deterministic fixture
generation, and the CLI. Use SQL in DuckDB for checks and audit persistence. The
runtime has one database writer, bounded to two DuckDB threads and a 512 MB memory
limit. Raw order values use `VARCHAR`; timestamp parsing is explicit in the rules.

**Alternatives.** PostgreSQL would add a server, credentials, and lifecycle work
without a present multiuser requirement. Airflow would add scheduling and service
operations to an on-demand batch workload. dbt would add a transformation lifecycle
when this project primarily compares snapshots rather than builds analytical models.
These components are deferred until a concrete workload requires them.

**Consequences.** The project is easy to run locally and its SQL is directly
inspectable. It does not demonstrate distributed execution, remote connectors,
continuous scheduling, or production alert delivery. DuckDB is the analytical
engine and the local evidence store, not a claim of production-scale architecture.

## ADR-002: immutable evidence and explicit baselines

The processing identity derives from input bytes, normalized rule configuration,
the explicit UTC reference time, the implementation version, batch identity, and
the selected baseline reference. Repeating the same request returns the existing
immutable result. Changing those inputs creates a distinct run.

An exclusive file lock protects ingestion and writes for a database. Successful
evaluation publishes the run, check results, and failed-check incidents in one
transaction. An operational failure must not leave a partially published quality
report; failed attempts are recorded separately from completed checks.

Preflight errors (configuration, unavailable files, invalid baseline) produce a
structured CLI error without a durable attempt. Ingestion/evaluation errors after
the transaction begins roll back before an attempt is stored. Engine version is
persisted with every completed run and its exported evidence.

A volume baseline is an explicitly selected healthy run for the same batch. There
is no implicit selection of the latest run, learned threshold, or statistical model.
No baseline means that volume anomaly evaluation is `skipped`, not healthy.

## Boundaries and failure semantics

- Input files and configuration are validated before evaluation. The supported
  configuration does not accept executable SQL.
- Checks return observed values, thresholds, severity, status, and explanatory
  details. An evaluated rule breach differs from a pipeline or ingestion error.
- Failed checks produce classified incidents tied to their run. Severity supports
  triage; it does not send a notification or repair a record.
- Temporary ingestion tables are isolated from durable audit tables. Input files
  remain evidence and are never rewritten during reconciliation.
- Static export includes aggregate results and editorial metadata only. It requires
  separate consumer acceptance under the shared draft contract.
