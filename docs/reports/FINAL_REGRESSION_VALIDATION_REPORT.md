# Regression validation (Phase 5 vs rc.2 vs rc.3)
| Metric | Phase 5 (production now) | rc.2 | rc.3 | Note |
|---|---|---|---|---|
| DNS correctness (valid corpus, 1,155 hosts) | 0 false positives | not measured | **0** (measured on production = Phase 5 Master) | rc.3 changes no blocking rule except applying `enabled:false` |
| Ad coverage (600+600 corpora) | 86.9 % / 49.0 % | - | **expected unchanged**; re-measure after migration (the Master rebuild after upgrade must keep it) | |
| Warm cache latency (inside VPS) | 0.48 ms median | - | not applicable (no engine change) | |
| P95/P99 during background work | - | - | 0.82 / 1.0 ms during a full rebuild (test host) | |
| AdGuard Home RSS | 195.8 MiB | same binary | same binary | |
| Full rebuild peak memory | ~220 MiB staging (historical) | - | 250 MiB peak under MemoryHigh 249 MiB, completed | |
| Update behaviour on a failing source | whole update aborts | same | last good copy kept, backoff | improvement |
| Recovery from a bad migration/upgrade | manual | partial rollback | full transactional rollback | improvement |
| Restart policy | restart after 3 failures of any kind | same | restart only for restartable classes, breaker | improvement |
| Backup completeness | config + Master | config + Master | + revisions, links, timer state | improvement |
**Not measured / cannot be before migration:** rc.3 on the 2-vCPU VPS, any production latency or RAM change, DNS correctness of the rebuilt Master after the SEMVER bump. These are part of the post-migration acceptance list in the readiness report.
