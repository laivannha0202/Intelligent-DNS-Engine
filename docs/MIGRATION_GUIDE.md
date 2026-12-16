# Migration guide

This guide adopts an existing AdGuard Home installation, for example the Phase 5 layout under `/opt/adguard-optimization` with AdGuard Home in `/opt/AdGuardHome`. Migration keeps your data and AdGuard Home in place, and does not restart AdGuard Home.

Migration is different from a fresh install. A fresh install refuses to overwrite an existing AdGuard Home unless you pass `--migrate` to `install.sh`; the dedicated path is `installer/migrate.sh`.

Status: `migrate.sh` dry run is implemented. The integration test (WSL2, Ubuntu 20.04, 22.04 and 24.04) runs `migrate.sh --apply` on a Phase 5-style fixture. The production host is still on the Phase 5 layout; `migrate.sh --apply` has **not** been run there.

## What `migrate.sh` does

`installer/migrate.sh [--apply] [--ide-home DIR] [--agh-dir DIR] [--profile P]`

| Flag | Default | Meaning |
|---|---|---|
| (none) | dry run | Prints the plan and changes nothing |
| `--apply` | off | Performs the migration. Requires root |
| `--ide-home DIR` | `/opt/adguard-optimization` | Existing engine directory (must contain `scripts/`) |
| `--agh-dir DIR` | `/opt/AdGuardHome` | Existing AdGuard Home directory (must contain `AdGuardHome.yaml`) |
| `--profile P` | `lite` | `lite`, `balanced` or `performance` |

With `--apply`, in order:

1. Backs up with secrets (`ide-backup.sh --secrets`).
2. Reads `AdGuardHome.yaml` to find the listen address, TLS server name and NextDNS id, then writes `/etc/ide/ide.conf`.
3. Installs the new engine scripts. The old scripts are kept in `$IDE_HOME/scripts.pre-ide-<timestamp>`.
4. Adds systemd drop-ins (`10-ide.conf`) so the existing `adguard-master-update`, `adguard-discover`, `adguard-quality`, `adguard-qlog-intel`, `adguard-source-watch` and `adguard-relay-health` units run through the governor and the update lock. Unit names are kept.
5. Enables the `ide-retention`, `ide-backup` and `ide-report` timers.
6. Runs `drift.py --accept` to record the post-migration state as approved, then `ide doctor`.

It does not move data and does not restart AdGuard Home.

It refuses to run when:

- AdGuard Home or the engine directory is missing (exit 1).
- `filters/pending` is a symlink, meaning a native refresh is waiting for confirmation. Migrate after it confirms.
- The profile is unknown (exit 64).
- An unknown option is given (exit 64).

## Step 1: take a backup

Keep your own copy before any change:

```bash
sudo tar -czf /root/pre-migration-$(date -u +%Y%m%dT%H%M%SZ).tar.gz \
  /opt/AdGuardHome/AdGuardHome.yaml /opt/AdGuardHome/userfilters /opt/adguard-optimization/config
```

## Step 2: dry run

Run the dry run as a normal user. It needs no root:

```bash
cd /opt/src/intelligent-dns-engine
./installer/migrate.sh --ide-home /opt/adguard-optimization --agh-dir /opt/AdGuardHome --profile lite
```

Read the plan. Check that the listen address, TLS name and NextDNS id match what the server really uses. If the derived values are wrong, fix the underlying AdGuard Home configuration first; migration reads it.

## Step 3: apply

```bash
sudo ./installer/migrate.sh --apply --ide-home /opt/adguard-optimization --agh-dir /opt/AdGuardHome --profile lite
```

Choose `--profile` to match the host. The profile sets resource limits (see [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md)). `--profile lite` is the validated low-memory profile.

## Step 4: verify

```bash
ide status
ide doctor
ide drift
systemctl list-timers 'ide-*' 'adguard-*'
systemctl cat adguard-master-update | grep -E 'ExecStart|SuccessExitStatus'
dig @YOUR_DNS_ADDRESS pagead2.googlesyndication.com +short   # 0.0.0.0
```

`ide drift` must report no unexpected changes right after migration, because `drift.py --accept` recorded the state. Later changes are reported, not reverted.

## Rollback

If the result is wrong:

1. Restore the previous engine scripts from `$IDE_HOME/scripts.pre-ide-<timestamp>` and remove the drop-ins in `/etc/systemd/system/adguard-*.service.d/10-ide.conf`, then `systemctl daemon-reload`.
2. Remove `/etc/ide/ide.conf` if you do not need it.
3. Restore the data from your backup (see [BACKUP_RESTORE.md](BACKUP_RESTORE.md)).

Do not restart AdGuard Home unless you have checked the restored configuration. Use `ide rollback` only to return to the previous Master, not to undo the migration.

Migration has not been run on a production host. Test on a copy first if you can, using `--ide-home` and `--agh-dir` pointing at it.

---

## Tiếng Việt

Hướng dẫn này tiếp nhận một cài đặt AdGuard Home đang có, ví dụ bố cục Phase 5 dưới `/opt/adguard-optimization` với AdGuard Home ở `/opt/AdGuardHome`. Việc chuyển đổi giữ nguyên dữ liệu và AdGuard Home tại chỗ, và không khởi động lại AdGuard Home.

Chuyển đổi khác với cài mới. Cài mới từ chối ghi đè AdGuard Home đang có nếu không truyền `--migrate` cho `install.sh`; đường dành riêng là `installer/migrate.sh`.

