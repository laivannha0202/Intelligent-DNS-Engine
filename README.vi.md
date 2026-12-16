# Intelligent-DNS-Engine

Công cụ lọc DNS tự quản lý, xây dựng trên AdGuard Home, dành cho máy chủ Linux ít RAM (đã kiểm chứng trên máy 2 vCPU / 952 MiB). Công cụ tự tạo danh sách chặn (gọi là "Master") từ một danh mục nguồn công khai, kiểm tra mọi bản dựng qua nhiều cổng kiểm soát, rồi mới cho AdGuard Home nạp. Không có gì được phục vụ khi chưa qua kiểm tra, và Master trước đó được giữ lại làm phương án dự phòng.

Kết quả Master Blocklist không được phân phối lại. Mỗi máy tự tạo danh sách của mình từ `config/sources.json`.

Phiên bản: `1.0.0-rc.1` (bản release candidate, chưa phải bản ổn định). `v0.5.0` là bản baseline Phase 5 đã làm sạch.

## Liên kết nhanh

- [Bắt đầu nhanh](docs/QUICK_START.md)
- [Hướng dẫn cài đặt](docs/INSTALLATION_GUIDE.md): bản phát hành đã kiểm chứng, thiết bị DNS, router, Android, iOS/iPadOS, Windows, macOS
- [Hướng dẫn chuyển đổi](docs/MIGRATION_GUIDE.md): tiếp nhận một AdGuard Home đang chạy
- [Hướng dẫn kiểm thử](docs/TESTING_GUIDE.md): local CI, integration test, build bản phát hành
- [Sao lưu và khôi phục](docs/BACKUP_RESTORE.md)
- [Xử lý sự cố](docs/TROUBLESHOOTING.md)
- [Đo hiệu năng](performance/README.md)
- Bản tiếng Anh của trang này: [README.md](README.md)

## Công cụ làm gì

- Tải các danh sách nguồn trong `config/sources.json` (chỉ HTTPS, yêu cầu có điều kiện, giới hạn kích thước, tuổi tối thiểu của từng nguồn trong `config/policy.json`).
- Loại bỏ quy tắc trùng lặp chính xác và quy tắc thừa đã được chứng minh (`engine/semdedup.py`); không bao giờ chạm vào ngoại lệ, bộ sửa đổi, regex hoặc mục tiêu `badfilter`.
- Chạy Master qua các cổng kiểm tra xuất bản, ngữ nghĩa và hằng ngày trước khi xuất bản cho AdGuard Home.
- Xác nhận Master bằng bộ hẹn giờ kiểm tra sức khỏe, rồi nâng cấp hoặc quay lui về bản Master trước đó.
- Chạy bộ điều tiết tài nguyên để các tác vụ nặng bị hoãn khi thiếu bộ nhớ, tải cao, steal, swap hoặc đĩa.
- Cung cấp sao lưu, xác minh, khôi phục, phát hiện trôi cấu hình, dọn dẹp lưu trữ và báo cáo sức khỏe qua CLI `ide`.
- Tìm nguồn ứng viên hằng tuần; mỗi lần chạy tối đa một nguồn được thăng cấp (`discover-sources.py --promote`), và nguồn đó vẫn phải qua mọi cổng cập nhật.
- Tùy chọn: phân tích nhật ký truy vấn (báo cáo ứng viên chỉ đọc) và mô-đun chuyển tiếp NextDNS cho một số máy chủ YouTube/Reddit đã chọn.

## Công cụ không làm gì

- Không chặn quảng cáo cosmetic, scriptlet, theo đường dẫn hoặc quảng cáo first-party trong trang.
- Không chặn quảng cáo video chèn trong luồng (chèn phía máy chủ).
- Không giải mã TLS, không cài CA, không làm proxy mở.

## Trạng thái

