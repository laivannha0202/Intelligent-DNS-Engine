# Final resource usage report

Host: 2 vCPU (AMD EPYC), 952 MiB RAM, 2 GiB swap (1 GiB file + 2x512 MiB zram), Ubuntu 20.04. Same method before and after: `ps`/`/proc`, `systemctl show`, `/usr/bin/time -v`, gate counters.

| Measure | Target (plan XIX) | Phase 5 baseline | Now | Verdict |
|---|---|---|---|---|
| AdGuard Home RSS (steady) | <= ~200 MiB | 176 MiB | 175-183 MiB (production unchanged) | met |
| Idle MemAvailable | >= ~400 MiB | 444 MiB | 414-444 MiB across this session | met |
| AdGuard Home CPU at low load | < 2 % | 0.7 % | 0.7 % | met |
| Warm-cache median (loopback) | < 1 ms | 0.314 ms | 0.44-0.48 ms (gate instance), P95 0.65-0.68 ms | met |
| OOM during update | none | none (Phase 5 staging OOM was earlier) | none (kernel log clean) | met |
| Swap-in/out sustained | none | none | governor sampled 0 pages/s | met |
| Extra resident daemons | none | none | none added (all new work is oneshot timers) | met |

## Cost of the new components (measured on the host)
| Component | Peak RSS | Time | Notes |
|---|---|---|---|
| governor.py (1 s sample) | ~10 MiB (python3.8 baseline) | 1.2 s | runs before every background task |
| qlog_intel.py, 130,917 log entries, 3 windows, 577k-rule lookup | 148 MiB | 15 s | inside the 200M unit cap (lite); live checks <= 80 `dig` queries |
| Full pipeline dry-run (download reuse + dedup + 3 gates) | gate instances 216-221 MiB HWM; build under 312M cap | 372 s | MemAvailable 437 MiB afterwards |
| ide-backup (no secrets) | tar+gzip streaming, `nice 15 ionice -c3` | tens of seconds | 118 MiB for the Phase 5 private backup with query log |
| retention.py | negligible | <1 s | stat-based |
| report.py | ~streaming over the query log | seconds | 3 canary names x 3 `dig` queries |

Disk on the production host before any retention: filters 620 MB, staging 116 MB, old backups 204 MB of 40 GB free. Retention is not yet active in production (awaiting `migrate.sh --apply`).

## Decision rule applied
No feature was kept that raised steady-state memory: nothing new runs permanently; nothing increases the cache or rule count. Candidate source lists were not added because their memory/benefit has not been measured.
