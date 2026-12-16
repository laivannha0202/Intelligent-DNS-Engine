# Performance tuning

This guide separates three kinds of content:

- **Measured**: observed on the validated host (Ubuntu 20.04 x86_64, 2 vCPU, about 952 MiB RAM, `lite` profile).
- **Implemented**: what the repository configures or runs today.
- **Research only**: recommendations from `research/part-A-dns-engines.md` that are not implemented here.

## Measured on the validated host (lite profile)

These figures come from the project fact sheet. They were measured by the maintainer on the lite-profile host. They are not CI results.

| Item | Value |
|------|-------|
| AGH resident memory (RSS), 577,697-rule Master | about 175 to 183 MiB |
| qlog-intel peak RSS, 130,917-entry log | about 148 MiB |
| qlog-intel run time, same log | about 15 s |
| Idle `MemAvailable` | about 414 to 444 MiB |

The lite profile's `MemoryMax` and governor thresholds are set against these numbers (see [CONFIGURATION.md](CONFIGURATION.md)).

## Measured: client to VPS

Measured from a client in Vietnam to a VPS in Tokyo (round-trip time about 80 ms). These are observations from one client and one VPS, not CI results.

| Item | Value |
|------|-------|
| Client to VPS RTT | about 80 ms |
| VPS, warm median (UDP, TCP and DoH with reused connections) | about 80 to 83 ms |
| VPS, DoT with a new connection | about 400 ms total |
| VPS, cold | about 148 ms |
| Public anycast resolvers, same client | about 35 ms |

- EDNS Client Subnet is forwarded: the upstream sees the client's /24.
- For CDN answers, the median TCP connect time through the VPS was 57.5 ms, against 44 to 46 ms through the other resolvers. This is suggestive (two rounds), not conclusive.
- The weakest groups through the VPS were Apple, Microsoft, streaming, gaming and CDN infrastructure. Google, Meta and Vietnamese services were equal or better.
- UDP/53 and TCP/53 to the VPS are reachable from the client.
- Full data: [docs/reports/FINAL_PERFORMANCE_REPORT.md](reports/FINAL_PERFORMANCE_REPORT.md).

## Implemented settings

Set by the renderer (see [CONFIGURATION.md](CONFIGURATION.md) for the full list):

| Setting | Value | Effect |
|---------|-------|--------|
| `dns.upstream_mode` | `load_balance` | One upstream per query, weighted by response time |
| `dns.cache_size` | profile `AGH_CACHE_SIZE` (32, 64 or 128 MiB) | DNS answer cache |
| `dns.cache_optimistic` | true, answer TTL 30 s, max age 12 h | Serves stale answers while refreshing |
| `dns.enable_dnssec` | true | Validation of signed answers |
| `dns.ratelimit` | 60 (30 when exposed) | Queries per second per client group |
| `dns.fastest_timeout` | 1 s | Used only if fastest-address mode is selected |
| `dns.upstream_timeout` | 3 s | Per-upstream timeout |

The upstream mode, cache and DNSSEC settings are the AGH defaults that the renderer keeps. The rate limit is not an AGH default: it is set by `render_config.py`.

## Research-verified behaviour of the upstream modes

From `research/part-A-dns-engines.md`, read against the AGH and dnsproxy source at the pinned reference.

| Mode | Behaviour | Trade-off |
|------|-----------|-----------|
| `load_balance` (used) | Weighted random choice by 1/mean(RTT µs); no decay; a failure is recorded as a 10 s RTT | One upstream per query; slower to recover after an upstream fails |
| `parallel` | Every query goes to every upstream | More upstream traffic and CPU |
| `fastest_addr` | Queries all upstreams, then TCP-pings ports 80 and 443 with a 1 s wait; IP cache TTL 600 s | Lower latency for dual-stack CDNs; extra queries and a ping per miss |

The research recommends keeping `load_balance`, avoiding `parallel` on a small VPS, and not enabling `fastest_addr` for routine use.

