# Security policy

This document covers the threat model, the protections the code implements, how secrets are handled, the open-resolver policy, and how to report a vulnerability. It states known gaps.

## Threat model

| Asset | Threat | Main control |
|-------|--------|--------------|
| DNS service on the host | Open resolver abused for amplification or as a relay | Loopback listen by default; `--allow-client` required for any other address; `ratelimit` |
| Admin UI of AdGuard Home | Remote login, brute force | Bind `127.0.0.1:3000`; bcrypt; 5 attempts then 15-minute lock |
| Source downloads | SSRF to internal services, DNS rebinding, oversized or hostile content | `safefetch.py` (discovery); HTTPS only; size caps; see gap below for the update path |
| Published Master | Poisoned or broken blocklist breaks resolution | Gates (dedup, publish gate, semantic and daily gate); health confirmation; rollback |
| Backups | Leak of secrets; tampered archive restored | Directory mode 0700; `--secrets` opt-in; `verify-backup.sh` checksums, path-traversal refusal |
| Operator credentials | Disclosure | Mode 0600 file; secrets excluded from normal backups |
| Repository | Committed secrets or personal data | gitleaks and `tools/privacy_scan.py` in CI; placeholders only in docs |

The project is a self-managed service on one host. It is not a multi-tenant service and has no central component.

## Open-resolver policy

- The default listen address is `127.0.0.1`.
- `install.sh` refuses a non-loopback `--listen-ip` unless `--allow-client CIDR` is given. The renderer writes `dns.allowed_clients` from it.
- `ide doctor` prints a warning when the server listens on a non-loopback address with an empty allow-list.
- IDE does not configure a host firewall. Restrict access at the network level as well.
- `refuse_any` is true and `ratelimit` is set (60 per second per client group, or 30 when exposed). See the rate-limit note in [docs/PERFORMANCE_TUNING.md](docs/PERFORMANCE_TUNING.md): the code value differs from the research recommendation.

## Source download protections

### `engine/safefetch.py` (used by discovery)

`safefetch.fetch` applies these checks:

- HTTPS only, port 443 only.
- No credentials in the URL, no whitespace, no CR or LF.
- Every resolved address must be global unicast. Loopback, private, link-local, cloud metadata, multicast and IPv4-mapped IPv6 are refused.
- The connection is pinned to the address that was validated (no second DNS lookup).
- Redirects are validated again, at most 3.
- Response body size is capped.
- Content encoding is not accepted.

`safefetch.validate_url` applies the URL rules. Tests in `tests/test_safefetch.py` cover scheme, private and special IP literals, credentials, port, whitespace and CRLF, the `localhost` name, a public literal (accepted), and a redirect to a private address (blocked).

### Known gap: update path

`engine/deduplicate.py` calls `safefetch.validate_url()` for each source URL, but its download step runs `curl`. `curl` resolves the host itself, so the validated address is not pinned for the update downloads. The download keeps `--proto =https`, a time limit, a retry limit and `--max-filesize`.

This is a code-reading observation. It was not reproduced. Treat the update downloads as trusted only to the extent that the source list in `config/sources.json` is trusted. Fixing it means routing the update download through `safefetch.fetch`.

## Secrets handling

| Item | Location | Mode | Notes |
|------|----------|------|-------|
| Admin credentials | `/root/.ide-admin-credentials` | 0600 | Written by `install.sh`; contains `user=`, `password=`, `admin_ui=` |
| `IDE_NEXTDNS_ID` | `/etc/ide/ide.conf` | as set by the operator | `ide config show` prints `<set>`; `ide config get` prints `<redacted>` |
| Backup directory | `$IDE_BACKUP_DIR` (`/var/backups/ide`) | 0700 | Snapshots are root-only |
| `secrets-state.tar.gz` | backup, only with `ide backup --secrets` | as backup | Opt-in; contains the state that normal backups exclude |
| TLS key | operator path given to `--tls-key` | operator-controlled | IDE does not copy or ship a key |

Scripts run with `umask 077` where they write files (`update-blocklists.sh`, `deduplicate.py`).

Do not paste credentials, keys or the admin password into issues, logs or docs. If a secret is committed, rotate it first, then remove it from history.

## Installer integrity

- AdGuard Home is downloaded over HTTPS (`curl --proto '=https' --tlsv1.2`) from the version pinned in `installer/versions.env`, and verified against the vendor `checksums.txt`.
- The Tranco ranking and the Public Suffix List are downloaded by the installer. They are not redistributed in the repository.
- The installer records the undo stack and rolls back on failure.

## Relay module

The optional NextDNS relay sends YouTube and related queries to a NextDNS profile when `IDE_NEXTDNS_ID` is set. Operators should decide whether that is acceptable for their network. Terms-of-service implications are unverified.

## Reporting a vulnerability

The repository does not yet define a security contact address. Until the owner publishes one:

1. Do not open a public issue with exploit details, credentials or a reproduction that exposes a host.
2. Contact the maintainer through a private channel agreed with the owner.
3. Include the version (`cat /opt/intelligent-dns-engine/VERSION`), the profile, the affected script or endpoint, and the steps to reproduce. Use placeholders such as `203.0.113.10` and `example.com` for addresses and domains.

Expect a response to be best effort. No support or patch timeline is promised.

## Out of scope

- Denial of service from an operator who exposes the resolver without a firewall.
- Issues in upstream AdGuard Home, dnsproxy, blocklist providers or systemd. Report those upstream.
- Blocking of content that the operator chose to allow in `config/sources.json`.

---

## Tiếng Việt

# Chính sách bảo mật

