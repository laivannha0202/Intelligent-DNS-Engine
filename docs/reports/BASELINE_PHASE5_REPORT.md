# BASELINE_PHASE5_REPORT (sanitized)

Measured 2026-12-16 ~04:00 UTC, read-only. Host identifiers, IPs, NextDNS profile ID and certificate paths removed.

## System
| Item | Value |
|---|---|
| OS / kernel | Ubuntu 20.04, 5.15.0-1081-oracle, uptime 20 d |
| RAM | 952 MiB total, 367 used, 434 available |
| Swap | 1 GiB file + 2x512 MiB zram, ~66 MiB used |
| Disk | 45 GB, 5.2 GB used (12%) |
| Load / CPU | load 0.00, idle ~100% |
| OOM events in kernel log | none |
| AdGuard Home | v1.0.2, RSS ~175 MiB, systemd memory ~205 MiB, 0 restarts |
| Memory PSI | avg300 some=1.29 full=1.28 (historic staging pressure), avg10=0 |

## DNS configuration (AdGuardHome.yaml, schema 35)
- Upstream: `upstream_mode: load_balance`; default Google DoT + DoH; NextDNS relay for YouTube/Reddit hosts only (optional module); selected YouTube subdomains forced to default.
- Cache: enabled, 128 MiB, optimistic on (answer TTL 30s, max age 12h), TTL min/max untouched (0).
- ECS enabled (`use_custom: false`), DNSSEC on, `refuse_any: true`, `ratelimit: 60`, `pending_requests` on.
- Fallback: Quad9 DoH, Cloudflare DoT. Bootstrap: 2 plain resolvers.
- TLS enabled, DoT 853/tcp, DoQ 853/udp, DoH via 443 (`serve_http3: false`).
- `allowed_clients: []`, `disallowed_clients: []` -> no client ACL at AdGuard level. Exposure depends on cloud security rules (not inspected). **Open-resolver risk unverified.**
- Query log 30 d, file-based; stats 30 d.
- Single local filter list (Master), `filters_update_interval: 1`, no user rules, no rewrites, no blocked services.

## Filter state
- Serving Master: 577,697 lines, sha256 prefix `d88f9d3f44e8dd24`; byte-identical to the file AdGuard reads and to its cache copy.
- Last stats: 737,615 raw -> 606,087 unique; 131,528 exact dups removed (matches Phase 5 report); 22,834 parent overlaps flagged.
- No `filters/pending`. 7 retained `rev.*` builds, `previous` present.
- 22 sources in `config/sources.json`.

## Timers (all enabled and active; last service Result=success)
| Timer | Last run | Next |
|---|---|---|
| health (5 min) | 04:00 | 04:05 |
| relay-health | 04:00 | 04:31 |
| master-update (05/11/17/23:15 +20m) | 23:28 prev day | 05:24 |
| qlog-intel (daily) | 03:46 | next day |
| source-watch (weekly) | **never triggered by timer** | Dec 20 |
| discover (weekly) | **never triggered by timer** | Dec 21 |
| quality (monthly) | **never triggered by timer** | Jan 1 |

Source-watch, discover and quality have only been run manually; scheduled execution is unobserved.

## Defects found in baseline
1. `health-tick.sh` takes `health.lock`, but `update-blocklists.sh` holds `update.lock`; separate locks, so health continues during builds (good) but there is no shared scheduler lock across discover/quality/qlog (Phase 7 item).
2. Hardcoded host private IP in ~20 scripts, public IP in User-Agent strings of 5 scripts, NextDNS profile ID in `relay-health.py`, interface `ens3` in 2 scripts. Must be parameterised before any export.
3. Production directory holds 620 MB filters, 116 MB staging, 204 MB older backups on a 45 GB disk. No retention for `staging/`.
4. `master-update.service` already uses MemoryMax=312M, CPUQuota=45%; qlog-intel MemoryMax=200M. discover/quality/source-watch limits not yet reviewed.
5. Python `yaml` available on VPS; `python3` absent from the local Windows PATH (tests must use `python`).

## Backups taken (private, never to GitHub)
Location on VPS: `/var/backups/ide-phase5-20261216T040353Z/` (root, 0700), 118 MB.
Contents: AdGuard config + Master, AdGuard state (stats/sessions/querylog), optimization scripts/config/reports/benchmarks, serving+previous revs, systemd units + TLS material + sysctl/sshd drop-ins, iptables dumps, MANIFEST.
`SHA256SUMS` verified OK. Isolated restore test: all archives listable; restored YAML byte-identical and parses; restored Master byte-identical; restored scripts identical and parse. Isolated dir removed.
No live restore was performed; no production file or service was modified.

## Portable snapshot
`IDE-workspace/raw/` (local, 67 files): scripts + non-secret config, scanned: contains private IP/host references listed above. NOT publishable until sanitised.
