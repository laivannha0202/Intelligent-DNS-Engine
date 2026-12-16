# Final reliability report (Phase 7)

Legend: **Written** = code exists; **Local test** = unit/sandbox/installer tests; **Integration** = real install on a disposable Ubuntu with systemd (`tools/integration-test.sh`); **Production** = running on the DNS host.

| Capability | Written | Local test | Integration | Production |
|---|---|---|---|---|
| Resource governor (MemAvailable, PSI, load, steal, swap-in, disk, AdGuard RSS) | yes | sandbox: go / defer (exit 75) | low-memory deferral of `ide update` (75), service unaffected | no (Phase 5 inline checks only) |
| Shared update lock + light/heavy classes | yes | sandbox: second heavy task deferred, light unaffected, `IDE_LOCK_HELD` | - | partial: discover/quality already used `flock` |
| Systemd limits per task (CPUQuota, MemoryHigh/Max, TasksMax, Nice, timeouts, ProtectSystem) | yes | rendered for 3 profiles | units installed and accepted by systemd 245/249/255 | master-update/qlog/discover/quality already had limits (Phase 5) |
| Retention (staging, orphans, revisions, logs) | yes | sandbox | dry-run on a live install | no |
| Backup / verify / restore (isolated root) | yes | sandbox: tamper + path-traversal rejection, retention | backup, verify, isolated restore, tampered backup rejected | Phase 5 backup verified earlier |
| Configuration drift (report-only, `--accept`) | yes | sandbox | clean after accept | no |
| Health report | yes | - | `ide report` runs | no |
| `ide doctor` (3x healthcheck retry) | yes | - | passes after install/upgrade/repair | no |
| Automatic rollback of a rejected candidate | Phase 5 code | - | **injected bad candidate: pending moved to `rejected`, Last Known Good restored in the AdGuard file, DNS stays healthy** | exercised in Phase 5 (documented) |
| Native refresh without restart | Phase 5 code | - | not exercised (needs an hours-long reload cycle) | **observed**: scheduled run 2026-12-16 05:31 UTC published and the health timer confirmed (new revision serving, no pending, 0 restarts) |
| Update-path fault injection | yes | - | 404 source, HTML error page, `https://127.0.0.1`, `https://169.254.169.254`, plain `http://`: every run aborts non-zero, Master/serving link/revisions untouched, nothing pending, DNS blocking intact (Ubuntu 20.04: 69/69 checks) | - |
| Installer failure rollback | yes | 3 injected failure points leave no file | - | - |
| Failed upgrade rollback (scripts, units, VERSION) | yes | - | verification failure (AdGuard stopped) restores everything | - |
| Migration of a Phase-5-style layout | yes | - | `migrate.sh --apply` on a fixture: drop-ins, scripts kept, AdGuard Home untouched | **dry-run only** on the real host |
| Reboot storm avoidance | `Persistent=true` + `RandomizedDelaySec` + one heavy lock + governor | - | - | not tested (reboot forbidden) |

## Honest limits
- The integration environments are WSL2 distros (shared host kernel and network namespace), not cloud images: resource-pressure behaviour (OOM, swap storms, CPU steal) was **not** reproduced; the governor's thresholds were exercised by forcing them, and by the production-limit pipeline dry-run (372 s, no OOM, 437 MiB free afterwards).
- Not fault-injected: interrupted build mid-publish, corrupted `sources-registry.json`, native-refresh failure after a real AdGuard reload, partial download of a *served* source (covered by size/turnover guards in code, not by a test), upstream-network outage.
- One 24.04 integration run had 4 doctor-dependent failures right after an AdGuard (re)start; not reproduced in later runs; `ide doctor` now retries the healthcheck and the test waits for readiness.
- Weekly/monthly timers (discover, quality, source-watch) have still never been observed firing on schedule on the production host (due 20 Dec, 21 Dec, 1 Jan). The daily/6-hour ones (master-update, health, relay-health, qlog-intel) are observed healthy.
