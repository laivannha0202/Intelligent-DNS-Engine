# Troubleshooting

Start with these commands on the server (as root or with `sudo`):

```bash
ide status
ide doctor
ide health
ide logs
ide drift
```

`ide status` prints the governor metrics. `ide doctor` checks the installation. `ide drift` reports changes from the recorded state; it never reverts them.

`ide doctor` retries the DNS healthcheck three times before it reports a failure. An integration run on Ubuntu 24.04 once showed four doctor failures that did not reproduce on rerun; the retry was added for that case.

## Filter update rejected

`review syntax changes`, `shared suffix` and `private-review` can isolate a changed source before merging. The updater keeps its verified previous copy and can publish unrelated changes. Review `reports/last-rejected.csv` and the update journal. A private conflict may involve a parent domain; query names are not included in the rejection reason. The final DNS check still rejects a combined revision that newly blocks a private sample.

For `resources`, compare the live and candidate RSS, p95 and p99 in the journal. Each profile uses 400 DNS probes; a latency failure does not necessarily mean the server ran out of RAM.

For `changed conversion exceptions`, review the actual raw diff first. Only additions can be approved: in the engine home, create a root-only `config/reviewed-exceptions.json` mapping each source ID to `[serving_raw_sha256, reviewed_raw_sha256]` (two hex strings in that order). Verify both hashes independently. Do not edit serving files. This approval cannot authorize a different download, an exception removal, a turnover violation or a failed DNS gate. Remove the entry after confirmation.

### Replaying a reviewed snapshot

Use only a root-owned, mode 0700 directory outside the checkout. Save the downloaded bytes as `<id>.txt`. In `manifest.json`, map each source ID to `{"url": "...", "from": "...", "to": "..."}` using the configured HTTPS URL, the verified serving source SHA-256, and the SHA-256 of the reviewed download. A direct feed with unusually high turnover may also specify `turnover`: the exact count of distinct added plus removed rules after omissions (at most 100,000). Verify provenance and the diff before authorizing this; never set it on a timer. Conversion exception approvals are separate.

For a known false positive or unsupported blocking rule, `config/omitted-rules.json` maps source IDs to arrays of SHA-256 digests of exact trimmed rule lines (UTF-8 without newline). It applies to direct feeds only. Exceptions are never omitted. Keep this file private and review configuration drift. Split large updates into separately tested revisions; do not raise the Master limit.

From the installed engine home, run `sudo env IDE_REVIEW_DIR=/absolute/review/path ./scripts/ide-run.sh --heavy -- ./scripts/update-blocklists.sh --dry-run`. Remove `--dry-run` to publish after reviewing the results. Confirm the intended source IDs actually changed and wait for native confirmation before a second revision. Delete the one-time snapshots and exception approvals when done.

## Exit code 75 (deferred)

A task that needs the governor or the update lock exits 75 when it is deferred. The systemd units set `SuccessExitStatus=75`, so a deferred run is not a failure.

Deferral happens when the governor sees pressure. Thresholds in `engine/governor.py`:

| Metric | Defers when |
|---|---|
| `MemAvailable` | below 330000 kB |
| Memory PSI avg10 | above 10 |
| Load per CPU | above 1.5 |
| CPU steal | above 20% |
| Swap-in rate | above 200 pages/s |
| Free disk | below 1024 MiB |

Check the reason in the deferred log:

```bash
tail -n 20 /opt/intelligent-dns-engine/logs/deferred.log
ide status
```

Wait for the next timer run, or trigger it when the host is idle: `sudo ide update`. Do not lower the thresholds to force a run on a host already under pressure.

Note: `ide update`, `ide discover`, `ide quality` and `ide backup` wait up to 600 s for the update lock (`--lock-wait 600`).

A task's last result is in `logs/task.<name>.status` (`<epoch> <rc> ok|deferred|failed`). Consecutive deferrals are counted in `logs/task.<name>.defer`. `ide doctor` warns when the count reaches `IDE_DEFER_WARN` (default 6). A task that keeps deferring needs the host pressure to drop; do not lower the thresholds.


## Lock problems

Heavy tasks share `$IDE_HOME/update.lock` (flock). The kernel releases the lock when the holding process dies, so a stale lock file is not a stuck lock. If a task waits too long:

