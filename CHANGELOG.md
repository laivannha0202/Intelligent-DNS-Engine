# Changelog

## 1.0.0-rc.10 - release candidate
- Opt in to coordinated feed checks, automatic isolation of incompatible new blocks and bounded conversion-exclusion changes with `IDE_AUTO_RECOVERY=1`. Failed inputs keep serving verified data.
- Verify large HaGeZi rotations against the official mirror and publish them separately. Keep Master limits and DNS gates in force. After native confirmation only the approved Master digest may advance.

## 1.0.0-rc.9 - release candidate
- Recover reviewed feeds from local snapshots tied to the source URL and both SHA-256 digests. An explicitly reviewed direct-feed delta must match its exact count; automatic updates and the Master limits are unchanged.
- Omit individually reviewed blocking rules by source and digest without exposing private query names. Track the omission file for configuration drift.
- Publish the project code under MIT. Third-party data retains its original terms.

## 1.0.0-rc.8 - release candidate
- Isolate unsupported rule changes, shared suffixes and likely private conflicts before merging. The final publication and DNS checks still apply.
- Allow manual review of additive conversion exceptions for a specific old/new source digest pair. Removing exceptions is still rejected.
- Compare 400 DNS probes per profile to reduce sensitivity to isolated latency spikes without raising the latency or RAM ceilings.
- Clean up temporary backup fixtures after tests.

## 1.0.0-rc.7 - release candidate (lab only)
### Fixed
- Reject anomalous source updates before merging any rules. Reuse only verified serving inputs, retain accepted HTTP validators, and report stale sources and recovery. A failed build no longer removes unrelated promoted sources. No change to the 30% turnover guard or Master publication gates.

## 1.0.0-rc.6 - release candidate (lab candidate, not tagged)
Low-memory Master Update. In the development comparison on a 949 MiB / 2-CPU WSL2 VM, identical inputs produced the same Master SHA-256 and semantic-gate result as rc.5 (25,746 names, 18,173 blocked, 0 mismatches). These are lab measurements, not production guarantees.
### Fixed
- **Master Update could not finish on the 952 MiB VPS** (rc.5 first scheduled run: `RuntimeError: RAM guard in gate`, nothing published). Peak memory per stage, same host and inputs (rc.5 -> rc.6): `deduplicate.py` 310 -> 145 MiB, `publish-gate.py` 147 -> 14 MiB, semantic-gate script 80 -> 30-60 MiB, staging AdGuard Home 216 -> 169 MiB (gate) and 171 -> 139 MiB (validation); lowest MemAvailable during the whole update 170 -> 322 MiB. Wall time 3m18s -> 3m27s, CPU time unchanged.
- `acceptance.py refresh` crashed on hosts installed by `installer/install.sh` (no `benchmarks/p2/before.json`, which only the legacy Phase-5 layout had), so the first native-refresh confirmation was rejected and the candidate rolled back. The first healthy measurement now becomes the reference (all endpoint guards still apply).
### Changed
- `deduplicate.py`: stages reordered so the per-rule index (~110 MiB) is released before the profile files and the semantic reducer are built; convert-time indexes are released after use; churn guard uses sorted streams (`engine/pubdiff.py`). `IDE_MEMTRACE=1` prints RSS at stage boundaries.
- `semdedup.py`: streaming implementation (files read three times instead of held as lists, interned domain strings, one set per rule kind); randomized equivalence test against the frozen rc.5 implementation (`tests/test_semdedup_stream.py`).
- Daily updates compare sorted streams and release cold staging file cache before starting DNS validation. The live resolver's cache is unchanged.
- The semantic gate keeps the sampling budget, checks exceptions on both sides, rejects incomplete answers and timeouts, and compares disk-backed decisions in batches of 4,000 names.
- Repair keeps an existing host configuration paired with AdGuard Home instead of replacing it with installer defaults.
- `stage.py`: staging instances run with `GOGC=25` (`STAGE_GOGC`; ~35 MiB lower peak while loading ~600k rules, +0.3 s). RAM guards now raise `Deferred` and exit 75 (DEFERRED, nothing published, retried at the next tick, `SuccessExitStatus=75` units) instead of failing; thresholds are unchanged (300 MiB to start an instance, 170 / 165 / 150 MiB while running). `STAGE_PPROF=1` (lab only) enables AdGuard Home's pprof on 127.0.0.1:16060.
### Added
- NextDNS quota estimate (`engine/nextdns_quota.py`, daily `ide-report`; no new timer): hourly counters of uncached NextDNS answers from the local query log, levels 70/85/95/100 %, always labelled ESTIMATED (lower bound, not an official figure). `IDE_NEXTDNS_LIMIT` (300000) and `IDE_NEXTDNS_RESET_DAY` (1).
- Query-log intelligence: `shared_infrastructure` class (confirmed/suspicious evidence on shared CDN/cloud names needs a hostname-exact review) and an `already_covered` count in `qlog-summary.json`.
- `tools/memtrace.py`: per-stage RSS/PSS/MemAvailable/cgroup trace for a Master Update on a disposable host.