Trạng thái: chạy thử (dry run) `migrate.sh` đã triển khai. Integration test (WSL2, Ubuntu 20.04, 22.04 và 24.04) chạy `migrate.sh --apply` trên một fixture kiểu Phase 5. Máy production vẫn ở bố cục Phase 5; `migrate.sh --apply` **chưa** được chạy ở đó.

## `migrate.sh` làm gì

`installer/migrate.sh [--apply] [--ide-home DIR] [--agh-dir DIR] [--profile P]`

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| (không có) | dry run | In kế hoạch, không thay đổi gì |
| `--apply` | tắt | Thực hiện chuyển đổi. Cần quyền root |
| `--ide-home DIR` | `/opt/adguard-optimization` | Thư mục engine hiện có (phải có `scripts/`) |
| `--agh-dir DIR` | `/opt/AdGuardHome` | Thư mục AdGuard Home hiện có (phải có `AdGuardHome.yaml`) |
| `--profile P` | `lite` | `lite`, `balanced` hoặc `performance` |

Với `--apply`, theo thứ tự:

1. Sao lưu kèm bí mật (`ide-backup.sh --secrets`).
2. Đọc `AdGuardHome.yaml` để lấy địa chỉ lắng nghe, tên máy TLS và id NextDNS, rồi ghi `/etc/ide/ide.conf`.
3. Cài các script engine mới. Script cũ được giữ trong `$IDE_HOME/scripts.pre-ide-<thời điểm>`.
4. Thêm drop-in systemd (`10-ide.conf`) để các unit `adguard-master-update`, `adguard-discover`, `adguard-quality`, `adguard-qlog-intel`, `adguard-source-watch` và `adguard-relay-health` chạy qua bộ điều tiết và khóa cập nhật. Tên unit giữ nguyên.
5. Bật các bộ hẹn giờ `ide-retention`, `ide-backup` và `ide-report`.
6. Chạy `drift.py --accept` để ghi nhận trạng thái sau chuyển đổi là đã duyệt, rồi `ide doctor`.

Không di chuyển dữ liệu và không khởi động lại AdGuard Home.

Lệnh từ chối chạy khi:

- Thiếu AdGuard Home hoặc thư mục engine (thoát mã 1).
- `filters/pending` là symlink, tức có một làm mới gốc đang chờ xác nhận. Hãy chuyển đổi sau khi xác nhận xong.
- Hồ sơ không hợp lệ (thoát mã 64).
- Tham số không xác định (thoát mã 64).

## Bước 1: sao lưu

Giữ một bản sao của riêng bạn trước khi thay đổi:

```bash
sudo tar -czf /root/pre-migration-$(date -u +%Y%m%dT%H%M%SZ).tar.gz \
  /opt/AdGuardHome/AdGuardHome.yaml /opt/AdGuardHome/userfilters /opt/adguard-optimization/config
```

## Bước 2: chạy thử

Chạy thử bằng người dùng thường, không cần root:

```bash
cd /opt/src/intelligent-dns-engine
./installer/migrate.sh --ide-home /opt/adguard-optimization --agh-dir /opt/AdGuardHome --profile lite
```

Đọc kế hoạch. Kiểm tra địa chỉ lắng nghe, tên TLS và id NextDNS có khớp với máy chủ thực tế không. Nếu giá trị suy ra sai, sửa cấu hình AdGuard Home trước; chuyển đổi đọc từ đó.

## Bước 3: áp dụng

```bash
sudo ./installer/migrate.sh --apply --ide-home /opt/adguard-optimization --agh-dir /opt/AdGuardHome --profile lite
```

Chọn `--profile` phù hợp với máy. Hồ sơ đặt giới hạn tài nguyên (xem [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md)). `--profile lite` là hồ sơ ít bộ nhớ đã kiểm chứng.

## Bước 4: xác minh

```bash
ide status
ide doctor
ide drift
systemctl list-timers 'ide-*' 'adguard-*'
systemctl cat adguard-master-update | grep -E 'ExecStart|SuccessExitStatus'
dig @YOUR_DNS_ADDRESS pagead2.googlesyndication.com +short   # 0.0.0.0
```

`ide drift` phải không báo thay đổi bất thường ngay sau chuyển đổi, vì `drift.py --accept` đã ghi nhận trạng thái. Các thay đổi sau đó sẽ được báo cáo, không tự động hoàn lại.

## Quay lui

Nếu kết quả sai:

1. Khôi phục script engine cũ từ `$IDE_HOME/scripts.pre-ide-<thời điểm>`, xóa drop-in trong `/etc/systemd/system/adguard-*.service.d/10-ide.conf`, rồi `systemctl daemon-reload`.
2. Xóa `/etc/ide/ide.conf` nếu không còn cần.
3. Khôi phục dữ liệu từ bản sao lưu (xem [BACKUP_RESTORE.md](BACKUP_RESTORE.md)).

Không khởi động lại AdGuard Home trừ khi bạn đã kiểm tra cấu hình được khôi phục. Chỉ dùng `ide rollback` để quay về Master trước đó, không dùng để hoàn tác chuyển đổi.

Chuyển đổi chưa được chạy trên máy production. Nếu có thể, thử trên một bản sao trước, bằng cách trỏ `--ide-home` và `--agh-dir` tới bản sao đó.
