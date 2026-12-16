# Testing guide

This guide lists how to run the checks, what CI runs, and exactly what has and has not been tested. Check the status table before relying on any result.

## Local checks

Run from the repository root. These are the same commands CI runs.

```bash
python3 -m compileall -q engine installer tools tests performance
python3 -m unittest discover -s tests -v
python3 tools/validate_config.py
python3 tools/privacy_scan.py
for f in engine/*.sh engine/ide installer/*.sh; do bash -n "$f"; done
shellcheck --severity=error engine/*.sh engine/ide installer/*.sh
```

- `validate_config.py` checks JSON, source and policy consistency, `https` URLs, unique ids, corpora row counts (600 each for `blind` and `marginal`), unit rendering for each profile, `render_config.py` (bind address 127.0.0.1, schema 35, refusal of a public listen address without `--allow-client`) and YAML parsing of workflows.
- `privacy_scan.py` scans tracked and untracked files (`git ls-files -co`) for private IPv4 addresses and secret patterns.
- Unit tests use the standard library `unittest`. The project has 41 tests: `test_qlog_intel` (13), `test_safefetch` (6), `test_semdedup` (9) and `test_source_lifecycle` (13).
- Install the test dependency once with `python3 -m pip install 'PyYAML==6.0.2'`.

Installer checks that are safe to run locally (no services are started):

```bash
sudo bash installer/install.sh --dry-run -y --profile lite --vietnam
bash installer/install.sh --dry-run -y --listen-ip 203.0.113.9   # must be refused
sudo bash installer/install.sh -y --destdir /tmp/ide-stage --no-agh-install --skip-bootstrap --profile balanced --prefix /opt/ide --agh-dir /opt/AGH
```

`--destdir` installs into a staging directory and starts no services. Re-run it to check idempotence.

## CI workflows

### `.github/workflows/ci.yml`

Runs on push to `main`, `develop`, `feature/**` and on pull requests. Concurrency cancels older runs on the same ref.

| Job | Runner | Steps |
|-----|--------|-------|
| `python` | ubuntu-22.04, Python 3.8, 3.10, 3.12 | Install PyYAML 6.0.2; `compileall`; `unittest discover`; `tools/validate_config.py` |
| `shell` | ubuntu-22.04 | `bash -n` on every script; shellcheck errors everywhere; shellcheck warnings on the newer scripts (`ide-run.sh`, `ide-backup.sh`, `restore.sh`, `verify-backup.sh`, `bootstrap.sh`, `ide`, `installer/*.sh`) |
| `secrets` | ubuntu-22.04 | gitleaks 8.30.1 (checksum verified) with full history; `python3 tools/privacy_scan.py` |
| `installer` | ubuntu-22.04 and ubuntu-24.04 | Preflight; dry-run with `--profile lite --vietnam`; refusal of `--listen-ip 203.0.113.9` without `--allow-client`; staged install with `--destdir` twice (idempotent), with checks for `ide-run.sh`, `ide.conf` and the master-update timer |

Actions are pinned by commit SHA.

### `.github/workflows/integration.yml` (manual)

Runs only on `workflow_dispatch`. It performs a real fresh install on a disposable GitHub-hosted runner (ubuntu-22.04):

1. `sudo bash installer/install.sh -y --profile lite` with loopback listen.
2. `ide status`, `ide doctor`, `dig` checks: `pagead2.googlesyndication.com` must answer `0.0.0.0`, and `example.com` must resolve.
3. `ide backup`, `ide verify-backup`, `ide restore --root <tmp> --apply`.
4. A second `ide update`.
5. `uninstall.sh -y`, then `uninstall.sh -y --purge --remove-agh`.
6. Uploads `/var/log/ide-install.log` as an artefact.

The workflow downloads all blocklists and runs several isolated AGH instances. Expect 15 to 25 minutes.

### `.github/workflows/release.yml`

Runs on tag push. The tag must match `VERSION`. It builds from `git archive` of tracked files, writes `SHA256SUMS`, checks for secret-like files, and uploads the artefact.

## Status of tests and checks

