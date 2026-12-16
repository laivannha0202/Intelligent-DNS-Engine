# Production migration to rc.5 (2026-12-16)

Scope approved by the owner: deploy the verified release candidate to the Oracle Tokyo VPS with **no change** to DNS behaviour (Google upstream, fallback, NextDNS for YouTube, ECS, cache, Master, certificate, endpoints), **no change** to access (firewall, iptables, `allowed_clients`, ports, SSH, router), no reboot, no AdGuard Home restart, no stress test. Open-resolver and admin-UI exposure remain **recorded, accepted risks**.

## What happened (3 attempts, 2 automatic rollbacks)
| # | Release | Result | Cause | Production afterwards |
|---|---|---|---|---|
| 1 | rc.3 (`7ac154e`) | aborted at stage `backup`, rolled back (exit 65) | `backup_safety.py` rejected the Let's Encrypt certificate: the yaml names `/etc/letsencrypt/live/<host>/fullchain.pem`, which is also inside the `/etc/letsencrypt` tree; GNU tar stored the second mention as a 0777 **hard-link** member and the check treated it as a world-writable file | identical, DNS up, AdGuard Home untouched |
| 2 | rc.4 (`f7acd7d`) | aborted at stage `backup`, rolled back (exit 1) | `verify-backup.sh` compared the manifest's Master hash with the *first* `master.txt` found in the revisions archive, which holds the serving **and** the previous revision (different Masters); on a host with a previous revision the result depends on directory order | identical |
| 3 | rc.5 (`99789bf`) | **migrated**; first run (17:50) rolled back at `verify`: `ide doctor` reported `FAIL adguard-master-update.service last result: exit-code` | the Phase-5 Master update that the timer started at 17:16 UTC (a catch-up after my first attempt had stopped the timers) failed on its own: its staging gate refused to start a second AdGuard Home with `Process or memory guard` (it requires 170 MiB MemAvailable while AdGuard Home held 230-255 MiB). Nothing was published (Master unchanged and consistent with AdGuard Home). Not caused by the migration, but the rollback was correct: the system was not healthy | the same |
| 3b | rc.5 | **success** 17:53 UTC after `systemctl reset-failed adguard-master-update.service` (clears the stale marker only; the journal keeps the evidence) | | migrated |
Each defect was fixed on `main`, covered by a regression test that fails without the fix, re-tested on Ubuntu 24.04 (unit 55/55, restore + disaster recovery 44/44, upgrade 20/20, migration 23/23, policy shellcheck clean) and released as a new tag (rc.3 and rc.4 tags are untouched; a premature rc.5 tag that had not been released was withdrawn once, before any release existed, to fix a shellcheck warning in a test script). The fixed verifier was also run against the real production backup of attempt 2: "Master hash matches manifest". Releases were built on the VPS (0.77 s, 13.5 MiB) and verified byte-identical on rebuild.
Lesson recorded: the preflight must include `systemctl --failed`, and the migration fixture must contain a previous revision and the Let's Encrypt symlink layout (both added to `tools/migration-test.sh` / `tools/restore-test.sh`).

## State after the migration
| Item | Result |
|---|---|
| `ide version` | `1.0.0-rc.5` (release asset sha256 of the tar.gz `3e7bd45a...bf5e5`) |
| AdGuard Home | v1.0.2, **same process (PID 215003, up 23 h)**: not restarted |
| `ide doctor` | all OK; timers: 7 original + 3 new (`ide-retention`, `ide-report`, `ide-backup`) enabled and active, no duplicates; drift manifest accepted (100 files); health class ok; only the expected `WARN open-resolver risk` |
| Config | AdGuardHome.yaml untouched (ECS on, cache 128 MiB, same upstreams); `/etc/ide/ide.conf` generated (profile lite, DoH=1, NextDNS set, floor 330 MiB, PSI 10, update cap 312M/45% CPU) |
| Units | six legacy `adguard-*` services keep their names and now carry the governor/lock drop-in `10-ide.conf`; legacy scripts preserved in `scripts.pre-ide-<ts>`; CLI `/usr/local/bin/ide` |
| Master | 577,190 rules, serving `rev.CqEsRM3Q` (unchanged, hash `c51692fe...`), previous `rev.gmRYhPZO` kept; the new pipeline has not yet produced a Master |
| Backup | a verified private backup was taken before the change (`/var/backups/ide`, 3 on disk, 254 MiB: two from the aborted attempts and the one of the successful run; root-only) |
| DNS from Vietnam | UDP 94 ms / TCP / DoT / DoH (real certificate) all answer; blocked ad host returns 0.0.0.0 |
| Valid corpus (1,155 hosts) | 1 sinked: `nextdoor.com` (its own upstream answer, known, not a Master rule); no new false positive |
| Ad corpora (sinked) | blind 474/600 (baseline 472/543 measured on the then-current sample), marginal 253/600 (baseline 252/514): same Master, same behaviour |
| Resources before -> after | AdGuard Home RSS 229-255 MiB -> 208-227 MiB (it fluctuates with the Go heap, not caused by the migration); MemAvailable 384 -> 367-398 MiB; PSI 0.00; load 0.05 -> 0.11; swap 76 -> 90 MiB (system) |
| Access | unchanged on purpose: `allowed_clients` empty, ports 53/443/853/3000 open: **open resolver and admin UI exposure remain**; no firewall/Oracle/router change |

## Acceptance status (honest)
| Item | Status |
|---|---|
| version, status, doctor, UDP/TCP/DoT/DoH, Master integrity, ad blocking, false-positive corpus | **PASS** (evidence above) |
| Drop-ins, shared lock, governor wrappers present | **PASS** (present and `ide doctor` resources OK); governor decision under real load **not yet observed** |
| DoQ | **not tested** (no client) |
| Automatic backup, last known good | migration backup verified (PASS); the weekly `ide-backup.timer` runs 2026-12-20 -> **pending** |
| Automatic Master update (rc.5 pipeline) | first run scheduled 2026-12-16 23:16 UTC -> **pending**. Risk: the previous (Phase 5) run failed on its 170 MiB memory guard; the rc.5 governor (floor 330 MiB, staging `GOMEMLIMIT` 155 MiB, cgroup cap 312M) should defer rather than fail, but this has never been exercised on this host under current AdGuard Home memory |
| Query intelligence (`qlog-intel`) 2026-12-17 03:47, retention 06:50, report 07:19 | **pending** |
| Source watch 2026-12-20, discovery 2026-12-21, quality 2027-01-01 | **pending** (not marked PASS before they run) |
| Self-healing | `adguard-health.timer` ticked after the migration with result success; classification and circuit breaker exercised only in tests -> **partially verified** |
| Independence from Windows/WSL/SSH | all timers are systemd on the VPS and no task depends on the PC; **final check (PC off, SSH closed) needs the owner** -> pending |
| 7-14 day observation | **not started** (day 0) |

## Findings and limits
- The Phase-5 updater cannot complete at the current AdGuard Home memory footprint (it failed once at 17:16 UTC and would keep failing); rc.5 is the intended remedy but unproven until 23:16 UTC. If it defers repeatedly, the owner-approved options are a `GOMEMLIMIT` drop-in for AdGuard Home (needs one restart) or a smaller cache.
- Open resolver and admin UI on HTTP port 3000: unchanged by decision.
- The test environment gaps that hid two defects are now closed in the fixtures; the lesson applies to any further production-only layout.
