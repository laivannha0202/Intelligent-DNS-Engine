# Changelog

## 1.0.0-rc.1 - unreleased (release candidate)
Added
- Resource governor (`governor.py`) and unified scheduler/lock policy (`ide-run.sh`); background units carry CPU/memory/task limits and treat exit 75 as "deferred".
- Retention (`retention.py`), backup/verify/restore (`ide-backup.sh`, `verify-backup.sh`, `restore.sh`), drift detection (`drift.py`), daily health report (`report.py`).
- Portable installer (`install.sh`, `preflight.sh`, `upgrade.sh`, `uninstall.sh`, `migrate.sh`) with lite/balanced/performance profiles and the Vietnam overlay; first Master built before AdGuard Home first starts (`bootstrap.sh`).
- `ide` management CLI.
- `safefetch.py` (SSRF-safe fetching) used by discovery and URL validation in the updater.
- Source lifecycle tool (`source_lifecycle.py`: quarantine, review, restore, remove).
- Query-log intelligence v2 (`qlog_intel.py`, `psl.py`): multi-signal classes, live re-check of CNAME-signal names, history state.
- Benchmark tools (`performance/`), device test kit, GitHub Actions (ci, manual integration, release), documentation (EN/VI), research notes.
Changed
- `update-blocklists.sh`, `load-now.sh` skip re-locking when run under `ide-run.sh`; `deduplicate.py` tolerates absent optional sources; `relay-health.py` is a no-op without `IDE_NEXTDNS_ID` and learns its address set.
Not changed
- No production configuration, upstream, cache or blocklist set was changed by this release candidate.

## 0.5.0 - Phase 5 baseline (sanitized)
- Exported Phase 1-5 pipeline: exact + semantic deduplication, differential semantic gate, staging/regression gates, native refresh with automatic rollback, source discovery/quality/watch, query-log intelligence.
- All host-specific values parameterized (`/etc/ide/ide.conf`). No behaviour change.
