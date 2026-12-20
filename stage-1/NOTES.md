# Exposure stage 1 checklist

## Review follow-up

- [x] Reproduce and correct the concentrated release planning timeout, preserving target selection and ties.
- [x] Verify replay on the same history through import and abrupt restart.
- [x] Wait up to 60 seconds for healthy HTTP after start and restart, including empty replies from mapped ports.
- [x] Rerun the documented checks and prepare the new revision for independent verification.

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

Replay uses caller identity and canonical JSON, with object member order immaterial and array order preserved. Authentication and authorization precede key lookup. The archive contains the reset and length-framed commands, including refusals. SHA-256 checks the archive for corruption and every replayed response against the original before a transactional replacement. The checksum does not authenticate the sender. The test endpoints require a trusted environment. The importer bounds decompressed history at 512 MiB.

The planner maximizes immediate risk removed, including penalties for new exposures. Ties prefer closing more exposures, then lower deployment and package IDs, then the earliest numeric release. It still fills slots when a fix has zero or negative net benefit. Weekday rankings expire on a change to any relevant state or when the next deadline passes. This policy makes no guarantee about optimal future loss.

Planning indexes changes in advisory coverage along the sorted releases of each package. The earliest release in a run with identical coverage gives the same immediate risk as all later ones in that run. If it is older than or equal to the installed version, no later release in the same run could close an installed exposure. Recomputing plans during replay still verifies the original response digest.

The corrected Docker build used 2 CPUs and 3 GiB. Eight HTTP tests passed both offline and on mapped ports. Two planner tests passed, including 1,200 comparisons with exhaustive search. With 3,000 releases of one package, 600 overlapping advisories and 300 different installations, the day 0 and 14 plans took 40.7 and 56.7 ms. Each selected 300 upgrades. Export took 17 ms and import into a second instance took 543 ms. Summaries matched after import and abrupt restart.

The offline dense probe used 20 teams, 300 deployments with 30 packages each, 100 packages, 3,000 releases, 600 advisories, 54,000 open exposures and 180 plans of 1,000 upgrades. Across 4,141 regular requests p99 was 15.1 ms and maximum was 34.1 ms. The 50-write burst peaked at 19 ms. Reset took 7.1 ms and import took 891 ms. After zero-timeout restart the plan, refusal and entire journal fingerprints matched. The probe holds scans fixed to stress planning. It does not cover every possible scan history. Independent review and the external harness run separately.
