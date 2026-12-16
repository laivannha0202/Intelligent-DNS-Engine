# Migration guide

This guide adopts an existing AdGuard Home installation, for example the Phase 5 layout under `/opt/adguard-optimization` with AdGuard Home in `/opt/AdGuardHome`. Migration keeps your data and AdGuard Home in place, and does not restart AdGuard Home.

Migration is different from a fresh install. A fresh install refuses to overwrite an existing AdGuard Home unless you pass `--migrate` to `install.sh`; the dedicated path is `installer/migrate.sh`.

Status: `migrate.sh` dry run is implemented. The integration test (WSL2, Ubuntu 20.04, 22.04 and 24.04) runs `migrate.sh --apply` on a Phase 5-style fixture. The production host is still on the Phase 5 layout; `migrate.sh --apply` has **not** been run there.

## What `migrate.sh` does

`installer/migrate.sh [--apply|--rollback] [--ide-home DIR] [--agh-dir DIR] [--profile P]`

| Flag | Default | Meaning |
|---|---|---|
| (none) | dry run | Prints the plan and changes nothing |
| `--apply` | off | Performs the migration as one transaction. Requires root |
| `--rollback` | off | Rolls back an interrupted migration. Requires root |
| `--ide-home DIR` | `/opt/adguard-optimization` | Existing engine directory (must contain `scripts/`) |
| `--agh-dir DIR` | `/opt/AdGuardHome` | Existing AdGuard Home directory (must contain `AdGuardHome.yaml`) |
| `--profile P` | `lite` | `lite`, `balanced` or `performance` |

The migration is one transaction. In order:

1. **Preflight.** Checks the directories and the conditions listed below.
2. **Snapshot timers.** Records the enable and active state of the `adguard-*` and `ide-*` timers.
3. **Quiesce.** Stops the active timers, takes `update.lock` and then `health.lock`. The lock wait is `IDE_LOCK_WAIT` seconds (default 600).
4. **Backup.** Takes a verified private backup with `ide-backup.sh --secrets`. This happens before `/etc/ide` is created.
5. **Stage and validate.** Renders the new configuration and units into a staging directory and validates them.
6. **Apply.** Applies the config, scripts and units. Each change is journalled in `$IDE_HOME/.migrate/tx-<UTC>/`. The apply steps are `apply-config`, `apply-scripts` and `apply-units`, then a reload.
7. **Verify.** Checks that the drop-ins are active, that DNS is healthy, and that `ide doctor` passes.
8. **Commit.** Runs `drift.py --accept` and starts the retention, backup and report timers.
9. **Restore timers.** Puts the timers back to the state recorded in step 2.

It does not move data and does not restart AdGuard Home. It detects the TLS host and DoH from `AdGuardHome.yaml` and writes `IDE_TLS_HOST` and `IDE_DOH` accordingly. DoH counts as reachable when the web UI listener is not loopback-only, or when DNS itself listens on loopback.

**Failure and interruption.** If any stage fails, or the process gets SIGINT or SIGTERM, every journalled path is rolled back: scripts, `/etc/ide`, `VERSION`, the CLI link, units, drop-ins, new config files, and the timer enable and active state. DNS is checked again afterwards.

If the process is killed with SIGKILL or power is lost, the marker `$IDE_HOME/.migrate/current` remains. The next run refuses and tells you to run `migrate.sh --rollback`.

Test hook (disposable hosts only): `IDE_TEST_FAIL_AT=<stage>` makes the run fail at a stage, and `IDE_TEST_FAIL_AT=kill9:<stage>` kills it there. Stages: `preflight quiesce backup stage apply-config apply-scripts apply-units reload verify commit`.

It refuses to run when:

- AdGuard Home or the engine directory is missing (exit 1).
- An interrupted migration exists (`$IDE_HOME/.migrate/current`).
- `filters/pending` is a symlink, meaning a native refresh is waiting for confirmation. Migrate after it confirms.
- The profile is unknown (exit 64).
- An unknown option is given (exit 64).
- It is not run as root with `--apply` or `--rollback` (exit 77).
- The update lock stays busy beyond `IDE_LOCK_WAIT` (exit 75).

