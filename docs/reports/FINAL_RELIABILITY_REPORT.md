# Final reliability report (Phase 7)

## Implemented
| Requirement | Implementation | Verified by |
|---|---|---|
| Resource governor (MemAvailable, CPU load, CPU steal, memory PSI, swap-in, disk, AdGuard RSS) | `engine/governor.py`, thresholds per profile (`IDE_MIN_MEM_KB`, `IDE_MAX_PSI`, ...) | sandbox test: normal run exit 0; impossible floor exit 75 |
| Unified lock and scheduling policy | `engine/ide-run.sh`: governor preflight, then `flock` on `update.lock` shared by update, discovery, quality, retention, backup, lifecycle; health check keeps its own lock so it is never blocked; exit 75 = deferred (units: `SuccessExitStatus=75`); kernel drops the lock if the holder dies (no stale locks); hung holders bounded by unit `TimeoutStartSec` | sandbox: deferred task does not run; second heavy task deferred while first holds lock; light task unaffected; child sees `IDE_LOCK_HELD=1` |
| Limits per background task (systemd) | `systemd/*.in` + profile values: CPUQuota, MemoryHigh (80 % of MemoryMax), MemoryMax, TasksMax, Nice, CPUWeight, TimeoutStartSec, ProtectSystem=strict, NoNewPrivileges | `render_units.py` for 3 profiles (validate_config); not applied to the live host yet |
| Staging/retention | `engine/retention.py` (dry run default): old/oversized staging, orphan `filters/tmp*`, revisions beyond N (never serving/previous/current/pending/rejected), reports, logs | sandbox behaviour test |
| Backup, verify, restore, migrate | `ide-backup.sh`, `verify-backup.sh`, `restore.sh`, `migrate.sh`, `upgrade.sh`, `uninstall.sh` | sandbox: checksum, tamper rejection, path-traversal refusal, isolated restore, retention; migrate dry run against the real host |
| Configuration drift | `engine/drift.py` (report-only, `--accept` approval) | sandbox: none/clean/changed |
| Health report | `engine/report.py` (query-log latency P50/P95/P99 cold vs warm, cache hit, block %, empty-answer %, RAM/CPU/disk/swap/OOM, timer results, Master checksum, rollback count, drift) | not run on a live host with timers yet |
| Open-resolver safety (new installs) | installer refuses a non-loopback listen address without `--allow-client`; admin UI on loopback; rate limit lower when exposed | dry-run refusal tests |

## Existing Phase 5 mechanisms retained (proven in production, not re-tested here)
Atomic publish (`mv -T` of the Master file), native refresh without restart, pending/confirm/reject with automatic restore of Last Known Good, 3-strike health restart policy, conditional downloads, source turnover/size/churn guards, 7 retained revisions.

## Failure scenarios from the plan
| Scenario | Status |
|---|---|
| Upstream outage, source HTTP 404/429/500, invalid filter, truncated download, source checksum anomaly | Covered by Phase 5 guards (HTTP != 200/304 aborts the run keeping the serving Master; size/turnover/syntax guards). **Not re-run as injected-fault tests in this phase.** |
| Low memory / resource exhaustion | Governor defers; updater has its own MemAvailable checks (335,872 kB / 320,000 kB); a production-limit dry-run completed with 437 MiB available afterwards. No fault was injected. |
| Staging timeout, interrupted build, partial publication | Unit `TimeoutStartSec`; stage dir removed by trap; publish is a single `mv`; **not fault-injected now**. |
| Lock contention | Tested (sandbox). |
| Corrupted state / backup | Tested for backups (tamper, traversal). Registry corruption not tested. |
| Restart storm | Health policy unchanged (restart only after 3 consecutive failures). No new restart logic added. |
| Reboot storm | Timers are `Persistent=true` with `RandomizedDelaySec`; heavy tasks serialise on one lock and defer under pressure. **Reboot not performed (forbidden).** |

## Timer evidence
At inventory time all 7 Phase 5 timers were enabled and active; 4 had run on schedule with `Result=success`. `source-watch`, `discover` and `quality` had **never been triggered by their timers** (first scheduled runs: 20 Dec, 21 Dec, 1 Jan); they were only run manually. This is unobserved scheduled behaviour, not a pass.

## Open items
Live deployment of the new units/drop-ins (`migrate.sh --apply`) awaits approval; first scheduled runs of weekly/monthly timers must be observed before they are called verified; fault-injection suite for the Phase 5 recovery paths is not written.
