# Data and rule contract

## Scope and grain

One execution compares a complete source snapshot and destination snapshot for one
named batch, with a complete customer reference snapshot. The default batch name is
`orders`. The grain is one order per `order_id` within that batch. Identifiers are
synthetic strings; they do not represent real customers.

The evaluator compares the supplied populations in full. It does not infer time
windows, filter late events, maintain a streaming watermark, or merge partial
extracts. Supply equivalent extraction boundaries on both sides. The explicit,
timezone-aware `as_of` argument is the reference instant for freshness evaluation.

| File | Format | Required fields |
| --- | --- | --- |
| `source.csv` | UTF-8 CSV with header | `order_id`, `customer_id`, `amount`, `updated_at` |
| `target.json` | JSON array of order objects | Same four order fields |
| `customers.json` | JSON array of customer objects | `customer_id` |
| `manifest.json` | Generator provenance | Scenario, seed, count, reference time, generator version, synthetic source, license |

Order fields are ingested as `VARCHAR`. JSON nulls and empty required values are
quality defects. Amounts are decimal strings in the generator; value reconciliation
compares raw strings and does not normalize currency or numeric precision.
`updated_at` must parse as a timestamp for time-based checks. Use ISO 8601 UTC values
in external fixtures to avoid ambiguous local-time interpretation.

Source order keys and customer reference keys must be unique and nonblank. Violations
of these trusted-input preconditions are ingestion errors with persisted attempts,
not destination quality scores. Destination duplicates and nulls remain inspectable
quality defects. An empty JSON array has no physical schema; the adapter uses the
expected column names so count/freshness checks can assess it.

JSON scalar values are normalized to text before schema inspection. This catches
column additions/removals but does not detect a JSON number changing into a string
with the same textual value. All engine sessions use UTC; naive event timestamps
are interpreted in UTC, while the CLI reference timestamp always requires an offset.

## Rules

| Rule | Evidence and expected condition |
| --- | --- |
| `volume_difference` | Absolute source/destination row-count difference is zero |
| `missing_records` | No source order key is absent from the destination |
| `unexpected_records` | No destination order key is absent from the source |
| `duplicate_keys` | No excess destination rows share an order key |
| `null_required` | Required destination fields contain no null or empty values |
| `referential_integrity` | Destination customer keys exist in the customer snapshot |
| `schema_drift` | Destination column names and raw types match the four-column contract |
| `timestamp_validity` | Destination timestamps can be parsed |
| `freshness` | Latest valid destination update is within the configured age and is not in the future; an empty dataset cannot establish freshness |
| `volume_anomaly` | Destination volume remains within the configured relative tolerance of an explicit healthy baseline |
| `value_mismatch` | Uniquely matched order keys have equal customer, amount, and update values |

Column drift can make dependent rules impossible to execute. Such checks are
`skipped` with a reason instead of being counted as passed. Missing baseline data
also produces a skipped anomaly rule. A `passed` check means its assertion was
evaluated and satisfied; a `failed` check means it was evaluated and violated.

`config/default.json` is an example explicit configuration. The defaults are a
24-hour freshness limit, a 0.2 relative volume tolerance, and all four order columns
required. Configuration accepts known rule severities (`warning`, `error`, or
`critical`) and validates numeric thresholds before ingestion. The expected raw
schema is fixed in version 1; arbitrary datasets and arbitrary SQL are unsupported.
Thresholds describe this demonstration workload rather than an inferred business SLA.

## Synthetic scenarios

The generator uses a local seeded random number generator and a supplied reference
time. Identical seed, count, reference time, and scenario reproduce the input bytes.
It refuses to overwrite an existing input directory.

| Scenario | Introduced defect |
| --- | --- |
| `healthy` | None |
| `missing` | Last destination order removed |
| `duplicate` | First destination order copied |
| `null` | One destination amount set to null |
| `orphan` | One destination customer changed to an unknown key |
| `schema` | Additional destination column |
| `stale` | All destination update times moved 48 hours before the reference time |
| `volume` | Destination truncated to half the source population |
| `mismatch` | One destination amount changed |
| `invalid_timestamp` | One destination update replaced with invalid text |
| `empty` | Destination replaced with an empty array |
| `unexpected` | An extra destination order key added |
| `mixed` | Missing, duplicate, null, orphan, schema, and stale defects combined |

Multiple rules can fail for one injected problem. For example, removing an order
can violate both volume equality and missing-record reconciliation. Incident counts
represent failed assertions, not a deduplicated count of underlying business events.

## Public integration

The shared `CONTRATO-INTEGRACAO.md` is draft version `0.1`; this project does not
approve or modify it unilaterally. The producer exports a static package containing
case-study Markdown and JSON metadata with measured aggregate metrics. Publication
and consumer integration remain separate actions.

Export metadata uses a stable project slug, actual update and measurement times,
implemented technology tags, relative package paths, and synthetic-data provenance.
No repository URL is asserted before authorized public publication. No credentials,
local absolute paths, private logs, or row-level input records belong in the public
package. Claude must review compatibility and record acceptance before integration.

Following explicit publication authorization, the public repository is
`https://github.com/guibesp/data-sentinel`; exported snapshots now include that URL.
This does not change the shared draft contract or its pending consumer acceptance.