## Step 1: take a backup

The migration takes its own private backup. Keep your own copy too, before any change:

```bash
sudo tar -czf /root/pre-migration-$(date -u +%Y%m%dT%H%M%SZ).tar.gz \
  /opt/AdGuardHome/AdGuardHome.yaml /opt/AdGuardHome/userfilters /opt/adguard-optimization/config
```

## Step 2: dry run

Run the dry run to read the plan:

```bash
cd /opt/src/intelligent-dns-engine
./installer/migrate.sh --ide-home /opt/adguard-optimization --agh-dir /opt/AdGuardHome --profile lite
```

Check that the listen address, TLS name and NextDNS id match what the server really uses. If the derived values are wrong, fix the underlying AdGuard Home configuration first; migration reads it.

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

**Before commit (interrupted or failed run).** The run rolls itself back on failure or on SIGINT/SIGTERM. After a hard kill, roll back with:

```bash
sudo ./installer/migrate.sh --rollback
```

It rolls back the journal named in `$IDE_HOME/.migrate/current` and re-checks DNS. With no marker it does nothing and exits 0.

**After commit.** `--rollback` does nothing once the migration is committed. Go back with the pre-migration backup, using [BACKUP_RESTORE.md](BACKUP_RESTORE.md). The old scripts are kept in `$IDE_HOME/scripts.pre-ide-<timestamp>` for reference.

Do not restart AdGuard Home unless you have checked the restored configuration. Use `ide rollback` only to return to the previous Master, not to undo the migration.

Migration has not been run on a production host. Test on a copy first if you can, using `--ide-home` and `--agh-dir` pointing at it.

## Upgrading an installed version

`installer/upgrade.sh` moves an installed engine to a new `VERSION`:

```bash
sudo ./installer/upgrade.sh --dry-run    # show the plan
sudo ./installer/upgrade.sh              # asks for confirmation
sudo ./installer/upgrade.sh -y           # no prompt
sudo ./installer/upgrade.sh --rollback   # roll back an interrupted upgrade
```

- It uses the same transaction library as migration (`engine/lib-tx.sh`). The journal is `$IDE_HOME/.upgrade/`, and the marker is `$IDE_HOME/.upgrade/current`.
- Stages: preflight, quiesce, backup, stage, apply, reload, verify, commit. Failure or a signal rolls back.
- It refuses a downgrade unless you pass `--allow-downgrade`.
- It refuses while a pipeline task is running (exit 75), and while an interrupted migration exists.
- It keeps your configuration and drop-ins.
- On a host adopted by `migrate.sh` (marker `$IDE_HOME/.migrate/last-migration.json`), it keeps the legacy `adguard-*` timers and creates no duplicate `ide-*` updater timers.
- The drift baseline is accepted only if there was no drift before the upgrade.
- The first update after upgrading rebuilds the Master once through the normal gates, because the source-state version changed.

The integration test (WSL2) covers a failed upgrade that rolls back and a healthy upgrade. It has not been run on a production host.

---

## Tiếng Việt

Hướng dẫn này tiếp nhận một cài đặt AdGuard Home đang có, ví dụ bố cục Phase 5 dưới `/opt/adguard-optimization` với AdGuard Home ở `/opt/AdGuardHome`. Việc chuyển đổi giữ nguyên dữ liệu và AdGuard Home tại chỗ, và không khởi động lại AdGuard Home.

Chuyển đổi khác với cài mới. Cài mới từ chối ghi đè AdGuard Home đang có nếu không truyền `--migrate` cho `install.sh`; đường dành riêng là `installer/migrate.sh`.

Trạng thái: chạy thử (dry run) `migrate.sh` đã triển khai. Integration test (WSL2, Ubuntu 20.04, 22.04 và 24.04) chạy `migrate.sh --apply` trên một fixture kiểu Phase 5. Máy production vẫn ở bố cục Phase 5; `migrate.sh --apply` **chưa** được chạy ở đó.

## `migrate.sh` làm gì

