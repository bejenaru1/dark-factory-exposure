# Exposure stage 1 checklist

- [ ] §§1–2. Self-contained HTTP service, Dockerfile, RUN.md, PORT, health and no runtime network dependency. Exercise 2 CPUs, 3 GiB, readiness under 60 s, 50 in flight, 1 s responses and 10 s reset/import at fleet scale. Persist every acknowledged write across abrupt restart.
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
- [ ] Build and run tests, record assumptions and independent review handoff.
