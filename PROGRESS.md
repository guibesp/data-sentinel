# Progress

## Public repository authorization — 2026-12-27

- Owner now authorizes public portfolio repositories under guibesp and incremental
  fast-forward pushes. This supersedes the initial local-only restriction below.
- Created https://github.com/guibesp/data-sentinel as public from the start, retaining
  the existing four real commits. Configured description and eight relevant topics.
- Confirmed codex-dotfiles is private; no changes were made to it or to Claude's project.
- Retained MIT for original software and CC0-1.0 for synthetic data; rationale and
  per-push review procedure recorded in docs/publication.md.
- Added reusable reachable-history/tracked-content and personal-identity checks.
  Initial audit: four commits and 41 historical blobs, no findings; seven scanner
  behavior tests passed. These patterns complement manual content review.
- First push completed as a normal fast-forward of the five reviewed commits. Final
  pre-push audit: five commits / 51 historical blobs, no findings; personal authors
  and committers verified. No existing commit hash or timestamp was changed.
- GitHub confirms PUBLIC visibility, main default branch, MIT license and eight topics.
- Publication follow-up: 21 focused tests passed; lint/format passed for 15 Python files.
- Remote CI succeeded for Python 3.12 and 3.14 on Linux, including the full test suite,
  demo and uploaded artifacts: https://github.com/guibesp/data-sentinel/actions/runs/52143395909
- Repository URL added to exports using the original persisted measurement time;
  no synthetic processing metric or historical run was rewritten.

## Initial implementation history

- Authorized scope: implement Data Sentinel locally, create incremental commits with the
  configured personal Git identity; no remote publication. Previous planning-only rules
  are superseded for this project by the explicit development request.
- Reviewed portfolio instructions, shared planning/protocol/contract/tracking, and
  available English resume (technical keywords only; no resume data copied into project).
- Architecture: Python + SQL + DuckDB, CSV source / JSON destination, transactional
  audit history, deterministic scenarios, static editorial export. No runtime services.
- Shared contract 0.1 remains a draft; producer proposal requires consumer acceptance.
- Core implemented: 11 SQL checks, input adapters, configured severities/thresholds,
  bounded DuckDB, writer lock, immutable replay, atomic history/incidents, attempt errors.
- First real demonstration executed all 13 scenarios: healthy passed, 12 corrupted
  scenarios failed as intended. Mixed case reconciles equal counts but detects missing
  and duplicate keys, nulls, orphans, drift, stale events and value differences.
- Verified milestone: 24 focused tests passed (22 rule cases, replay and rollback/recovery);
  Ruff lint passed. Full first suite: 52 passed / 1 test expectation corrected from
  12 to the actual 11 checks. Full final suite pending after review fixes.
- Independent review led to stricter editorial validation and persisted engine version.
- Docker Compose configuration validated; Docker daemon unavailable, so container
  build/run remains untested. No other project's services were changed.
- CLI, static atomic export, optional isolated Compose and GitHub Actions are implemented.
- Integrated suite: 67 passed. Added trusted-key rejection and explicit UTC/provenance
  tests: 3 passed. Full consolidated rerun in progress. Dependency check passed.
- UTC configuration was moved to a post-connect SQL SET after a targeted test exposed
  that setting extension-backed TimeZone in connect(config=...) fails in DuckDB 1.4.4.
- Final validation: **70 tests passed in 110.77 seconds**; Ruff lint and format passed
  for all 13 Python files; pip check passed; Compose config passed. Final full demo
  completed all 13 scenarios and generated the committed aggregate evidence package.
- Manual CLI replay of the final healthy batch returned run_reused with the same ID.
- Implementation, English documentation and local evidence are ready for review.
  Shared editorial contract acceptance, Docker execution and remote CI remain pending;
  publication and push remain unauthorized. No remote is configured.
- Incremental commits: foundation, quality engine, then CLI/demo/export/CI; final
  documentation/evidence commit follows verification. All use personal identity only.
