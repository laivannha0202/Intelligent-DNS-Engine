# Post-rc.2 baseline and continuation audit

Date of measurements: 2026-12-16 (UTC). "Historical" = copied from earlier reports; "measured" = taken in this audit. Nothing here changed production.

## 1. Repository
| Item | State |
|---|---|
| Branch / head at start | `main` `872127b` (rc.2 release commit); product commit `1295e3b` |
| Tags | `v0.5.0`, `v1.0.0-rc.1` (`d38b0d1`), `v1.0.0-rc.2` (`872127b`) - none moved |
| Working tree at start | clean |
| Product delta rc.1 -> rc.2 | installer wizard, `--doh`/`IDE_DOH`, TLS validation, `fetch-release.sh`, README/docs; engine scripts unchanged except `healthcheck.sh`, `tls.sh`, `ide-env.sh` |
| Open findings carried from rc.1/rc.2 (all re-checked in code, none had been fixed) | non-transactional `migrate.sh`/`upgrade.sh`; backup without revisions/state; restore without lock/staging; updater `curl` re-resolving DNS; fetch-state not saved when nothing changed; one-error health restart; governor checked only before the lock wait |

## 2. Production VPS (read-only, measured 2026-12-16 09:27 UTC and later)
| Item | Value |
|---|---|
| OS / kernel | Ubuntu 20.04, 5.15.0-1081-oracle; 2 vCPU; 952 MiB RAM, swap 2 GiB (57 MiB used) |
| Uptime / load | up 20 d; load 0.08 |
| AdGuard Home | v1.0.2, active, `NRestarts=0`, RSS 200,480 kB, cgroup memory 239 MB, MemAvailable 425-436 MB |
| Memory pressure | PSI memory some avg10 2.28 (momentary), avg300 0.08; no OOM message in 14 days of kernel log |
| Disk | / 45 G, 12 % used |
| Listeners | UDP+TCP 53 and 853 on the private address, TCP 443 and 3000 on all interfaces (DoH + admin UI) |
| Master | 577,179 rules (`validated.txt`), sha256 `768856ee...` (published by the 05:31 UTC run) |
| Timers | health 5 min, relay-health, master-update (last run 11:41 UTC exit 0), qlog-intel (next 17 Dec 03:43), source-watch (ran 15 Dec 19:18; next 20 Dec), discover (next 21 Dec), quality (next 1 Jan 2027). All unit `Result=success` |
| Layout | Phase 5 (`/opt/adguard-optimization`, `adguard-*` units, no `/etc/ide`): **not migrated** |
| AdGuard Home cache | `cache_size` **134,217,728 (128 MiB)**, optimistic cache on (TTL 30 s, max age 12 h), `cache_ttl_min/max` 0, DNSSEC on, ECS on (client subnet, `use_custom: false`), `upstream_mode: load_balance`, `ratelimit: 60` |

## 3. Baseline figures re-verified
| Figure | Historical | Measured now | Note |
|---|---|---|---|
| Master rules | 577,697 baseline / 577,179 candidate | **577,179** | candidate is the published one |
| AdGuard Home RSS | 175-200 MiB | 195.8 MiB (200,480 kB) | |
| MemAvailable idle | 414-444 MiB | 425-436 MiB | |
| Warm-cache latency inside the VPS | 0.44-0.48 ms | cached answers in the AdGuard query log: median **0.48 ms**, P95 54 ms, P99 78 ms (88,511 cached of 207,917 queries in 21.7 h) | P95/P99 of "cached" include optimistic-refresh answers |
| Uncached, not blocked | - | median 57.3 ms, P90 115, P95 189, P99 443 ms (n = 28,856) | long-tail names; see the performance report for why |
| Cache hit ratio / blocked share | - | 42.6 % cached, 43.6 % blocked | 21.7 h of real traffic |
| Ad coverage | 176/200 popular, 81/200 hard | popular corpus (600 hosts): 472 sunk, 71 answered, 49 NXDOMAIN, 5 empty -> **86.9 %** of resolving hosts blocked (472/543); hard corpus (600): 252 sunk, 262 answered -> **49.0 %** (252/514) | different (larger) sample than the old 200+200 subsets; same ballpark |
| Valid-domain false positives | 0/1,235 | **0/1,155** (corpus `config/p2/valid.tsv`); the one sink (`nextdoor.com`) is a `0.0.0.0` answer published by the upstream itself (checked through Google DoH JSON): not a Master rule | |
| Semantic differential | 0/28,424 mismatches | not re-run (needs a full build with the AdGuard engine; covered by the pipeline gate on every update) | historical |
| Query Intelligence v2 peak RAM | ~148 MiB | not re-run in this audit | historical |
| Full pipeline dry-run | ~372 s | integration installs (lite, bootstrap) took 118-300 s on a 12-core WSL host | not comparable to the 2-vCPU VPS |
| CDN TCP connect median via VPS | 57.5 ms | ECS A/B in the CDN report: 66.4 ms without ECS -> **44.2 ms with ECS** over 70 hosts, client in Vietnam | different method |
| Encrypted clients | - | **0 of 207,917 logged queries used DoH/DoT/DoQ**; every client query was plain DNS | |

## 4. Technology status matrix
Legend: S source written, T locally tested, I integration tested (real install on disposable systemd host), R released (rc.2), P running on the VPS, A accepted on the VPS. `P/A` are "no" for everything new because production is still on Phase 5.

| Technology | S | T | I | R (rc.2) | P (VPS) | A (VPS) | Note |
|---|---|---|---|---|---|---|---|
| AdGuard Home core (official binary) | yes | n/a | yes | pinned v1.0.2 | yes (v1.0.2) | yes | unchanged |
| Exact + semantic dedup, publish/semantic/regression gates | yes | yes | yes | yes | yes (Phase 5 code) | yes (each update) | |
| Native refresh + confirm + rollback to Last Known Good | yes | yes | yes | yes | yes (Phase 5) | yes (observed 15-16 Dec) | |
| Source discovery / quality / watch | yes | yes | yes | yes | timers armed | **no**: discover and quality never fired yet | |
| Query-log intelligence v2 | yes | yes | yes | yes | yes | yes (daily timer) | |
| Resource governor + shared lock | yes | yes | yes | yes | no | no | |
| Backup / verify / restore | yes | yes | yes | yes (incomplete, see hardening report) | no | no | rebuilt in this release |
| Installer / profiles / wizard / DoH opt-in | yes | yes | yes | yes | n/a | n/a | fresh installs only |
| Migration `migrate.sh` | yes | dry-run on VPS | yes (fixture) | yes (non-transactional) | no | no | rebuilt in this release |
| Optional NextDNS relay (YouTube, Reddit) | yes | partly | no | yes | yes | partly (relay latency measured, playback not) | |

## 5. Not verified in this audit
Device-level ad removal, Windows-off independence (no test of that was possible from here), QUIC/DoQ client behaviour, ARM64 hardware, Debian.
