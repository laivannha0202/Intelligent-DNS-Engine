# Testing guide

This guide lists how to run the checks, what the local CI runs, and exactly what has and has not been tested. Check the status table before relying on any result.

GitHub Actions is not used. The workflows in `.github/workflows/` are optional and have never run, so no check result in this project comes from GitHub. Local CI is the primary gate.

## Local CI (primary)

Run the full local check suite from the repository root:

```bash
tools/local-ci.sh                 # Linux, WSL or Git Bash
tools/local-ci.sh --strict        # skipped steps also fail
tools/local-ci.ps1 -Wsl Ubuntu    # Windows PowerShell 5.1 or 7; runs the Linux steps in a WSL distro
```

Options:

- `--strict` (`-Strict`): a step that is skipped counts as a failure.
- `--skip-network` (`tools/local-ci.sh` only): skip steps that need network access (installer tests need it for Tranco and PSL data).
- `--only STEP[,STEP]`: run only the named steps.
- `--log-dir DIR`: write output to `DIR` instead of `ci-logs/<UTC timestamp>/`.
- `-Integration` (`tools/local-ci.ps1`): also run the integration test (see below) in the WSL distro. The distro must be disposable.

Steps, in order:

| Step | What it checks |
|------|----------------|
| `py-compile` | `compileall` for `engine`, `installer`, `tools`, `tests`, `performance` |
| `unit-tests` | 41 `unittest` tests |
| `config-validation` | `tools/validate_config.py` |
| `yaml-validation` | YAML parsing of configuration and workflow files |
| `actionlint` | Workflow linting; skipped if `actionlint` is not installed |
| `shell-syntax` | `bash -n` on every shell script |
| `shellcheck` | shellcheck on the scripts; skipped if shellcheck is not installed |
| `sandbox-behaviour` | `tests/sandbox.sh`, 23 behavioural checks (Linux) |
| `installer-tests` | `tests/installer_test.sh`: dry-run, refusal paths, staged install twice, rollback at three injected failure points, refusal when an existing AdGuard Home is present. Needs network for Tranco and PSL |
| `license-check` | `tools/license_check.py` |
| `secret-scan` | `tools/privacy_scan.py`; gitleaks if installed (history scan, otherwise reported as not performed); `tools/denylist_scan.py` only when `IDE_PRIVATE_DENYLIST` points to a private file |
| `release-verify` | `tools/verify-release.sh` on `dist/`; runs only when `dist/` exists |

Output goes to `ci-logs/<UTC>/`:

- one log per step;
- `results.tsv` and `result.json` with the result of each step;
- `SUMMARY.md` with the commit SHA, whether the tree was clean or dirty, the OS, and the versions of Python, PyYAML, shellcheck and gitleaks.

The last line is `LOCAL CI PASS` or `LOCAL CI FAIL`. The exit code is 0 or 1.

## Integration test (disposable host only)

`tools/integration-test.sh` installs the project for real. Run it as root in a disposable Linux environment with systemd. It refuses to run unless `/etc/ide-disposable` exists, and it refuses if `/opt/intelligent-dns-engine`, `/opt/AdGuardHome` or `/etc/ide` already exist.

```bash
sudo touch /etc/ide-disposable   # only in the throw-away environment
sudo bash tools/integration-test.sh
```

It runs 58 checks, covering:

- preflight, and refusal on a port-53 conflict;
- a real fresh install: AdGuard Home download with checksum, the first Master build with all gates, and the systemd units;
- DNS resolves, and an ad host is blocked;
- 10 timers active;
- `doctor`, `status`, `report`, `config`, `retention`, `drift`;
- idempotent reinstall, and refusal over an existing AdGuard Home;
- low-memory deferral (exit 75);
- backup, verify, restore, and tamper rejection;
- `ide update`, and rollback refusal;
- an injected rejected candidate (pending to rejected, Last Known Good restored, DNS healthy);
- upgrade dry-run, a failed upgrade that is rolled back (scripts, units, version), and a healthy upgrade;
- migrate dry-run and `--apply` on a Phase-5-style fixture (adguard-* units get drop-ins);
- uninstall that keeps data (marks `VERSION.uninstalled`; a reinstall then needs `install.sh --repair`), repair, and purge.

