# Autonomous filter engine (sources, discovery, quality, query-log intelligence)

**Status: PARTIAL - mechanisms exist and are tested; the weekly/monthly timers have not yet fired on the production host, so autonomous operation there is unproven.**

| Area | State | Evidence |
|---|---|---|
| Update pipeline (download, validate, dedup, semantic gate, regression, publish, confirm, Last Known Good) | working on production (last run 2026-12-16 11:41 UTC, exit 0) and in every integration install | production units `Result=success`; integration |
| Per-source health | new in rc.3: etag, last_ok/last_fail/last_error, fail_count, exponential backoff, last-good reuse; atomic save also when nothing changed | integration (404 source, backoff, no-change run) |
| Fetch security | validated, address-pinned, no proxies, redirects re-validated, caps and deadlines | `tests/test_safefetch.py`, integration faults |
| Source lifecycle (quarantine/review/restore/remove) | unchanged, 226-line tool with tests | `tests/test_source_lifecycle.py` |
| `enabled` flag | now honoured everywhere in the pipeline | `tests/test_idecfg_sources.py` |
| Discovery | uses the pinned fetcher already; limits unchanged (30 repos, 40 candidates, 1 promotion, 60,000 new domains) | not changed on purpose: no measurement justified different limits |
| Query-log intelligence | v2 kept; made `--heavy` so it cannot overlap a staging build; v3 **not created** (no measured improvement to claim) | scheduler tests |
| Semantic dedup | unchanged; every update re-proves equivalence with the real AdGuard engine | pipeline gate |
Not done: incremental discovery cursors / checkpoints (no measurement showed the current per-run bounds to be a problem), ownership-change detection beyond what quality scoring records, a re-run of the 28,424-name semantic differential outside the update path.
First scheduled runs to watch on production (never executed on schedule so far): discover 21 Dec, source-watch 20 Dec (ran once on 15 Dec), quality 1 Jan 2027. Check with `systemctl list-timers`, `systemctl show adguard-discover -p ExecMainExitTimestamp -p Result` and `ide doctor` (task lines).
