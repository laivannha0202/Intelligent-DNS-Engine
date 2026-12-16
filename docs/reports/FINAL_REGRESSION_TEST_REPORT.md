# Final regression and test report

Every number was produced by commands run on the stated environment; the Local CI report lists commit SHAs and log locations.

| Suite | Environment | Result |
|---|---|---|
| Unit tests (41: semdedup 9, safefetch 6, qlog-intel 13, source lifecycle 13) | Ubuntu 20.04 (3.8), 22.04 (3.10), 24.04 (3.12), Windows (3.15, 1 symlink test skipped), ARM64 emulated (3.10) | all OK |
| `tests/sandbox.sh` (23: governor, lock exclusivity/deferral, backup, verify, tamper/traversal, isolated restore, retention, drift, relay no-op) | Ubuntu 20.04/22.04/24.04, ARM64 emulated | all OK |
| `tests/installer_test.sh` (dry-run, 5 argument refusals, open-resolver guard, staged install, modes, overlay, no placeholders, idempotency, rollback at 3 injected points, existing-AdGuard refusal) | Ubuntu 20.04/22.04/24.04, ARM64 emulated | all OK |
| `tools/validate_config.py`, `license_check.py`, `privacy_scan.py`, gitleaks (tree + history), private-denylist scan | Windows + Linux | clean |
| shellcheck (error everywhere, warning on v1.0 scripts) | 0.7.0 (20.04), 0.8/0.9 (22.04/24.04), 0.12 (Windows) | clean |
| `tools/integration-test.sh` (58 checks, +11 fault-injection checks = 69) | real installs on Ubuntu 20.04, 22.04, 24.04 (WSL2 + systemd) | PASS 69/69 on each (see Local CI report for the commit) |
| Pipeline regression on production data (`update-blocklists.sh --dry-run`, production limits) | production host, read-only mirror | exit 0, 372 s, 28,424 names compared with the real engine, 0 mismatches, 0 of 1,235 valid hosts blocked, coverage panels >= live, no OOM |
| Ad-host blocking path check | VPS UDP/TCP/DoT/DoH | 13/13 sinks on every transport |

## Defects found by the local CI and integration tests (all fixed, re-tested)
1. Comment-only `custom-block.txt` (the shipped template) made the first Master build abort (`empty cb`), and an empty `cb.txt` then tripped the gate: fresh installs could not complete.
2. Installer rollback left `AdGuardHome.yaml` and the admin credentials behind.
3. Preflight port detection read the wrong `ss` column (blocked nothing); after fixing it, it also had to stop treating this installation's own AdGuard Home as a conflict.
4. Failed `upgrade.sh` restored scripts but not units or `VERSION`.
5. Uninstall (keep data) followed by install reported "nothing to do" while units were gone; now `VERSION.uninstalled` + `--repair`.
6. `--destdir` staging required a running systemd (preflight blocker).
7. Shell warnings only visible with shellcheck 0.7 (unused loop variables), SC1090 noise.
8. A LAN gateway address in a report (caught by `privacy_scan.py`).
9. `ide doctor` right after an AdGuard Home start could fail while rules were still loading (flaky on 24.04): retry added.

## Behaviour changes versus Phase 5 (intended)
Host values in `/etc/ide/ide.conf`; `IDE_LOCK_HELD` guard in locking scripts; optional sources tolerated by `deduplicate.py`; every source URL passes `safefetch.validate_url`; discovery fetches through `safefetch`; empty custom-block template ignored; `qlog-intel` v2; relay module optional; new retention/backup/drift/report/lifecycle tools.

## Not tested
Debian, real ARM64, cloud images/bare metal, PowerShell 7, DoQ/HTTP3, resource-exhaustion (OOM/swap storm) behaviour, interrupted publish, discovery/quality runs on their own timers, device-level ad removal.
