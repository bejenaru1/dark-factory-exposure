# Exposure stage 1 checklist

## Review follow-up

- [x] Time 54,000 daily scans across 300 deployments and 180 days.
- [x] Compact successful scan history while preserving package order, historical replies, deadlines and validation.
- [x] Verify fresh-instance transfer, early scan retry, malformed transfer rollback and restart.
- [x] Rerun prior performance and correctness checks before review.

- [x] Reproduce and correct the concentrated release planning timeout, preserving target selection and ties.
- [x] Verify replay on the same history through import and abrupt restart.
- [x] Wait up to 60 seconds for healthy HTTP after start and restart, including empty replies from mapped ports.
- [x] Rerun the documented checks and prepare the new revision for independent verification.

## Specification

- [x] §§1–2. Self-contained HTTP service, Dockerfile, RUN.md, PORT, health and no runtime network dependency. Exercise 2 CPUs, 3 GiB, readiness under 60 s, 50 in flight, 1 s responses and 10 s reset/import at fleet scale. Persist every acknowledged write across abrupt restart.
- [x] §3. Exact nonnegative integer days, highest successful day only, reject stale writes without effects. Validate ASCII identifiers, package names, strict three-part numeric versions and half-open, nullable, increasing ranges.
- [x] §4. Validate every nested object and required field, reject extras, wrong types and malformed input. Structured errors. Order token, role, path visibility, body/key, retry, time, state.
- [x] §4. Atomic reset validates unique nonempty tokens and IDs, team references, criticality 1–5, nonempty distinct weekdays 0–6. Clear history, day and all derived state.
- [x] §5. Bearer scopes, team isolation with 404, ops-only token rotation for one team or feed/scanner, 404 unknown team, retire tokens forever and omit secrets.
- [x] §§6–7. Unique package releases and advisory IDs. Allow unreleased advisories, 1–10 ranges, severity 0–100, likelihood 0–1000, publish and single exploit flag with days, ops reads.
- [x] §8. Only full scans replace runs, including empty scans. Unique packages, known releases, sorted reads and nullable last scan. Ops changes at least one of criticality/windows and immediately affects records, weights and future plans.
- [x] §9. Open on publish or scan, preserve opening and deadline while affected, close on departure, reopen fresh. Severity deadlines 7/30/90/180 days, live version, exploited and strict overdue flags.
- [x] §9. Ordered open exposures per visibility, optional deployment filter, exclusive two-ID cursor, limit 1–500 (100 default), correct has_more.
- [x] §§1,10,14. One plan per day, 0–1000 slots, current weekday windows, installed pairs once, newer released targets only. Fill while a fix exists, never alter inventory. Rank for loss reduction.
- [x] §11. Exact summary at accepted day including open, overdue and exploited counts and criticality × severity × exploited × overdue risk.
- [x] §12. All seven mutations require a 1–200 character key. Caller-scoped replay of status and body including refusals before stale checks, path/body conflict, concurrency, rotation and restart.
- [x] §13. Export and atomically restore complete history, tokens, day, plans, deadlines and retries. Reject altered or invalid imports without side effects.
- [x] Build and run tests, record assumptions and prepare independent review handoff.

## Design and verification

The HTTP adapter reads each body outside the lock. A single writer validates and applies a command while holding the same lock used for reads. The SQLite WAL commit precedes the response. NORMAL synchronization covers abrupt process and container termination with the host and disk intact. Host power loss was outside the test.

Replay uses caller identity, ignores JSON object member order and preserves array order. Authentication and authorization precede key lookup. A successful scan stores the day and ordered release IDs, assigned in publication order. Replay validates the IDs, unique package names, deployment, key and day before applying the same scan transition as a live request. This recovers the response with the deployment settings in effect at that moment. Other commands, including refused scans, retain their original request bytes. A background connection runs passive WAL checkpoints.

The archive contains the reset and length-framed commands, including refusals. SHA-256 checks the archive for corruption and every replayed response against the original before a transactional replacement. The checksum does not authenticate the sender. The test endpoints require a trusted environment. The importer bounds decompressed history at 512 MiB.

The planner maximizes immediate risk removed, including penalties for new exposures. Ties prefer closing more exposures, then lower deployment and package IDs, then the earliest numeric release. It still fills slots when a fix has zero or negative net benefit. Weekday rankings expire on a change to any relevant state or when the next deadline passes. This policy makes no guarantee about optimal future loss.

Planning indexes changes in advisory coverage along the sorted releases of each package. The earliest release in a run with identical coverage gives the same immediate risk as all later ones in that run. If it is older than or equal to the installed version, no later release in the same run could close an installed exposure. Recomputing plans during replay still verifies the original response digest.

The corrected Docker build used 2 CPUs and 3 GiB. Nine HTTP tests passed both offline and on mapped ports. Two planner tests passed, including 1,200 comparisons with exhaustive search. The journal test rejected six malformed records with valid outer checksums, leaving state unchanged. With 3,000 releases of one package, 600 overlapping advisories and 300 different installations, the day 0 and 14 plans took 42 and 56 ms. Each selected 300 upgrades. Export took 19 ms and import into a second instance took 607 ms.

The offline dense probe held scans fixed with 20 teams, 300 deployments with 30 packages each, 100 packages, 3,000 releases, 600 advisories, 54,000 open exposures and 180 plans of 1,000 upgrades. Across 4,141 regular requests p99 was 21.9 ms and maximum was 56.2 ms. The 50-write burst peaked at 29.4 ms. Reset took 8 ms and import took 1.022 s. After zero-timeout restart the plan, refusal and entire journal fingerprints matched.

The separate daily workload advanced one package per deployment per day for 179 days after an initial scan. For 54,000 scans of 30 packages, imports took 5.604 and 5.193 s. With a fresh permutation for each scan using Python Random(731).sample, they took 6.221 and 5.651 s. The runs overlapped and regular requests peaked at 946 ms. A fresh container imported the original export in 5.769 s and returned a byte-identical archive. Before and after zero-timeout restart, key 31 replayed the sorted day 0 packages with version 1.0.0, reordered input returned 409, and live inventory stayed at day 179 with version 1.0.179. Independent review and the external harness run separately.
