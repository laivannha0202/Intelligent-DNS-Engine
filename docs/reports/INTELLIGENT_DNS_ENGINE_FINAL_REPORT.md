# Intelligent-DNS-Engine - final report (v1.0.0-rc.1 candidate)

Verdict: **release candidate; not accepted as stable.** The production host still runs the unchanged Phase 5 configuration (no benefit was demonstrated that justified changing live DNS, cache, upstream or blocklists). The new engine tooling has been validated on staging/sandbox/dry-run only. The sanitized tree is pushed to the now-private GitHub repository (`main`, tag `v0.5.0`); GitHub Actions could not start any workflow (account/repository-level `startup_failure`), so CI has not run.

| Technology | Before | After | Files | Test result | Resources | Real benefit | Prod / staging | Not done and why |
|---|---|---|---|---|---|---|---|---|
| Host parameterisation | IPs, host name, interface, relay ID hardcoded in ~20 scripts | all in `/etc/ide/ide.conf` | `engine/idecfg.py`, `ide-env.sh`, all engine scripts | privacy scans 0 hits; production dry-run uses it | none | portable, publishable | staging/dry-run | - |
| Resource governor | ad-hoc `MemAvailable` checks in updater | one governor for all background tasks | `governor.py`, `ide-run.sh` | sandbox: go/defer exit codes | ~10 MiB for 1.2 s per task | deferral instead of OOM | sandbox | not deployed to production |
| Unified lock/scheduler | `flock` per unit, health separate | shared `update.lock` for all heavy tasks, light class, defer exit 75, health independent | `ide-run.sh`, `systemd/*.in` | exclusivity + deferral tested | none | no concurrent writers | sandbox | not deployed |
| Retention | none for staging (116 MB, 204 MB old backups) | bounded staging/revisions/logs | `retention.py` | sandbox | negligible | disk bound | sandbox | not deployed |
| Backup/verify/restore | Phase 2 `backup.sh`, manual rollback | consistent backup under lock, manifest+SHA256, tamper/traversal checks, isolated restore | `ide-backup.sh`, `verify-backup.sh`, `restore.sh` | sandbox 8 checks; production backup of Phase 5 verified earlier | tar/gzip, nice/ionice | recoverability | sandbox + Phase 0 production backup | live restore never performed |
| Drift detection | none | report-only manifest | `drift.py` | sandbox | negligible | detects unexpected change | sandbox | not deployed |
| Health report | scattered | one JSON report | `report.py` | not run on a live host | seconds | monitoring without new daemon | - | not tested live |
| SSRF-safe fetch | https-only curl; discovery followed redirects/any scheme | pinned, validated, capped | `safefetch.py` | 6 unit tests | none | closes SSRF paths | logic | live discovery not re-run |
| Source lifecycle | quarantine on failure only | quarantine/review/restore/remove with gates | `source_lifecycle.py` | 13 fixture tests | none | controlled recovery | logic | Evaluated/Staging/Approved not persisted states |
| Query-log intelligence | 3 signals, level A/B/C | 6 classes, multi-signal, live verification, history | `qlog_intel.py`, `psl.py` | 13 unit tests; real log run | 148 MiB, 15 s | removed 99 % false candidates; confirms native CNAME uncloaking | production log (read-only) | SDK graph, reputation scoring |
| Installer + profiles | none (manual) | preflight, install, upgrade, uninstall, migrate; lite/balanced/performance; Vietnam overlay | `installer/*`, `profiles/*` | dry-run, refusal, staged x2, migrate dry-run | n/a | repeatable deployment | staging | fresh install, upgrade, uninstall, ARM64, 22.04/24.04 untested |
| Benchmark kit | `cdn-bench.ps1` (Phase 2) | PS 5.1 + Python tool, separated phases, compare mode | `performance/` | one real run | n/a | honest methodology | client side | PS7, DoT/DoH mode, multi-window runs |
| CI | none | ci, manual integration, release (pinned SHAs, least privilege) | `.github/workflows/` | YAML valid | free runners | automated checks | not run | needs private repo + push |
| Documentation | reports only | EN/VI guides, architecture, limits, licences | `README*`, `docs/` | cross-checked, corrected | n/a | usability | - | see limitations |
| DNS/CDN tuning | Phase 5 | **unchanged** | - | - | - | none claimed | production unchanged | no measured improvement |
| Ad-blocking sources | 21 enabled + Vietnam | **unchanged** | - | - | - | none claimed | production unchanged | candidates need measuring |
| YouTube/Reddit | NextDNS relay | unchanged, optional module | `relay-health.py` | no-op test | - | - | production unchanged | no full-blocking claim |

## Resource targets (plan XIX)
AdGuard Home RSS 175-183 MiB (<=200 target), idle MemAvailable 414-444 MiB (>=400), CPU 0.7 % (<2 %), warm median 0.44-0.48 ms (<1 ms), no OOM, no sustained swap activity. No permanent daemon added.

## Production decision rules (plan XV) applied
No serious regression in the test set (0 mismatches, 0 false blocks); essential rules preserved; no timeout increase observed; no OOM; resource budget respected; Last Known Good and rollback exist (Phase 5, tested in production earlier). **Missing for deployment of the new tooling:** the first observed scheduled runs, a real fresh-install integration run, and owner approval for `migrate.sh --apply`. Therefore production remains Phase 5.

## Next actions
1. Resolve the Actions `startup_failure` (account/billing/policy), run CI, fix findings.
2. Run the manual `integration.yml` (fresh install on a disposable runner).
3. Approve and run `installer/migrate.sh --apply` on the production host in a quiet window (no AdGuard Home restart by design); observe the next full timer cycle.
4. Collect device results with `tests/DEVICE_TEST_KIT.md`; add DoT/DoH mode to the benchmark; evaluate candidate lists offline.
5. Tag `v1.0.0-rc.1` only after steps 1-2 are green.
