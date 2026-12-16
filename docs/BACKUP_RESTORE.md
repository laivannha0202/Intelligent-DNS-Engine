# Backup, restore and rollback

This guide covers the `ide backup`, `ide verify-backup`, `ide restore` and `ide rollback` commands. Run them as root on the server.

## What a backup contains

`engine/ide-backup.sh [--secrets] [--keep N] [--dir DIR]` writes to `$IDE_BACKUP_DIR` (default `/var/backups/ide`) a directory named `ide-<UTC timestamp>/`, mode 0700, containing:

| File | Contents |
|---|---|
| `engine.tar.gz` | Engine scripts and config |
| `adguard.tar.gz` | AdGuard Home configuration and data |
| `master-lkg.tar.gz` | Last Known Good Master (`filters/serving`) |
| `systemd.tar.gz` | IDE and AdGuard unit files |
| `secrets-state.tar.gz` | Only with `--secrets`: AdGuard `data/` and `/etc/letsencrypt` |
| `MANIFEST.json` | Metadata and Master hash |
| `SHA256SUMS` | Checksums of all archives |

Without `--secrets`, the backup omits `secrets-state.tar.gz`. Keep backups off the server when they include secrets.

## Create a backup

```bash
sudo ide backup
sudo ide backup --secrets
sudo ide backup --keep 8 --dir /srv/backups/ide
```

| Flag | Meaning |
|---|---|
| `--secrets` | Include `secrets-state.tar.gz` |
| `--keep N` | Keep the newest N backups. Default comes from the profile |
| `--dir DIR` | Write to DIR instead of `$IDE_BACKUP_DIR` |

Retention: `IDE_BACKUP_KEEP` per profile is lite 6, balanced 8, performance 14. Without a profile value the default is 8. The weekly `ide-backup` timer creates a backup on Sundays at 01:30 UTC (+ up to 30 minutes).

## Verify a backup

```bash
sudo ide verify-backup /var/backups/ide/ide-20250101T013000Z
```

`verify-backup.sh` checks:

- Checksums against `SHA256SUMS`.
- Archive listings, and refuses path traversal in archive members.
- YAML parse of the AdGuard configuration.
- Master hash against `MANIFEST.json`.

Run it before relying on a backup, and after copying it to another machine.

## Restore

`ide restore` is a dry run by default and writes nothing.

```bash
sudo ide restore /var/backups/ide/ide-20250101T013000Z
sudo ide restore /var/backups/ide/ide-20250101T013000Z --root /tmp/ide-restore
sudo ide restore /var/backups/ide/ide-20250101T013000Z --only adguard --apply
```

| Flag | Meaning |
|---|---|
| (none) | Dry run: prints what would be restored |
| `--root DIR` | Restore into an isolated tree at DIR instead of the live paths |
| `--only X` | Restore only one archive group |
| `--apply` | Write the files to the live paths |

Restore never restarts AdGuard Home. After `--apply`, check the state and reload or restart on purpose:

```bash
ide status
ide doctor
sudo systemctl restart AdGuardHome   # only after you have checked the restored config
```

Use `--root` first to inspect a backup without touching the live system.

Restore into an isolated root is tested. Restore onto the live system (`--apply`) is not tested on a real host.

## Roll back the Master

`ide rollback` re-publishes `filters/previous` as the current Master and reloads AdGuard Home natively.

```bash
sudo ide rollback
```

- It refuses to run while `filters/pending` exists (a candidate is awaiting confirmation).
- It waits for `update.lock`. If the lock is busy it exits 75 (deferred); retry later.
- It does not restore configuration or data. For that, use `ide restore`.

Promotion model for context: a new candidate is written to `filters/pending`, then the health timer confirms it and promotes it (`serving`, `previous`, `current`), or restores the previous Master and moves the candidate to `filters/rejected`.

## Retention and disk use

`ide retention` (dry run) and `ide retention --apply` remove:

- Staging files older than `IDE_KEEP_STAGING_DAYS` and beyond `IDE_MAX_STAGING_MB`.
- Orphan `filters/tmp*` directories.
- `filters/rev.*` beyond `IDE_KEEP_REVS`. It never touches `serving`, `previous`, `current`, `pending` or `rejected`.
- Reports older than 60 days.
- Logs truncated to `IDE_MAX_LOG_LINES`.

The daily `ide-retention` timer runs `--apply` at 06:50 UTC (+ up to 30 minutes).

## Tested status

- Tested on Ubuntu 20.04 in a `/tmp` sandbox: backup, verify, isolated restore, tamper detection, retention.
- Not tested: restore with `--apply` onto a live host; the scheduled backup timer on a real host.

---

## Tiếng Việt

Hướng dẫn này bao gồm các lệnh `ide backup`, `ide verify-backup`, `ide restore` và `ide rollback`. Chạy bằng root trên máy chủ.

## Bản sao lưu chứa gì

`engine/ide-backup.sh [--secrets] [--keep N] [--dir DIR]` ghi vào `$IDE_BACKUP_DIR` (mặc định `/var/backups/ide`) một thư mục tên `ide-<thời điểm UTC>/`, quyền 0700, gồm:

