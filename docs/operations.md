# Local operations

Run commands from the Data Sentinel repository root after installing the project
as described in the README. The examples assume the `data-sentinel` CLI is on the
active virtual environment's path. PowerShell accepts these command lines.

## Evaluate a healthy batch

```console
data-sentinel generate --output workspace/healthy --scenario healthy --as-of 2026-12-27T12:00:00Z
data-sentinel run --input workspace/healthy --database workspace/sentinel.duckdb --as-of 2026-12-27T12:00:00Z --config config/default.json
data-sentinel history --database workspace/sentinel.duckdb
```

Keep the healthy result's run ID as an explicit baseline. To demonstrate a volume
regression, generate a distinct input directory and pass that baseline ID:

```console
data-sentinel generate --output workspace/volume --scenario volume --as-of 2026-12-27T12:00:00Z
data-sentinel run --input workspace/volume --database workspace/sentinel.duckdb --as-of 2026-12-27T12:00:00Z --config config/default.json --baseline-run BASELINE_RUN_ID
```

Replace `BASELINE_RUN_ID` with the actual run ID. A baseline must be a healthy run
for the same batch. Keep the reference time fixed when reproducing a scenario;
advancing it changes the freshness question and processing identity.

## Demonstration and static export

```console
data-sentinel demo --workspace workspace/demo
data-sentinel export --database workspace/sentinel.duckdb --run-id RUN_ID --output workspace/public
```

Use the demo results and exported check evidence to inspect actual processing
results. Synthetic fixtures alone are not validation evidence. The export is a
local proposal for portfolio review; the command does not deploy a website, publish
a repository, or copy files into the other project's working tree.

## Recover and reprocess

The original input directory is immutable evidence. To correct an ingestion issue,
prepare a new input directory, retain the failed attempt details, and execute the
corrected input. Do not edit persisted history to hide a failure.

Repeating an identical run request reuses its existing result rather than appending
duplicate checks or incidents. Changed data, configuration, reference time, baseline,
or batch identity creates new evidence. This is full-batch reprocessing; there are
no offsets to reset and no automatic source repairs.

If a process exits while holding the application lock, first verify that no runner
is still using the database. Investigate the lock before removing it. Do not bypass
locking to permit concurrent writers. Back up the closed database and its input
evidence before maintenance; this project does not provide online backup tooling.

## Interpret failures

| Observation | Operator response |
| --- | --- |
| Completed run contains failed checks | Inspect observed values, thresholds, and classified incidents; reconcile upstream extraction or transformation logic |
| Check is skipped | Read the reason; provide a valid baseline or restore the required schema, then evaluate a new run |
| Ingestion or execution error | Inspect the failed attempt and structured log; fix the input or environment before retrying |
| Database is locked | Wait for the active local process; investigate stale state rather than starting competing writers |

No command sends an alert or automatically modifies source/destination records.
Treat thresholds and severities as a configured demonstration policy; production
use would require explicit ownership, an escalation policy, and operational SLAs.

## Resource isolation

The local runtime needs no listening port or persistent service. DuckDB is bounded
to two threads and 512 MB of query memory. Optional Docker Compose execution uses
the Data Sentinel project namespace, no published ports, a one-CPU limit, and a
1 GB container memory limit. It must not stop or reuse another project's containers.
Use the validation evidence to distinguish configured container limits from a
container workflow actually exercised on the current machine.