Tài liệu này bao gồm mô hình mối đe dọa, các biện pháp bảo vệ mà mã thực hiện, cách xử lý bí mật, chính sách resolver mở, và cách báo cáo lỗ hổng. Các khoảng trống đã biết được nêu rõ.

## Mô hình mối đe dọa

| Tài sản | Mối đe dọa | Biện pháp chính |
|---------|------------|-----------------|
| Dịch vụ DNS trên máy | Resolver mở bị lạm dụng để khuếch đại hoặc làm relay | Mặc định lắng nghe loopback; cần `--allow-client` cho địa chỉ khác; `ratelimit` |
| Giao diện quản trị AGH | Đăng nhập từ xa, dò mật khẩu | Bind `127.0.0.1:3000`; bcrypt; 5 lần thử rồi khóa 15 phút |
| Tải nguồn | SSRF tới dịch vụ nội bộ, DNS rebinding, nội dung quá lớn hoặc độc hại | `safefetch.py` (khám phá); chỉ HTTPS; giới hạn kích thước; xem khoảng trống bên dưới cho đường cập nhật |
| Master đã xuất bản | Danh sách chặn bị nhiễm độc hoặc hỏng làm gãy phân giải | Các cổng kiểm tra; xác nhận sức khỏe; quay lui |
| Sao lưu | Lộ bí mật; khôi phục bản bị giả mạo | Thư mục mode 0700; `--secrets` là tùy chọn; `verify-backup.sh` kiểm tra checksum và chặn path traversal |
| Thông tin đăng nhập vận hành | Lộ | File mode 0600; sao lưu thường không chứa bí mật |
| Repository | Commit bí mật hoặc dữ liệu cá nhân | gitleaks và `tools/privacy_scan.py` trong CI; chỉ dùng placeholder trong tài liệu |

## Chính sách resolver mở

- Địa chỉ lắng nghe mặc định là `127.0.0.1`.
- `install.sh` từ chối `--listen-ip` không phải loopback nếu thiếu `--allow-client CIDR`.
- `ide doctor` cảnh báo khi lắng nghe địa chỉ không phải loopback với danh sách cho phép rỗng.
- IDE không cấu hình tường lửa máy chủ. Hãy hạn chế truy cập ở tầng mạng.
- `refuse_any` bật; `ratelimit` đặt theo renderer (xem khoảng trống về giới hạn tốc độ trong [docs/PERFORMANCE_TUNING.md](docs/PERFORMANCE_TUNING.md)).

## Biện pháp bảo vệ khi tải nguồn

### `engine/safefetch.py` (dùng cho khám phá)

- Chỉ HTTPS, chỉ cổng 443.
- Không có thông tin đăng nhập trong URL, không có khoảng trắng, CR hay LF.
- Mọi địa chỉ được phân giải phải là global unicast. Loopback, riêng tư, link-local, metadata đám mây, multicast và IPv4-mapped IPv6 bị từ chối.
- Kết nối được ghim vào địa chỉ đã kiểm tra (không tra DNS lần hai).
- Chuyển hướng được kiểm tra lại, tối đa 3 lần.
- Kích thước nội dung bị giới hạn; không chấp nhận content-encoding.

Test trong `tests/test_safefetch.py` bao phủ các trường hợp trên.

### Khoảng trống đã biết: đường cập nhật

`engine/deduplicate.py` gọi `safefetch.validate_url()` cho mỗi URL nhưng việc tải thực hiện bằng `curl`. `curl` tự phân giải tên máy, nên địa chỉ đã kiểm tra không được ghim cho các lần tải cập nhật. Đây là quan sát từ đọc mã, chưa được tái hiện. Coi các tải cập nhật là đáng tin chỉ trong phạm vi danh sách nguồn trong `config/sources.json` đáng tin. Cách sửa là chuyển tải cập nhật qua `safefetch.fetch`.

## Xử lý bí mật

- Thông tin đăng nhập quản trị: `/root/.ide-admin-credentials`, mode 0600.
- `IDE_NEXTDNS_ID`: `ide config show` in `<set>`, `ide config get` in `<redacted>`.
- Thư mục sao lưu: mode 0700. `secrets-state.tar.gz` chỉ có khi chạy `ide backup --secrets`.
- Khóa TLS: do người vận hành cung cấp; IDE không sao chép hay kèm theo.

Không dán thông tin đăng nhập, khóa hoặc mật khẩu quản trị vào issue, log hay tài liệu. Nếu bí mật bị commit, đổi bí mật trước rồi mới xóa khỏi lịch sử.

## Toàn vẹn trình cài đặt

- AdGuard Home được tải qua HTTPS từ phiên bản ghim trong `installer/versions.env`, và kiểm tra với `checksums.txt` của nhà cung cấp.
- Bảng xếp hạng Tranco và Public Suffix List do trình cài đặt tải; không được phân phối trong repository.

## Báo cáo lỗ hổng

Repository chưa định nghĩa địa chỉ liên hệ bảo mật. Cho tới khi chủ sở hữu công bố:

1. Không mở issue công khai có chi tiết khai thác, thông tin đăng nhập hay bước tái hiện làm lộ máy.
2. Liên hệ người bảo trì qua kênh riêng đã thống nhất với chủ sở hữu.
3. Kèm phiên bản, profile, script hoặc endpoint liên quan và các bước tái hiện. Dùng placeholder như `203.0.113.10` và `example.com`.

Phản hồi theo nỗ lực tốt nhất; không hứa thời gian vá lỗi.

## Ngoài phạm vi

- Từ chối dịch vụ do người vận hành phơi bày resolver mà không có tường lửa.
- Lỗi trong AdGuard Home, dnsproxy, nhà cung cấp danh sách chặn hoặc systemd: báo cáo cho dự án upstream.
