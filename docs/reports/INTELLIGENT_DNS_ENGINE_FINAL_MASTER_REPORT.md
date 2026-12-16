# Intelligent-DNS-Engine - final master report (rc.3 checkpoint)

## Executive summary
The project is AdGuard Home (official, unmodified v1.0.2) plus a self-managing filtering pipeline, installer and recovery tooling. rc.3 closes the safety gaps found by auditing rc.2 and re-measures performance. **Status: rc.3 released as a pre-release; production still runs Phase 5; migration awaits your approval; Stable is not claimed.** The measurements say the DNS/CDN configuration is already the best of the tested options; the real work was in transactions, recovery, fetch safety and honest classification of failures.
Technologies removed or rejected: second resident resolvers, a prefetcher, parallel/fastest upstream mode, cache enlargement/TTL stretching, Quad9 as a primary (82.9 ms long-tail median), a separate query-log v3, a Node-based list compiler.

## Phase status
| Phase | Status | Where |
|---|---|---|
| 0 Audit | DONE | FINAL_POST_RC2_BASELINE_REPORT |
| 1 Technology research | DONE (targeted, not exhaustive) | FINAL_GLOBAL_TECHNOLOGY_GAP_REPORT |
| 2 Hardening | DONE, tested | FINAL_DEEP_CODE_HARDENING_REPORT, FAULT_INJECTION |
| 3 DNS performance | DONE: no change justified | FINAL_MAXIMUM_DNS_PERFORMANCE_REPORT |
| 4 Vietnam CDN | DONE: keep ECS+Google | FINAL_VIETNAM_CDN_INTELLIGENCE_REPORT |
| 5 Ad blocking | PARTIAL (coverage + gap analysis; no browser study, no device test) | FINAL_DEEP_AD_BLOCKING_REPORT |
| 6 Autonomous filter engine | PARTIAL (mechanisms tested; weekly/monthly timers not yet observed on production) | FINAL_AUTONOMOUS_FILTER_ENGINE_REPORT |
| 7 YouTube/Reddit independent research | NOT STARTED (optional) | FINAL_INDEPENDENT_YOUTUBE_RESEARCH_REPORT |
| 8 Ultra-light | PARTIAL (test-host evidence only) | FINAL_ULTRALIGHT_ENGINE_REPORT |
| 9 Self-healing | DONE in tests, not deployed | FINAL_SELF_HEALING_MAINTENANCE_REPORT |
| 10 Access protection | REVIEW DONE, **decision pending** | FINAL_DNS_ACCESS_PROTECTION_REPORT |
| 11 Router/device validation | PARTIAL | FINAL_REAL_DEVICE_VALIDATION_REPORT |
| 12 CI/fault/regression | DONE (see CI report) | FINAL_LOCAL_CI_REPORT |
| 13 Installer/docs | DONE | FINAL_INSTALLER_DOCUMENTATION_DELTA_REPORT |
| 14 Release candidate | see release report | FINAL_RELEASE_CANDIDATE_REPORT |
| 15 Production readiness | READY FOR APPROVAL | FINAL_PRODUCTION_READINESS_REPORT |
| 16-17 Migration, stabilisation, Stable | NOT STARTED (needs approval and 7-14 days) | - |

## Before/after (what changed in behaviour, not in speed)
No speed change is claimed. Latency, cache hit ratio, RSS and ad coverage are the Phase 5 numbers in the baseline report because rc.3 does not alter the DNS path. Improvements are in recoverability, safety and observability.

## Evidence quality
Code inspection and unit tests (54); disposable-host integration and fault injection on Ubuntu 20.04/22.04/24.04 (WSL2, shared kernel, 32 GiB RAM - not representative of the VPS for timing); production **read-only** measurement (query-log aggregates, corpus probes, exposure probes); staging benchmarks from the VPS and from one client in Vietnam. Missing: real-device validation, ARM64 hardware, long-duration soak, anything on production after migration.

## Findings
Confirmed and fixed: 14 items (hardening report). Production blocker, not fixed (needs approval): open resolver + exposed admin UI. Optional research not done: YouTube/Reddit independent path.

## User guide
README (EN/VI) section 1; migration/rollback/restore in `docs/MIGRATION_GUIDE.md` and `docs/BACKUP_RESTORE.md`; troubleshooting in `docs/TROUBLESHOOTING.md`.