The last recorded result is PASS 85/85 on Ubuntu 20.04.5 (Python 3.8.10), 22.04.5 (Python 3.10.12) and 24.04.5 (Python 3.12.3). Each run was in a WSL2 distro with systemd (cgroup v2), x86_64.

Limits of these results:

- WSL2 shares the host kernel (6.18) and network namespace. This is not a bare-metal or cloud-image test.
- One earlier 24.04 run had four failures, all in checks that run `ide doctor` right after AdGuard Home was (re)started. They did not reproduce in the next run. The doctor now retries the DNS healthcheck three times, and the test waits for readiness.

## ARM64 (emulated)

ARM64 was tested only under qemu-user in an Ubuntu 22.04 aarch64 chroot, without systemd. The following passed there:

- 41 unit tests and 23 sandbox checks;
- the installer tests;
- a staged install with the real arm64 AdGuard Home v1.0.2 binary (downloaded, checksum verified, `--version` run).

This is not an integration run: no bootstrap and no services were started. It is not evidence for ARM64 hardware.

## Release build

Releases are built locally, not by a workflow:

```bash
tools/build-release.sh [--allow-dirty]    # writes dist/
tools/verify-release.sh [dist] [--rebuild]
```

`build-release.sh` writes `intelligent-dns-engine-v<VERSION>.tar.gz` and `.zip` from `git archive` of tracked files, `MANIFEST.json` (per-file SHA-256, commit, local CI result), `RELEASE_NOTES.md` and `SHA256SUMS`.

`verify-release.sh` checks the checksums, that tar and zip have the same content, the manifest, forbidden files (keys, `.env`, `ide.conf`, Master and validated lists, query logs, backups), the privacy and licence scans, and optionally a byte-identical rebuild.

A GitHub Release, if created, is uploaded by hand (web UI or API) from these files.

## Optional GitHub Actions workflows

The following workflows exist but are not used and are not a release condition:

- `ci.yml`: Python, shell, secrets and installer jobs.
- `integration.yml`: manual fresh-install test on a GitHub-hosted runner.
- `release.yml`: tag-triggered build.

They have never run. The account reported `startup_failure` for them; the cause was not investigated. Do not describe any of these checks as passed.

## Installer checks that are safe to run

These start no services:

```bash
sudo bash installer/install.sh --dry-run -y --profile lite --vietnam
bash installer/install.sh --dry-run -y --listen-ip 203.0.113.9   # must be refused
sudo bash installer/install.sh -y --destdir /tmp/ide-stage --no-agh-install --skip-bootstrap --profile balanced --prefix /opt/ide --agh-dir /opt/AGH
```

`--destdir` installs into a staging directory and starts no services. It runs preflight with `--no-systemd-check`. Re-run it to check idempotence.

## Status of tests and checks

"Run" means the maintainer ran it on the stated system. Only the listed results are recorded.

