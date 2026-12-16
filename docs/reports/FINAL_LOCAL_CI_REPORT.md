# Final local CI report

## v1.0.0-rc.3 (current)
**Strict local CI at product commit `ed12220`: Ubuntu 20.04 (production OS) 12/12, Windows PowerShell 5.1 8/8; Ubuntu 22.04 and 24.04 12/12 at the preceding commit `5c256b4` (the only product-code difference since is the `ide doctor` watchdog rule).** Evidence: `ci-evidence/rc.3/`.
Integration on Ubuntu 20.04 (full): **77/80**. The three failures were the new fetch-state assertions in `tools/integration-test.sh`: they assumed no upstream list changes during the run, but EasyList changed (hourly), so the update legitimately published a new revision and the state is stored with that revision until AdGuard Home confirms it. This was a **test-harness defect, not a product defect** (product behaviour was verified in a standalone reproduction first). The rewritten test reads the state the run produced and passed 5/5 on the final code.
Re-runs on the final code, Ubuntu 20.04: upgrade 20/20, backup/restore + disaster recovery 42/42, transactional migration 23/23, shellcheck 0.7 policy clean. Ubuntu 24.04 (final code) and 22.04 (before the doctor change): fresh install, `ide doctor`, upgrade 20/20, restore + disaster recovery 42/42.
| Symptom | Root cause | Class |
|---|---|---|
| `ide doctor` FAIL right after an install/upgrade, upgrade rolled back (24.04) | `ide-health.service` had one failed tick (exit 1 while rules were still loading) and doctor treated "last result" as fatal for 5 minutes | **product** - fixed: a failed watchdog tick is a WARN, the current health class decides |
| 7 restore-test failures (20.04) | the disaster-recovery step wipes the resolver; the router sinks `filters.adtidy.org` and `github.com` could not be resolved | environment/harness - names are pinned before the wipe |
| Installer tests failing on 20.04 (twice) | another distro (shared WSL network namespace) or an earlier test host still held 127.0.0.1:53 | environment - tests now run strictly one at a time |
| Migration test hung 14 minutes | its cleanup enabled `ide-*.service` (running a real discovery) instead of the `.timer` units | harness - fixed |
| Installs failing with `0.0.0.0` for a source host | the home router sinks `filters.adtidy.org`; safefetch correctly refuses non-global addresses | environment (router change); IP-literal upstreams (`--upstream`) and one pinned host are used for tests |
| 11/12 steps on 22.04 once | tree dirty because reports were being written during the run | process |
Not re-run (no relevant code change): ARM64 emulation, rc.2's TLS/DoH matrix on 22.04/24.04.

## v1.0.0-rc.2 and rc.1 (history)

**Result: LOCAL CI PASS** (strict mode: no step failed and no step skipped) on all four environments below, at commit `c6a56aa561998ad329290ad02c2453744b5bbe3f`.
**GitHub Actions was not run** and no GitHub Actions result is claimed. The workflows in `.github/workflows/` are optional files kept for later use; they are not a release condition (owner decision: no paid services).

> **Commit identifiers.** The SHAs quoted in this report (`c6a56aa`, `85974eb`) belong to the local history as it was when the tests ran. Before the first push of these commits, a LAN gateway address found in an earlier report text was scrubbed from the unpushed history (`git filter-branch`, no force-push: those commits had never left this machine), which renumbered them. The tested tree is unchanged: `git diff` between the old tip and the rewritten tip is empty, and the product directories were identical to the tested ones.

## Tools
| Tool | Purpose |
|---|---|
| `tools/local-ci.sh [--strict] [--skip-network] [--only STEP] [--log-dir DIR]` | all checks on Linux/WSL/Git Bash; writes per-step logs, `results.tsv`, `result.json`, `SUMMARY.md` (commit SHA, tree state, OS, tool versions); prints `LOCAL CI PASS|FAIL` |
| `tools/local-ci.ps1 [-Wsl DISTRO] [-Integration] [-Strict]` | the same for Windows PowerShell 5.1/7; can drive a WSL distro |
| `tools/integration-test.sh` | real install on a disposable systemd host: 69 checks (refuses to run unless `/etc/ide-disposable` exists and the host is clean) |
| `tools/build-release.sh`, `tools/verify-release.sh [--rebuild]` | reproducible release archives, manifest, checksums, and their verification |
| `tools/license_check.py`, `tools/privacy_scan.py`, `tools/denylist_scan.py`, gitleaks | licence and secret/privacy gates |