## Research recommendations

Recommendations 1 to 8 from `research/part-A-dns-engines.md`, section 5, with their status here:

| # | Recommendation | Status in this repository |
|---|----------------|---------------------------|
| 1 | Keep `load_balance`; avoid `parallel` | Implemented (renderer sets `load_balance`) |
| 2 | Keep optimistic cache (30 s, 12 h) | Implemented |
| 3 | Keep DNSSEC on | Implemented |
| 4 | Rate limit 20 req/s with IPv4 /24 and IPv6 /56 grouping | **Conflicts with code.** The renderer sets 60 (30 when exposed), IPv4 /32 and IPv6 /56. The research values are not applied |
| 5 | Do not enable `fastest_addr` routinely | Implemented (not set; AGH default mode is `load_balance`) |
| 6 | Weekly dns-bench or dnspyre on a systemd timer | **Not implemented.** No benchmark timer exists in `systemd/`. `ide benchmark` runs `performance/dns_bench.py` on demand |
| 7 | Timer that checks AGH HTTP status and DoH endpoint | **Not implemented as a separate timer.** `ide-health` (every 5 min) runs `healthcheck.sh`, which checks DNS answers and restarts AGH after 3 consecutive failures |
| 8 | Check AGH schema (35) before upgrades | Manual step. Not automated |

Recommendation 4 is the one that matters for operators. Check the value you deploy. The renderer behaviour is the one tested by `tools/validate_config.py` (bind address and schema, not the rate-limit number).

## Benchmark tools

| Tool | Where | Purpose | Status |
|------|-------|---------|--------|
| `performance/dns_bench.py` | repository | Upstream ranking. Invoked by `ide benchmark` | Included. Not a local CI step |
| `performance/dns_transport_bench.py` | repository | Latency over UDP, TCP, DoT and DoH to a resolver | Included. DoQ not measured |
| `performance/cdn-bench.ps1` | repository | CDN benchmark for Windows | Included. PowerShell 7 not tested |
| `performance/hostsets` | repository | Host sets used by the benchmarks | Included |
| dns-bench (external) | research | Reliability-aware scoring. Research describes the method | Not used by IDE |
| dnspyre (external) | research | Load testing | Not used by IDE; use low concurrency on a VPS |

Example, run on the host (flags are passed through to `dns_bench.py`; see its `--help`):

```bash
sudo ide benchmark --help
```

Run benchmarks at low rate. The research warns that test traffic to upstreams and high concurrency can affect a small VPS.

## Governor tuning

Thresholds live in `ide.conf` and can be changed without code edits:

```bash
sudo ide config get IDE_MIN_MEM_KB
sudoedit /etc/ide/ide.conf        # change IDE_MIN_MEM_KB, IDE_MAX_PSI, ...
sudo ide status
```

Lowering a threshold lets heavy tasks run on a more loaded host. Raising it defers them more often. Deferrals are logged to `logs/deferred.log` in `IDE_HOME`. A deferral is expected when the host is busy.

## Checklist for a slow or memory-tight host

1. Confirm the profile matches RAM: `sudo ide config get IDE_PROFILE`.
2. Check the deferral log: `tail -n 50 /opt/intelligent-dns-engine/logs/deferred.log`.
3. Check memory and pressure: `free -m` and `cat /proc/pressure/memory`.
4. Confirm the cache size matches the profile: `grep cache_size /opt/AdGuardHome/AdGuardHome.yaml`.
5. Keep heavy tasks serial. Do not start `ide update` while a timer task is running; the lock makes it wait or fail.

## Limits of this document

- Measurements are from one host class. Balanced and performance profiles have no separate measurements.
- The client-to-VPS measurements come from one client location and one VPS.
- No load test of the DNS path is included in the repository.
- Research files cite the pinned AGH tag; upstream behaviour may change at later tags. Check the schema before upgrading (recommendation 8).

---

## Tiếng Việt