| Tệp | Nội dung |
|---|---|
| `engine.tar.gz` | Script và cấu hình engine |
| `adguard.tar.gz` | Cấu hình và dữ liệu AdGuard Home |
| `master-lkg.tar.gz` | Master đáng tin cậy gần nhất (`filters/serving`) |
| `systemd.tar.gz` | Tệp unit của IDE và AdGuard |
| `secrets-state.tar.gz` | Chỉ với `--secrets`: `data/` của AdGuard và `/etc/letsencrypt` |
| `MANIFEST.json` | Siêu dữ liệu và hash của Master |
| `SHA256SUMS` | Checksum của mọi tệp nén |

Không có `--secrets`, bản sao lưu không chứa `secrets-state.tar.gz`. Khi bản sao lưu có bí mật, hãy giữ nó ngoài máy chủ.

## Tạo bản sao lưu

```bash
sudo ide backup
sudo ide backup --secrets
sudo ide backup --keep 8 --dir /srv/backups/ide
```

| Tham số | Ý nghĩa |
|---|---|
| `--secrets` | Gồm `secrets-state.tar.gz` |
| `--keep N` | Giữ N bản sao mới nhất. Mặc định lấy từ hồ sơ |
| `--dir DIR` | Ghi vào DIR thay vì `$IDE_BACKUP_DIR` |

Lưu giữ: `IDE_BACKUP_KEEP` theo hồ sơ là lite 6, balanced 8, performance 14. Không có giá trị hồ sơ thì mặc định là 8. Bộ hẹn giờ `ide-backup` hằng tuần tạo bản sao vào Chủ nhật lúc 01:30 UTC (+ tối đa 30 phút).

## Xác minh bản sao lưu

```bash
sudo ide verify-backup /var/backups/ide/ide-20250101T013000Z
```

`verify-backup.sh` kiểm tra:

- Checksum so với `SHA256SUMS`.
- Danh sách nội dung tệp nén, và từ chối đường dẫn thoát ra ngoài (path traversal) trong thành viên của tệp nén.
- Phân tích YAML của cấu hình AdGuard.
- Hash Master so với `MANIFEST.json`.

Chạy trước khi dựa vào một bản sao lưu, và sau khi sao chép sang máy khác.

## Khôi phục

`ide restore` mặc định là dry run và không ghi gì.

```bash
sudo ide restore /var/backups/ide/ide-20250101T013000Z
sudo ide restore /var/backups/ide/ide-20250101T013000Z --root /tmp/ide-restore
sudo ide restore /var/backups/ide/ide-20250101T013000Z --only adguard --apply
```

| Tham số | Ý nghĩa |
|---|---|
| (không có) | Dry run: in những gì sẽ được khôi phục |
| `--root DIR` | Khôi phục vào cây cách ly tại DIR thay vì đường dẫn thật |
| `--only X` | Chỉ khôi phục một nhóm tệp nén |
| `--apply` | Ghi tệp vào đường dẫn thật |

Khôi phục không bao giờ khởi động lại AdGuard Home. Sau `--apply`, kiểm tra trạng thái và tải lại hoặc khởi động lại có chủ đích:

```bash
ide status
ide doctor
sudo systemctl restart AdGuardHome   # chỉ sau khi đã kiểm tra cấu hình được khôi phục
```

Dùng `--root` trước để xem bản sao lưu mà không chạm vào hệ thống đang chạy.

Khôi phục vào cây cách ly đã được kiểm thử. Khôi phục lên hệ thống thật (`--apply`) chưa được kiểm thử trên máy thật.

## Quay lui Master

`ide rollback` đưa `filters/previous` trở lại làm Master hiện tại và nạp lại AdGuard Home theo cách tự nhiên.

```bash
sudo ide rollback
```

- Từ chối chạy khi `filters/pending` tồn tại (có một ứng viên đang chờ xác nhận).
- Chờ `update.lock`. Nếu khóa đang bận, thoát với mã 75 (bị hoãn); thử lại sau.
- Không khôi phục cấu hình hay dữ liệu. Để làm việc đó, dùng `ide restore`.

Mô hình thăng cấp để tham khảo: ứng viên mới được ghi vào `filters/pending`, sau đó bộ hẹn giờ kiểm tra sức khỏe xác nhận và thăng cấp (`serving`, `previous`, `current`), hoặc khôi phục Master trước đó và chuyển ứng viên vào `filters/rejected`.

## Lưu giữ và dung lượng đĩa

`ide retention` (dry run) và `ide retention --apply` xóa:

- Tệp staging cũ hơn `IDE_KEEP_STAGING_DAYS` và vượt `IDE_MAX_STAGING_MB`.
- Thư mục `filters/tmp*` mồ côi.
- `filters/rev.*` vượt quá `IDE_KEEP_REVS`. Không bao giờ chạm vào `serving`, `previous`, `current`, `pending` hay `rejected`.
- Báo cáo cũ hơn 60 ngày.
- Nhật ký được cắt còn `IDE_MAX_LOG_LINES`.

Bộ hẹn giờ `ide-retention` hằng ngày chạy `--apply` lúc 06:50 UTC (+ tối đa 30 phút).

## Trạng thái kiểm thử

- Đã kiểm thử trên Ubuntu 20.04 trong sandbox `/tmp`: sao lưu, xác minh, khôi phục cách ly, phát hiện giả mạo, lưu giữ.
- Chưa kiểm thử: khôi phục với `--apply` lên máy thật; bộ hẹn giờ sao lưu định kỳ trên máy thật.