| Area | Status | Evidence |
|------|--------|----------|
| Unit tests (41) | Pass on Python 3.8.10 (Ubuntu 20.04) and 3.15 (Windows; one symlink test skipped on Windows) | Maintainer run |
| Unit tests on Python 3.10 and 3.12 as a separate run | Not recorded | Those interpreters are the ones used by the 22.04 and 24.04 integration runs |
| `tests/sandbox.sh` (23 behavioural checks) | Pass on Ubuntu 20.04 | Maintainer run |
| `tests/installer_test.sh` | Part of local CI `installer-tests`; needs network | Local CI |
| Integration test (85 checks) | PASS 85/85 on Ubuntu 20.04.5, 22.04.5 and 24.04.5 under WSL2 with systemd | Maintainer run |
| ARM64 | Emulated only (qemu-user, no systemd): unit tests, sandbox, installer tests, staged install with arm64 AGH v1.0.2 | Maintainer run |
| `validate_config.py` | Part of local CI `config-validation` | Local CI |
| Installer preflight, dry-run, refusal paths | Run on Ubuntu 20.04 x86_64 (host) and in the integration test | Maintainer run |
| `--destdir` staged install, twice (idempotent) | Run on Ubuntu 20.04 x86_64 | Maintainer run |
| Backup, verify, tamper detection | Run in a `/tmp` sandbox on Ubuntu 20.04, and in the integration test | Maintainer run |
| Restore transaction (`tools/restore-test.sh`, 42 checks) | Disposable host only (`/etc/ide-disposable` required) | Maintainer run |
| Migration and upgrade transactions (`tools/migration-test.sh`, 23 checks; `tools/upgrade-test.sh`, 20 checks) | Disposable host only (`/etc/ide-disposable` required) | Maintainer run |
| `tests/sandbox.sh` (extended), `tests/test_backup_safety.py`, `tests/test_idecfg_sources.py`, `tests/test_safefetch.py` (extended), `tools/resource-test.sh` | Sandbox or host tests (see each script) | Maintainer run |
| Retention, drift, governor, `ide-run` lock exclusivity | Run in a `/tmp` sandbox on Ubuntu 20.04 | Maintainer run |
| `upgrade.sh` (failed upgrade rolled back, healthy upgrade) | Integration test under WSL2 only | Integration test |
| `uninstall.sh` (keep data, purge, reinstall with `--repair`) | Integration test under WSL2 only | Integration test |
| `migrate.sh` dry-run and `--apply` on a Phase-5-style fixture | Integration test under WSL2 only; not run on the production host | Integration test |
| qlog-intel v2 | Run against a real query log (130,917 entries). Live resolver checks re-query CNAME-to-blocked names (default budget 80): on this log 99 of 100 were already blocked natively by the AGH CNAME check, 1 suspicious | Maintainer run |
| Full `update-blocklists.sh --dry-run` on the production host | Run from a read-only mirror under MemoryMax 312M and CPUQuota 45%: exit 0 in 372 s, no OOM, MemAvailable 437 MiB after the run. Semantic gate: 28,424 names, 0 mismatches. Blocked-in-sample count identical before and after (18,620). 0 false blocks of 1,235 valid-corpus entries. Peak staging RSS 216-221 MiB. Nothing published | Maintainer run |
| Ubuntu 22.04 and 24.04 | Integration test under WSL2 only (not cloud images or bare metal) | Integration test |
| Debian | **Not tested** | - |
| ARM64 hardware | **Not tested** | - |
| Real production host: `upgrade.sh`, `uninstall.sh`, `migrate.sh --apply` | **Not tested** | - |
| DoQ | **Not tested** (the benchmark measures it only if `aioquic` is present; not measured) | - |
| `cdn-bench.ps1` with PowerShell 7 | **Not tested** | - |
| GitHub Actions workflows | **Never run** (`startup_failure`, not investigated); optional, not a gate | - |

Do not describe the project as tested beyond this table.

## Sandbox method

For destructive or stateful operations, use an isolated root:

```bash
export SANDBOX=$(mktemp -d /tmp/ide-sandbox.XXXXXX)
sudo bash installer/install.sh -y --destdir "$SANDBOX" --no-agh-install --skip-bootstrap --profile lite --prefix /opt/intelligent-dns-engine --agh-dir /opt/AdGuardHome
sudo bash engine/ide-backup.sh --dir "$SANDBOX/backups"
sudo bash engine/verify-backup.sh "$SANDBOX/backups/ide-<UTC>"
sudo bash engine/restore.sh "$SANDBOX/backups/ide-<UTC>" --root "$SANDBOX/restore"
```

- `restore.sh` is a dry run by default. Add `--apply` only inside the sandbox.
- Replace `<UTC>` with the directory name the backup printed.
- Do not point a sandbox at `/opt` or `/etc` of a production host.

