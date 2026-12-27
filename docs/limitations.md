# Known limitations

- The connectors accept local synthetic CSV and JSON snapshots. There is no remote
  database, object-storage, API, streaming, or CDC connector.
- This is a bounded single-writer local workload. It does not provide a distributed
  scheduler, high availability, remote access control, or a production service SLA.
- The four-column order contract and customer reference model are deliberate limits.
  Schema drift inspects the raw ingested representation. Values are strings, so a
  semantic type change inside a string requires an explicit rule to detect it.
- Amount comparison is textual. Equivalent numeric representations such as `1.0`
  and `1.00` can differ. There is no currency model, rounding policy, or financial
  reconciliation claim.
- Freshness uses the supplied reference instant and the latest valid destination
  update. It does not prove every row is recent or that an upstream extract is
  complete. Empty destination data cannot prove freshness.
- Volume anomaly detection compares a destination count with one explicit healthy
  baseline and a fixed relative tolerance. It is not a seasonal model or a
  statistically calibrated anomaly detector.
- Reconciliation checks and incidents can overlap. The quality pass rate, if
  reported, measures evaluated assertions; it is not an estimate of row-level
  correctness or a business availability SLO.
- Incidents record failed assertions and severity. Notifications, acknowledgement,
  assignment, resolution workflows, and automatic remediation are outside scope.
- Idempotency applies to the evaluator's local run identity and audit publication.
  It does not imply exactly-once delivery from external systems.
- Input byte differences can produce distinct runs even when rows are semantically
  equivalent. Updating implementation semantics requires advancing the version used
  in processing identity.
- Audit history has no automatic retention, database migration framework, or online
  backup. Keep closed-database backups and preserve input evidence before maintenance.
- Python adapters load whole files into memory before ingestion. The DuckDB memory
  setting does not limit Python allocations. Use small bounded local snapshots;
  no large-file throughput or memory benchmark has been established.
- File capture is immutable within a run, but it is not a cross-file filesystem
  transaction. Producers must finish all inputs before invoking the evaluator.
- Structured command errors include safe diagnostic categories and exception classes.
  They intentionally omit raw exception messages, source values and local paths.
- Docker execution remains unverified. The CI workflow has now passed remotely on
  Linux with Python 3.12 and 3.14; the exact run is linked in docs/validation.md.
- The public integration schema remains shared draft `0.1`. Static export is ready
  for consumer review, not approved publication or completed website integration.
