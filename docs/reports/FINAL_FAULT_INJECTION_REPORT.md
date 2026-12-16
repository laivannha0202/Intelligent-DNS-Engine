# Fault injection report (rc.3)
All injections ran on disposable systemd hosts; nothing was injected on production. Result = PASS only when the post-state was verified, not when the command merely failed.
| Area | Injected fault | Expected | Result (Ubuntu 20.04 unless noted) |
|---|---|---|---|
| Migration | failure at each of 9 stages (quiesce, backup, stage, apply-config, apply-scripts, apply-units, reload, verify, commit) | byte-identical tree, units, drop-ins, `/etc/ide`, timers restored, DNS up, AdGuard Home PID unchanged | 9/9 PASS |
| Migration | SIGKILL mid-apply; second run; `--rollback` | journal left, second run refuses, rollback restores identical state | PASS |
| Migration | existing TLS yaml with shared listener / loopback-only UI | `IDE_DOH` 1 / 0 detected | PASS |
| Upgrade | failure at 7 stages; downgrade; lock contention; DNS down during verify; SIGKILL + rollback | identical state / refusal / exit 75 / full rollback | 20/20 PASS (also 22.04, 24.04) |
| Restore | failure at 7 stages; lock contention; SIGKILL + rollback; no confirmation | every file rolled back / exit 75 / exit 64 | PASS |
| Backup verify | corrupt archive, missing archive, corrupt manifest, unsigned manifest, extra archive, checksum-list traversal, unsafe members (re-signed), invalid YAML (re-signed), wrong Master hash (re-signed), incomplete set (re-signed) | all rejected, restore changes nothing | 10/10 PASS |
| Disaster recovery | purge everything, skeleton install, restore, restart | ad host blocked, Master hash equal, timers armed, doctor OK | PASS (20.04, 22.04, 24.04) |
| Source fetch | HTTP 404 (new source), HTML page, loopback, cloud-metadata address, plain http | update aborts, Master/serving untouched | 5/5 PASS |
| Source fetch | HTTP 404 on an EXISTING source | last good copy kept, fail_count 1, backoff >= 50 min, not refetched | PASS |
| Source fetch (unit) | DNS rebinding to a private address, env proxy, oversize body, gzip, slow transfer | refused | PASS (`tests/test_safefetch.py`) |
| Health | 30 ticks of upstream/network/tls/transport/filter failure | 0 restarts | PASS (sandbox) |
| Health | 14 ticks of a dead resolver | 3 restarts then circuit open | PASS (sandbox) |
| Publish | rejected pending revision | Last Known Good restored, DNS up | PASS (integration) |
| Resources | full rebuild under MemoryMax 312 MiB | completes, DNS unaffected | PASS (22.04, indicative) |
**Not injected:** disk-full during publish, OOM during native refresh, power loss on real hardware, network partition mid-restore, corrupt Master on the serving link. These are covered by design (atomic renames, journal-first, Last Known Good) but have **no test evidence**; do not treat them as verified.