```bash
systemctl list-units 'ide-*' 'adguard-*' --state=running
ps -eo pid,etime,cmd | grep -E 'update|discover|quality|retention|backup'
```

Stop the running unit if it is hung, not the lock file:

```bash
sudo systemctl stop ide-master-update.service
```

The health check uses `health.lock` and is never blocked by builds.

## Health failures

`health-tick.sh` runs every 5 minutes. `engine/healthclass.sh` puts each failure into one class, printed as `class=<name>` by `ide doctor`:

| Class | Restart AdGuard Home? |
|---|---|
| `ok` | not applicable |
| `process` | yes, after `IDE_HEALTH_FAILS` consecutive failures |
| `dns-core` | yes, after `IDE_HEALTH_FAILS` consecutive failures |
| `memory` | yes, only when AdGuard Home RSS is above `IDE_AGH_MAX_RSS_KB` (450000 kB) |
| `upstream`, `external-network`, `transport`, `tls`, `filter` | no. A restart of AdGuard Home does not fix these |

A restart is also refused by the circuit breaker: at most `IDE_HEALTH_MAX_RESTARTS` (3) restarts per hour, and `IDE_HEALTH_COOLDOWN` (600 s) apart. After a restart, the tick verifies recovery.

Every decision is written to `logs/health-events.jsonl`. The counters are `logs/health.fail` (consecutive failures) and `logs/health.restarts`. If a restart did not happen, the event log states why: the class does not allow it, the failure count is below `IDE_HEALTH_FAILS`, RSS is under the limit, or the circuit breaker is open.


```bash
cat /opt/intelligent-dns-engine/logs/health.fail
ide health
journalctl -u ide-health -n 50 --no-pager
```

If AdGuard Home keeps restarting, check memory first (`ide status`), then the AdGuard log:

```bash
journalctl -u AdGuardHome -n 100 --no-pager
```

## Interrupted migration, upgrade or restore

If a migration, upgrade or restore was stopped by SIGKILL or power loss, its marker stays behind: `$IDE_HOME/.migrate/current`, `$IDE_HOME/.upgrade/current` or `$IDE_HOME/.restore/current`. Roll it back with the matching command, then run `ide doctor`:

```bash
sudo ./installer/migrate.sh --rollback   # migration
sudo ./installer/upgrade.sh --rollback   # upgrade
sudo ide restore --rollback              # restore
```

While a marker exists, new migrations and restores refuse to run. A restore also refuses while any of the three markers exists, and an upgrade refuses while an interrupted migration exists. The journal directories are kept for inspection.

## Master not updating or rejected
## Master not updating or rejected

The Master is validated before it is served. A candidate can be rejected by a gate (`publish-gate.py`, `semantic-gate.py`, `gate.py`) or by confirmation (`confirm-master.sh`). On rejection the previous Master stays, and the candidate moves to `filters/rejected`.

Check:

```bash
ide report
ls -l /opt/intelligent-dns-engine/filters/
journalctl -u ide-master-update -n 200 --no-pager
```

