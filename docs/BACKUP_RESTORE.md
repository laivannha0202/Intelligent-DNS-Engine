# Backup and restore

IDE keeps backups in `IDE_BACKUP_DIR` (default `/var/backups/ide`). Snapshots are taken by `ide backup` and by the weekly backup timer. Each snapshot is a directory with a `MANIFEST.json`, a `SHA256SUMS` file and one archive per part.

Backups are private. The AdGuard Home configuration contains the admin password hash, and `--secrets` backups also contain the TLS private key and query-log data. Never publish a backup or attach it to an issue.

## What a backup contains

`ide-backup.sh` records its kind in `MANIFEST.json` (`kind`):

| Kind | Created by | Archives |
|---|---|---|
| `recovery` (default) | `ide backup` | `engine.tar.gz` (engine config, scripts, `VERSION`, `/etc/ide`, filter revision links), `revisions.tar.gz` (SERVING and PREVIOUS revision directories, with each source's cache), `adguard.tar.gz` (`AdGuardHome.yaml` and user filters), `systemd.tar.gz` (units, drop-ins, timer enable and active state, CLI link) |
| `full-private` | `ide backup --secrets` | the `recovery` archives, plus `secrets-state.tar.gz` (AdGuard Home data and query log, `/etc/letsencrypt`, and the TLS certificate and key named in `AdGuardHome.yaml`) |

New backups do not contain a `master-lkg.tar.gz`. `verify-backup.sh` still accepts that archive in backups made by rc.1 and rc.2.

Backups are taken while holding `update.lock`. Any archive error aborts the backup and leaves no partial snapshot. The default number of snapshots kept is `IDE_BACKUP_KEEP` (profile `lite` 6, `balanced` 8, `performance` 14; the script default is 8).

## Create a backup

```bash
sudo ide backup                  # recovery kind
sudo ide backup --secrets        # full-private kind
```

Options of `engine/ide-backup.sh`: `--secrets`, `--keep N`, `--dir D`.

## Verify a backup

```bash
ide verify-backup /var/backups/ide/<snapshot>
```

Verification does not touch production. It checks:

- `SHA256SUMS` covers exactly the archives present;
- the manifest has the expected schema;
- every archive member is safe: no absolute or `..` names, no symlinks that escape the archive root or reach members through a symlink, no devices or FIFOs, no setuid or world-writable entries, and size caps;
- `AdGuardHome.yaml` parses;
- the Master hash equals the one in the manifest;
- the serving revision is present in `revisions.tar.gz`.

Exit code 65 means the backup is unsafe or corrupt. Exit code 66 means the path is not a backup directory.

## Restore

`restore.sh` is a dry run by default and prints what it would extract.

```bash
ide restore DIR                                  # dry run
ide restore DIR --only engine|adguard|systemd|revisions|secrets
ide restore DIR --root /tmp/ide-restore --apply  # validated extraction only, into an isolated root
sudo ide restore DIR --apply --yes               # restore into /
```

`--root R` extracts only when combined with `--apply`. It does not stop services, take locks or touch `/`.

Restore into `/` is a transaction:

1. It verifies the backup in full.
2. It takes `update.lock` and `health.lock` (wait limit `IDE_LOCK_WAIT`, default 600 s).
3. It extracts into a staging directory and validates it: YAML parses, scripts compile, the Master hash matches, and the serving link points to a revision that exists.
4. It takes a pre-restore backup into `$IDE_BACKUP_DIR/pre-restore/` (4 kept).
5. It writes a journal to `$IDE_HOME/.restore/` and applies the files.
6. It re-enables the timers recorded in the manifest.
7. It checks health. On failure it rolls back every journalled path. The health rollback applies only if DNS was healthy before the restore started.

Restore needs `--yes`, or you must type `restore` at an interactive terminal. Without either it exits with code 64. It refuses while a `.migrate`, `.upgrade` or `.restore` marker exists (see [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md)).

AdGuard Home is not restarted by restore. Restart it in a maintenance window:

```bash
sudo systemctl restart AdGuardHome
```

If a restore was interrupted, roll it back:

```bash
sudo ide restore --rollback
```

Exit codes: 64 usage, 65 verification failed, 66 not a backup directory, 75 lock busy, 77 root required.

## Disaster recovery on a new host

The recipe is tested by `tools/restore-test.sh` on a disposable host:

```bash
sudo ./installer/uninstall.sh --purge --remove-agh
sudo ./installer/install.sh -y --skip-bootstrap
sudo ide restore /path/to/snapshot --apply --yes
sudo systemctl restart AdGuardHome
sudo ide doctor
```

## Portable migration

To move an installation, copy the snapshot and restore its `engine.tar.gz` and `revisions.tar.gz` archives on the new host with `--only engine` and `--only revisions`. Add `adguard.tar.gz` and `systemd.tar.gz` if the new host runs the same AdGuard Home setup.

## Tests

- `tools/restore-test.sh` (42 checks) runs backup, verify and restore on a disposable host. It needs `/etc/ide-disposable`.
- `tests/test_backup_safety.py` covers the member checks in `engine/backup_safety.py`.

The restore into `/` has been run only on disposable hosts. It has not been run on a production host.

## Weekly backup timer

`ide-backup.timer` runs on Sundays at 01:30. Backups in the timer are of the `recovery` kind.

---

## Tiếng Việt

# Sao lưu và khôi phục

IDE lưu bản sao lưu trong `IDE_BACKUP_DIR` (mặc định `/var/backups/ide`). Bản chụp được tạo bởi `ide backup` và bởi bộ hẹn giờ sao lưu hằng tuần. Mỗi bản chụp là một thư mục có `MANIFEST.json`, tệp `SHA256SUMS` và một archive cho mỗi phần.

Bản sao lưu là riêng tư. Cấu hình AdGuard Home chứa hash mật khẩu quản trị, và bản `--secrets` còn chứa khóa riêng TLS và dữ liệu nhật ký truy vấn. Không bao giờ công khai bản sao lưu hoặc đính kèm vào issue.

## Bản sao lưu chứa gì

`ide-backup.sh` ghi loại bản sao lưu vào `MANIFEST.json` (`kind`):

| Loại | Tạo bởi | Archive |
|---|---|---|
| `recovery` (mặc định) | `ide backup` | `engine.tar.gz` (cấu hình engine, script, `VERSION`, `/etc/ide`, liên kết revision của bộ lọc), `revisions.tar.gz` (thư mục revision SERVING và PREVIOUS, kèm cache của từng nguồn), `adguard.tar.gz` (`AdGuardHome.yaml` và bộ lọc người dùng), `systemd.tar.gz` (unit, drop-in, trạng thái enable và active của timer, liên kết CLI) |
| `full-private` | `ide backup --secrets` | các archive của `recovery`, cộng `secrets-state.tar.gz` (dữ liệu và nhật ký truy vấn của AdGuard Home, `/etc/letsencrypt`, chứng chỉ và khóa TLS được nêu trong `AdGuardHome.yaml`) |

Bản sao lưu mới không có `master-lkg.tar.gz`. `verify-backup.sh` vẫn chấp nhận archive này trong bản sao lưu tạo bởi rc.1 và rc.2.

Bản sao lưu được tạo khi đang giữ `update.lock`. Mọi lỗi archive sẽ hủy bản sao lưu và không để lại bản chụp dở dang. Số bản chụp giữ lại là `IDE_BACKUP_KEEP` (profile `lite` 6, `balanced` 8, `performance` 14; mặc định của script là 8).

## Tạo bản sao lưu

```bash
sudo ide backup                  # loại recovery
sudo ide backup --secrets        # loại full-private
```

Tùy chọn của `engine/ide-backup.sh`: `--secrets`, `--keep N`, `--dir D`.

## Xác minh bản sao lưu

```bash
ide verify-backup /var/backups/ide/<snapshot>
```

Xác minh không chạm vào production. Nó kiểm tra:

- `SHA256SUMS` phủ đúng các archive hiện có;
- manifest đúng schema;
- mọi thành viên archive an toàn: không có tên tuyệt đối hoặc `..`, không có symlink thoát khỏi gốc archive hoặc truy cập thành viên qua symlink, không có thiết bị hoặc FIFO, không có mục setuid hoặc ghi được cho mọi người, và có giới hạn kích thước;
- `AdGuardHome.yaml` phân tích được;
- hash Master bằng hash trong manifest;
- revision đang phục vụ có trong `revisions.tar.gz`.

Mã thoát 65 nghĩa là bản sao lưu không an toàn hoặc hỏng. Mã thoát 66 nghĩa là đường dẫn không phải thư mục sao lưu.

## Khôi phục

`restore.sh` mặc định chỉ chạy thử (dry run) và in ra những gì sẽ giải nén.

```bash
ide restore DIR                                  # chạy thử
ide restore DIR --only engine|adguard|systemd|revisions|secrets
ide restore DIR --root /tmp/ide-restore --apply  # chỉ giải nén có kiểm tra, vào root tách biệt
sudo ide restore DIR --apply --yes               # khôi phục vào /
```

`--root R` chỉ giải nén khi có kèm `--apply`. Nó không dừng dịch vụ, không giữ khóa và không chạm vào `/`.

Khôi phục vào `/` là một giao dịch:

1. Xác minh đầy đủ bản sao lưu.
2. Giữ `update.lock` và `health.lock` (thời gian chờ `IDE_LOCK_WAIT`, mặc định 600 giây).
3. Giải nén vào thư mục staging và kiểm tra: YAML phân tích được, script biên dịch được, hash Master khớp, liên kết serving trỏ tới revision có tồn tại.
4. Tạo bản sao lưu trước khôi phục trong `$IDE_BACKUP_DIR/pre-restore/` (giữ 4 bản).
5. Ghi nhật ký vào `$IDE_HOME/.restore/` và áp dụng các tệp.
6. Bật lại các timer được ghi trong manifest.
7. Kiểm tra sức khỏe. Nếu lỗi, nó hoàn lại mọi đường dẫn đã ghi nhật ký. Hoàn lại theo sức khỏe chỉ áp dụng khi DNS khỏe trước khi khôi phục bắt đầu.

Khôi phục cần `--yes`, hoặc bạn phải gõ `restore` tại terminal tương tác. Nếu không có một trong hai, lệnh thoát với mã 64. Lệnh từ chối chạy khi còn marker `.migrate`, `.upgrade` hoặc `.restore` (xem [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md)).

Khôi phục không khởi động lại AdGuard Home. Hãy khởi động lại trong khung bảo trì:

```bash
sudo systemctl restart AdGuardHome
```

Nếu khôi phục bị gián đoạn, hoàn lại bằng:

```bash
sudo ide restore --rollback
```

Mã thoát: 64 sai cú pháp, 65 xác minh thất bại, 66 không phải thư mục sao lưu, 75 khóa đang bận, 77 cần root.

## Khôi phục thảm họa trên máy mới

Quy trình này được `tools/restore-test.sh` kiểm thử trên máy dùng một lần:

```bash
sudo ./installer/uninstall.sh --purge --remove-agh
sudo ./installer/install.sh -y --skip-bootstrap
sudo ide restore /path/to/snapshot --apply --yes
sudo systemctl restart AdGuardHome
sudo ide doctor
```

## Chuyển máy

Để chuyển một cài đặt, sao chép bản chụp và khôi phục các archive `engine.tar.gz` và `revisions.tar.gz` trên máy mới bằng `--only engine` và `--only revisions`. Thêm `adguard.tar.gz` và `systemd.tar.gz` nếu máy mới dùng cùng cấu hình AdGuard Home.

## Kiểm thử

- `tools/restore-test.sh` (42 kiểm tra) chạy sao lưu, xác minh và khôi phục trên máy dùng một lần. Cần `/etc/ide-disposable`.
- `tests/test_backup_safety.py` kiểm tra các điều kiện thành viên trong `engine/backup_safety.py`.

Khôi phục vào `/` mới chỉ chạy trên máy dùng một lần. Chưa chạy trên máy production.

## Timer sao lưu hằng tuần

`ide-backup.timer` chạy vào Chủ nhật lúc 01:30. Các bản sao lưu do timer tạo thuộc loại `recovery`.