# Tinh chỉnh hiệu năng

Hướng dẫn này tách ba loại nội dung:

- **Đã đo**: quan sát trên máy đã xác thực (Ubuntu 20.04 x86_64, 2 vCPU, khoảng 952 MiB RAM, profile `lite`).
- **Đã triển khai**: những gì repository cấu hình hoặc chạy hiện nay.
- **Chỉ có trong nghiên cứu**: khuyến nghị từ `research/part-A-dns-engines.md` chưa được triển khai ở đây.

## Số đo trên máy đã xác thực (profile lite)

Các số này lấy từ fact sheet của dự án, do người bảo trì đo trên máy profile lite. Đây không phải kết quả CI.

| Hạng mục | Giá trị |
|----------|---------|
| RSS của AGH, Master 577.697 quy tắc | khoảng 175 đến 183 MiB |
| Đỉnh RSS của qlog-intel, log 130.917 dòng | khoảng 148 MiB |
| Thời gian chạy qlog-intel, cùng log | khoảng 15 s |
| `MemAvailable` khi nhàn rỗi | khoảng 414 đến 444 MiB |

## Đo từ client đến VPS

Đo từ client ở Việt Nam tới VPS ở Tokyo (độ trễ khứ hồi khoảng 80 ms). Đây là quan sát từ một client và một VPS, không phải kết quả CI.

| Hạng mục | Giá trị |
|----------|---------|
| Độ trễ khứ hồi client tới VPS | khoảng 80 ms |
| VPS, trung vị khi ấm (UDP, TCP và DoH dùng lại kết nối) | khoảng 80 đến 83 ms |
| VPS, DoT với kết nối mới | khoảng 400 ms tổng |
| VPS, khi nguội | khoảng 148 ms |
| Resolver anycast công cộng, cùng client | khoảng 35 ms |

- EDNS Client Subnet được chuyển tiếp: upstream thấy /24 của client.
- Với câu trả lời CDN, trung vị thời gian bắt tay TCP qua VPS là 57,5 ms, so với 44 đến 46 ms qua các resolver khác. Đây là gợi ý (hai vòng đo), chưa kết luận.
- Các nhóm yếu nhất qua VPS là Apple, Microsoft, streaming, game và hạ tầng CDN. Google, Meta và dịch vụ Việt Nam ngang bằng hoặc tốt hơn.
- UDP/53 và TCP/53 tới VPS truy cập được từ client.
- Dữ liệu đầy đủ: [docs/reports/FINAL_PERFORMANCE_REPORT.md](reports/FINAL_PERFORMANCE_REPORT.md).

## Thiết lập đã triển khai

Renderer đặt các giá trị sau (xem [CONFIGURATION.md](CONFIGURATION.md)):

- `upstream_mode` là `load_balance`: mỗi truy vấn chọn một upstream theo trọng số thời gian phản hồi.
- Cache theo profile (32, 64 hoặc 128 MiB), cache tối ưu với TTL trả lời 30 s và tuổi tối đa 12 giờ.
- DNSSEC bật.
- `ratelimit` 60 (30 khi bị phơi bày). Đây không phải mặc định của AGH; do `render_config.py` đặt.

## Hành vi các chế độ upstream (đã đối chiếu nghiên cứu)

| Chế độ | Hành vi | Đánh đổi |
|--------|---------|----------|
| `load_balance` (đang dùng) | Chọn ngẫu nhiên có trọng số theo 1/trung bình RTT (µs); không suy giảm; lỗi được ghi như RTT 10 s | Một upstream mỗi truy vấn; phục hồi chậm khi upstream lỗi |
| `parallel` | Mỗi truy vấn gửi tới mọi upstream | Tốn băng thông upstream và CPU hơn |
| `fastest_addr` | Truy vấn mọi upstream, sau đó TCP-ping cổng 80 và 443 với chờ 1 s; cache IP 600 s | Độ trễ thấp hơn cho CDN hai ngăn xếp; thêm truy vấn và ping |

