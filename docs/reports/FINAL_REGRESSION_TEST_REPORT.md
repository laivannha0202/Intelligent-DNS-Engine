# Final regression and test report

All results below were produced by commands run after the last edit of the corresponding code unless stated.

## Automated tests
| Suite | Where run | Result |
|---|---|---|
| `python -m unittest discover -s tests` (41 tests: semdedup 9, safefetch 6, qlog-intel 13, source lifecycle 13) | Ubuntu 20.04, Python 3.8.10 | 41 OK |
| same | Windows, Python 3.15 | 41 OK, 1 skipped (symlink privilege; the case runs on Linux) |
| `bash tests/sandbox.sh` (23 behavioural checks) | Ubuntu 20.04 | ALL PASSED |
| `tools/validate_config.py` | Windows | 0 errors (sources/policy consistency, corpus shape, unit rendering x3 profiles, config renderer, open-resolver refusal) |
| `shellcheck --severity=error` on all shell scripts; `--severity=warning` on scripts written for v1.0 | Windows (shellcheck 0.12) | clean |
| `tools/privacy_scan.py`, local denylist scan, gitleaks 8.30.1 (working tree) | Windows | 0 findings |
| GitHub Actions (`ci.yml`) | GitHub | **did not start**: `startup_failure` for every workflow including a one-step control (account/repository-level); `actionlint` clean |

## Installer
| Test | Host | Result |
|---|---|---|
| `preflight.sh` (read-only) | production host | OK, 0 blockers; correctly warns about existing AdGuard Home, ports 443/853/3000 in use, resolved |
| `install.sh --dry-run -y --profile lite --vietnam` | production host | plan printed, nothing changed |
| Refusal paths: public `--listen-ip` without `--allow-client`; malformed `--nextdns-id` | production host | refused |
| Existing AdGuard Home without `--migrate` | production host (preflight + logic) | refuses to overwrite |
| Failure with rollback: staged install without bcrypt/htpasswd | Ubuntu 20.04 | failed at the credential step, rollback removed everything created |
| `--destdir` staged install, twice | Ubuntu 20.04 | files, modes (config 0600, yaml 0600, credentials 0600, ide.conf 0640), 10 timers + 11 services rendered; second run = no-op; Tranco (20,000 rows) and PSL (17,157 lines) downloaded; Vietnam overlay applied |
| `migrate.sh` dry run | production host | detected layout, bind address, TLS name, relay profile, 7 timers; plan printed |
| Real fresh install (bootstrap + AdGuard Home start), `upgrade.sh`, `uninstall.sh`, `migrate.sh --apply` | - | **not run**: not allowed on production; designed for the manual `integration.yml` workflow on a disposable runner |

## Filter pipeline regression (parameterized engine vs production data)
`update-blocklists.sh --dry-run` from a read-only mirror, production unit limits, production host: exit 0 in 372 s; 3 sources changed; 605,531 unique -> 577,179 after semantic reduction; semantic gate 28,424 names, 0 mismatches (blocked 18,620 before and after); valid corpus 0/1,235 blocked; blind/marginal coverage >= live (marginal threat 57 vs 56); private-log decision delta 0; load times 5.6-7.1 s; HWM 216-221 MiB; no OOM.
This verifies the sanitisation/parameterisation of the Phase 5 scripts on real data. It does not verify publish/confirm/rollback (dry run), which are unchanged Phase 5 code apart from the lock-inheritance guard.

## Behaviour changes versus Phase 5 (all intended)
1. Scripts read host values from `/etc/ide/ide.conf` (same values when migrated).
2. `update-blocklists.sh`, `load-now.sh`, `bootstrap.sh`, `ide-backup.sh`, `source_lifecycle.py` skip taking `update.lock` when `IDE_LOCK_HELD=1` (run under `ide-run.sh`).
3. `deduplicate.py`: A/B diagnostic profiles ignore sources that are absent; every source URL is validated by `safefetch.validate_url` before download.
4. `discover-sources.py` fetches through `safefetch`.
5. `qlog-intel` replaced by v2 (same output file names, new `class` column replaces `level`).
6. `relay-health.py` is a no-op without `IDE_NEXTDNS_ID` and learns its address set instead of a hardcoded one.

## Not tested
Ubuntu 22.04/24.04, Debian, ARM64 (CI matrix defined for 22.04/24.04 only); PowerShell 7; fault-injected recovery scenarios; timers' first scheduled runs of discover/quality/source-watch; device-level ad effectiveness; DoQ/DoH3 from clients.
