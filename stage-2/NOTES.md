# Exposure Stage 2 checklist

The 13 starting files matched the frozen Stage 1 tree 52b8231d2086e63a0608cac764b6ebbb25b28ead byte for byte.

## API and storage

- [ ] Preserve health, strict nested validation, error precedence, nonnegative days, stale time, reset, token rotation, credentials and team isolation. Persist successful and refused caller keys across concurrency, restart and transfer.
- [ ] Preserve inventory replacement only on scans, published/exploited days, continuous exposure lifetimes, severity deadlines, live risk, sorted pagination, exact integer arithmetic and one plan per day.
- [ ] Key all packages by ecosystem and name. Default omitted ecosystem to plain. Include it in every new record, sort by ecosystem and package, and support the ecosystem exposure filter.
- [ ] Validate lengths, digits, numeric limits and all version grammars. Preserve spelling on release, range, scan, exposure, yank and plan. Compare equivalent aliases as one version.
- [ ] Test plain numeric components, wren prereleases with numeric identifiers newer than letters and ignored metadata, heron epoch, padding and suffix order, crane epoch, revision, tilde, letters, punctuation and numeric runs.
- [ ] Share slots per non-plain target across deployments. Plain upgrades each consume one. Respect windows, slots 0–1000, released newer targets, one upgrade per installed pair and fill while a fix exists.
- [ ] Feed yanks use keys, original release spelling, unknown and duplicate errors, no future targeting, continued scanning.
- [ ] Team-owned and ops freezes use keys, validate day ≤ from ≤ until, hide other deployments, exclude every inclusive interval.
- [ ] Import frozen Stage 1 journals atomically, continue as plain, replay exact old responses, reject invalid imports and round-trip both histories across forced restart.

## Dashboard and checks

- [ ] Public self-contained operations page. Token, Open, Refresh and error test IDs. No fleet data before successful ops access or after an error.
- [ ] Five plain integer summaries, five ecosystem options, first 50 ordered exposure rows with required IDs and values. Exploited takes precedence over overdue. Refresh keeps token and filter. Ignore obsolete responses.
- [ ] Verify desktop and mobile layouts and browser interactions. Standalone Dockerfile and guide, offline startup, 2 CPUs, 3 GiB, 50 in flight, 60 s readiness, 1 s ordinary and 10 s reset/import limits. Record evidence, assumptions and independent review handoff.