Nghiên cứu khuyến nghị giữ `load_balance`, tránh `parallel` trên VPS nhỏ, và không bật `fastest_addr` thường xuyên.

## Khuyến nghị nghiên cứu

| # | Khuyến nghị | Trạng thái |
|---|-------------|-----------|
| 1 | Giữ `load_balance` | Đã triển khai |
| 2 | Giữ cache tối ưu (30 s, 12 giờ) | Đã triển khai |
| 3 | Giữ DNSSEC | Đã triển khai |
| 4 | Giới hạn 20 yêu cầu/giây, nhóm IPv4 /24 | **Mâu thuẫn với mã.** Renderer đặt 60 (30 khi bị phơi bày), IPv4 /32. Giá trị nghiên cứu không được áp dụng |
| 5 | Không bật `fastest_addr` thường xuyên | Đã triển khai (không đặt) |
| 6 | dns-bench hoặc dnspyre hằng tuần qua timer systemd | **Chưa triển khai.** Không có timer benchmark trong `systemd/`. `ide benchmark` chạy thủ công |
| 7 | Timer kiểm tra HTTP của AGH và endpoint DoH | **Chưa triển khai như timer riêng.** `ide-health` (mỗi 5 phút) chạy `healthcheck.sh`, khởi động lại AGH sau 3 lần lỗi liên tiếp |
| 8 | Kiểm tra schema AGH (35) trước khi nâng cấp | Bước thủ công |

Khuyến nghị 4 quan trọng nhất với người vận hành. Hãy kiểm tra giá trị bạn triển khai.

## Công cụ benchmark

- `performance/dns_bench.py`: xếp hạng upstream, được gọi bởi `ide benchmark`. Không phải bước của local CI.
- `performance/dns_transport_bench.py`: đo độ trễ UDP, TCP, DoT và DoH tới một resolver. DoQ chưa được đo.
- `performance/cdn-bench.ps1`: benchmark CDN cho Windows. PowerShell 7 chưa được kiểm thử.
- dns-bench và dnspyre là công cụ bên ngoài, chỉ được nêu trong nghiên cứu; IDE không dùng.

```bash
sudo ide benchmark --help
```

Chạy benchmark với tốc độ thấp. Lưu lượng thử tới upstream và đồng thời cao có thể ảnh hưởng VPS nhỏ.

## Tinh chỉnh governor

Ngưỡng nằm trong `/etc/ide/ide.conf`:

```bash
sudo ide config get IDE_MIN_MEM_KB
sudoedit /etc/ide/ide.conf
sudo ide status
```

Hạ ngưỡng cho phép tác vụ nặng chạy khi máy bận hơn. Nâng ngưỡng khiến chúng bị hoãn thường xuyên hơn. Các lần hoãn được ghi vào `logs/deferred.log` trong `IDE_HOME`.

## Danh sách kiểm tra cho máy chậm hoặc thiếu RAM

1. Kiểm tra profile khớp RAM: `sudo ide config get IDE_PROFILE`.
2. Xem nhật ký hoãn: `tail -n 50 /opt/intelligent-dns-engine/logs/deferred.log`.
3. Kiểm tra bộ nhớ và áp lực: `free -m` và `cat /proc/pressure/memory`.
4. Kiểm tra cache: `grep cache_size /opt/AdGuardHome/AdGuardHome.yaml`.
5. Giữ tác vụ nặng chạy tuần tự. Không chạy `ide update` khi timer đang làm việc; khóa sẽ khiến lệnh chờ hoặc thất bại.

## Giới hạn của tài liệu này

- Số đo đến từ một loại máy. Profile balanced và performance chưa có số đo riêng.
- Số đo từ client đến VPS đến từ một vị trí client và một VPS.
- Repository không có kiểm thử tải cho đường DNS.
- Tệp nghiên cứu tham chiếu thẻ AGH đã ghim; hành vi có thể đổi ở các thẻ sau.