Clean up with `rm -rf "$SANDBOX"` once the test is done.

## Adding tests

- New tests cover consumer-visible bugs and edge cases, not wiring or source text.
- Tests must be deterministic and isolated. Do not require network access or a running AGH, unless the test is in the installer tests that already need it.
- Place tests in `tests/` and keep the unittest standard library style.

---

## Tiếng Việt

# Hướng dẫn kiểm thử

Hướng dẫn này liệt kê cách chạy các kiểm tra, local CI chạy gì, và chính xác những gì đã hoặc chưa được kiểm thử. Đọc bảng trạng thái trước khi tin vào bất kỳ kết quả nào.

Không dùng GitHub Actions. Các workflow trong `.github/workflows/` là tùy chọn, chưa từng chạy, nên không có kết quả kiểm tra nào của dự án đến từ GitHub. Local CI là cổng kiểm tra chính.

## Local CI (chính)

Chạy toàn bộ kiểm tra cục bộ từ thư mục gốc repository:

```bash
tools/local-ci.sh                 # Linux, WSL hoặc Git Bash
tools/local-ci.sh --strict        # bước bị bỏ qua cũng tính là lỗi
tools/local-ci.ps1 -Wsl Ubuntu    # Windows PowerShell 5.1 hoặc 7; chạy các bước Linux trong distro WSL
```

Tùy chọn:

- `--strict` (`-Strict`): bước bị bỏ qua được tính là lỗi.
- `--skip-network` (chỉ `tools/local-ci.sh`): bỏ qua các bước cần mạng (test trình cài đặt cần mạng để tải dữ liệu Tranco và PSL).
- `--only STEP[,STEP]`: chỉ chạy các bước được nêu tên.
- `--log-dir DIR`: ghi kết quả vào `DIR` thay vì `ci-logs/<dấu thời gian UTC>/`.
- `-Integration` (`tools/local-ci.ps1`): chạy thêm integration test (xem bên dưới) trong distro WSL. Distro phải dùng một lần.

Các bước, theo thứ tự:

| Bước | Kiểm tra gì |
|------|-------------|
| `py-compile` | `compileall` cho `engine`, `installer`, `tools`, `tests`, `performance` |
| `unit-tests` | 41 test `unittest` |
| `config-validation` | `tools/validate_config.py` |
| `yaml-validation` | Phân tích YAML của file cấu hình và workflow |
| `actionlint` | Lint workflow; bỏ qua nếu chưa cài `actionlint` |
| `shell-syntax` | `bash -n` trên mọi script shell |
| `shellcheck` | shellcheck trên các script; bỏ qua nếu chưa cài shellcheck |
| `sandbox-behaviour` | `tests/sandbox.sh`, 23 kiểm tra hành vi (Linux) |
| `installer-tests` | `tests/installer_test.sh`: dry-run, đường từ chối, cài vào staging hai lần, rollback tại ba điểm lỗi được chèn, từ chối khi đã có AdGuard Home. Cần mạng cho Tranco và PSL |
| `license-check` | `tools/license_check.py` |
| `secret-scan` | `tools/privacy_scan.py`; gitleaks nếu đã cài (quét lịch sử, nếu không có thì báo là chưa thực hiện); `tools/denylist_scan.py` chỉ khi `IDE_PRIVATE_DENYLIST` trỏ tới file riêng |
| `release-verify` | `tools/verify-release.sh` trên `dist/`; chỉ chạy khi có `dist/` |

Kết quả ghi vào `ci-logs/<UTC>/`:

- một log cho mỗi bước;
- `results.tsv` và `result.json` với kết quả từng bước;
- `SUMMARY.md` với mã commit SHA, cây làm việc sạch hay bẩn, hệ điều hành, và phiên bản Python, PyYAML, shellcheck, gitleaks.

Dòng cuối là `LOCAL CI PASS` hoặc `LOCAL CI FAIL`. Mã thoát là 0 hoặc 1.

## Integration test (chỉ trên máy dùng một lần)