`installer/migrate.sh [--apply|--rollback] [--ide-home DIR] [--agh-dir DIR] [--profile P]`

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| (không có) | dry run | In kế hoạch, không thay đổi gì |
| `--apply` | tắt | Thực hiện chuyển đổi dưới dạng một giao dịch. Cần quyền root |
| `--rollback` | tắt | Hoàn lại một chuyển đổi bị gián đoạn. Cần quyền root |
| `--ide-home DIR` | `/opt/adguard-optimization` | Thư mục engine hiện có (phải có `scripts/`) |
| `--agh-dir DIR` | `/opt/AdGuardHome` | Thư mục AdGuard Home hiện có (phải có `AdGuardHome.yaml`) |
| `--profile P` | `lite` | `lite`, `balanced` hoặc `performance` |

Chuyển đổi là một giao dịch. Theo thứ tự:

1. **Preflight.** Kiểm tra thư mục và các điều kiện liệt kê bên dưới.
2. **Ghi trạng thái timer.** Ghi trạng thái enable và active của các timer `adguard-*` và `ide-*`.
3. **Quiesce.** Dừng các timer đang active, giữ `update.lock` rồi `health.lock`. Thời gian chờ khóa là `IDE_LOCK_WAIT` giây (mặc định 600).
4. **Sao lưu.** Tạo bản sao lưu riêng đã xác minh bằng `ide-backup.sh --secrets`. Việc này diễn ra trước khi `/etc/ide` được tạo.
5. **Staging và kiểm tra.** Dựng cấu hình và unit mới trong thư mục staging rồi kiểm tra.
6. **Áp dụng.** Áp dụng cấu hình, script và unit. Mỗi thay đổi được ghi nhật ký trong `$IDE_HOME/.migrate/tx-<UTC>/`. Các bước là `apply-config`, `apply-scripts`, `apply-units`, rồi reload.
7. **Xác minh.** Kiểm tra drop-in đã active, DNS khỏe, và `ide doctor` đạt.
8. **Commit.** Chạy `drift.py --accept` và khởi động các timer retention, backup và report.
9. **Khôi phục timer.** Đưa các timer về trạng thái đã ghi ở bước 2.

Lệnh không di chuyển dữ liệu và không khởi động lại AdGuard Home. Nó phát hiện TLS host và DoH từ `AdGuardHome.yaml` và ghi `IDE_TLS_HOST`, `IDE_DOH` tương ứng. DoH được coi là truy cập được khi listener giao diện web không chỉ loopback, hoặc khi chính DNS lắng nghe trên loopback.

**Lỗi và gián đoạn.** Nếu bất kỳ bước nào lỗi, hoặc tiến trình nhận SIGINT hoặc SIGTERM, mọi đường dẫn đã ghi nhật ký đều được hoàn lại: script, `/etc/ide`, `VERSION`, liên kết CLI, unit, drop-in, tệp cấu hình mới, và trạng thái enable và active của timer. Sau đó DNS được kiểm tra lại.

Nếu tiến trình bị kill bằng SIGKILL hoặc mất điện, marker `$IDE_HOME/.migrate/current` vẫn còn. Lần chạy sau sẽ từ chối và yêu cầu chạy `migrate.sh --rollback`.

Hook kiểm thử (chỉ trên máy dùng một lần): `IDE_TEST_FAIL_AT=<stage>` làm lần chạy lỗi tại một bước, còn `IDE_TEST_FAIL_AT=kill9:<stage>` kill tiến trình tại bước đó. Các bước: `preflight quiesce backup stage apply-config apply-scripts apply-units reload verify commit`.

Lệnh từ chối chạy khi:

- Thiếu AdGuard Home hoặc thư mục engine (thoát mã 1).
- Còn chuyển đổi bị gián đoạn (`$IDE_HOME/.migrate/current`).
- `filters/pending` là symlink, tức có một làm mới gốc đang chờ xác nhận. Hãy chuyển đổi sau khi xác nhận xong.
- Hồ sơ không hợp lệ (thoát mã 64).
- Tham số không xác định (thoát mã 64).
- Không chạy bằng root khi dùng `--apply` hoặc `--rollback` (thoát mã 77).
- Khóa cập nhật bận quá `IDE_LOCK_WAIT` (thoát mã 75).

## Bước 1: sao lưu

