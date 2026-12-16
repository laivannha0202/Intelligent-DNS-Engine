# Production readiness (rc.3) - status: READY FOR PRODUCTION APPROVAL

Nothing has been applied to the VPS. This document is what you approve. Status ladder: code written, locally tested, integration tested, release published = **done**; production deployed, production verified, stable = **not yet**.

## 1. What is better than Phase 5 (all evidence-backed, none on production yet)
| Area | Phase 5 | rc.3 |
|---|---|---|
| Failure handling of install/upgrade/migration/restore | manual or partial | journalled transactions, tested at every stage, SIGKILL recovery |
| Backup | config + Master | + serving/previous revisions, links, timer state; verified for unsafe archives; tested disaster recovery |
| Source downloads | `curl` (re-resolves DNS, honours proxies) | pinned address, caps, deadlines, bounded retries, backoff, last-good reuse |
| Disabled sources | still applied (2 exception lists) | not applied |
| Watchdog | restart after 3 failures of any kind | restarts only restartable failures; circuit breaker; JSON events |
| Scheduling | governor before lock only | also after the lock; memory-heavy tasks serialised; deferral streaks visible |
Not better (unchanged, measured): DNS latency, cache, upstream, ECS, ad coverage.

## 2. Gate checklist
| Gate | Status |
|---|---|
| Verified backup + tested restore + disaster recovery | PASS (20.04/22.04/24.04) |
| Transactional migration/upgrade with rollback | PASS (20.04; 22.04 earlier) |
| Safe source fetch, atomic fetch-state | PASS |
| Shared locking, governor, timer safety | PASS (sandbox + integration) |
| Resource pressure test | PASS on a test host; **not on the 952 MiB VPS** |
| DNS regression | production corpus measured on Phase 5 (0 FP); rc.3 re-measure is a post-migration step |
| Access protection review | DONE, **decision pending** (section 4) |
| Local CI / integration | PASS (see CI report; 77/80 full run explained, reruns green) |
| Production baseline | measured 2026-12-16 |
| Rollback plan | section 5 |
No known severe defect is open.

## 3. Migration plan (`sudo bash installer/migrate.sh --apply` from a checkout of `v1.0.0-rc.3`)
Dry-run against the real production layout (read-only) detected: IDE_HOME `/opt/adguard-optimization`, AGH `/opt/AdGuardHome`, TLS host present, **DoH=1**, NextDNS set, timers `adguard-{discover,health,master-update,qlog-intel,quality,relay-health,source-watch}`.
| Step | Effect |
|---|---|
| Preflight | refuses if a native refresh is pending, a job is running, <1 GiB free, or the Master differs from the serving revision |
| Quiesce | stops the 7 timers, takes `update.lock` + `health.lock` (DNS keeps being served; AdGuard Home untouched) |
| Backup | private backup in `/var/backups/ide` (~20-30 MiB compressed) verified before anything changes |
| Files replaced | the engine scripts that exist both in the release and in `scripts/` (the Phase-5 names; originals kept in `scripts.pre-ide-<ts>` and in the journal); exact counts are printed by the run |
| Files created | the scripts that are new in the release (incl. `lib-tx.sh`, `backup_safety.py`, `healthclass.sh`), `/etc/ide/ide.conf` (TLS host + DoH=1 + NextDNS id), missing default config files, `VERSION`, `/usr/local/bin/ide` |
| Units | drop-ins (`10-ide.conf`) for 6 existing services (governor + shared lock + exit 75 = deferred); new `ide-retention/backup/report` units and timers. `adguard-health` keeps its unit: it runs `scripts/health-tick.sh`, which is replaced by the classifying version |
| Kept | AdGuardHome.yaml, certificates, Master/serving/previous/rejected, `config/*` operator files, source registry, legacy-only scripts, all unit names and endpoints |
| Verify | drop-ins really active (`systemctl show`), DNS health check (UDP/TCP/DoT/DoH on the private address), `ide doctor` |
| Commit | drift baseline, timers restarted, `.migrate/last-migration.json` |
| AdGuard Home restart | **none**. DNS interruption: **none expected**. Cost: **none** |
Expected visible effects after approval: `ide doctor` prints `WARN open-resolver risk` (it is true, see section 4); the first update after migration rebuilds the Master once (SEMVER bump, ~6 min on the VPS, memory capped at 312 MiB) and the result goes through the normal gates, so rule count may change slightly because the two disabled exception lists stop applying.
Resource impact: no resident process added; timers unchanged except three light daily/weekly ones.

## 4. Open resolver and admin UI - decision needed
Facts in `FINAL_DNS_ACCESS_PROTECTION_REPORT.md` (verified from an unlisted Vietnamese address: external names resolved; 53/443/853/3000/22 open; admin UI on plain HTTP 3000). Not part of the migration; I will not change AdGuard Home access lists, iptables or Oracle rules without your explicit approval. Recommended order if you agree: (1) rate limit per source instead of the global iptables cap, (2) `allowed_clients` with your fixed CIDRs and ClientIDs for roaming devices, (3) close 3000 and plain 53 except from known sources. Each step has a rollback (restore `AdGuardHome.yaml` from the migration backup; remove the iptables rule).

## 5. Rollback
- Failure during `--apply`: automatic (every journalled path, timers, drop-ins); DNS re-checked; AdGuard Home never stopped.
- Hard kill during `--apply`: `sudo bash installer/migrate.sh --rollback`.
- After a successful migration: `sudo ide restore /var/backups/ide/<pre-migration backup> --apply --yes` or restore `scripts.pre-ide-<ts>`; the old scripts and units are unchanged in name and path, so Phase 5 can be re-pointed in minutes.
- Full disaster recovery tested: purge, skeleton install, `ide restore`, restart AdGuard Home.

## 6. Post-migration acceptance list (to run after approval, in this order)
1. `ide version`, `ide status`, `ide doctor`, `systemctl list-timers` (7 legacy + 3 new); `systemctl show` of the six drop-ins.
2. DNS: UDP, TCP, DoT, DoH from this PC: valid names resolve; `pagead2.googlesyndication.com` -> `0.0.0.0`; the 1,155-host valid corpus 0 false positives; the 600+600 ad corpora within a few points of 86.9 % / 49.0 %.
3. RAM/CPU/swap vs baseline (RSS ~196 MiB, MemAvailable ~430 MiB, load 0.08).
4. First scheduled runs: master-update, health, qlog (17 Dec 03:43), source-watch (20 Dec), discover (21 Dec), quality (1 Jan 2027).
5. Independence: close SSH, shut this PC down for >=1 timer cycle (needs your cooperation), then read `logs/task.*.status` and `health-events.jsonl`.
6. 7-14 days observation, then decide Stable.

## 7. Remaining risks
Open resolver/admin UI (section 4); Phase 5 production never exercised the new scripts (only fixtures and the real yaml in dry-run); a hard kill needs a manual `--rollback`; the VPS cloud firewall rules were not visible to me; DoQ untested with a client; Ubuntu 20.04 is past standard support.