## Steps and results at `c6a56aa` (12 on Linux, 8 on Windows)
| Step | Ubuntu 20.04.5 | Ubuntu 22.04.5 | Ubuntu 24.04.5 | Windows (PS 5.1) |
|---|---|---|---|---|
| py-compile | PASS | PASS | PASS | PASS |
| unit-tests (41) | PASS | PASS | PASS | PASS |
| config-validation | PASS | PASS | PASS | PASS |
| yaml-validation | PASS | PASS | PASS | PASS |
| actionlint 1.7.12 | PASS | PASS | PASS | PASS |
| shell-syntax | PASS | PASS | PASS | - |
| shellcheck | PASS (0.7.0) | PASS (0.8.0) | PASS (0.9.0) | PASS (0.12.0) |
| sandbox-behaviour (23) | PASS | PASS | PASS | - (needs Linux) |
| installer-tests | PASS | PASS | PASS | - (needs Linux) |
| license-check | PASS | PASS | PASS | PASS |
| secret-scan (privacy scan + gitleaks 8.30.1 over history + private-value denylist) | PASS | PASS | PASS | PASS |
| release-verify (archives built from the same commit) | PASS | PASS | PASS | - |
| **overall (strict)** | **PASS 12/12** | **PASS 12/12** | **PASS 12/12** | **PASS 8/8** |
Environment per run (python, PyYAML, bash, tool versions, kernel, CPUs, RAM, commit, clean/dirty tree) is recorded in `ci-evidence/rc.1/<env>/SUMMARY.md` and `result.json`; exit codes are in the same files.

## Integration test (69 checks) - real install, systemd, DNS
| Environment | Result | Code state |
|---|---|---|
| Ubuntu 20.04.5, Python 3.8.10 | PASS 69/69 | commit `85974eb` |
| Ubuntu 22.04.5, Python 3.10.12 | PASS 69/69 | commit `85974eb` |
| Ubuntu 24.04.5, Python 3.12.3 | PASS 69/69 | commit `85974eb` |
`85974eb` and `c6a56aa` differ only in one lint-driven line of `tools/integration-test.sh` plus documentation/reports; all product code (`engine/`, `installer/`, `systemd/`, `profiles/`, `config/`, `performance/`) is identical (`git diff --stat 85974eb c6a56aa -- engine installer systemd profiles config performance` is empty). The logs are in `ci-evidence/*/integration.log`.
Covered: preflight; port-conflict refusal; fresh install (AdGuard Home download + checksum, first Master with all gates, 10 timers); DNS answers and ad host blocked; doctor/status/report/config/retention/drift; idempotent reinstall; existing-AdGuard refusal; low-memory deferral; backup/verify/isolated restore/tamper rejection; `ide update`; rejected-candidate rollback; five bad-source injections (404, HTML page, `https://127.0.0.1`, `https://169.254.169.254`, plain `http`); upgrade dry run, failed upgrade rolled back, healthy upgrade; migrate dry run and `--apply` on a Phase-5-style fixture; uninstall (keep data), repair, purge.

## Reproducible release build
`tools/build-release.sh` at `c6a56aa` produced a byte-identical `intelligent-dns-engine-v1.0.0-rc.1.tar.gz` on Ubuntu 20.04, 22.04 and 24.04 (sha256 `85b1efeb...cc2`, `ci-evidence/rc.1/release-build-SHA256SUMS.txt`). The `.zip` differs byte-wise on 24.04 (different zip implementation); its content is identical (`verify-release.sh` compares tar and zip contents). The release actually published is built after the final commit (see `GITHUB_RELEASE_REPORT.md`).

## Defects the local CI and integration tests found (all fixed and re-run)
See `FINAL_REGRESSION_TEST_REPORT.md` (9 items: fresh-install abort on the comment-only custom-block template, incomplete installer rollback, wrong `ss` column in preflight, upgrade rollback gaps, uninstall/reinstall semantics, `--destdir` needing systemd, shellcheck 0.7 findings, a LAN address in a report, a doctor start-up race).

## Limits of this evidence
- Integration hosts are WSL2 distros (shared host kernel 6.18, shared network namespace, 32 GiB RAM, cgroup v2). Not cloud images, not bare metal, not a 1 GiB host.
- Debian, real ARM64, PowerShell 7: not tested. ARM64 emulation (qemu-user chroot): 41 unit tests, sandbox, installer tests and a staged install with the real arm64 AdGuard Home binary passed; no services, no full install.
- Discovery, source-quality and source-watch were not executed by the integration test (they depend on third-party APIs and long runs).
- Windows runs only the platform-independent steps.