- `filters/pending` present: a candidate is awaiting confirmation. Wait for the health timer, or see below.
- A rule rejected with `review production drift`: AdGuard Home has `user_rules` or `whitelist_filters`. Remove the rules added in the UI. Do not add rules there (see [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md#12-custom-rules-and-allowlist)).
- Rejection by the volume or shared-suffix guard: the new list differs too much from the last good build. Check the source changes before forcing anything.

To return to the previous Master:

```bash
sudo ide rollback
```

`ide rollback` refuses while `filters/pending` exists.

## A source keeps failing or is in backoff

Per-source fetch state is in `config/fetch-state.json`:

```bash
jq . /opt/intelligent-dns-engine/config/fetch-state.json
```

Check `last_ok`, `last_error`, `fail_count`, `backoff_until` and `status`: `HEALTHY`, `UPDATED`, `UNCHANGED`, `RECOVERED`, `BACKOFF`, `STALE_SERVING_LAST_GOOD` or `FAILED_NO_LAST_GOOD`. For `CONTENT_REJECTED`, compare `rejected_sha` with the upstream revision; `sha` identifies accepted bytes.

- After a failure, `backoff_until` is set to 1 hour times 2^n, up to 24 hours. A source in backoff that has a serving copy is not fetched again before that time.
- Only verified serving copies can be reused. An integrity failure stops the build.
- A new source that fails aborts the run.

Fix the cause in `last_error` (for example a changed URL or a licence block), then run `sudo ide update`.

## A site is blocked that should not be
## A site is blocked that should not be

1. Find the rule that blocks it. Query AdGuard Home's query log in the admin UI (reached through the SSH tunnel) or `dig` the name.
2. Decide the fix:
   - The source list is wrong: change `config/sources.json` (or remove the source), then `sudo ide update`.
   - A hosts-style conversion blocks a service you use: add the registrable domain or host to `config/p3-exclude.txt`, then `sudo ide update`.
   - A block rule you added yourself is wrong: remove it from `config/custom-block.txt`, then `sudo ide update`.
3. Record the evidence in the commit message or as a comment.

`filters/custom-allow.txt` and `config/qlog-fp.txt` do not allow names in the Master. See the allowlist table in [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md#12-custom-rules-and-allowlist).

## DNS not answering

```bash
ss -lntup | grep -E ':53|:853|:443'
systemctl status AdGuardHome --no-pager
dig @203.0.113.10 example.com +short
dig @203.0.113.10 example.com +tcp +short
```

Check in order:

1. The listen address matches `IDE_DNS_ADDR` in `/etc/ide/ide.conf`.
2. The client is inside an `--allow-client` CIDR. Connections from outside it are refused by design.
3. The firewall allows the port from that client (see [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md#5-firewall)).
4. Port 53 is not held by `systemd-resolved` or another resolver on the listen address. Preflight refuses the install if it is in use, but services can start later.

## Encrypted DNS (DoH, DoT, DoQ) fails

- TLS is enabled only when `--tls-host`, `--tls-cert` and `--tls-key` were all given at install time. Check `ide config show | grep IDE_TLS_HOST`.
- The certificate must match the hostname and be readable by AdGuard Home.
- Ports: 443/TCP for DoH, 853/TCP for DoT, 853/UDP for DoQ must be open to the client.
- Test from a machine inside the allowed network:

```bash
curl -v --http2 "https://dns.example.com/dns-query?dns=AAABAAABAAAAAAAAB2V4YW1wbGUDY29tAAABAAE"
```

Client configuration steps for DoH/DoT on Android, iOS, Windows and macOS have not been tested by the project; check the current device settings.

## Clients still see ads

- The client uses hard-coded DNS, its own encrypted DNS, or IPv6 DNS that bypasses the server. Check the device's DNS settings and the router's IPv6 settings.
- The ad is served in-page (cosmetic, first-party), in a video stream, or from a path rather than a domain. DNS cannot block those. See the limits in [README.md](../README.md).
- Clear the device or browser DNS cache, or wait for the TTL.

For YouTube or Reddit specifically: the optional NextDNS relay (`IDE_NEXTDNS_ID`) does not stop in-stream (SSAI) ads, and its terms of service are unverified.

## Benchmark or performance problems

- `ide benchmark` needs `performance/` and its own flags; see [performance/README.md](../performance/README.md).
- The PowerShell 7 path (`performance/cdn-bench.ps1`) is not tested.
- High memory: AdGuard Home with a 577,697-rule Master measured about 175–183 MiB RSS on the `lite` profile. The `performance` profile uses a larger cache (128 MiB) and needs more RAM.

## Backup or restore problems

- `ide verify-backup DIR` fails: the archive or `SHA256SUMS` changed since the backup. Restore from another copy.
- `ide restore DIR` without `--apply` is a dry run and only prints. `--root R` extracts only with `--apply`. Restore into `/` needs `--yes` or typing `restore`, and refuses while an interrupted migration, upgrade or restore exists. AdGuard Home is not restarted, so a restored `AdGuardHome.yaml` takes effect only after `sudo systemctl restart AdGuardHome`.
- See [BACKUP_RESTORE.md](BACKUP_RESTORE.md).

## Install or upgrade problems

- Preflight blocks: RAM below 700 MiB, free disk below 3072 MiB, Python below 3.8, no systemd, or port 53 in use. Fix the reason and rerun.
- `install.sh` refuses to overwrite an existing AdGuard Home: use `--migrate` or [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md).
- Re-applying files to an existing install: `--repair`. It keeps `AdGuardHome.yaml` and the Master. After an uninstall, reinstall needs `--repair` too.
- Installer log: `/var/log/ide-install.log`.
- `upgrade.sh` and `uninstall.sh`: the integration test (WSL2) covers a failed upgrade that rolls back, a healthy upgrade, keep-data uninstall, repair and purge. Neither has run on a production host. Take a backup first.
- Developers: `tools/local-ci.sh` (or `tools/local-ci.ps1` on Windows) runs the repository checks; `tools/integration-test.sh` runs the installer integration test on a disposable Linux host. See [TESTING_GUIDE.md](TESTING_GUIDE.md).

## Known limits (not bugs)

- DNS cannot block cosmetic, scriptlet, path-based or first-party in-page ads, or in-stream video ads.
- No TLS interception, no CA installation, no open proxy by design.
- DoQ, DoH and DoT need your own certificate.
- Master output is not redistributed; each host builds its own from `config/sources.json`.

---

## Tiếng Việt

Bắt đầu bằng các lệnh sau trên máy chủ (bằng root hoặc `sudo`):

```bash
ide status
ide doctor
ide health
ide logs
ide drift
```

`ide status` in các chỉ số của bộ điều tiết. `ide doctor` kiểm tra cài đặt. `ide drift` báo các thay đổi so với trạng thái đã ghi; nó không bao giờ hoàn lại.

`ide doctor` thử lại kiểm tra DNS ba lần trước khi báo lỗi. Một lần chạy integration trên Ubuntu 24.04 từng báo bốn lỗi doctor không tái hiện khi chạy lại; việc thử lại được thêm để xử lý trường hợp đó.

## Mã thoát 75 (bị hoãn)

Tác vụ cần bộ điều tiết hoặc khóa cập nhật sẽ thoát với mã 75 khi bị hoãn. Các unit systemd đặt `SuccessExitStatus=75`, nên lần chạy bị hoãn không phải là lỗi.

Việc hoãn xảy ra khi bộ điều tiết thấy áp lực tài nguyên. Ngưỡng trong `engine/governor.py`:

| Chỉ số | Hoãn khi |
|---|---|
| `MemAvailable` | dưới 330000 kB |
| PSI bộ nhớ avg10 | trên 10 |
| Tải trên mỗi CPU | trên 1.5 |
| CPU steal | trên 20% |
| Tốc độ swap-in | trên 200 trang/giây |
| Đĩa trống | dưới 1024 MiB |

Xem lý do trong nhật ký bị hoãn:

```bash
tail -n 20 /opt/intelligent-dns-engine/logs/deferred.log
ide status
```

Chờ lần chạy kế tiếp của bộ hẹn giờ, hoặc kích hoạt khi máy rảnh: `sudo ide update`. Đừng hạ ngưỡng để ép chạy trên máy đang chịu áp lực.

Lưu ý: `ide update`, `ide discover`, `ide quality` và `ide backup` chờ tối đa 600 giây để lấy khóa cập nhật (`--lock-wait 600`).

Kết quả gần nhất của tác vụ nằm trong `logs/task.<tên>.status` (`<epoch> <rc> ok|deferred|failed`). Số lần hoãn liên tiếp được đếm trong `logs/task.<tên>.defer`. `ide doctor` cảnh báo khi số đếm đạt `IDE_DEFER_WARN` (mặc định 6). Tác vụ bị hoãn liên tục cần chờ áp lực máy giảm; đừng hạ ngưỡng.


## Sự cố khóa

Các tác vụ nặng dùng chung `$IDE_HOME/update.lock` (flock). Kernel giải phóng khóa khi tiến trình giữ nó chết, nên tệp khóa cũ không có nghĩa là khóa bị kẹt. Nếu một tác vụ chờ quá lâu:

```bash
systemctl list-units 'ide-*' 'adguard-*' --state=running
ps -eo pid,etime,cmd | grep -E 'update|discover|quality|retention|backup'
```

Dừng unit đang chạy nếu nó bị treo, không phải tệp khóa:

```bash
sudo systemctl stop ide-master-update.service
```

Kiểm tra sức khỏe dùng `health.lock` và không bao giờ bị các lần dựng chặn.

## Lỗi kiểm tra sức khỏe

`health-tick.sh` chạy mỗi 5 phút. `engine/healthclass.sh` xếp mỗi lỗi vào một lớp, `ide doctor` in ra dạng `class=<tên>`:

| Lớp | Khởi động lại AdGuard Home? |
|---|---|
| `ok` | không áp dụng |
| `process` | có, sau `IDE_HEALTH_FAILS` lỗi liên tiếp |
| `dns-core` | có, sau `IDE_HEALTH_FAILS` lỗi liên tiếp |
| `memory` | có, chỉ khi RSS của AdGuard Home vượt `IDE_AGH_MAX_RSS_KB` (450000 kB) |
| `upstream`, `external-network`, `transport`, `tls`, `filter` | không. Khởi động lại AdGuard Home không sửa được các lỗi này |

Bộ ngắt mạch cũng từ chối khởi động lại: tối đa `IDE_HEALTH_MAX_RESTARTS` (3) lần mỗi giờ, cách nhau tối thiểu `IDE_HEALTH_COOLDOWN` (600 giây). Sau khi khởi động lại, tác vụ kiểm tra xác nhận phục hồi.

Mọi quyết định được ghi vào `logs/health-events.jsonl`. Bộ đếm là `logs/health.fail` (số lỗi liên tiếp) và `logs/health.restarts`. Nếu không khởi động lại, nhật ký sự kiện ghi lý do: lớp lỗi không cho phép, số lỗi chưa đủ `IDE_HEALTH_FAILS`, RSS dưới ngưỡng, hoặc bộ ngắt mạch đang mở.


```bash
cat /opt/intelligent-dns-engine/logs/health.fail
ide health
journalctl -u ide-health -n 50 --no-pager
```

Nếu AdGuard Home liên tục khởi động lại, kiểm tra bộ nhớ trước (`ide status`), rồi nhật ký AdGuard:

```bash
journalctl -u AdGuardHome -n 100 --no-pager
```

## Chuyển đổi, nâng cấp hoặc khôi phục bị gián đoạn

Nếu chuyển đổi, nâng cấp hoặc khôi phục bị dừng bởi SIGKILL hoặc mất điện, marker của nó vẫn còn: `$IDE_HOME/.migrate/current`, `$IDE_HOME/.upgrade/current` hoặc `$IDE_HOME/.restore/current`. Hoàn lại bằng lệnh tương ứng, rồi chạy `ide doctor`:

```bash
sudo ./installer/migrate.sh --rollback   # chuyển đổi
sudo ./installer/upgrade.sh --rollback   # nâng cấp
sudo ide restore --rollback              # khôi phục
```

Khi còn marker, chuyển đổi và khôi phục mới từ chối chạy. Khôi phục cũng từ chối khi còn bất kỳ marker nào trong ba marker, còn nâng cấp từ chối khi còn chuyển đổi bị gián đoạn. Thư mục journal được giữ lại để kiểm tra.

## Master không cập nhật hoặc bị từ chối
## Master không cập nhật hoặc bị từ chối

Master được kiểm tra trước khi phục vụ. Một ứng viên có thể bị từ chối bởi một cổng (`publish-gate.py`, `semantic-gate.py`, `gate.py`) hoặc bởi bước xác nhận (`confirm-master.sh`). Khi bị từ chối, Master trước đó được giữ lại và ứng viên chuyển vào `filters/rejected`.

Kiểm tra:

```bash
ide report
ls -l /opt/intelligent-dns-engine/filters/
journalctl -u ide-master-update -n 200 --no-pager
```

- Có `filters/pending`: một ứng viên đang chờ xác nhận. Chờ bộ hẹn giờ kiểm tra sức khỏe, hoặc xem bên dưới.
- Quy tắc bị từ chối với `review production drift`: AdGuard Home có `user_rules` hoặc `whitelist_filters`. Xóa các quy tắc đã thêm trong giao diện. Không thêm quy tắc ở đó (xem [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md#12-quy-tắc-tùy-chỉnh-và-danh-sách-cho-phép)).
- Bị từ chối bởi cổng khối lượng hoặc hậu tố dùng chung: danh sách mới khác quá nhiều so với bản dựng tốt gần nhất. Kiểm tra thay đổi nguồn trước khi ép.

Để quay về Master trước đó:

```bash
sudo ide rollback
```

`ide rollback` từ chối chạy khi `filters/pending` tồn tại.

## Nguồn liên tục lỗi hoặc đang trong backoff

Trạng thái lấy dữ liệu của từng nguồn nằm trong `config/fetch-state.json`:

```bash
jq . /opt/intelligent-dns-engine/config/fetch-state.json
```

Kiểm tra `last_ok`, `last_error`, `fail_count`, `backoff_until` và `status`: `HEALTHY`, `UPDATED`, `UNCHANGED`, `RECOVERED`, `BACKOFF`, `STALE_SERVING_LAST_GOOD` hoặc `FAILED_NO_LAST_GOOD`. Nếu thấy `CONTENT_REJECTED`, đối chiếu `rejected_sha` với upstream; `sha` thuộc về bản đã chấp nhận.

- Sau lỗi, `backoff_until` được đặt bằng 1 giờ nhân 2^n, tối đa 24 giờ. Nguồn đang backoff và có bản đang phục vụ sẽ không được tải lại trước thời điểm đó.
- Chỉ dùng lại bản đã kiểm chứng. Lỗi toàn vẹn sẽ dừng build.
- Nguồn mới lỗi sẽ làm dừng lần chạy.

Sửa nguyên nhân trong `last_error` (ví dụ URL đổi hoặc bị chặn giấy phép), rồi chạy `sudo ide update`.

## Một trang bị chặn nhầm
## Một trang bị chặn nhầm

1. Tìm quy tắc đang chặn. Xem nhật ký truy vấn của AdGuard Home trong giao diện quản trị (qua đường hầm SSH) hoặc `dig` tên miền.
2. Quyết định cách sửa:
   - Danh sách nguồn sai: đổi `config/sources.json` (hoặc xóa nguồn), rồi `sudo ide update`.
   - Chuyển đổi kiểu hosts chặn một dịch vụ bạn dùng: thêm tên miền gốc hoặc host vào `config/p3-exclude.txt`, rồi `sudo ide update`.
   - Một quy tắc chặn do bạn thêm bị sai: xóa khỏi `config/custom-block.txt`, rồi `sudo ide update`.
3. Ghi bằng chứng vào thông điệp commit hoặc dưới dạng chú thích.

`filters/custom-allow.txt` và `config/qlog-fp.txt` không cho phép tên nào trong Master. Xem bảng danh sách cho phép trong [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md#12-quy-tắc-tùy-chỉnh-và-danh-sách-cho-phép).

## DNS không trả lời

```bash
ss -lntup | grep -E ':53|:853|:443'
systemctl status AdGuardHome --no-pager
dig @203.0.113.10 example.com +short
dig @203.0.113.10 example.com +tcp +short
```

Kiểm tra theo thứ tự:

1. Địa chỉ lắng nghe khớp với `IDE_DNS_ADDR` trong `/etc/ide/ide.conf`.
2. Client nằm trong một CIDR `--allow-client`. Kết nối từ ngoài đó bị từ chối theo thiết kế.
3. Tường lửa cho phép cổng từ client đó (xem [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md#5-tường-lửa)).
4. Cổng 53 không bị `systemd-resolved` hoặc bộ phân giải khác giữ trên địa chỉ lắng nghe. Preflight từ chối cài nếu cổng đang dùng, nhưng dịch vụ có thể khởi động sau.

## DNS mã hóa (DoH, DoT, DoQ) lỗi

- TLS chỉ bật khi đã truyền đủ `--tls-host`, `--tls-cert` và `--tls-key` lúc cài. Kiểm tra `ide config show | grep IDE_TLS_HOST`.
- Chứng chỉ phải khớp tên máy và AdGuard Home đọc được.
- Cổng: 443/TCP cho DoH, 853/TCP cho DoT, 853/UDP cho DoQ phải mở tới client.
- Kiểm tra từ máy trong mạng được phép:

```bash
curl -v --http2 "https://dns.example.com/dns-query?dns=AAABAAABAAAAAAAAB2V4YW1wbGUDY29tAAABAAE"
```

Các bước cấu hình client DoH/DoT trên Android, iOS, Windows và macOS dự án chưa kiểm thử; hãy kiểm tra cài đặt thiết bị hiện tại.

## Client vẫn thấy quảng cáo

- Client dùng DNS cố định, DNS mã hóa riêng, hoặc DNS IPv6 đi vòng qua máy chủ. Kiểm tra cài đặt DNS của thiết bị và cài đặt IPv6 của router.
- Quảng cáo được phục vụ trong trang (cosmetic, first-party), trong luồng video, hoặc từ một đường dẫn chứ không phải tên miền. DNS không chặn được những loại đó. Xem giới hạn trong [README.vi.md](../README.vi.md).
- Xóa cache DNS của thiết bị hoặc trình duyệt, hoặc chờ TTL hết hạn.

Riêng YouTube hoặc Reddit: chuyển tiếp NextDNS tùy chọn (`IDE_NEXTDNS_ID`) không chặn được quảng cáo trong luồng (SSAI), và điều khoản dịch vụ của nó chưa được xác minh.

## Vấn đề đo hiệu năng hoặc hiệu năng

- `ide benchmark` cần thư mục `performance/` và các tham số riêng; xem [performance/README.md](../performance/README.md).
- Đường PowerShell 7 (`performance/cdn-bench.ps1`) chưa được kiểm thử.
- Bộ nhớ cao: AdGuard Home với Master 577.697 quy tắc đo được khoảng 175–183 MiB RSS trên hồ sơ `lite`. Hồ sơ `performance` dùng bộ nhớ đệm lớn hơn (128 MiB) và cần nhiều RAM hơn.

## Vấn đề sao lưu hoặc khôi phục

- `ide verify-backup DIR` lỗi: tệp nén hoặc `SHA256SUMS` đã thay đổi kể từ khi sao lưu. Khôi phục từ bản sao khác.
- `ide restore DIR` không có `--apply` là chạy thử và chỉ in ra. `--root R` chỉ giải nén khi có `--apply`. Khôi phục vào `/` cần `--yes` hoặc gõ `restore`, và từ chối khi còn chuyển đổi, nâng cấp hoặc khôi phục bị gián đoạn. AdGuard Home không được khởi động lại, nên `AdGuardHome.yaml` được khôi phục chỉ có hiệu lực sau `sudo systemctl restart AdGuardHome`.
- Xem [BACKUP_RESTORE.md](BACKUP_RESTORE.md).

## Vấn đề cài đặt hoặc nâng cấp

- Preflight chặn: RAM dưới 700 MiB, đĩa trống dưới 3072 MiB, Python dưới 3.8, không có systemd, hoặc cổng 53 đang dùng. Sửa nguyên nhân rồi chạy lại.
- `install.sh` từ chối ghi đè AdGuard Home đang có: dùng `--migrate` hoặc [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md).
- Áp dụng lại tệp cho cài đặt có sẵn: `--repair`. Giữ `AdGuardHome.yaml` và Master. Sau khi gỡ cài đặt, cài lại cũng cần `--repair`.
- Nhật ký cài đặt: `/var/log/ide-install.log`.
- `upgrade.sh` và `uninstall.sh`: integration test (WSL2) bao phủ nâng cấp lỗi được rollback, nâng cấp thành công, gỡ cài đặt giữ dữ liệu, sửa chữa và purge. Cả hai chưa chạy trên máy production. Sao lưu trước.
- Nhà phát triển: `tools/local-ci.sh` (hoặc `tools/local-ci.ps1` trên Windows) chạy các kiểm tra của repository; `tools/integration-test.sh` chạy integration test của trình cài đặt trên máy Linux dùng một lần. Xem [TESTING_GUIDE.md](TESTING_GUIDE.md).

## Giới hạn đã biết (không phải lỗi)

- DNS không chặn được quảng cáo cosmetic, scriptlet, theo đường dẫn, first-party trong trang, hay quảng cáo video trong luồng.
- Không có giải mã TLS, không cài CA, không có proxy mở theo thiết kế.
- DoQ, DoH và DoT cần chứng chỉ riêng của bạn.
- Đầu ra Master không được phân phối lại; mỗi máy tự dựng từ `config/sources.json`.