`tools/integration-test.sh` cài đặt dự án thật. Chạy với quyền root trong môi trường Linux dùng một lần có systemd. Script từ chối chạy nếu không có `/etc/ide-disposable`, và từ chối nếu đã tồn tại `/opt/intelligent-dns-engine`, `/opt/AdGuardHome` hoặc `/etc/ide`.

```bash
sudo touch /etc/ide-disposable   # chỉ trong môi trường dùng một lần
sudo bash tools/integration-test.sh
```

Chạy 58 kiểm tra, bao gồm:

- kiểm tra trước cài đặt, và từ chối khi xung đột cổng 53;
- cài mới thật: tải AdGuard Home có kiểm tra checksum, build Master đầu tiên với đầy đủ cổng kiểm soát, và các unit systemd;
- DNS phân giải được, và một host quảng cáo bị chặn;
- 10 timer đang hoạt động;
- `doctor`, `status`, `report`, `config`, `retention`, `drift`;
- cài lại idempotent, và từ chối khi đã có AdGuard Home;
- trì hoãn do thiếu bộ nhớ (thoát 75);
- sao lưu, xác minh, khôi phục, và từ chối file bị giả mạo;

- `ide update`, và từ chối rollback;
- một candidate bị từ chối được chèn vào (pending sang rejected, khôi phục Last Known Good, DNS khỏe);
- upgrade dry-run, upgrade lỗi được rollback (script, unit, phiên bản), và upgrade thành công;
- migrate dry-run và `--apply` trên fixture kiểu Phase 5 (unit adguard-* nhận drop-in);
- gỡ cài đặt giữ dữ liệu (đánh dấu `VERSION.uninstalled`; cài lại cần `install.sh --repair`), repair, và purge.

Kết quả ghi nhận gần nhất là PASS 85/85 trên Ubuntu 20.04.5 (Python 3.8.10), 22.04.5 (Python 3.10.12) và 24.04.5 (Python 3.12.3). Mỗi lần chạy trong một distro WSL2 có systemd (cgroup v2), x86_64.

Giới hạn của các kết quả này:

- WSL2 dùng chung kernel (6.18) và không gian mạng với máy chủ. Đây không phải kiểm thử trên bare metal hay image cloud.
- Một lần chạy 24.04 trước đó có bốn lỗi, đều nằm ở các kiểm tra chạy `ide doctor` ngay sau khi (khởi động lại) AdGuard Home. Lỗi không tái hiện ở lần chạy sau. Hiện `doctor` thử lại kiểm tra DNS ba lần, và test chờ sẵn sàng.

## ARM64 (giả lập)

ARM64 chỉ được kiểm thử bằng qemu-user trong chroot aarch64 của Ubuntu 22.04, không có systemd. Các mục sau đã đạt:

- 41 unit test và 23 kiểm tra sandbox;
- các test trình cài đặt;
- cài vào staging với binary arm64 thật của AdGuard Home v1.0.2 (tải về, kiểm tra checksum, chạy `--version`).

Đây không phải integration run: không bootstrap và không khởi động dịch vụ. Không phải bằng chứng cho phần cứng ARM64.

## Build bản phát hành

Bản phát hành được build cục bộ, không qua workflow:

```bash
tools/build-release.sh [--allow-dirty]    # ghi vào dist/
tools/verify-release.sh [dist] [--rebuild]
```

`build-release.sh` ghi `intelligent-dns-engine-v<VERSION>.tar.gz` và `.zip` từ `git archive` của các file đã theo dõi, `MANIFEST.json` (SHA-256 từng file, commit, kết quả local CI), `RELEASE_NOTES.md` và `SHA256SUMS`.

`verify-release.sh` kiểm tra checksum, nội dung tar và zip giống nhau, manifest, các file bị cấm (khóa, `.env`, `ide.conf`, danh sách Master và đã xác thực, query log, bản sao lưu), quét quyền riêng tư và giấy phép, và tùy chọn build lại cho ra byte giống hệt.

