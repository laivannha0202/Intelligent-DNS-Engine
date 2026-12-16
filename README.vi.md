<p align="center"><img src="docs/assets/logo.svg" alt="Intelligent-DNS-Engine" width="760"></p>

<p align="center">
<img src="docs/assets/badge-version.svg" alt="version"> <img src="docs/assets/badge-status.svg" alt="status"> <img src="docs/assets/badge-adguardhome.svg" alt="AdGuard Home"> <img src="docs/assets/badge-localci.svg" alt="local CI"> <img src="docs/assets/badge-integration.svg" alt="integration"> <img src="docs/assets/badge-license.svg" alt="license">
</p>

<p align="center"><a href="README.md">English</a> | <b>Tiếng Việt</b></p>

**Intelligent-DNS-Engine** biến [AdGuard Home](https://github.com/AdguardTeam/AdGuardHome) thành một máy chủ DNS tự quản lý, chặn quảng cáo và trình theo dõi, chạy tốt trên VPS 1 GiB. Dự án tự xây dựng danh sách chặn từ các nguồn công khai, chỉ loại bỏ các luật thừa khi có thể chứng minh kết quả giống hệt, kiểm thử mọi bản build với engine AdGuard Home thật trước khi phát hành, nạp lại cấu hình mà không khởi động lại DNS, tự khôi phục về bản trước, tự sao lưu và cài đặt chỉ bằng một lệnh.

| | |
|---|---|
| **Phiên bản** | `1.0.0-rc.3` - **release candidate**, không phải bản ổn định |
| **AdGuard Home** | binary chính thức `v1.0.2`, được ghim trong `installer/versions.env`, tải qua HTTPS và xác minh với `checksums.txt` của nhà cung cấp |
| **Bản phát hành** | [v1.0.0-rc.3 pre-release](https://github.com/laivannha0202/Intelligent-DNS-Engine/releases/tag/v1.0.0-rc.3) (repository riêng tư: đăng nhập GitHub để mở) |
| **Kiến trúc** | `x86_64` đã kiểm thử; `arm64` chỉ được giả lập (xem [Kiểm thử](#15-kiểm-thử-và-xác-thực)) |
| **Hệ điều hành đã kiểm thử** | Ubuntu 20.04, 22.04, 24.04 (cài đặt đầy đủ dưới systemd). Debian, các bản phân phối khác: **chưa kiểm thử** |
| **Tài nguyên** | đã xác thực trên **2 vCPU / 952 MiB RAM**; trình cài đặt từ chối khi RAM dưới 700 MiB hoặc dung lượng trống dưới 3 GiB; RSS điển hình của AdGuard Home 175-183 MiB với Master 577k luật |
| **CI** | **local CI** không tốn chi phí (không dùng GitHub Actions). Kết quả gần nhất được ghi lại: xem [Kiểm thử](#15-kiểm-thử-và-xác-thực) |

---

## 1. Cài đặt nhanh

> Mọi nội dung dưới đây đã được kiểm tra với mã nguồn trong repository này. Hãy chạy trên **máy chủ** (Ubuntu có systemd). Thay các địa chỉ ví dụ (`203.0.113.10`, `198.51.100.0/24`, `dns.example.com`) bằng địa chỉ của bạn.

**1. Lấy mã nguồn tại thẻ phát hành** (repository là riêng tư: GitHub sẽ hỏi tên người dùng và một *token chỉ đọc dạng fine-grained*; không bao giờ đặt token vào URL):

```bash
git clone --branch v1.0.0-rc.5 --depth 1 https://github.com/laivannha0202/Intelligent-DNS-Engine.git
cd Intelligent-DNS-Engine
# or with a read-only deploy key:
# GIT_SSH_COMMAND='ssh -i ~/.ssh/ide_deploy -o IdentitiesOnly=yes' \
#   git clone --branch v1.0.0-rc.5 --depth 1 git@github.com:laivannha0202/Intelligent-DNS-Engine.git
```

**2. Kiểm tra những gì đã tải về:**

```bash
cat VERSION                       # 1.0.0-rc.5
git describe --tags --exact-match # v1.0.0-rc.3
```

*Tùy chọn - xác minh các gói phát hành đã công bố* (SHA-256 của mọi tệp phát hành; token được đọc từ biến môi trường, không bao giờ được in ra):

```bash
GITHUB_TOKEN=YOUR_READ_ONLY_TOKEN bash tools/fetch-release.sh v1.0.0-rc.3 /tmp/ide-release
```

**3. Chạy thử** (in ra kế hoạch, không thay đổi gì, không cần quyền root):

```bash
bash installer/install.sh --dry-run -y
```

**4. Cài đặt**

```bash
sudo bash installer/install.sh                 # guided: asks a few questions, shows the plan, asks to confirm
sudo bash installer/install.sh -y              # automatic: profile chosen from RAM, DNS for this machine only
```

Trình cài đặt phát hiện RAM/CPU/đĩa/cổng, chọn profile, tải và xác minh AdGuard Home, build và kiểm thử Master đầu tiên **trước khi** AdGuard Home khởi động, cài đặt các timer systemd, chạy kiểm tra sức khỏe và in ra những việc cần làm tiếp theo. Chạy lại cùng phiên bản sẽ không thay đổi gì; bất kỳ lỗi nào cũng sẽ hoàn tác việc cài đặt.

**Profile và tùy chọn**

```bash
sudo bash installer/install.sh -y --profile lite          # < 1.5 GiB RAM  (cache 32 MiB)
sudo bash installer/install.sh -y --profile balanced      # 1.5 - 4 GiB    (cache 64 MiB)
sudo bash installer/install.sh -y --profile performance   # > 4 GiB        (cache 128 MiB)
sudo bash installer/install.sh -y --vietnam               # add the Vietnam overlay (ABPVN list + Vietnamese-service exclusions)
```

**Phục vụ các thiết bị khác** (mạng gia đình/văn phòng, VPN). Mặc định **không có open resolver**: địa chỉ không phải loopback sẽ bị từ chối trừ khi bạn cũng liệt kê các mạng được phép truy vấn. Trình cài đặt không thay đổi tường lửa của bạn; hãy tự mở 53/tcp+udp chỉ cho các mạng đó.

```bash
sudo bash installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24 --allow-client 192.0.2.7
```

**DNS mã hóa (DoT, DoQ, DoH tùy chọn)** với *chứng chỉ riêng* của bạn cho một tên miền trỏ về máy chủ. DoT và DoQ lắng nghe ở cổng 853; thêm `--doh` để phục vụ DoH trên 443 (giao diện web quản trị dùng chung listener HTTPS đó, vì vậy hãy hạn chế cổng 443 trong tường lửa):

```bash
sudo bash installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24 \
  --tls-host dns.example.com \
  --tls-cert /etc/letsencrypt/live/dns.example.com/fullchain.pem \
  --tls-key  /etc/letsencrypt/live/dns.example.com/privkey.pem  [--doh]
```

**Mở giao diện quản trị** (chỉ lắng nghe ở `127.0.0.1:3000`; dùng đường hầm SSH từ máy tính của bạn):

```bash
ssh -L 3000:127.0.0.1:3000 YOUR_USER@YOUR_SERVER       # then browse http://127.0.0.1:3000
sudo cat /root/.ide-admin-credentials                  # random password; change it after the first login
```

**Kiểm tra DNS hoạt động** (trên máy chủ, hoặc từ một client được phép với `@203.0.113.10`):

```bash
sudo ide doctor
dig @127.0.0.1 example.com +short                      # a real address
dig @127.0.0.1 pagead2.googlesyndication.com +short    # 0.0.0.0  (blocked)
```

**Nâng cấp** (một giao dịch: sao lưu đã xác minh trước, không bao giờ khởi động lại AdGuard Home, mọi lỗi đều hoàn tác từng tệp, unit và trạng thái timer; sau khi bị kill cứng hãy chạy `sudo bash installer/upgrade.sh --rollback`):

```bash
git fetch --depth 1 origin tag NEW_TAG && git checkout NEW_TAG
sudo bash installer/upgrade.sh
```

**Di chuyển một cài đặt hiện có** (ví dụ bố cục Phase-5 dưới `/opt/adguard-optimization`; lệnh đầu tiên là chạy thử):

```bash
sudo bash installer/migrate.sh                         # plan only
sudo bash installer/migrate.sh --apply                 # one transaction: verified backup, staged files, journalled apply; any failure rolls everything back; AdGuard Home is not restarted
sudo bash installer/migrate.sh --rollback              # only after a hard kill (power loss, SIGKILL) left a journal
```

**Sao lưu và khôi phục** (các bản sao lưu nằm trong `/var/backups/ide` và là dữ liệu riêng tư; khôi phục là chạy thử trừ khi có `--apply`, và khôi phục vào `/` còn cần `--yes` hoặc gõ `restore`):

```bash
sudo ide backup                                        # recovery backup; --secrets = full private backup (TLS key, query log)
sudo ide verify-backup /var/backups/ide/ide-YYYYMMDDTHHMMSSZ
sudo ide restore /var/backups/ide/ide-YYYYMMDDTHHMMSSZ [--only engine|adguard|systemd|revisions|secrets] [--apply --yes]
```

Khôi phục thảm họa trên máy đã xóa sạch: `sudo bash installer/install.sh -y --skip-bootstrap`, rồi `sudo ide restore DIR --apply --yes`, rồi `sudo systemctl restart AdGuardHome` và `sudo ide doctor` (đúng chuỗi này được `tools/restore-test.sh` kiểm thử).

**Gỡ cài đặt** (mặc định giữ lại dữ liệu và AdGuard Home):

```bash
sudo bash installer/uninstall.sh                       # removes units and the `ide` command
sudo bash installer/uninstall.sh --purge --remove-agh  # also deletes engine data, configuration and AdGuard Home
sudo bash installer/install.sh --repair                # re-apply after a keep-data uninstall
```

Không bao giờ chạy script từ xa bằng cách pipe trực tiếp vào shell: hãy làm theo các bước ở trên.

---

## 2. Tính năng chính

| Lĩnh vực | Bạn nhận được gì |
|---|---|
| **Chặn quảng cáo / trình theo dõi** | 21 nguồn được chọn lọc (22 với overlay Việt Nam) gộp thành một Master duy nhất (~577k luật trên máy đã xác thực) với khử trùng lặp chính xác và ngữ nghĩa *có thể chứng minh*; exception, modifier, regex và `badfilter` không bao giờ bị động đến; kiểm tra CNAME gốc của AdGuard Home bao phủ các trình theo dõi bị che giấu |
| **DNS / CDN** | upstream của AdGuard Home với `load_balance`, cache lạc quan, DNSSEC, chuyển tiếp ECS (/24 của client, để CDN ánh xạ theo vị trí của client), DoT / DoQ / DoH với chứng chỉ riêng của bạn; công cụ benchmark cho UDP, TCP, DoT và DoH |
| **Tự động hóa** | timer: cập nhật Master 4 lần/ngày, kiểm tra sức khỏe mỗi 5 phút, phân tích query log hằng ngày, khám phá nguồn hằng tuần, kiểm tra sức khỏe nguồn hằng tuần, đánh giá chất lượng nguồn hằng tháng, lưu giữ hằng ngày, sao lưu hằng tuần, báo cáo sức khỏe hằng ngày |
| **An toàn** | mọi bản build phải qua các cổng publish, tương đương ngữ nghĩa (engine AdGuard Home thật), dương tính giả và tài nguyên; nạp lại native không cần khởi động lại; tự động khôi phục về Last Known Good; cài đặt, nâng cấp, di chuyển và khôi phục là **giao dịch có nhật ký và hoàn tác đầy đủ**; tải xuống chỉ kết nối tới địa chỉ đã xác thực (chống DNS rebinding, bỏ qua proxy, giới hạn kích thước/thời gian); nguồn lỗi tiếp tục phục vụ bản tốt gần nhất kèm backoff; AdGuard Home chỉ bị khởi động lại với những lỗi mà khởi động lại có thể khắc phục, có cầu dao ngắt |
| **Tài nguyên thấp** | không có daemon thường trú bổ sung (chỉ timer systemd oneshot); resource governor hoãn các tác vụ nền khi áp lực về bộ nhớ/tải/swap/đĩa; một tác vụ nặng tại một thời điểm; giới hạn CPU/RAM cho từng tác vụ; dung lượng đĩa cho staging/log/sao lưu được giới hạn |
| **Quản lý** | một CLI, `ide`; sao lưu/khôi phục/xác minh; phát hiện drift; vòng đời nguồn (cách ly, xem xét, khôi phục, xóa) |
| **Di động** | một trình cài đặt cho Ubuntu 20.04/22.04/24.04 x86_64 với các profile Lite / Balanced / Performance và overlay Việt Nam |

## 3. Kiến trúc

Các thành phần kết hợp với nhau như thế nào - và phần nào là AdGuard Home, phần nào là dự án này:

| Tầng | Được cung cấp bởi |
|---|---|
| **Lõi DNS AdGuard Home** (resolver, cache, DoH/DoT/DoQ, so khớp luật, giao diện web) | **binary AdGuard Home chính thức**, không chỉnh sửa và được ghim phiên bản; dự án này không fork hay build lại |
| **Pipeline lọc** (tải, khử trùng lặp, cổng kiểm soát, publish, xác nhận, khôi phục) | Intelligent-DNS-Engine (`engine/`) |
| **Global Source Discovery**, **Semantic Deduplication**, **Query Log Intelligence** | Intelligent-DNS-Engine |
| **Resource Governor**, **Automatic Recovery**, **Automatic Management** (timer, lưu giữ, sao lưu, drift, báo cáo sức khỏe) | Intelligent-DNS-Engine |
| **Trình cài đặt di động** và CLI `ide` | Intelligent-DNS-Engine (`installer/`, `engine/ide`) |

```mermaid
flowchart LR
  subgraph Sources["Nguồn công khai"]
    S1["21 danh sách chặn<br/>config/sources.json"]
    S2["Khám phá: GitHub / GitLab / Codeberg"]
  end
  subgraph Pipeline["Pipeline lọc (timer, mỗi lần một tác vụ)"]
    G0["Governor + khóa<br/>ide-run.sh"] --> D1["Tải có điều kiện<br/>safefetch (chống SSRF)"]
    D1 --> D2["Khử trùng lặp chính xác + ngữ nghĩa"]
    D2 --> D3["Cổng: publish, tương đương ngữ nghĩa,<br/>dương tính giả, tài nguyên"]
    D3 --> D4["Publish tệp + pending"]
  end
  S1 --> D1
  S2 -. "thăng hạng tối đa 1 mỗi lần chạy" .-> S1
  D4 --> AGH
  subgraph AGH["AdGuard Home (binary chính thức)"]
    A1["DNS 53 / DoT / DoQ / DoH"] --- A2["Cache + upstream + Master"]
  end
  H["Timer kiểm tra sức khỏe (5 phút)"] -->|"xác nhận hoặc từ chối"| D4
  H -. "từ chối: khôi phục Last Known Good" .-> A2
  Q["Query-log intelligence<br/>(chỉ đọc)"] --> A2
  B["Sao lưu / lưu giữ / drift / báo cáo"] --- Pipeline
  C["Client"] --> A1
```

```mermaid
flowchart TD
  T["timer systemd"] --> R["ide-run.sh"]
  R --> GV{"Resource governor<br/>RAM, PSI, tải, steal, swap, đĩa"}
  GV -- "tài nguyên thấp" --> DEF["exit 75: hoãn sang lần kích hoạt tiếp theo"]
  GV -- ok --> L{"update.lock đang rảnh?"}
  L -- bận --> DEF
  L -- yes --> TASK["tác vụ (nice, ionice, giới hạn CPU/RAM)"]
  HC["kiểm tra sức khỏe"] -. "khóa riêng, không bao giờ bị chặn" .-> AGH2["AdGuard Home"]
```

## 4. Công nghệ

AdGuard Home (chính thức, được ghim phiên bản) | Python 3 standard library + PyYAML | bash | timer systemd và giới hạn cgroup | curl, dig, openssl | Xếp hạng Tranco và Public Suffix List (tải khi cài đặt, không phân phối lại). Không dùng Docker, cơ sở dữ liệu, Redis, bộ giám sát hay mô hình ML thường trú.

## 5. Yêu cầu hệ thống

| | Tối thiểu | Đã xác thực |
|---|---|---|
| CPU | 1 vCPU | 2 vCPU (AMD EPYC) |
| RAM | 700 MiB (trình cài đặt chặn dưới mức này) | 952 MiB, RAM khả dụng khi nhàn rỗi 414-444 MiB |
| Đĩa | 3 GiB trống (trình cài đặt chặn dưới mức này) | 45 GB, đã dùng 12 % |
| HĐH | Linux có systemd, Python >= 3.8 | Ubuntu 20.04 / 22.04 / 24.04 x86_64 |
| Mạng | HTTPS đi ra (nguồn, tải AdGuard Home); cổng 53 trống trên địa chỉ lắng nghe | - |
Ubuntu 20.04 đã hết thời gian hỗ trợ tiêu chuẩn: vẫn hoạt động, nhưng với máy chủ Internet mới hãy chọn 22.04 hoặc 24.04.

## 6. Các profile cài đặt

| Profile | RAM | Cache AdGuard | Giới hạn tác vụ nền (update) | Ghi chú |
|---|---|---|---|---|
| `lite` | < 1.5 GiB | 32 MiB | 312 MiB / 45 % CPU | lớp máy đã xác thực |
| `balanced` | 1.5 - 4 GiB | 64 MiB | 512 MiB / 60 % CPU | giá trị ngoại suy, không đo riêng |
| `performance` | > 4 GiB | 128 MiB | 1 GiB / 100 % CPU | giá trị ngoại suy, không đo riêng |
| `--vietnam` | overlay | - | - | thêm danh sách ABPVN của Việt Nam và các ngoại lệ không bao giờ tự động chặn cho dịch vụ Việt Nam; kết hợp với bất kỳ profile nào |
Các profile là tệp thuần trong `profiles/`; giá trị của máy chủ nằm trong `/etc/ide/ide.conf`.

## 7. Benchmark hiệu năng

Đo từ một client Windows ở Việt Nam tới một resolver trên VPS ở Tokyo (3 vòng, 70 hostname, `performance/dns_transport_bench.py`). Median / P95 tính bằng ms; tỷ lệ lỗi <= 0.5 %. **Một client, một mạng: chỉ mang tính tham khảo, không phải xếp hạng.**

| Resolver / giao thức | ấm, kết nối mới | ấm, tái sử dụng kết nối | nguội (NXDOMAIN duy nhất) |
|---|---|---|---|
| Máy chủ này, UDP | 83 / 120 | - | 148 / 183 |
| Máy chủ này, TCP | 85 / 126 | 78 / 110 | 148 / 178 |
| Máy chủ này, DoT | 205 / 259 | 80 / 110 | 271 / 304 |
| Máy chủ này, DoH (HTTP/1.1) | 83 / 118 | 80 / 112 | 147 / 207 |
| Google 8.8.8.8 (UDP / DoT / DoH) | 36 / 76 / 42 | - / 30 / 44 | 33 / 84 / 40 |
| Cloudflare 1.1.1.1 (UDP / DoT / DoH) | 33 / 111 / 33 | - / 29 / 32 | 37 / 118 / 37 |

- Khoảng 80 ms là độ trễ khứ hồi VN-Tokyo, không phải chi phí của engine (median cache ấm trên chính máy chủ dưới 0.5 ms). Tái sử dụng kết nối giúp DoT/DoH nhanh ngang UDP.
- ECS được chuyển tiếp: upstream thấy /24 của chính client, nên câu trả lời CDN được ánh xạ theo vị trí client.
- Chất lượng câu trả lời CDN (kết nối TCP tới địa chỉ được trả về, 70 host): VPS 57.5 ms so với 44-46 ms qua các đường khác; bằng hoặc tốt hơn với Google, Meta và các dịch vụ Việt Nam, kém hơn với Apple, Microsoft, streaming và game. Chỉ mang tính gợi ý (2 vòng); không có gì được thay đổi vì kết quả này.
- Chưa đo: DoQ, HTTP/2 và HTTP/3 (không có stack QUIC trong standard library), các client và mạng khác.
**Số đo rc.3 (2026-12-16, VPS Tokyo và cùng client):**
- Upstream từ VPS, 300 tên miền đuôi dài: median Google 15,7 ms, Cloudflare 16,6 ms, Quad9 82,9 ms qua UDP thường (P95 307 / 766 / 502 ms); qua DoT: Google 15,9, Cloudflare 10,7, Quad9 12,8 ms, còn Cloudflare Gateway riêng là 16,9 ms, có 4 chặn nhầm trên 700 host hợp lệ và ánh xạ CDN kém hơn 2,4 lần. Google vẫn là mặc định; không đổi fallback.
- ECS: khi chuyển tiếp /24 của client, địa chỉ CDN gần hơn: median TCP connect 66,4 -> 44,2 ms trên 70 host (Meta 68,6 -> 25,6, ByteDance 68,9 -> 27,4). Apple, Microsoft, game và streaming trả về cùng địa chỉ dù có ECS hay không (~57-69 ms): DNS không cải thiện được từ Tokyo.
- Cache: 12.038 tên riêng biệt trong 21,7 giờ; cache 10.000 mục đã đạt trần 90,5 %, tỷ lệ hit thực tế là 75,6 %. Không khuyến nghị đổi cache.
- Dựng lại toàn bộ Master dưới giới hạn production (MemoryMax 312 MiB, CPU 45 %): đỉnh 250 MiB, 3 phút 26 giây, DNS vẫn trả lời với median 0,54 ms (0 lỗi trong 1.027 lần thăm dò) - trên máy thử 12 nhân nên thời gian chỉ mang tính tham khảo.
Chi tiết và phương pháp: [FINAL_PERFORMANCE_REPORT](docs/reports/FINAL_PERFORMANCE_REPORT.md), [PERFORMANCE_TUNING](docs/PERFORMANCE_TUNING.md).

## 8. Chặn quảng cáo nâng cao

- **Thiết kế phạm vi bao phủ:** quảng cáo banner/hiển thị/mobile/trong ứng dụng, trình theo dõi, telemetry, nguồn malware/phishing, danh sách thiết bị (Smart-TV, push), danh sách pop-up, tên miền bypass DNS mã hóa, danh sách tiếng Việt, cùng các luật *plain-host* đã chuyển đổi từ EasyList/EasyPrivacy/AdGuard/uBlock.
- **Che giấu CNAME:** AdGuard Home kiểm tra mọi đích CNAME một cách native. Đo trên một log truy vấn thật gồm 130.917 truy vấn: 99 trên 100 tên có đích CNAME bị chặn đã bị chặn sẵn trực tiếp.
- **Query Log Intelligence v2** (chỉ đọc): phân loại các tên không bị chặn thành critical / legitimate / confirmed / suspicious / unknown dựa trên các tín hiệu độc lập (CNAME tới họ bị chặn hoặc trình theo dõi, đồng thuận nhiều danh sách, anh em của một họ trình theo dõi, mẫu subdomain xoay vòng, lịch sử lần đầu xuất hiện). Tần suất hoặc từ khóa không bao giờ là tín hiệu. **Nó không bao giờ tự thay đổi Master.**
- **Đánh giá nguồn:** 11 danh sách ứng viên được đo với Master đang chạy và lưu lượng thật; không danh sách nào được thêm (không có giá trị biên, hoặc xung đột với ngân hàng/CDN/ứng dụng). Phương pháp: `tools/evaluate_sources.py`.
- **Giới hạn thực tế:** DNS không thể loại bỏ quảng cáo cosmetic, scriptlet, dựa trên đường dẫn, first-party hoặc video chèn trong luồng (chèn phía máy chủ), cũng như các lớp phủ chống adblock. Không có giải mã TLS và không có CA nào được cài đặt. Việc loại bỏ quảng cáo trên thiết bị thật **chưa được đo** (bộ công cụ: [`tests/DEVICE_TEST_KIT.md`](tests/DEVICE_TEST_KIT.md)).
- YouTube/Reddit: có một module relay NextDNS tùy chọn (`--nextdns-id`); không đưa ra tuyên bố về việc chặn hoàn toàn.

## 9. Cập nhật tự động

| Timer | Khi nào | Thực hiện |
|---|---|---|
| `ide-master-update` | 05, 11, 17, 23 h UTC (+ độ trễ ngẫu nhiên) | tải có điều kiện, khử trùng lặp, cổng kiểm soát, publish; AdGuard Home nạp lại native |
| `ide-health` | mỗi 5 phút | healthcheck; xác nhận hoặc từ chối Master đang pending; khởi động lại AdGuard Home chỉ sau 3 lần thất bại liên tiếp |
| `ide-qlog-intel`, `ide-report` | hằng ngày | phân tích chỉ đọc, báo cáo sức khỏe |
| `ide-discover` / `ide-source-watch` | hằng tuần | tìm nguồn ứng viên (thăng hạng tối đa 1 mỗi lần chạy, vẫn qua cổng kiểm soát) / theo dõi nguồn |
| `ide-quality` | hằng tháng | chấm điểm nguồn, loại bỏ các nguồn đã chứng minh là thừa |
| `ide-retention` / `ide-backup` | hằng ngày / hằng tuần | giới hạn dung lượng đĩa / sao lưu cấu hình |
Tất cả đều dùng `Persistent=true` với độ trễ ngẫu nhiên và một khóa dùng chung, nên việc khởi động lại máy không làm chạy mọi thứ cùng lúc.

## 10. Lệnh quản trị

| Lệnh | Mục đích |
|---|---|
| `sudo ide status` / `sudo ide doctor` / `ide health` / `ide report` | trạng thái, chẩn đoán đầy đủ, kiểm tra DNS, báo cáo sức khỏe |
| `sudo ide update` | build, kiểm thử và publish Master ngay bây giờ |
| `sudo ide discover` / `ide quality` / `ide qlog` | khám phá nguồn, xem xét chất lượng, ứng viên từ query log |
| `sudo ide source list\|quarantine\|review\|restore\|remove` | vòng đời nguồn |
| `sudo ide backup` / `ide verify-backup DIR` / `ide restore DIR` | sao lưu, xác minh, khôi phục |
| `sudo ide rollback` | publish lại Master trước đó qua đường an toàn thông thường |
| `ide drift [--accept]` / `ide retention [--apply]` | drift cấu hình, lưu giữ dung lượng đĩa |
| `ide config show` / `ide logs` / `ide benchmark` / `ide version` | cấu hình (ẩn bí mật), nhật ký journal, benchmark, phiên bản |

## 11. Cấu hình

Các giá trị của máy chủ nằm trong `/etc/ide/ide.conf` (do trình cài đặt ghi, mode 0640): `IDE_HOME`, `AGH_DIR`, `IDE_DNS_ADDR`, `IDE_IFACE`, `IDE_TLS_HOST`, `IDE_DOH`, `IDE_NEXTDNS_ID`, `IDE_BACKUP_DIR` và các giới hạn của profile. Nguồn: `config/sources.json`, tuổi làm mới cho từng nguồn: `config/policy.json`, luật chặn riêng của bạn: `config/custom-block.txt` (cần có bằng chứng), ngoại lệ: `config/p3-exclude.txt`. Tham khảo đầy đủ: [CONFIGURATION](docs/CONFIGURATION.md).

## 12. Nâng cấp và di chuyển

Xem các lệnh ở trên và [MIGRATION_GUIDE](docs/MIGRATION_GUIDE.md). Nâng cấp không bao giờ khởi động lại AdGuard Home; việc di chuyển một máy Phase-5 hiện có mới chỉ **chạy thử** trên máy production (đường `--apply` đã được kiểm thử tích hợp trên một fixture).

## 13. Sao lưu và khôi phục

[BACKUP_RESTORE](docs/BACKUP_RESTORE.md): bản sao lưu nhất quán, có checksum, có lưu giữ; xác minh từ chối việc bị sửa đổi và các đường dẫn archive không an toàn; khôi phục là chạy thử trừ khi có `--apply`, giải nén vào thư mục tạm, kiểm tra hợp lệ, sao lưu trước khi khôi phục, ghi nhật ký từng tệp và hoàn tác nếu lỗi; `--root DIR` khôi phục vào một thư mục cách ly.

## 14. Xử lý sự cố

[TROUBLESHOOTING](docs/TROUBLESHOOTING.md). Các bước đầu tiên: `sudo ide doctor`, `ide status`, `ide logs`, `sudo ide report`. Mã thoát 75 từ một timer nghĩa là "đã hoãn vì tài nguyên thấp hoặc tác vụ khác đang giữ khóa" - không phải lỗi.

## 15. Kiểm thử và xác thực

Cổng chất lượng: **local CI** (`tools/local-ci.sh`, `tools/local-ci.ps1`) cùng với **kiểm thử tích hợp cài đặt thật** (`tools/integration-test.sh`). Không sử dụng GitHub Actions và các workflow của nó (`.github/workflows/`) là tệp tùy chọn chưa bao giờ chạy.

| Kiểm tra | Kết quả |
|---|---|
| **CI cục bộ nghiêm ngặt** tại commit sản phẩm `ed12220` (12 bước: biên dịch, 54 unit test, kiểm tra cấu hình/YAML, actionlint, cú pháp shell, shellcheck, 32 kiểm tra sandbox, 19+ test trình cài đặt, kiểm tra giấy phép, quét bí mật/riêng tư/denylist, xác minh bản phát hành) | Ubuntu **20.04 (hệ điều hành production) 12/12**; Ubuntu 22.04 và 24.04 12/12 (ở commit liền trước, mã sản phẩm chỉ khác quy tắc watchdog của `ide doctor`); Windows PowerShell 5.1 **8/8** |
| **Integration test, Ubuntu 20.04** (cài thật trên máy systemd dùng một lần: cài đặt, DNS/chặn, sao lưu, cập nhật, lỗi nguồn được cố ý gây ra, rollback, nâng cấp, khôi phục, migration, gỡ/sửa/purge, DNS mã hóa) | chạy đầy đủ **77/80**; 3 lỗi là các kiểm tra fetch-state mới, vốn giả định sai rằng các danh sách upstream không đổi trong một giờ (đã sửa test, xem báo cáo). Sau khi sửa, các khối liên quan được chạy lại trên mã cuối: fetch-state 5/5, **upgrade 20/20, sao lưu/khôi phục + khôi phục thảm họa 42/42, migration giao dịch 23/23** (gây lỗi ở mọi giai đoạn, SIGKILL + `--rollback`) |
| **Tương thích Ubuntu 22.04 và 24.04** | cài mới + DNS + `ide doctor`, upgrade 20/20, khôi phục + khôi phục thảm họa 42/42 trên cả hai (24.04 trên mã cuối; 22.04 trước thay đổi doctor); integration đầy đủ của rc.2 (85/85 trên 20.04/22.04/24.04) được giữ cho phần không đổi |
| **Hồi quy tài nguyên** (dựng lại toàn bộ Master dưới giới hạn cgroup của production, Ubuntu 22.04 trên máy 32 GiB) | hoàn tất, đỉnh 250 MiB trên giới hạn 312 MiB, 3 phút 26 giây; DNS vẫn trả lời (1.027 lần thăm dò, 0 lỗi) |
| **Build tái lập** | bản lưu trữ phát hành được build từ commit đã gắn tag trên một máy khác (xem báo cáo phát hành) |
| **Máy production** | đã migrate từ Phase 5 lên `1.0.0-rc.5` ngày 2026-12-16 (không restart AdGuard Home); đang nghiệm thu, các tác vụ định kỳ chưa được quan sát đủ |
| **ARM64** | ở rc.1 chỉ giả lập: không phải test phần cứng; Debian, cloud image, PowerShell 7 và client DoQ chưa được kiểm thử |

Nhật ký, phiên bản công cụ và commit SHA: [`docs/reports/ci-evidence/`](docs/reports/ci-evidence) và [FINAL_LOCAL_CI_REPORT](docs/reports/FINAL_LOCAL_CI_REPORT.md). Các máy tích hợp là các distribution WSL2 có systemd (dùng chung kernel máy chủ, 32 GiB RAM): chúng chứng minh hành vi của trình cài đặt/engine theo từng bản Ubuntu, không phải hành vi với 1 GiB RAM. **Chưa kiểm thử:** Debian, phần cứng ARM64, cloud image, PowerShell 7, client DoQ, việc loại bỏ quảng cáo ở cấp thiết bị.


## 16. Giới hạn

- Chỉ ở tầng DNS: không chặn quảng cáo cosmetic/scriptlet/đường dẫn/first-party/trong luồng; không giải mã TLS; không có open proxy.
- DNS mã hóa cần chứng chỉ riêng của bạn (không có chứng chỉ nào được đính kèm). Trình cài đặt không đụng tới tường lửa. DoQ được AdGuard Home cấu hình trên UDP 853 nhưng chưa có kiểm thử client ở đây.
- `--doh` làm cho giao diện web quản trị có thể truy cập trên cùng địa chỉ HTTPS: hãy hạn chế cổng 443.
- Production **chưa** được di chuyển sang bản phát hành này; máy production Phase 5 không thay đổi. Giao dịch bị SIGKILL cần `--rollback` thủ công (nhật ký sẽ hướng dẫn).
- ECS chuyển tiếp /24 của client tới upstream (đây là điều làm địa chỉ CDN gần hơn); chỉ tắt nếu bạn ưu tiên quyền riêng tư hơn tốc độ.
- Release candidate: các timer hằng tuần/hằng tháng (khám phá, đánh giá chất lượng, theo dõi nguồn) chưa được quan sát chạy theo lịch riêng.
- Danh sách đầy đủ: [LIMITATIONS](docs/LIMITATIONS.md).

## 17. Giấy phép và ghi công bên thứ ba

Chưa chọn giấy phép cho dự án: mọi quyền được bảo lưu bởi chủ repository ([LICENSE.md](LICENSE.md)). AdGuard Home là GPL-3.0 và được tải xuống, không phân phối lại; danh sách chặn Master đã biên dịch **không** được phân phối lại (mỗi máy tự build). Các danh sách nguồn, registry, xếp hạng Tranco và Public Suffix List giữ nguyên điều khoản riêng của chúng: [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES.md). Ghi chú nghiên cứu: [research/](research).

## Tài liệu

[Quick start](docs/QUICK_START.md) | [Installation guide](docs/INSTALLATION_GUIDE.md) | [Architecture](docs/ARCHITECTURE.md) | [Configuration](docs/CONFIGURATION.md) | [Performance tuning](docs/PERFORMANCE_TUNING.md) | [Source management](docs/SOURCE_MANAGEMENT.md) | [Deduplication](docs/DEDUPLICATION.md) | [Backup & restore](docs/BACKUP_RESTORE.md) | [Migration](docs/MIGRATION_GUIDE.md) | [Troubleshooting](docs/TROUBLESHOOTING.md) | [Testing guide](docs/TESTING_GUIDE.md) | [Limitations](docs/LIMITATIONS.md) | [Security](SECURITY.md) | [Contributing](CONTRIBUTING.md) | [Reports](docs/reports)