Taken from the project records. "Run" means the maintainer ran it on the stated system. "CI" means a CI run result exists.

| Area | Status | Evidence |
|------|--------|----------|
| Unit tests (41) | Pass on Python 3.8.10 (Ubuntu 20.04) and 3.15 (Windows; one symlink test skipped on Windows) | Maintainer run |
| `tests/sandbox.sh` (23 behavioural checks) | Pass on Ubuntu 20.04 | Maintainer run |
| Unit tests on Python 3.10 and 3.12 | Not recorded | CI matrix written; no CI run yet |
| `validate_config.py` | Written | Not recorded as run |
| Installer preflight, dry-run, refusal paths | Run on Ubuntu 20.04 x86_64 | Maintainer run |
| `--destdir` staged install, twice (idempotent) | Run on Ubuntu 20.04 x86_64 | Maintainer run |
| Backup, verify, isolated restore, tamper detection | Run in a `/tmp` sandbox on Ubuntu 20.04 | Maintainer run |
| Retention, drift, governor, `ide-run` lock exclusivity | Run in a `/tmp` sandbox on Ubuntu 20.04 | Maintainer run |
| qlog-intel v2 | Run against a real query log (130,917 entries). Live resolver checks re-query CNAME-to-blocked names (default budget 80): on this log 99 of 100 were already blocked natively by the AGH CNAME check, 1 suspicious | Maintainer run |
| Full `update-blocklists.sh --dry-run` on the production host | Run from a read-only mirror under MemoryMax 312M and CPUQuota 45%: exit 0 in 372 s, no OOM, MemAvailable 437 MiB after the run. Semantic gate: 28,424 names, 0 mismatches. Blocked-in-sample count identical before and after (18,620). 0 false blocks of 1,235 valid-corpus entries. Peak staging RSS 216-221 MiB. Nothing published | Maintainer run |
| CI workflows (`ci.yml`, `integration.yml`, `release.yml`) | Written and pinned | **Not run yet** |
| Real fresh install end to end (bootstrap and AGH start) | **Not tested** | - |
| Ubuntu 22.04 and 24.04 | **Not tested** on a host | CI job written only |
| Debian | **Not tested** | - |
| ARM64 | **Not tested** | - |
| `upgrade.sh` on a real host | **Not tested** | - |
| `uninstall.sh` on a real host | **Not tested** | - |
| `migrate.sh --apply` on a real host | **Not tested** | - |
| `cdn-bench.ps1` with PowerShell 7 | **Not tested** | - |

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
- Tests must be deterministic and isolated. Do not require network access or a running AGH.
- Place tests in `tests/` and keep the unittest standard library style.

---

## Tiếng Việt

# Hướng dẫn kiểm thử

Hướng dẫn này liệt kê cách chạy các kiểm tra, CI chạy gì, và chính xác những gì đã hoặc chưa được kiểm thử. Đọc bảng trạng thái trước khi tin vào bất kỳ kết quả nào.

## Kiểm tra cục bộ

Chạy từ thư mục gốc repository. Đây là các lệnh CI chạy:

```bash
python3 -m compileall -q engine installer tools tests performance
python3 -m unittest discover -s tests -v
python3 tools/validate_config.py
python3 tools/privacy_scan.py
for f in engine/*.sh engine/ide installer/*.sh; do bash -n "$f"; done
shellcheck --severity=error engine/*.sh engine/ide installer/*.sh
```

- `validate_config.py` kiểm tra JSON, tính nhất quán nguồn và chính sách, URL `https`, id duy nhất, số dòng corpus (600 mỗi tập), render unit cho từng profile, và `render_config.py`.
- `privacy_scan.py` quét địa chỉ IPv4 riêng và mẫu bí mật trong file theo dõi và chưa theo dõi.
- Unit test dùng `unittest` của thư viện chuẩn. Dự án có 41 test: `test_qlog_intel` (13), `test_safefetch` (6), `test_semdedup` (9) và `test_source_lifecycle` (13).

Kiểm tra trình cài đặt an toàn để chạy cục bộ (không khởi động dịch vụ):