Chuyển đổi tự tạo bản sao lưu riêng. Vẫn nên giữ một bản sao của riêng bạn trước khi thay đổi:

```bash
sudo tar -czf /root/pre-migration-$(date -u +%Y%m%dT%H%M%SZ).tar.gz \
  /opt/AdGuardHome/AdGuardHome.yaml /opt/AdGuardHome/userfilters /opt/adguard-optimization/config
```

## Bước 2: chạy thử

Chạy thử để đọc kế hoạch:

```bash
cd /opt/src/intelligent-dns-engine
./installer/migrate.sh --ide-home /opt/adguard-optimization --agh-dir /opt/AdGuardHome --profile lite
```

Kiểm tra địa chỉ lắng nghe, tên TLS và id NextDNS có khớp với máy chủ thực tế không. Nếu giá trị suy ra sai, sửa cấu hình AdGuard Home trước; chuyển đổi đọc từ đó.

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

`ide drift` không được báo thay đổi bất thường ngay sau chuyển đổi, vì `drift.py --accept` đã ghi nhận trạng thái. Các thay đổi sau đó sẽ được báo cáo, không tự động hoàn lại.

## Quay lui

**Trước commit (lần chạy bị gián đoạn hoặc lỗi).** Lần chạy tự hoàn lại khi lỗi hoặc khi nhận SIGINT/SIGTERM. Sau khi bị hard kill, hoàn lại bằng:

```bash
sudo ./installer/migrate.sh --rollback
```

Lệnh hoàn lại journal được nêu trong `$IDE_HOME/.migrate/current` và kiểm tra lại DNS. Không có marker thì lệnh không làm gì và thoát mã 0.

**Sau commit.** `--rollback` không làm gì khi chuyển đổi đã commit. Để quay lại, dùng bản sao lưu trước chuyển đổi, theo [BACKUP_RESTORE.md](BACKUP_RESTORE.md). Các script cũ được giữ trong `$IDE_HOME/scripts.pre-ide-<thời điểm>` để tham khảo.

Không khởi động lại AdGuard Home trừ khi bạn đã kiểm tra cấu hình được khôi phục. Chỉ dùng `ide rollback` để quay về Master trước đó, không dùng để hoàn tác chuyển đổi.

Chuyển đổi chưa được chạy trên máy production. Nếu có thể, thử trên một bản sao trước, bằng cách trỏ `--ide-home` và `--agh-dir` tới bản sao đó.

## Nâng cấp phiên bản đã cài

`installer/upgrade.sh` đưa engine đã cài lên một `VERSION` mới:

```bash
sudo ./installer/upgrade.sh --dry-run    # xem kế hoạch
sudo ./installer/upgrade.sh              # hỏi xác nhận
sudo ./installer/upgrade.sh -y           # không hỏi
sudo ./installer/upgrade.sh --rollback   # hoàn lại một lần nâng cấp bị gián đoạn
```

- Dùng cùng thư viện giao dịch với chuyển đổi (`engine/lib-tx.sh`). Journal là `$IDE_HOME/.upgrade/`, marker là `$IDE_HOME/.upgrade/current`.
- Các bước: preflight, quiesce, backup, stage, apply, reload, verify, commit. Lỗi hoặc tín hiệu sẽ kích hoạt hoàn lại.
- Từ chối hạ cấp trừ khi truyền `--allow-downgrade`.
- Từ chối khi có tác vụ pipeline đang chạy (thoát mã 75), và khi còn chuyển đổi bị gián đoạn.
- Giữ cấu hình và drop-in của bạn.
- Trên máy đã được `migrate.sh` tiếp nhận (marker `$IDE_HOME/.migrate/last-migration.json`), nó giữ các timer `adguard-*` cũ và không tạo timer cập nhật `ide-*` trùng lặp.
- Baseline drift chỉ được chấp nhận nếu trước nâng cấp không có drift.
- Lần cập nhật đầu tiên sau khi nâng cấp dựng lại Master một lần qua các cổng bình thường, vì phiên bản trạng thái nguồn đã thay đổi.

Integration test (WSL2) bao phủ trường hợp nâng cấp lỗi được hoàn lại và nâng cấp thành công. Chưa chạy trên máy production.
