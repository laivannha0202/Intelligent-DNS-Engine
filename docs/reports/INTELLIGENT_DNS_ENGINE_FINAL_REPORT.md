# Intelligent-DNS-Engine - final report (v1.0.0-rc.1, release candidate)

**Verdict.** The engine, installer, reliability tooling, local CI and release build are complete and pass their local and integration tests on Ubuntu 20.04/22.04/24.04 x86_64 (WSL2 with systemd). The production DNS host is **still on the unchanged Phase 5 configuration**: no production change has been applied because (a) no measured configuration beat the current one and (b) `migrate.sh --apply` awaits the owner's approval after the dry-run below. Nothing here is labelled stable.

Evidence levels used below: **W** code written | **L** local test (unit/sandbox/installer, Linux+Windows) | **I** integration (real install, disposable systemd host) | **P** running in production | **U** unverified.

| Technology | Before | After | Files | W | L | I | P | Resource cost | Benefit / note |
|---|---|---|---|---|---|---|---|---|---|
| Host parameterisation | ~20 scripts hardcode IP/host/iface/relay ID | `/etc/ide/ide.conf` | `engine/idecfg.py`, `ide-env.sh` | yes | yes | yes | dry-run only | none | portable, publishable |
| Resource governor | inline checks | one governor | `governor.py`, `ide-run.sh` | yes | yes | yes (deferral 75) | no | ~10 MiB, 1.2 s/task | defer instead of OOM |
| Shared lock / scheduler | per-unit flock | one heavy lock + light class | `ide-run.sh`, `systemd/*` | yes | yes | yes | partial | none | no concurrent writers |
| Retention | none | bounded | `retention.py` | yes | yes | dry-run | no | negligible | disk bound |
| Backup / verify / restore | Phase 2 scripts | consistent, checksummed, isolated restore | `ide-backup.sh`, `verify-backup.sh`, `restore.sh` | yes | yes | yes | P5 backup verified | tar/gzip nice'd | recoverability |
| Drift detection, health report | none | report-only | `drift.py`, `report.py` | yes | drift yes | yes | no | seconds | detects unexpected change |
| Safe fetch (SSRF) | curl https-only; discovery followed redirects | pinned/validated | `safefetch.py` | yes | 6 tests | yes (SSRF sources rejected in update path) | no | none | closes SSRF paths |
| Source lifecycle | quarantine on failure | + review/restore/remove | `source_lifecycle.py` | yes | 13 tests | - | no | none | controlled recovery |
| Query-log intelligence v2 | 3 signals | classes + live check | `qlog_intel.py`, `psl.py` | yes | 13 tests | - | read-only run on real log | 148 MiB, 15 s | 99/100 candidates were already blocked natively |
| Installer + profiles + CLI | manual | install/upgrade/uninstall/migrate/repair, lite/balanced/performance/vietnam | `installer/*`, `profiles/*`, `engine/ide` | yes | yes | yes (69 checks x 3 distros) | no | - | repeatable deployment |
| Update-path fault handling | Phase 5 guards | verified | `deduplicate.py`, `update-blocklists.sh` | Phase 5 | - | yes (5 bad-source injections) | observed in Phase 5 | - | Master never replaced by a bad build |
| Rollback of a rejected Master | Phase 5 | verified end to end | `confirm-master.sh` | Phase 5 | - | yes | P5 (observed) | - | Last Known Good restored |
| Native refresh (no restart) | Phase 5 | unchanged | `update-blocklists.sh` | Phase 5 | - | - | **observed**: scheduled run 05:31 UTC confirmed, 0 restarts | - | zero DNS interruption |
| Benchmarks | `cdn-bench.ps1` | + transport benchmark (UDP/TCP/DoT/DoH) | `performance/*` | yes | smoke | - | measured from VN | - | see performance report |
| Local CI + release build | none | local, logged, reproducible | `tools/*` | yes | yes | yes | n/a | - | no paid service |
| DNS/CDN tuning | Phase 5 | **unchanged** | - | - | - | - | P5 | - | no change proven better |
| Blocklist set (21 sources) | Phase 5 | **unchanged** (11 candidates evaluated, none added) | `tools/evaluate_sources.py` | yes | - | - | P5 | - | no value without collisions |
| NextDNS relay | Phase 5 | optional module | `relay-health.py` | yes | no-op test | - | unchanged | - | no completeness claim |
| Device-level ad effectiveness | - | kit only | `tests/DEVICE_TEST_KIT.md` | yes | - | - | - | - | **U**: owner must run |
| ARM64 / Debian / bare metal / PowerShell 7 / DoQ | - | - | - | - | ARM64 emulated partial | - | - | - | **U** |

## Resource targets (plan XIX), production host
AdGuard Home RSS 175-183 MiB (<=200), idle MemAvailable 414-444 MiB (>=400), AdGuard CPU 0.7 % (<2 %), warm-cache median < 0.5 ms on the box, no OOM in the kernel log, no sustained swap activity, no permanent daemon added. These describe the **unchanged** production host; the new tools were measured in sandbox/dry-run (qlog 148 MiB/15 s; pipeline dry-run under production limits 372 s, 437 MiB free afterwards).

## Findings that need the owner
1. **The home router's DNS answers are not filtered** (0/13 ad hosts blocked via the router vs 13/13 via the VPS). Devices using the router resolver get no ad blocking. Router settings are out of scope for this work and were not touched.
2. UDP/53 and TCP/53 to the VPS work from the client (the Phase 3 note saying otherwise is retracted).
3. CDN answers obtained through the Tokyo resolver connect ~12 ms (25 %) slower on median than via other paths, concentrated in Apple/Microsoft/streaming/gaming/CDN-infrastructure names. A staging A/B is proposed in the performance report; nothing changed.
4. Weekly/monthly timers have not yet fired on schedule (20 Dec, 21 Dec, 1 Jan).
5. Licence choice and review of `blind.tsv`/`marginal.tsv` before any public release.

## Production migration status (plan section VIII)
Read-only checks run on 2026-12-16 08:00 UTC: AdGuard Home active, 0 restarts, RSS ~200 MiB, MemAvailable 422 MiB, load 0.08; Phase 5 backup `SHA256SUMS` verified (all 7 archives OK); `migrate.sh` dry run: detected layout, bind address, TLS name, relay profile and 7 `adguard-*` timers; plan = backup (with secrets) -> `/etc/ide/ide.conf` -> 19 scripts replaced, 16 added, 3 identical, legacy-only scripts untouched, old scripts kept as `scripts.pre-ide-<ts>` -> drop-ins for the 6 existing services -> 3 new timers (retention, backup, report); no AdGuard Home restart. Rollback: restore `scripts.pre-ide-<ts>`, delete the drop-ins and `/etc/ide`, `daemon-reload` (all reversible; Phase 5 backup verified). **`--apply` has not been run; awaiting owner confirmation.**