```bash
sudo bash installer/install.sh --dry-run -y --profile lite --vietnam
bash installer/install.sh --dry-run -y --listen-ip 203.0.113.9   # phải bị từ chối
sudo bash installer/install.sh -y --destdir /tmp/ide-stage --no-agh-install --skip-bootstrap --profile balanced --prefix /opt/ide --agh-dir /opt/AGH
```

## Workflow CI

- `ci.yml`: job `python` (Python 3.8, 3.10, 3.12), `shell` (bash -n và shellcheck), `secrets` (gitleaks 8.30.1 và privacy scan), `installer` (Ubuntu 22.04 và 24.04: dry-run, từ chối, cài vào destdir hai lần).
- `integration.yml`: chỉ chạy thủ công. Cài thật trên runner GitHub dùng một lần, build Master đầu tiên, health, sao lưu/xác minh/khôi phục, gỡ bỏ. Mất 15 đến 25 phút.
- `release.yml`: chạy khi đẩy tag; tag phải khớp `VERSION`; tạo `SHA256SUMS`.

## Trạng thái kiểm thử

| Hạng mục | Trạng thái |
|----------|-----------|
| Unit test (41) | Đạt trên Python 3.8.10 (Ubuntu 20.04) và 3.15 (Windows; một test symlink bị bỏ qua trên Windows) |
| `tests/sandbox.sh` (23 kiểm tra hành vi) | Đạt trên Ubuntu 20.04 |
| Unit test trên Python 3.10, 3.12 | Chưa ghi nhận |
| Kiểm tra trước cài đặt, dry-run, đường từ chối | Đã chạy trên Ubuntu 20.04 x86_64 |
| Cài vào destdir hai lần (idempotent) | Đã chạy trên Ubuntu 20.04 x86_64 |
| Sao lưu, xác minh, khôi phục cách ly, phát hiện giả mạo | Đã chạy trong sandbox `/tmp` trên Ubuntu 20.04 |
| Lưu giữ, drift, governor, độc quyền khóa `ide-run` | Đã chạy trong sandbox `/tmp` trên Ubuntu 20.04 |
| qlog-intel v2 | Đã chạy trên log truy vấn thật (130.917 dòng). Kiểm tra trực tiếp CNAME-tới-bị-chặn (ngân sách mặc định 80): trên log này 99 trên 100 đã bị AGH chặn sẵn qua kiểm tra CNAME, 1 đáng ngờ |
| `update-blocklists.sh --dry-run` đầy đủ trên máy production | Chạy từ bản sao chỉ đọc, MemoryMax 312M, CPUQuota 45%: thoát 0 sau 372 s, không OOM, MemAvailable 437 MiB sau khi chạy. Cổng ngữ nghĩa: 28.424 tên, 0 sai khác. Số tên bị chặn trong mẫu (18.620) giống hệt trước và sau. 0 chặn nhầm trên 1.235 mục corpus hợp lệ. RSS đỉnh staging 216-221 MiB. Không xuất bản gì |
| Workflow CI | Đã viết và ghim; **chưa chạy** |
| Cài đặt thật đầu cuối | **Chưa kiểm thử** |
| Ubuntu 22.04, 24.04, Debian, ARM64 | **Chưa kiểm thử** trên máy |
| `upgrade.sh`, `uninstall.sh`, `migrate.sh --apply` trên máy thật | **Chưa kiểm thử** |
| `cdn-bench.ps1` với PowerShell 7 | **Chưa kiểm thử** |

Không mô tả dự án là đã kiểm thử vượt quá bảng này.

## Phương pháp sandbox

Dùng một thư mục gốc cách ly cho thao tác có trạng thái. Không trỏ sandbox vào `/opt` hay `/etc` của máy production. `restore.sh` mặc định chỉ chạy thử; chỉ thêm `--apply` bên trong sandbox. Xóa sandbox sau khi xong.

## Thêm test

Test phải bao phủ lỗi hiển thị với người dùng và trường hợp biên, không kiểm tra cấu hình hay mã nguồn. Test phải xác định và độc lập, không cần mạng hay AGH đang chạy.