Nếu tạo GitHub Release, file được tải lên thủ công (giao diện web hoặc API) từ các file này.

## Workflow GitHub Actions (tùy chọn)

Các workflow sau tồn tại nhưng không được dùng và không phải điều kiện phát hành:

- `ci.yml`: các job Python, shell, bí mật và trình cài đặt.
- `integration.yml`: test cài mới thủ công trên runner do GitHub cung cấp.
- `release.yml`: build khi đẩy tag.

Chúng chưa từng chạy. Tài khoản báo `startup_failure`; nguyên nhân chưa được điều tra. Không mô tả bất kỳ kiểm tra nào trong số này là đã đạt.

## Kiểm tra trình cài đặt an toàn để chạy

Các lệnh này không khởi động dịch vụ:

```bash
sudo bash installer/install.sh --dry-run -y --profile lite --vietnam
bash installer/install.sh --dry-run -y --listen-ip 203.0.113.9   # phải bị từ chối
sudo bash installer/install.sh -y --destdir /tmp/ide-stage --no-agh-install --skip-bootstrap --profile balanced --prefix /opt/ide --agh-dir /opt/AGH
```

`--destdir` cài vào thư mục staging và không khởi động dịch vụ nào. Nó chạy preflight với `--no-systemd-check`. Chạy lại để kiểm tra tính idempotent.

## Trạng thái kiểm thử

"Đã chạy" nghĩa là người bảo trì đã chạy trên hệ thống được nêu. Chỉ ghi nhận các kết quả được liệt kê.

| Hạng mục | Trạng thái | Bằng chứng |
|----------|-----------|-----------|
| Unit test (41) | Đạt trên Python 3.8.10 (Ubuntu 20.04) và 3.15 (Windows; một test symlink bị bỏ qua trên Windows) | Người bảo trì chạy |
| Unit test trên Python 3.10 và 3.12 như lần chạy riêng | Chưa ghi nhận | Các trình thông dịch này là bản dùng trong integration run của 22.04 và 24.04 |
| `tests/sandbox.sh` (23 kiểm tra hành vi) | Đạt trên Ubuntu 20.04 | Người bảo trì chạy |
| `tests/installer_test.sh` | Thuộc bước `installer-tests` của local CI; cần mạng | Local CI |
| Integration test (85 kiểm tra) | PASS 85/85 trên Ubuntu 20.04.5, 22.04.5 và 24.04.5 dưới WSL2 có systemd | Người bảo trì chạy |
| ARM64 | Chỉ giả lập (qemu-user, không systemd): unit test, sandbox, test trình cài đặt, cài staging với AGH arm64 v1.0.2 | Người bảo trì chạy |
| `validate_config.py` | Thuộc bước `config-validation` của local CI | Local CI |
| Trình cài đặt: kiểm tra trước, dry-run, đường từ chối | Đã chạy trên Ubuntu 20.04 x86_64 (máy chủ) và trong integration test | Người bảo trì chạy |
| Cài vào destdir hai lần (idempotent) | Đã chạy trên Ubuntu 20.04 x86_64 | Người bảo trì chạy |
| Sao lưu, xác minh, phát hiện giả mạo | Đã chạy trong sandbox `/tmp` trên Ubuntu 20.04, và trong integration test | Người bảo trì chạy |
| Giao dịch khôi phục (`tools/restore-test.sh`, 42 kiểm tra) | Chỉ trên host dùng thử (cần `/etc/ide-disposable`) | Người bảo trì chạy |
| Giao dịch chuyển đổi và nâng cấp (`tools/migration-test.sh`, 23 kiểm tra; `tools/upgrade-test.sh`, 20 kiểm tra) | Chỉ trên host dùng thử (cần `/etc/ide-disposable`) | Người bảo trì chạy |
| `tests/sandbox.sh` (mở rộng), `tests/test_backup_safety.py`, `tests/test_idecfg_sources.py`, `tests/test_safefetch.py` (mở rộng), `tools/resource-test.sh` | Sandbox hoặc host test (xem từng script) | Người bảo trì chạy |
| Lưu giữ, drift, governor, độc quyền khóa `ide-run` | Đã chạy trong sandbox `/tmp` trên Ubuntu 20.04 | Người bảo trì chạy |
| `upgrade.sh` (upgrade lỗi được rollback, upgrade thành công) | Chỉ integration test dưới WSL2 | Integration test |
| `uninstall.sh` (giữ dữ liệu, purge, cài lại với `--repair`) | Chỉ integration test dưới WSL2 | Integration test |
| `migrate.sh` dry-run và `--apply` trên fixture kiểu Phase 5 | Chỉ integration test dưới WSL2; không chạy trên máy production | Integration test |
| qlog-intel v2 | Đã chạy trên log truy vấn thật (130.917 dòng). Kiểm tra trực tiếp CNAME-tới-bị-chặn (ngân sách mặc định 80): trên log này 99 trên 100 đã bị AGH chặn sẵn qua kiểm tra CNAME, 1 đáng ngờ | Người bảo trì chạy |
| `update-blocklists.sh --dry-run` đầy đủ trên máy production | Chạy từ bản sao chỉ đọc, MemoryMax 312M, CPUQuota 45%: thoát 0 sau 372 s, không OOM, MemAvailable 437 MiB sau khi chạy. Cổng ngữ nghĩa: 28.424 tên, 0 sai khác. Số tên bị chặn trong mẫu (18.620) giống hệt trước và sau. 0 chặn nhầm trên 1.235 mục corpus hợp lệ. RSS đỉnh staging 216-221 MiB. Không xuất bản gì | Người bảo trì chạy |
| Ubuntu 22.04 và 24.04 | Chỉ integration test dưới WSL2 (không phải image cloud hay bare metal) | Integration test |
| Debian | **Chưa kiểm thử** | - |
| Phần cứng ARM64 | **Chưa kiểm thử** | - |
| Máy production thật: `upgrade.sh`, `uninstall.sh`, `migrate.sh --apply` | **Chưa kiểm thử** | - |
| DoQ | **Chưa kiểm thử** (benchmark chỉ đo khi có `aioquic`; chưa đo) | - |
| `cdn-bench.ps1` với PowerShell 7 | **Chưa kiểm thử** | - |
| Workflow GitHub Actions | **Chưa từng chạy** (`startup_failure`, chưa điều tra); tùy chọn, không phải cổng kiểm tra | - |

