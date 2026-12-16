# Changelog

## 1.0.0-rc.2 - release candidate
Release candidate, not a stable release. AdGuard Home v1.0.2 (official binary, SHA-256 verified, pinned in `installer/versions.env`). `v1.0.0-rc.1` is left untouched.
Download and install (private repository; token = read-only fine-grained token with Contents: Read):
- `git clone --branch v1.0.0-rc.2 --depth 1 https://github.com/laivannha0202/Intelligent-DNS-Engine.git` (GitHub asks for username and token), then `cd Intelligent-DNS-Engine && sudo bash installer/install.sh`
- Or verify the assets: `GITHUB_TOKEN=... bash tools/fetch-release.sh v1.0.0-rc.2 /tmp/ide-release` (checks `SHA256SUMS`, then extract the tar.gz and run `sudo bash installer/install.sh`).
Added
- Guided installer (`install.sh -i`, automatic on a terminal without arguments): detects resources, suggests a profile, asks for Vietnam overlay, listen address, allowed client networks (required for any non-loopback address), encrypted DNS and optional NextDNS, prints a plan and asks to confirm.
- `install.sh --doh` and `IDE_DOH` in `ide.conf`; `--tls-host/--tls-cert/--tls-key` must be given together and be readable (exit 64 otherwise).
- `tools/fetch-release.sh` (download and verify release assets from the private repository), `tools/make_badges.py` (status badges from real results), logo and badges in `docs/assets/`.
- Integration test now also installs with encrypted DNS on a non-loopback address (DoT, DoQ listener, optional DoH, verified certificate): 85 checks.
Fixed
- With a non-loopback `--listen-ip` and TLS, AdGuard Home served DoH on `127.0.0.1:443` only and the health check expected it on the listen address (it would have restarted AdGuard Home repeatedly). DoH is now opt-in (`--doh`) and the health check only requires it where it is served.
- A partial or unreadable TLS argument set used to install with TLS silently disabled.
Changed
- README (EN/VI) rewritten: quick installation first, architecture, benchmark and test tables; documentation uses the real repository URL.
Not changed
- No production configuration, upstream, cache or blocklist was changed. Production still runs Phase 5; migration is not applied.

## 1.0.0-rc.1 - published (tag unchanged)
Added
- Resource governor (`governor.py`) and unified scheduler/lock policy (`ide-run.sh`); background units carry CPU/memory/task limits and treat exit 75 as "deferred".
- Retention (`retention.py`), backup/verify/restore (`ide-backup.sh`, `verify-backup.sh`, `restore.sh`), drift detection (`drift.py`), daily health report (`report.py`).
- Portable installer (`install.sh`, `preflight.sh`, `upgrade.sh`, `uninstall.sh`, `migrate.sh`) with lite/balanced/performance profiles and the Vietnam overlay; first Master built before AdGuard Home first starts (`bootstrap.sh`).
- `ide` management CLI.
- `safefetch.py` (SSRF-safe fetching) used by discovery and URL validation in the updater.
- Source lifecycle tool (`source_lifecycle.py`: quarantine, review, restore, remove).
- Query-log intelligence v2 (`qlog_intel.py`, `psl.py`): multi-signal classes, live re-check of CNAME-signal names, history state.
- Benchmark tools (`performance/`: `cdn-bench.ps1`, `dns_bench.py`, `dns_transport_bench.py`), device test kit, documentation (EN/VI), research notes.
- Zero-cost local CI: `tools/local-ci.sh`, `tools/local-ci.ps1`, `tools/integration-test.sh` (69 checks on a disposable systemd host), `tools/build-release.sh`, `tools/verify-release.sh`, `tools/license_check.py`, `tools/denylist_scan.py`, `tools/evaluate_sources.py`, `tests/installer_test.sh`. GitHub Actions workflows are kept as optional and have never run.
- `install.sh --repair`; `preflight.sh --no-systemd-check`.
Fixed (found by the local CI and integration tests)
- First Master build aborted with the shipped comment-only `custom-block.txt`; installer rollback left yaml/credentials behind; preflight read the wrong `ss` column and blocked on its own AdGuard Home; failed upgrade did not restore units/VERSION; reinstall after a keep-data uninstall reported "nothing to do"; `--destdir` required a running systemd.
Changed
- `update-blocklists.sh`, `load-now.sh` skip re-locking when run under `ide-run.sh`; `deduplicate.py` tolerates absent optional sources; `relay-health.py` is a no-op without `IDE_NEXTDNS_ID` and learns its address set.
Not changed
- No production configuration, upstream, cache or blocklist set was changed by this release candidate.

## 0.5.0 - Phase 5 baseline (sanitized)
- Exported Phase 1-5 pipeline: exact + semantic deduplication, differential semantic gate, staging/regression gates, native refresh with automatic rollback, source discovery/quality/watch, query-log intelligence.
- All host-specific values parameterized (`/etc/ide/ide.conf`). No behaviour change.
