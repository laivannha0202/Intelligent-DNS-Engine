<p align="center"><img src="docs/assets/logo.svg" alt="Intelligent-DNS-Engine" width="760"></p>

<p align="center">
<img src="docs/assets/badge-version.svg" alt="version"> <img src="docs/assets/badge-status.svg" alt="status"> <img src="docs/assets/badge-adguardhome.svg" alt="AdGuard Home"> <img src="docs/assets/badge-license.svg" alt="license">
</p>

<p align="center">
<b>DNS tự host, chặn quảng cáo và trình theo dõi, chạy trên VPS nhỏ.</b><br>
Tự dựng danh sách chặn, kiểm thử trước khi phát hành và tự khôi phục khi lỗi.
</p>

<p align="center"><a href="README.md">English</a> | <b>Tiếng Việt</b></p>

<p align="center">
<a href="#tính-năng">Tính năng</a> · <a href="#cài-đặt-nhanh">Cài đặt nhanh</a> · <a href="#sử-dụng">Sử dụng</a> · <a href="#cách-hoạt-động">Cách hoạt động</a> · <a href="#yêu-cầu">Yêu cầu</a> · <a href="#hiệu-năng">Hiệu năng</a> · <a href="#tài-liệu">Tài liệu</a>
</p>

---

Intelligent-DNS-Engine quản lý một bản [AdGuard Home](https://github.com/AdguardTeam/AdGuardHome) chính thức, không sửa đổi, và bổ sung quy trình lọc, các bước kiểm tra an toàn, tự động hóa và trình cài đặt.

> [!NOTE]
> `1.0.0-rc.10` là bản **release candidate**, chưa phải bản ổn định. Đọc [giới hạn](#giới-hạn) trước khi phụ thuộc vào nó.

## Tính năng

- **Chặn lọc.** 21 nguồn chọn lọc (22 khi bật lớp Việt Nam) cho quảng cáo, trình theo dõi, telemetry, mã độc và lừa đảo, gộp thành một danh sách khoảng 577 nghìn luật.
- **Khử trùng lặp an toàn.** Chỉ loại luật khi chứng minh được kết quả giống hệt. Không động tới luật ngoại lệ, modifier, regex và `badfilter`.
- **Phát hành có cổng kiểm tra.** Mỗi bản build được thử với engine AdGuard Home thật, rồi nạp lại mà không khởi động lại DNS. Lỗi thì giữ bản tốt gần nhất.
- **Tự động.** Timer systemd cập nhật danh sách 4 lần mỗi ngày, kiểm tra sức khỏe mỗi 5 phút, lo sao lưu, dọn dẹp và rà soát nguồn.
- **DNS mã hóa.** DoT, DoQ và tùy chọn DoH bằng chứng chỉ của bạn.
- **Nhẹ.** Không Docker, không cơ sở dữ liệu, không thêm daemon thường trú. Đã xác thực trên 2 vCPU, 952 MiB RAM.
- **Thao tác an toàn.** Cài đặt, nâng cấp, di chuyển và khôi phục đều tự hoàn tác khi lỗi.

## Cài đặt nhanh

Cần máy chủ Linux dùng systemd (khuyên dùng Ubuntu 22.04 hoặc 24.04), tối thiểu 700 MiB RAM và 3 GiB đĩa trống.

```bash
git clone --branch v1.0.0-rc.10 --depth 1 https://github.com/laivannha0202/Intelligent-DNS-Engine.git
cd Intelligent-DNS-Engine
bash installer/install.sh --dry-run -y    # in kế hoạch, không thay đổi gì
sudo bash installer/install.sh            # cài đặt có hướng dẫn
```

Kiểm tra:

```bash
sudo ide doctor
dig @127.0.0.1 example.com +short                      # một địa chỉ thật
dig @127.0.0.1 pagead2.googlesyndication.com +short    # 0.0.0.0 (đã chặn)
```

## Sử dụng

### Phục vụ thiết bị khác

Mặc định chỉ chính máy chủ truy vấn được. Địa chỉ công khai bị từ chối nếu bạn không khai báo mạng client. Trình cài đặt không sửa tường lửa.

```bash
sudo bash installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

### DNS mã hóa

DoT và DoQ dùng cổng 853. `--doh` phục vụ thêm DoH trên cổng 443, dùng chung listener với giao diện quản trị, nên hãy giới hạn cổng này bằng tường lửa.

```bash
sudo bash installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24 \
  --tls-host dns.example.com \
  --tls-cert /etc/letsencrypt/live/dns.example.com/fullchain.pem \
  --tls-key  /etc/letsencrypt/live/dns.example.com/privkey.pem --doh
```

### Giao diện quản trị

Chỉ lắng nghe ở `127.0.0.1:3000`. Mở đường hầm SSH, truy cập `http://127.0.0.1:3000`, rồi đổi mật khẩu được sinh sẵn sau lần đăng nhập đầu.

```bash
ssh -L 3000:127.0.0.1:3000 YOUR_USER@YOUR_SERVER
sudo cat /root/.ide-admin-credentials    # chạy trên máy chủ
```

### Lệnh quản lý

| Lệnh | Công dụng |
|---|---|
| `sudo ide status` · `sudo ide doctor` · `ide health` · `ide report` | Trạng thái, chẩn đoán, kiểm tra DNS, báo cáo |
| `sudo ide update` | Build, kiểm thử và phát hành danh sách ngay |
| `sudo ide rollback` | Phát hành lại danh sách trước |
| `sudo ide source list\|quarantine\|review\|restore\|remove` | Quản lý nguồn |
| `sudo ide backup` · `ide verify-backup DIR` · `ide restore DIR` | Sao lưu và khôi phục |
| `ide drift` · `ide config show` · `ide logs` · `ide benchmark` | Sai lệch cấu hình, cấu hình, nhật ký, đo hiệu năng |

### Nâng cấp và gỡ cài đặt

```bash
git fetch --depth 1 origin tag NEW_TAG && git checkout NEW_TAG
sudo bash installer/upgrade.sh      # sao lưu trước, lỗi thì hoàn tác

sudo bash installer/uninstall.sh    # giữ dữ liệu và AdGuard Home
```

Với hệ thống đã cài từ trước, xem [hướng dẫn di chuyển](docs/MIGRATION_GUIDE.md).

### Cấu hình

Thiết lập của máy nằm ở `/etc/ide/ide.conf`. Trình cài đặt chọn profile theo RAM: `lite` (dưới 1,5 GiB), `balanced` (1,5 đến 4 GiB) hoặc `performance` (trên 4 GiB). Chỉ `lite` đã được đo. Thêm `--vietnam` để có danh sách và ngoại lệ cho Việt Nam.

Đặt `IDE_AUTO_RECOVERY=1` để các lần cập nhật theo lịch cách ly luật mới không tương thích thay vì từ chối cả nguồn. Xem [quản lý nguồn](docs/SOURCE_MANAGEMENT.md). Toàn bộ thiết lập có trong [cấu hình](docs/CONFIGURATION.md).

## Cách hoạt động

```mermaid
flowchart LR
  S["Danh sách công khai"] --> D["Tải an toàn"]
  D --> U["Khử trùng lặp"]
  U --> G{"Cổng kiểm tra:<br/>tương đương, chặn nhầm,<br/>tài nguyên"}
  G -- đạt --> A["AdGuard Home<br/>DNS / DoT / DoQ / DoH"]
  G -- lỗi --> K["Giữ bản tốt gần nhất"]
  H["Kiểm tra sức khỏe"] -. "hoàn tác khi lỗi" .-> A
  C["Client"] --> A
```

Mỗi máy tự tải nguồn và dựng danh sách của mình. Bộ điều phối tài nguyên hoãn tác vụ nền khi RAM, tải, swap hoặc đĩa căng. Chi tiết: [kiến trúc](docs/ARCHITECTURE.md) và [khử trùng lặp](docs/DEDUPLICATION.md).

## Yêu cầu

| | Tối thiểu | Đã xác thực |
|---|---|---|
| CPU | 1 vCPU | 2 vCPU |
| RAM | 700 MiB | 952 MiB |
| Đĩa | 3 GiB trống | 45 GB |
| Hệ điều hành | Linux dùng systemd, Python 3.8+ | Ubuntu 20.04, 22.04, 24.04 trên x86_64 |
| Mạng | HTTPS ra ngoài, cổng 53 trống | |

Ubuntu 20.04 đã hết hỗ trợ tiêu chuẩn, không nên chọn cho máy mới. ARM64 mới chỉ giả lập. Các bản phân phối khác chưa kiểm thử.

## Hiệu năng

Một client Windows ở Việt Nam đo tới máy chủ ở Tokyo, độ trễ trung vị khi cache đã nóng. Chỉ để tham khảo, không phải xếp hạng.

| Giao thức | Kết nối mới (ms) | Tái sử dụng kết nối (ms) |
|---|---|---|
| UDP | 83 | |
| TCP | 85 | 78 |
| DoT | 205 | 80 |
| DoH | 83 | 80 |

Phần lớn là thời gian đi lại trên mạng: trung vị cache nóng ngay trên máy chủ dưới 0,5 ms. Các resolver anycast công cộng trả lời nhanh hơn từ cùng client (khoảng 30 đến 45 ms). Xem [báo cáo hiệu năng](docs/reports/FINAL_PERFORMANCE_REPORT.md) và [hướng dẫn tinh chỉnh](docs/PERFORMANCE_TUNING.md).

## Giới hạn

- Chặn ở tầng DNS không loại được quảng cáo dạng hiển thị, cùng tên miền với trang hoặc chèn trong luồng video. Không can thiệp TLS.
- Chưa đo hiệu quả chặn quảng cáo trên thiết bị thật.
- DNS mã hóa cần chứng chỉ của bạn. DoQ chưa được kiểm thử bằng client.
- ECS gửi dải /24 của client tới resolver upstream để có câu trả lời CDN tốt hơn. Tắt nếu bạn ưu tiên riêng tư.

Danh sách đầy đủ ở [giới hạn](docs/LIMITATIONS.md). Những gì đã và chưa kiểm thử ở [hướng dẫn kiểm thử](docs/TESTING_GUIDE.md).

## Tài liệu

| Bắt đầu | Vận hành | Dự án |
|---|---|---|
| [Cài đặt nhanh](docs/QUICK_START.md) | [Cấu hình](docs/CONFIGURATION.md) | [Kiến trúc](docs/ARCHITECTURE.md) |
| [Hướng dẫn cài đặt](docs/INSTALLATION_GUIDE.md) | [Sao lưu và khôi phục](docs/BACKUP_RESTORE.md) | [Kiểm thử](docs/TESTING_GUIDE.md) |
| [Di chuyển](docs/MIGRATION_GUIDE.md) | [Xử lý sự cố](docs/TROUBLESHOOTING.md) | [Nhật ký thay đổi](CHANGELOG.md) |

## Đóng góp

Hoan nghênh issue và pull request. Đọc [CONTRIBUTING](CONTRIBUTING.md) trước, và báo lỗ hổng theo [SECURITY](SECURITY.md).

## Giấy phép

Mã và tài liệu của dự án theo [giấy phép MIT](LICENSE.md). AdGuard Home (GPL-3.0) được tải riêng. Dữ liệu bên thứ ba giữ [điều khoản gốc](THIRD_PARTY_LICENSES.md).