Không mô tả dự án là đã kiểm thử vượt quá bảng này.

## Phương pháp sandbox

Dùng một thư mục gốc cách ly cho thao tác có trạng thái:

```bash
export SANDBOX=$(mktemp -d /tmp/ide-sandbox.XXXXXX)
sudo bash installer/install.sh -y --destdir "$SANDBOX" --no-agh-install --skip-bootstrap --profile lite --prefix /opt/intelligent-dns-engine --agh-dir /opt/AdGuardHome
sudo bash engine/ide-backup.sh --dir "$SANDBOX/backups"
sudo bash engine/verify-backup.sh "$SANDBOX/backups/ide-<UTC>"
sudo bash engine/restore.sh "$SANDBOX/backups/ide-<UTC>" --root "$SANDBOX/restore"
```

- `restore.sh` mặc định chỉ chạy thử. Chỉ thêm `--apply` bên trong sandbox.
- Thay `<UTC>` bằng tên thư mục mà bản sao lưu đã in ra.
- Không trỏ sandbox vào `/opt` hay `/etc` của máy production.

Dọn dẹp bằng `rm -rf "$SANDBOX"` khi xong.

## Thêm test

- Test mới bao phủ lỗi hiển thị với người dùng và trường hợp biên, không kiểm tra wiring hay mã nguồn.
- Test phải xác định và độc lập. Không yêu cầu mạng hay AGH đang chạy, trừ các test trình cài đặt vốn đã cần mạng.
- Đặt test trong `tests/` và giữ kiểu `unittest` của thư viện chuẩn.
