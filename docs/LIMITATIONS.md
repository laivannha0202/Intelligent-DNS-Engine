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

## Security scope

- DoQ, DoH and DoT need the operator's own certificate. None is shipped.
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
- Ubuntu 22.04, Ubuntu 24.04, Debian and ARM64 are **not tested** (see [TESTING_GUIDE.md](TESTING_GUIDE.md)).

## Untested or unverified

These items have no test result in the project records:

| Item | Status |
|------|--------|
| Real fresh install end to end (bootstrap and AGH start) | Not tested |
| Ubuntu 22.04 and 24.04 install | Not tested on a host. CI job written, not run |
| Debian | Not tested |
| ARM64 | Not tested |
| `upgrade.sh` on a real host | Not tested |
| `uninstall.sh` on a real host | Not tested |
| `migrate.sh --apply` on a real host | Not tested |
| `cdn-bench.ps1` with PowerShell 7 | Not tested |
| CI (GitHub Actions) workflows | Written and pinned; **not run yet** |
| Publish, confirm and rollback steps of the update pipeline with the parameterised scripts | Not run (the production dry run stops before publishing); unchanged Phase 5 code |
| Balanced and performance profiles | Values defined; no separate measurements |
| DNSSEC validation logic inside dnsproxy | Unverified in research |
| Tranco and Public Suffix List licence terms | Not verified in research files (see THIRD_PARTY_LICENSES.md) |

## Known conflicts and gaps

- **Rate limit.** The research recommends 20 requests per second with IPv4 /24 grouping. The renderer sets `ratelimit` 60 (30 when exposed) with IPv4 /32. The code is the actual behaviour. See [PERFORMANCE_TUNING.md](PERFORMANCE_TUNING.md).
- **Benchmark timer.** The research recommends a weekly benchmark timer. None exists in `systemd/`.
- **Source lifecycle.** Only some states and transitions are implemented. Staging, Approved, Review and Restore as source states are not (see [SOURCE_MANAGEMENT.md](SOURCE_MANAGEMENT.md)).
- **Download pinning.** The URL download in `deduplicate.py` uses `curl` after `safefetch.validate_url`. The pinned fetch (`safefetch.fetch`) is used by discovery. See [SECURITY.md](../SECURITY.md).
- **Hard-coded memory thresholds.** `update-blocklists.sh` contains fixed `MemAvailable` values (335872 kB and 320000 kB) in addition to the governor thresholds.
- **Source name.** The `config/sources.json` entry for 646 is named `HaGeZi Pro++:` with a trailing colon. It is reported as-is.
- **Python version.** Unit tests pass on Python 3.8 (Ubuntu 20.04) and 3.15 (Windows). CI targets 3.8, 3.10 and 3.12. 3.10 and 3.12 are not recorded as run.
- **Governor errors.** A governor error exits with its own code, not 75, so it shows as a unit failure. This is intended but may look like a fault.

## Operational limits

- One heavy task at a time (all profiles). A long update delays discovery, quality, retention and backup.
- The health check restarts AGH after 3 consecutive failures. A bad Master that passes the gates but fails the health check is rolled back, not blocked in advance.
- The query-log intelligence is read-only and produces candidates only. It does not edit the Master.
- Without `config/psl.dat`, query-log analysis uses a heuristic for registrable domains.
- Discovery quality depends on the status of upstream repositories and their licences.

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

## Phạm vi bảo mật

- DoQ, DoH, DoT cần chứng chỉ của người vận hành. Không có chứng chỉ kèm theo.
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
- Ubuntu 22.04, 24.04, Debian và ARM64 **chưa được kiểm thử**.

## Chưa kiểm thử hoặc chưa xác minh

- Cài đặt mới đầu cuối trên máy thật (bootstrap và khởi động AGH): chưa kiểm thử.
- `upgrade.sh`, `uninstall.sh`, `migrate.sh --apply` trên máy thật: chưa kiểm thử.
- `cdn-bench.ps1` với PowerShell 7: chưa kiểm thử.
- Workflow CI trên GitHub Actions: đã viết và ghim phiên bản, **chưa chạy**.
- Các bước publish, confirm và rollback của pipeline với script tham số hóa: chưa chạy (dry run dừng trước khi publish); là mã Phase 5 không đổi.
- Profile balanced và performance: đã định nghĩa giá trị, chưa đo riêng.
- Logic xác thực DNSSEC bên trong dnsproxy: chưa xác minh trong nghiên cứu.
- Điều khoản giấy phép của Tranco và Public Suffix List: không có trong các file nghiên cứu.

## Mâu thuẫn và khoảng trống đã biết

- **Giới hạn tốc độ**: nghiên cứu khuyến nghị 20 yêu cầu/giây; renderer đặt 60 (30 khi bị phơi bày) với nhóm IPv4 /32. Mã là hành vi thực tế.
- **Timer benchmark**: nghiên cứu khuyến nghị timer hằng tuần; không tồn tại trong `systemd/`.
- **Vòng đời nguồn**: chỉ một phần trạng thái được triển khai (xem [SOURCE_MANAGEMENT.md](SOURCE_MANAGEMENT.md)).
- **Ghim tải xuống**: tải URL trong `deduplicate.py` dùng `curl` sau `validate_url`; khám phá dùng `safefetch.fetch` có ghim IP.
- **Ngưỡng bộ nhớ cố định** trong `update-blocklists.sh` (335872 kB và 320000 kB), ngoài ngưỡng governor.
- **Tên nguồn 646** có dấu hai chấm cuối (`HaGeZi Pro++:`), báo cáo nguyên văn.
- **Phiên bản Python**: test đạt trên 3.8 và 3.15 (Windows). CI nhắm 3.8, 3.10, 3.12; 3.10 và 3.12 chưa được ghi nhận là đã chạy.
- **Lỗi governor** thoát với mã riêng, không phải 75, nên hiện như lỗi unit.

## Giới hạn vận hành

- Một tác vụ nặng tại một thời điểm. Cập nhật dài làm trễ khám phá, chất lượng, lưu giữ và sao lưu.
- Health restart AGH sau 3 lần lỗi liên tiếp. Master xấu vượt qua cổng nhưng hỏng ở health sẽ được quay lui, không bị chặn trước.
- qlog-intel chỉ đọc và chỉ đưa ra ứng viên; không sửa Master.
- Không có `config/psl.dat` thì phân tích query log dùng heuristic.
