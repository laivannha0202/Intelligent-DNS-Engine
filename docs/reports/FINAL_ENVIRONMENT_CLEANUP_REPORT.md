# Environment cleanup (VPS-first development)

## Windows
| Item | Before | After |
|---|---|---|
| WSL distributions | Ubuntu-22.04, ide-focal (Ubuntu 20.04, imported), Ubuntu-24.04 | **Ubuntu-24.04 only** (WSL2 platform untouched) |
| Removed | `ide-focal` (ext4.vhdx 3.3 GB + arm64 chroot 811 MB inside) and `Ubuntu-22.04` (vhdx ~2.9-3.6 GB, 272 MB of test backups inside); both held only disposable test installs, repository copies (all on GitHub) and test logs (preserved in `docs/reports/ci-evidence/rc.3`). You confirmed the removal before `wsl --unregister` was run | |
| Free space on C: | 268.03 GB | **275.05 GB** (+7.0 GB) |
| `IDE-workspace\wsl` | 3.3 GB (disk images, two tar exports, scripts) | 0.1 MB (helper scripts only) |
| Workspace duplicates removed | build output (`dist`, `dist-vps`), `ci-logs` (regenerable), a git bundle, a screenshot, two tool zips (extracted copies kept), 24 superseded test logs/helper scripts, all `__pycache__` in the repository | ~13.5 MB |
| Kept | repository + Git history, GitHub release, `data/` evidence and measurement files (client address inside: stays local), `raw/` and the private denylist (never committed), `tools/` (gitleaks, actionlint, scanners), SSH key, credential manager entry, benchmark output |
| Not touched | other WSL distributions (none existed), `%TEMP%`, anything outside `IDE-workspace` |
| Candidate not deleted (your call) | `IDE-workspace\project-full` (1 MB, an older non-git export) and `bench-out` (14 MB raw benchmark output with a client address) |
| Ubuntu 24.04 WSL2 | kept: has `/root/tools/fetch-release.sh`, the rc.3 archive used for the ClientID test; no installed test host left running (verified: no AdGuard Home process, `/opt` empty) |

## VPS (read-only audit, then only safe project leftovers removed under the shared `update.lock`)
| Item | Before | After |
|---|---|---|
| Disk used | 5,441 MiB of 45 GB | 5,423 MiB |
| Removed | project test files in `/tmp` (cname candidates 14 MB, discovery/quality/probe logs, a policy test file) and the temporary bundle/clone/timing files created for the build test | ~18 MiB |
| Left alone on purpose | AdGuard Home, Master, serving/previous/current/rejected revisions, source registry, certificates, systemd units and timers, 6 old Phase-4/5 backup directories (204 MB, they are the only pre-migration recovery points), `staging/` research artefacts (116 MB: the new retention timer prunes them by age after migration; deleting by hand would be irreversible), `reports/` (49 MB), system caches (apt 112 MB, journal 57 MB: not project data), `/tmp/3x-ui-install.sh` and `/tmp/ide_last_backup` (not recognised as this project's: not touched) |
| Not done | no reboot, no package changes, no firewall/SSH change, no Ubuntu upgrade |

## Build on the VPS
Works and is cheap: release build 0.70 s / 13.5 MiB, verification with rebuild 1.7 s / 12 MiB at nice 19, no effect on DNS (load average stayed 0.00-0.11). Heavy or destructive tests stay off the VPS (integration, disaster recovery, purge, staging instances); they run on the 24.04 WSL2 disposable host. The VPS has no GitHub credential: source goes there as a git bundle, the release is published from the PC.

## State of production DNS (2026-12-16, after all measurements)
AdGuard Home active, 0 restarts, UDP/53 answers in 78 ms from Vietnam, load 0.11. **RSS grew from 195.8 MiB (morning) to ~247.6 MiB and MemAvailable fell from ~430 to ~370 MiB** after roughly 4,000 corpus queries, 1,500 benchmark queries and the 11:41 native refresh: expected cache/GC growth, still above the 330 MiB governor floor, but note it: if it does not settle, the health tick's `memory` class will report it (restarts only above 450,000 kB RSS).
Production remains on Phase 5; no migration has been applied.

## GitHub
Private (unauthenticated web returns 404), `main` = `7ac154e` + this documentation commit, tags rc.1/rc.2/rc.3 intact, no workflows run, no cost. One repository, one installer, one release.

## Remaining risks
Open resolver / admin UI on production (plan awaiting approval); migration not yet applied; ARM64 emulation environment is gone (rc.1's ARM64 evidence cannot be re-run without rebuilding it); the router's DNS filtering can disturb any test on this network (IP-literal upstreams are the workaround).
