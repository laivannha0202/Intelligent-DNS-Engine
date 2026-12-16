# Limitations

This page lists what IDE does not do, what is not verified, and what is known to conflict. Read it before deploying.

## What DNS filtering cannot do

IDE works at DNS level. It answers or refuses names. It cannot:

- block cosmetic (element hiding) rules;
- block scriptlet rules;
- block path-based rules (URL path patterns);
- block first-party in-page ads served from the same domain as the content;
- block in-stream video ads (SSAI) served from the same domain as the video;
- inspect or modify HTTPS content (no TLS interception, no CA is installed);
- act as an open proxy (by design).

- **ECS.** The client's /24 is forwarded to the upstream by design (`edns_client_subnet` is enabled by default). The upstream therefore sees the client subnet.
- **Cache and CDN.** Cached answers can be stale up to their TTL limits. CDN choice depends on the upstream resolver's location, not on this box.
- **Apple, Microsoft, gaming and streaming mapping.** From a Tokyo resolver, these names map to distant CDN nodes and were measured 57–69 ms away. DNS cannot fix that from this location; it is a measured limit, not a tuning target.

## Security scope

- DoQ, DoH and DoT need the operator's own certificate. None is shipped.
- `--doh` makes the admin web UI reachable on the listen address. AdGuard Home serves DoH and the web UI on the same HTTPS listener, so the UI binds the listen address too (unless `--admin-bind` is passed). Restrict port 443 and the admin port in your firewall. The admin password is still required.
- Encrypted DNS (DoT and DoH with the operator's own certificate) was verified in the integration test with a self-signed CA on Ubuntu 22.04 only.
- DoQ is configured on UDP/853 but has not been tested with a client.
- The installer refuses a non-loopback listen address without `--allow-client`. Clients outside the allow-list are not served, but IDE does not configure a host firewall.
- The admin UI binds to `127.0.0.1:3000` by default. Exposing it is an operator decision.

## Redistribution and licences

- **The Master blocklist is not redistributed.** Each host builds its own from `config/sources.json`.
- Source licences vary. The status of each is in [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md). Several are `unverified`.
- The corpora `config/p2/blind.tsv` and `config/p2/marginal.tsv` are labelled domain samples derived from third-party lists. Their licence review is **pending** before any public release. They are in the repository today.
- No project licence has been chosen. `LICENSE.md` says all rights are reserved pending the owner's decision. Do not assume a licence for contributions or redistribution.

## Relay module (NextDNS)

- Optional. Active only when `IDE_NEXTDNS_ID` is set.
- It routes YouTube and related hosts through a NextDNS profile.
- It does not block in-stream (SSAI) ads, and the research says so.
- It does not block all YouTube or Reddit ads. No such claim is made.
- Terms-of-service implications are **unverified**.

## Platform support

- Ubuntu 20.04 is past standard support. It is allowed for compatibility and is **not recommended** for new Internet-facing deployments.
- Ubuntu 20.04, 22.04 and 24.04 (x86_64) have passed the integration test, but only inside WSL2 with systemd. That is not a cloud image or bare-metal result.
- Ubuntu 22.04 and 24.04 have not been installed on a bare-metal or cloud host.
- Debian is **not tested**.
- ARM64 is **emulated only** (qemu-user, no systemd). Real ARM64 hardware is **not tested**.

## Untested or unverified

These items have no test result in the project records:

| Item | Status |
|------|--------|
| Fresh install on a real production host (bootstrap and AGH start) | Not tested on a production host. Passed in the integration test under WSL2 |
| Ubuntu 22.04 and 24.04 on bare metal or cloud images | Not tested. Integration test passed under WSL2 only |
| Debian | Not tested |
| ARM64 hardware | Not tested. Emulated only |
| `upgrade.sh` on a production host | Not tested on a production host. Integration test (failed-upgrade rollback and healthy upgrade) passed under WSL2 |
| `uninstall.sh` on a production host | Not tested on a production host. Integration test passed under WSL2 |
| `migrate.sh --apply` on a production host | Not run. Integration test passed on a Phase-5-style fixture under WSL2 |
| `cdn-bench.ps1` with PowerShell 7 | Not tested |
| GitHub Actions workflows | **Never run** (account-level `startup_failure`, not investigated). Optional; not a release condition. Local CI is the gate |
| Publish, confirm and rollback steps of the update pipeline with the parameterised scripts | Published in the scheduled Phase 5 update at 05:31 UTC; the native refresh was confirmed without restart. The rollback path is covered by the integration test only. Production code is still unchanged Phase 5 |
| Balanced and performance profiles | Values defined; no separate measurements |
| DNSSEC validation logic inside dnsproxy | Unverified in research |
| DoQ transport | Not measured. The benchmark measures it only if `aioquic` is installed |
| Tranco and Public Suffix List licence terms | Not verified in research files (see THIRD_PARTY_LICENSES.md) |

## Known conflicts and gaps

- **Rate limit.** The research recommends 20 requests per second with IPv4 /24 grouping. The renderer sets `ratelimit` 60 (30 when exposed) with IPv4 /32. The code is the actual behaviour. See [PERFORMANCE_TUNING.md](PERFORMANCE_TUNING.md).
- **Benchmark timer.** The research recommends a weekly benchmark timer. None exists in `systemd/`.
- **Source lifecycle.** Only some states and transitions are implemented. Staging, Approved, Review and Restore as source states are not (see [SOURCE_MANAGEMENT.md](SOURCE_MANAGEMENT.md)).
- **Download pinning.** The URL download in `deduplicate.py` uses `curl` after `safefetch.validate_url`. The pinned fetch (`safefetch.fetch`) is used by discovery. See [SECURITY.md](../SECURITY.md).
- **Hard-coded memory thresholds.** `update-blocklists.sh` contains fixed `MemAvailable` values (335872 kB and 320000 kB) in addition to the governor thresholds.
- **Source name.** The `config/sources.json` entry for 646 is named `HaGeZi Pro++:` with a trailing colon. It is reported as-is.
- **Python version.** Unit tests are recorded on Python 3.8 (Ubuntu 20.04) and 3.15 (Windows). The integration runs used Python 3.8.10 (Ubuntu 20.04), 3.10.12 (Ubuntu 22.04) and 3.12.3 (Ubuntu 24.04). A separate unit-test run on 3.10 and 3.12 is not recorded.
- **Governor errors.** A governor error exits with its own code, not 75, so it shows as a unit failure. This is intended but may look like a fault.

## Operational limits

- One heavy task at a time (all profiles). A long update delays discovery, quality, retention and backup.
- The health check restarts AGH only for `process`, `dns-core` and `memory` failures, after `IDE_HEALTH_FAILS` consecutive failures and within `IDE_HEALTH_MAX_RESTARTS` per hour. Other classes are not fixed by a restart. A bad Master that passes the gates but fails the health check is rolled back, not blocked in advance.
- The query-log intelligence is read-only and produces candidates only. It does not edit the Master.
- Without `config/psl.dat`, query-log analysis uses a heuristic for registrable domains.
- Discovery quality depends on the status of upstream repositories and their licences.
- WSL2 test results share the host kernel and network namespace. Do not read them as proof of behaviour on a separate machine.
- A hard kill (SIGKILL or power loss) during migration, upgrade or restore leaves a `current` marker. Only the matching `--rollback` clears it; nothing rolls back automatically after a hard kill.

---

## Tiếng Việt

# Giới hạn

Trang này liệt kê những gì IDE không làm, những gì chưa được xác minh, và những mâu thuẫn đã biết. Đọc trước khi triển khai.

## DNS không làm được gì

IDE hoạt động ở tầng DNS. Nó trả lời hoặc từ chối tên miền. Nó không thể:

- chặn quy tắc ẩn phần tử (cosmetic);
- chặn quy tắc scriptlet;
- chặn quy tắc theo đường dẫn URL;
- chặn quảng cáo trong trang cùng tên miền với nội dung (first-party);
- chặn quảng cáo chèn trong luồng video (SSAI) cùng tên miền với video;
- kiểm tra hoặc sửa nội dung HTTPS (không có TLS interception, không cài CA);
- hoạt động như proxy mở (theo thiết kế).

- **ECS.** Thông tin /24 của client được chuyển tiếp tới upstream theo thiết kế (`edns_client_subnet` bật mặc định). Upstream vì vậy thấy subnet của client.
- **Cache và CDN.** Câu trả lời cache có thể cũ tới giới hạn TTL. Lựa chọn CDN phụ thuộc vị trí của upstream resolver, không phụ thuộc máy này.
- **Ánh xạ Apple, Microsoft, game và streaming.** Từ resolver ở Tokyo, các tên này ánh xạ tới node CDN xa và đo được 57–69 ms. DNS không sửa được điều này từ vị trí đó; đây là giới hạn đã đo, không phải mục tiêu tinh chỉnh.

## Phạm vi bảo mật

- DoQ, DoH, DoT cần chứng chỉ của người vận hành. Không có chứng chỉ kèm theo.
- `--doh` làm giao diện quản trị web truy cập được trên địa chỉ lắng nghe. AdGuard Home phục vụ DoH và giao diện web trên cùng một listener HTTPS, nên giao diện cũng gắn vào địa chỉ lắng nghe (trừ khi truyền `--admin-bind`). Hãy giới hạn cổng 443 và cổng quản trị bằng tường lửa. Mật khẩu quản trị vẫn bắt buộc.
- DNS mã hóa (DoT và DoH với chứng chỉ của người vận hành) đã được kiểm tra trong integration test bằng CA tự ký, chỉ trên Ubuntu 22.04.
- DoQ được cấu hình trên UDP/853 nhưng chưa kiểm thử với client.
- Trình cài đặt từ chối địa chỉ lắng nghe không phải loopback nếu thiếu `--allow-client`. IDE không cấu hình tường lửa máy chủ.
- Giao diện quản trị bind `127.0.0.1:3000` mặc định. Việc phơi bày là quyết định của người vận hành.

## Phân phối lại và giấy phép

- **Master không được phân phối lại.** Mỗi máy tự xây từ `config/sources.json`.
- Giấy phép của nguồn khác nhau. Trạng thái từng nguồn nằm trong [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md); nhiều nguồn ở trạng thái `unverified`.
- Các tập `config/p2/blind.tsv` và `config/p2/marginal.tsv` là mẫu tên miền có nhãn, lấy từ danh sách bên thứ ba. Việc rà soát giấy phép **đang chờ** trước khi phát hành công khai.
- Dự án chưa chọn giấy phép. `LICENSE.md` ghi mọi quyền được bảo lưu chờ quyết định của chủ sở hữu.

## Module relay (NextDNS)

- Tùy chọn, chỉ hoạt động khi đặt `IDE_NEXTDNS_ID`.
- Không chặn quảng cáo chèn trong luồng video (SSAI).
- Không chặn được toàn bộ quảng cáo YouTube hay Reddit.
- Tác động đến điều khoản dịch vụ **chưa được xác minh**.

## Hỗ trợ nền tảng

- Ubuntu 20.04 đã hết hỗ trợ chuẩn. Chỉ cho tương thích, **không khuyến nghị** cho triển khai mới hướng Internet.
- Ubuntu 20.04, 22.04 và 24.04 (x86_64) đã qua integration test, nhưng chỉ trong WSL2 có systemd. Đây không phải kết quả trên image cloud hay bare metal.
- Ubuntu 22.04 và 24.04 chưa được cài trên máy bare metal hay cloud.
- Debian **chưa kiểm thử**.
- ARM64 **chỉ giả lập** (qemu-user, không systemd). Phần cứng ARM64 thật **chưa kiểm thử**.

## Chưa kiểm thử hoặc chưa xác minh

- Cài đặt mới trên máy production (bootstrap và khởi động AGH): chưa kiểm thử trên máy production. Đã đạt integration test dưới WSL2.
- Ubuntu 22.04 và 24.04 trên bare metal hay image cloud: chưa kiểm thử. Chỉ đạt integration test dưới WSL2.
- `upgrade.sh` trên máy production: chưa kiểm thử trên máy production. Integration test (rollback khi upgrade lỗi và upgrade thành công) đã đạt dưới WSL2.
- `uninstall.sh` trên máy production: chưa kiểm thử trên máy production. Integration test đã đạt dưới WSL2.
- `migrate.sh --apply` trên máy production: chưa chạy. Integration test đã đạt trên fixture kiểu Phase 5 dưới WSL2.
- `cdn-bench.ps1` với PowerShell 7: chưa kiểm thử.
- Workflow GitHub Actions: **chưa từng chạy** (tài khoản báo `startup_failure`, chưa điều tra). Tùy chọn; không phải điều kiện phát hành. Local CI là cổng kiểm tra.
- Các bước publish, confirm và rollback của pipeline với script tham số hóa: bản cập nhật Phase 5 theo lịch lúc 05:31 UTC đã publish; làm mới native được xác nhận mà không khởi động lại. Đường rollback chỉ được kiểm tra trong integration test. Mã production vẫn là Phase 5 không đổi.
- Profile balanced và performance: đã định nghĩa giá trị, chưa đo riêng.
- Logic xác thực DNSSEC bên trong dnsproxy: chưa xác minh trong nghiên cứu.
- Transport DoQ: chưa đo. Benchmark chỉ đo khi đã cài `aioquic`.
- Điều khoản giấy phép của Tranco và Public Suffix List: không có trong các file nghiên cứu.

## Mâu thuẫn và khoảng trống đã biết

- **Giới hạn tốc độ**: nghiên cứu khuyến nghị 20 yêu cầu/giây; renderer đặt 60 (30 khi bị phơi bày) với nhóm IPv4 /32. Mã là hành vi thực tế.
- **Timer benchmark**: nghiên cứu khuyến nghị timer hằng tuần; không tồn tại trong `systemd/`.
- **Vòng đời nguồn**: chỉ một phần trạng thái được triển khai (xem [SOURCE_MANAGEMENT.md](SOURCE_MANAGEMENT.md)).
- **Ghim tải xuống**: tải URL trong `deduplicate.py` dùng `curl` sau `validate_url`; khám phá dùng `safefetch.fetch` có ghim IP.
- **Ngưỡng bộ nhớ cố định** trong `update-blocklists.sh` (335872 kB và 320000 kB), ngoài ngưỡng governor.
- **Tên nguồn 646** có dấu hai chấm cuối (`HaGeZi Pro++:`), báo cáo nguyên văn.
- **Phiên bản Python**: unit test được ghi nhận trên 3.8 và 3.15 (Windows). Integration run dùng Python 3.8.10 (Ubuntu 20.04), 3.10.12 (Ubuntu 22.04) và 3.12.3 (Ubuntu 24.04). Chưa có lần chạy unit test riêng trên 3.10 và 3.12.
- **Lỗi governor** thoát với mã riêng, không phải 75, nên hiện như lỗi unit.

## Giới hạn vận hành

- Một tác vụ nặng tại một thời điểm. Cập nhật dài làm trễ khám phá, chất lượng, lưu giữ và sao lưu.
- Health chỉ restart AGH với lỗi `process`, `dns-core` và `memory`, sau `IDE_HEALTH_FAILS` lần lỗi liên tiếp và trong giới hạn `IDE_HEALTH_MAX_RESTARTS` mỗi giờ. Các lớp khác không được sửa bằng restart. Master xấu vượt qua cổng nhưng hỏng ở health sẽ được quay lui, không bị chặn trước.
- qlog-intel chỉ đọc và chỉ đưa ra ứng viên; không sửa Master.
- Không có `config/psl.dat` thì phân tích query log dùng heuristic.
- Hard kill (SIGKILL hoặc mất điện) khi chuyển đổi, nâng cấp hoặc khôi phục để lại marker `current`. Chỉ lệnh `--rollback` tương ứng mới xóa được; không có gì tự động quay lui sau hard kill.
- Chất lượng khám phá phụ thuộc vào trạng thái và giấy phép của các repository upstream.
- Kết quả integration trên WSL2 dùng chung kernel và không gian mạng với máy chủ. Không coi đó là bằng chứng hành vi trên máy khác.