Trạng thái theo từng tính năng. "Đã kiểm thử" chỉ liệt kê những gì thực sự đã chạy; xem [Hạn chế](#hạn-chế).

Việc kiểm thử do local CI (`tools/local-ci.sh`, `tools/local-ci.ps1`) và integration test (`tools/integration-test.sh`) thực hiện. Không dùng GitHub Actions và đó không phải điều kiện phát hành: các workflow trong `.github/workflows/` là tùy chọn và chưa từng chạy.

| Tính năng | Trạng thái | Nơi đã kiểm thử | Production hay staging |
|---|---|---|---|
| Trình cài đặt: kiểm tra trước, `--dry-run`, đường từ chối | Đã triển khai | Ubuntu 20.04 x86_64 (máy chủ); integration test trên 20.04, 22.04, 24.04 (WSL2) | Chưa chạy trên máy production |
| Trình cài đặt: cài đặt staged `--destdir` (chạy hai lần, idempotent) | Đã triển khai | Ubuntu 20.04 x86_64 | Chỉ staging |
| Cài đặt mới từ đầu đến cuối (bootstrap, tải và khởi động AdGuard Home, build Master đầu tiên) | Đã triển khai | Integration test trên 20.04, 22.04, 24.04 (WSL2, systemd): PASS 58/58 | Chưa chạy trên máy production |
| Sửa chữa cài đặt (`install.sh --repair`) và rollback file, YAML, thông tin xác thực và cấu hình | Đã triển khai | Integration test (WSL2) | Chưa chạy trên máy production |
| Quy trình cập nhật Master và các cổng kiểm tra | Đã triển khai | Đã chạy thử toàn bộ (dry run) với script tham số hóa trên máy production dưới giới hạn production: thoát 0 sau 372 giây, so sánh 28.424 tên miền với engine thật, 0 sai khác, 0/1.235 tên hợp lệ bị chặn, không OOM. Bản cập nhật Phase 5 theo lịch lúc 05:31 UTC đã được publish và làm mới native được xác nhận mà không khởi động lại | Máy production |
| Khử trùng lặp ngữ nghĩa (`semdedup.py`) | Đã triển khai, 9 unit test | Python 3.8 và 3.15 | Chỉ logic |
| Tải an toàn (`safefetch.py`), 6 unit test | Đã triển khai | Python 3.8 và 3.15 | Chỉ logic |
| Phân tích nhật ký truy vấn (`qlog-intel`) | Đã triển khai, 13 unit test, chỉ đọc | Chạy trên nhật ký truy vấn thật 130.917 mục | Nhật ký production, chỉ đọc |
| Sao lưu, xác minh, khôi phục, phát hiện giả mạo | Đã triển khai | Sandbox `/tmp`, Ubuntu 20.04; integration test (WSL2) | Sandbox |
| Quản lý vòng đời nguồn: cách ly, rà soát, khôi phục, gỡ bỏ (`ide source`) | Đã triển khai | Test fixture (13), Python 3.8 và 3.15 | Chỉ logic |
| Dọn dẹp lưu trữ và phát hiện trôi cấu hình | Đã triển khai | Sandbox `/tmp`, Ubuntu 20.04; integration test (WSL2) | Sandbox |
| Bộ điều tiết tài nguyên và khóa `ide-run` | Đã triển khai | Sandbox `/tmp`, Ubuntu 20.04; integration test (hoãn khi thiếu bộ nhớ, WSL2) | Sandbox |
| Báo cáo sức khỏe (`report.py`) | Đã triển khai | Integration test (`report`, WSL2) | Chưa chạy trên máy production |
| Khám phá và đánh giá nguồn (`discover-sources.py`, `source-quality.py`) | Đã triển khai | Không nằm trong danh sách kiểm thử | Chưa kiểm thử |
| `upgrade.sh` | Đã triển khai | Integration test: upgrade lỗi được rollback, upgrade thành công (WSL2) | Chưa chạy trên máy production |
| `uninstall.sh` | Đã triển khai | Integration test: gỡ bỏ giữ dữ liệu, repair, purge (WSL2) | Chưa chạy trên máy production |
| `migrate.sh` | Đã triển khai | Integration test: dry run và `--apply` trên fixture kiểu Phase 5 (WSL2) | Chưa chạy `--apply` trên máy production |
| Chuyển tiếp NextDNS (tùy chọn) | Đã triển khai, tùy chọn | Chưa kiểm thử | Chưa kiểm thử |
| Đo hiệu năng `performance/dns_bench.py`, `performance/dns_transport_bench.py` | Đã triển khai | Chạy bằng Python; đường PowerShell 7 chưa kiểm thử; DoQ chưa đo | Đã đo từ client Việt Nam tới VPS Tokyo (xem [PERFORMANCE_TUNING.md](docs/PERFORMANCE_TUNING.md)) |
| Local CI (`tools/local-ci.sh`, `tools/local-ci.ps1`) | Đã triển khai; cổng kiểm tra chính | Do người bảo trì chạy | Không áp dụng |
| Integration test (`tools/integration-test.sh`), 58 kiểm tra | Đã triển khai | PASS 58/58 trên Ubuntu 20.04.5, 22.04.5, 24.04.5 dưới WSL2 có systemd (x86_64). Không phải bare metal hay image cloud | Chỉ máy dùng một lần |
| ARM64 | Chỉ giả lập | qemu-user trong chroot aarch64 Ubuntu 22.04, không systemd: unit test, sandbox, test trình cài đặt, cài staging với binary AdGuard Home arm64 v1.0.2 thật | Chưa kiểm thử trên phần cứng |
| Workflow GitHub Actions (`ci.yml`, `integration.yml`, `release.yml`) | Tùy chọn, chưa từng chạy | Tài khoản báo `startup_failure`; nguyên nhân chưa điều tra | Không phải cổng kiểm tra |
| Debian | Chưa kiểm thử | - | Chưa kiểm thử |

Số unit test: 41 (`unittest` chuẩn: 13 `test_qlog_intel.py`, 6 `test_safefetch.py`, 9 `test_semdedup.py`, 13 `test_source_lifecycle.py`). Các kiểm tra khác: 23 kiểm tra hành vi trong `tests/sandbox.sh`, test trình cài đặt trong `tests/installer_test.sh` (cần mạng cho Tranco và PSL), và 58 kiểm tra integration cho mỗi distro.

## Local CI và phát hành

Chạy toàn bộ kiểm tra cục bộ từ thư mục gốc repository:

```bash
tools/local-ci.sh                 # Linux, WSL hoặc Git Bash; thêm --strict để lỗi khi có bước bị bỏ qua
tools/local-ci.ps1 -Wsl Ubuntu    # Windows PowerShell; chạy các bước Linux trong distro WSL
```

Kết quả ghi vào `ci-logs/<UTC>/` gồm log từng bước, `results.tsv`, `result.json` và `SUMMARY.md` (commit, trạng thái cây, hệ điều hành và phiên bản công cụ). Dòng cuối là `LOCAL CI PASS` hoặc `LOCAL CI FAIL`. Danh sách bước xem trong [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md).

Bản phát hành được build cục bộ:

```bash
tools/build-release.sh [--allow-dirty]    # ghi vào dist/: tar.gz, zip, MANIFEST.json, RELEASE_NOTES.md, SHA256SUMS
tools/verify-release.sh [dist] [--rebuild]
```

GitHub Release, nếu được tạo, được tải lên thủ công từ `dist/`.

## Bố cục kho mã

| Đường dẫn | Nội dung |
|---|---|
| `engine/` | Script chạy (sao chép vào `$IDE_HOME/scripts`) và CLI `ide` |
| `installer/` | `install.sh`, `preflight.sh`, `upgrade.sh`, `uninstall.sh`, `migrate.sh`, `render_config.py`, `render_units.py`, `versions.env` |
| `systemd/` | Mẫu unit (`*.in`) và bộ hẹn giờ |
| `profiles/` | Hồ sơ `lite`, `balanced`, `performance` và lớp phủ `vietnam` |
| `config/` | Danh mục nguồn, chính sách, quy tắc tùy chỉnh, danh sách loại trừ, mẫu cấu hình |
| `performance/` | Công cụ đo hiệu năng (`dns_bench.py`, `dns_transport_bench.py`, `cdn-bench.ps1`) và tập máy chủ |
| `tests/` | Unit test, `sandbox.sh` và `installer_test.sh` |
| `tools/` | Local CI (`local-ci.sh`, `local-ci.ps1`), integration test (`integration-test.sh`), build và xác minh bản phát hành (`build-release.sh`, `verify-release.sh`), kiểm tra cấu hình, quét quyền riêng tư và giấy phép, đánh giá nguồn ứng viên (`evaluate_sources.py`) |
| `research/` | Ghi chú nghiên cứu |
| `.github/workflows/` | `ci.yml`, `integration.yml` (thủ công), `release.yml`: tùy chọn, chưa từng chạy, không phải điều kiện phát hành |

Các giá trị riêng của máy chỉ nằm trong `/etc/ide/ide.conf`.

## Hạn chế

Xem [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) cho các sự cố vận hành. Các giới hạn đã biết:

- DNS không thể chặn quảng cáo cosmetic, scriptlet, theo đường dẫn, first-party hoặc quảng cáo video trong luồng.
- DoQ, DoH và DoT cần chứng chỉ của riêng bạn; không kèm chứng chỉ nào.
- Ubuntu 20.04 đã hết hỗ trợ chuẩn. Hệ điều hành này được cho phép vì lý do tương thích và không khuyến nghị cho triển khai mới hướng Internet.
- Kết quả integration đến từ WSL2 (dùng chung kernel và không gian mạng), không phải từ bare metal hay image cloud. Debian và phần cứng ARM64 thật chưa được kiểm thử.
- `config/p2/blind.tsv` và `config/p2/marginal.tsv` là mẫu tên miền có nhãn, lấy từ danh sách của bên thứ ba; việc rà soát giấy phép đang chờ trước khi công bố.
- Chưa chọn giấy phép cho dự án; `LICENSE.md` ghi mọi quyền được bảo lưu chờ chủ sở hữu quyết định.
- Hệ quả điều khoản dịch vụ của chuyển tiếp NextDNS chưa được xác minh.

## Quy ước tài liệu

Tài liệu ngắn gọn, theo tác vụ. Lệnh dùng giá trị giữ chỗ: `203.0.113.10` (địa chỉ ví dụ), `example.com`, `YOUR_HOST`, `/opt/intelligent-dns-engine`.