## 1.0.0-rc.5 - release candidate
Patch release on top of rc.4 (tags rc.3 and rc.4 are unchanged). Production is not migrated by this release yet.
Upgrading from rc.3/rc.4: `git fetch --depth 1 origin tag v1.0.0-rc.5 && git checkout v1.0.0-rc.5 && sudo bash installer/upgrade.sh`.
### Fixed
- `verify-backup.sh` (and therefore `migrate.sh`, `upgrade.sh` and `ide-backup`'s own verification) compared the manifest's Master hash with the first `master.txt` found in the revisions archive. The archive holds the serving AND the previous revision, whose Masters differ, so on a host with a previous revision the check failed at random ("Master hash mismatch") and the transaction rolled back. It now uses the serving revision named in the manifest (as `restore.sh` already did). Found by the second production migration attempt (rolled back automatically, nothing changed). Regression test in `tools/restore-test.sh` (three orderings); `tools/migration-test.sh` now keeps a previous revision with a different Master in its fixture. Verified against the real production backup taken by the failed attempt.

## 1.0.0-rc.4 - release candidate
Patch release on top of rc.3 (tag rc.3 is unchanged). The only code change is the fix below; everything else in the rc.3 notes applies. Production is not migrated by this release yet.
Verify/download exactly as for rc.3 with `v1.0.0-rc.4`. Upgrading from rc.3: `git fetch --depth 1 origin tag v1.0.0-rc.4 && git checkout v1.0.0-rc.4 && sudo bash installer/upgrade.sh`.
### Fixed
- `migrate.sh --apply` / `ide-backup.sh --secrets` refused a Let's Encrypt host ("unsafe or corrupt backup: world-writable .../fullchain.pem"): the certificate path named in `AdGuardHome.yaml` is also inside `/etc/letsencrypt`, so GNU tar stored the second mention as a 0777 hard-link member and the archive safety check mistook it for a world-writable file. The check now evaluates hard links by their target member and the backup no longer names certificate paths that the `/etc/letsencrypt` tree already covers. Found by the first production migration attempt (rolled back automatically, nothing changed); regression tests in `tests/test_backup_safety.py` and `tools/restore-test.sh`. (rc.3 is affected on hosts whose certificate lives under `/etc/letsencrypt`.)

## 1.0.0-rc.3 - release candidate
Release candidate, not a stable release. Production (Phase 5) is NOT yet migrated to it. AdGuard Home v1.0.2 (official binary, SHA-256 verified, pinned in `installer/versions.env`). `v1.0.0-rc.1` and `v1.0.0-rc.2` are untouched.
Download and install (private repository; token = read-only fine-grained token with Contents: Read):
- `git clone --branch v1.0.0-rc.3 --depth 1 https://github.com/laivannha0202/Intelligent-DNS-Engine.git`, then `cd Intelligent-DNS-Engine && sudo bash installer/install.sh`
- Or verify the assets: `GITHUB_TOKEN=... bash tools/fetch-release.sh v1.0.0-rc.3 /tmp/ide-release`.
Upgrading from rc.1/rc.2: `git fetch --depth 1 origin tag v1.0.0-rc.3 && git checkout v1.0.0-rc.3 && sudo bash installer/upgrade.sh`. The first Master update afterwards rebuilds once through the normal gates (disabled sources are no longer applied).
Added
- Transactional `migrate.sh`, `upgrade.sh` and `restore.sh` (shared journal `engine/lib-tx.sh`): staged and validated files, shared locks, journalled apply, automatic rollback of files, units, drop-ins and timer state, `--rollback` after a hard kill, DoH/TLS detection from an existing AdGuardHome.yaml, no duplicate updater timers on adopted hosts, downgrade guard.
- Complete recovery backups (serving and previous revision, links, timer state, CLI link), `engine/backup_safety.py` archive inspection, confirmation guard for restoring into `/`, tested disaster recovery.
- `healthclass.sh`: failure classification; AdGuard Home is restarted only for failures a restart can fix, with a circuit breaker and JSON events.
- Per-task status and deferral streaks (`logs/task.*`), shown by `ide doctor`; the governor is re-checked after the lock wait; `--upstream` / `IDE_UPSTREAMS` installer option.
- Tests: `tools/migration-test.sh`, `tools/upgrade-test.sh`, `tools/restore-test.sh`, `tools/resource-test.sh`; benchmarks `performance/longtail_ab.py`, `performance/ecs_ab.py`; new unit tests (54 in total).
Fixed
- Updater downloads connect only to the validated address (DNS rebinding), ignore proxies, re-validate redirects, stream with size and time caps.
- Source check results are saved even when nothing changed; a failing existing source keeps serving its last good copy with exponential backoff.
- `enabled: false` sources (including exceptions-only lists) were still downloaded and applied.
- qlog-intel is serialised with the update (memory); retention truncates logs in one pass and takes the shared lock; unreadable memory metrics defer work; `load-now.sh` works on fresh installs.
Changed
- Measured and documented (no configuration change): Google upstream, ECS and cache settings are the best of the options tested; see `docs/reports/`.
Not changed
- No production configuration, upstream, cache or blocklist was changed. Production still runs Phase 5; migration awaits approval.

## 1.0.0-rc.2 - published (tag unchanged)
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
