# Configuration

This document lists every host key, profile limit, installer flag and AdGuard Home setting that IDE writes or reads. Values are the ones in the repository files; a running host may differ after manual edits.

## Files

| File | Written by | Read by | Purpose |
|------|-----------|---------|---------|
| `/etc/ide/ide.conf` | `install.sh` (and `migrate.sh`) | `ide-env.sh`, `idecfg.py`, all scripts | Host values and profile limits |
| `profiles/lite.conf`, `balanced.conf`, `performance.conf` | repository | `install.sh`, appended into `ide.conf` | Profile limits |
| `profiles/vietnam.conf` | repository | `install.sh --vietnam` | Overlay flag |
| `profiles/vietnam.exclude.txt` | repository | update pipeline | Vietnamese service exclusions |
| `profiles/vietnam.sources.json` | repository | `install.sh --vietnam` | Vietnam overlay source |
| `config/sources.json` | repository and `discover-sources.py --promote` | update pipeline | Source catalogue |
| `config/policy.json` | repository | update pipeline | Per-source minimum age and group |
| `config/sources-registry.json` | discovery | discovery, quarantine | Discovery state (not a user-edited file) |
| `config/qlog-state.json` | `qlog-intel.py` | `qlog-intel.py` | Query-log state (first-seen history) |
| `config/qlog-fp.txt` | operator | `qlog-intel.py` | False-positive list (wins over candidates) |
| `config/psl.dat` | `install.sh` (downloads Public Suffix List) | `psl.py` | Suffix list; heuristic used if absent |
| `config/top20k.txt` | `install.sh` (downloads Tranco ranking) | `bootstrap.sh`, gates | Popular-domain corpus; required by bootstrap |
| `/root/.ide-admin-credentials` | `install.sh` | operator | Admin user and password, mode 0600 |

## `/etc/ide/ide.conf`

### Keys written by `install.sh`

| Key | Default | Meaning |
|-----|---------|---------|
| `IDE_HOME` | `/opt/intelligent-dns-engine` (`--prefix`) | Engine root |
| `AGH_DIR` | `/opt/AdGuardHome` (`--agh-dir`) | AdGuard Home directory |
| `IDE_DNS_ADDR` | `127.0.0.1` (`--listen-ip`) | Listen address for DNS |
| `IDE_IFACE` | auto (`ip route get 1.1.1.1`) | Network interface |
| `IDE_TLS_HOST` | unset (`--tls-host`) | Hostname for DoT/DoH certificate |
| `IDE_DOH` | `1` if the listen address is loopback or `--doh` is given, otherwise `0` | Whether DoH (443/TCP) is served. `healthcheck.sh` and `tls.sh` check port 443 only when this is `1`. Unset is treated as `1` (legacy behaviour) |
| `IDE_NEXTDNS_ID` | unset (`--nextdns-id`) | Optional NextDNS profile ID. Enables the relay module |
| `IDE_BACKUP_DIR` | `/var/backups/ide` | Backup root |

The profile `.conf` file is appended after these keys. `vietnam.conf` is appended when `--vietnam` is given.

### Defaults in `engine/ide-env.sh`

Used when a key is missing. Variables already set in the environment are not overridden.

| Variable | Default |
|----------|---------|
| `IDE_HOME` | `/opt/intelligent-dns-engine` |
| `AGH_DIR` | `/opt/AdGuardHome` |
| `IDE_DNS_ADDR` | `127.0.0.1` |
| `IDE_IFACE` | from `ip route get 1.1.1.1` |
| `IDE_CONF` | `/etc/ide/ide.conf` (path override) |
| `IDE_DOH` | `1` (unset is treated as `1`) |

### Governor and task limits

| Key | lite | balanced | performance | Meaning |
|-----|------|----------|-------------|---------|
| `IDE_PROFILE` | `lite` | `balanced` | `performance` | Profile name |
| `IDE_MIN_MEM_KB` | 330000 | 450000 | 900000 | Minimum `MemAvailable` in kB |
| `IDE_MAX_PSI` | 10 | 10 | 15 | Maximum memory PSI `some avg10` |
| `IDE_MAX_LOAD_PER_CPU` | 1.5 | 1.5 | 2 | Maximum load per CPU |
| `IDE_MIN_DISK_MB` | 1024 | 2048 | 4096 | Minimum free disk on `IDE_HOME` (MB) |
| `IDE_MAX_STEAL` | 20 (default) | 20 (default) | 20 (default) | Maximum CPU steal % (not set by profiles) |
| `IDE_MAX_SWAPIN` | 200 (default) | 200 (default) | 200 (default) | Maximum swap-in pages/s (not set by profiles) |
| `LIMIT_UPDATE_MEM` | 312M | 512M | 1G | `MemoryMax` for the update unit |
| `LIMIT_UPDATE_CPU` | 45% | 60% | 100% | `CPUQuota` for the update unit |
| `LIMIT_DISCOVER_MEM` | 250M | 350M | 600M | `MemoryMax` for discovery |
| `LIMIT_DISCOVER_CPU` | 30% | 40% | 60% | `CPUQuota` for discovery |
| `LIMIT_QUALITY_MEM` | 260M | 400M | 700M | `MemoryMax` for quality |
| `LIMIT_QUALITY_CPU` | 35% | 50% | 80% | `CPUQuota` for quality |
| `LIMIT_QLOG_MEM` | 200M | 300M | 500M | `MemoryMax` for qlog-intel |
| `LIMIT_QLOG_CPU` | 25% | 35% | 50% | `CPUQuota` for qlog-intel |
| `STAGE_GOMEMLIMIT` | 155MiB | 256MiB | 512MiB | Go memory limit for the staging step |

The `IDE_MAX_STEAL` and `IDE_MAX_SWAPIN` values are governor defaults in `governor.py`. The profile files do not set them.

### Health, locks and scheduling

| Variable | Default | Meaning |
|---|---|---|
| `IDE_UPSTREAMS` | `tls://dns.google https://dns.google/dns-query` | Space-separated upstreams. Overrides the defaults, like repeated `install.sh --upstream`. Use IP literals such as `tls://8.8.8.8` where plain DNS or resolver hostnames are blocked |
| `IDE_LOCK_WAIT` | 600 | Seconds `migrate.sh`, `upgrade.sh` and `restore.sh` wait for `update.lock` |
| `IDE_HEALTH_FAILS` | 3 | Consecutive failures before a restart is considered |
| `IDE_HEALTH_MAX_RESTARTS` | 3 | Restarts allowed per hour (circuit breaker) |
| `IDE_HEALTH_COOLDOWN` | 600 | Seconds between two restarts |
| `IDE_AGH_MAX_RSS_KB` | 450000 | AdGuard Home RSS above which a `memory` failure leads to a restart |
| `IDE_HEALTH_MIN_MEM_KB` | 102400 | Memory threshold (kB) used by `engine/healthclass.sh` |
| `IDE_DEFER_WARN` | 6 | Consecutive deferrals before `ide doctor` warns |

### Retention and backup

| Key | lite | balanced | performance | Meaning |
|-----|------|----------|-------------|---------|
| `IDE_KEEP_STAGING_DAYS` | 2 | 3 | 5 | Staging directories older than this are eligible for removal |
| `IDE_MAX_STAGING_MB` | 100 | 250 | 600 | Staging size cap |
| `IDE_KEEP_REVS` | 5 | 6 | 8 | Number of `filters/rev.*` revisions kept |
| `IDE_BACKUP_KEEP` | 6 | 8 | 14 | Number of backup snapshots kept |
| `IDE_MAX_LOG_LINES` | not set by profiles | | | Log truncation limit used by `retention.py` |

`retention.py` never removes `serving`, `previous`, `current`, `pending` or `rejected`.

### Other keys

| Key | Default | Meaning |
|-----|---------|---------|
| `AGH_CACHE_SIZE` | profile value; `33554432` if unset | AGH DNS cache size in bytes (passed as `--cache-size`) |
| `IDE_QLOG_LIVE_CHECKS` | 80 | Maximum live resolver checks per qlog-intel run |
| `IDE_LOCK_HELD` | unset | Set to `1` by `ide-run.sh` for heavy tasks. `bootstrap.sh` skips its own lock when set |
| `IDE_NEXTDNS_ID` | unset | See relay module below |

## Profiles

Profile is chosen by `--profile`. Without it, `install.sh` chooses from RAM: under 1500 MiB is `lite`, under 4000 MiB is `balanced`, otherwise `performance`.

| Profile | Intended host | Validation status |
|---------|---------------|-------------------|
| `lite` | 2 vCPU, about 952 MiB RAM | Measured on this host class (see [PERFORMANCE_TUNING.md](PERFORMANCE_TUNING.md)) |
| `balanced` | 1.5 to 4 GiB | Values only; not separately measured |
| `performance` | more than 4 GiB | Values only; not separately measured |

Every profile runs one heavy task at a time. The `performance` profile sets a 128 MiB AGH cache. The fact sheet records that the production host keeps a 128 MiB cache and was not changed by this profile work.

### Vietnam overlay

`--vietnam` appends `profiles/vietnam.conf` (`IDE_OVERLAY_VIETNAM=1`, no host values). It also:

- adds source id 647 (ABPVN Viet Nam, `filter_16` on HostlistsRegistry, `profiles/vietnam.sources.json`);
- adds `profiles/vietnam.exclude.txt` (`zdn.vn`, `zalo.me`, `zaloapp.com`) to exclusions.

## `install.sh` flags

| Flag | Default | Meaning |
|------|---------|---------|
| `--profile lite\|balanced\|performance` | auto from RAM | Profile |
| `--vietnam` | off | Apply Vietnam overlay |
| `--prefix DIR` | `/opt/intelligent-dns-engine` | Engine root (`IDE_HOME`) |
| `--agh-dir DIR` | `/opt/AdGuardHome` | AGH directory |
| `--listen-ip IP` | `127.0.0.1` | DNS listen address. Non-loopback needs `--allow-client` |
| `--allow-client CIDR` | none | Allowed client network. Repeatable. Required for a non-loopback listen address |
| `--tls-host NAME` | none | Hostname for TLS. Requires `--tls-cert` and `--tls-key` |
| `--tls-cert FILE` | none | Operator certificate file (not shipped) |
| `--tls-key FILE` | none | Operator private key file (not shipped) |
| `--doh` | off | Serve DoH on the listen address. Needs `--tls-host`, `--tls-cert` and `--tls-key`. The admin web UI then binds the listen address too; see [LIMITATIONS.md](LIMITATIONS.md) |
| `--nextdns-id ID` | none | Enable NextDNS relay module |
| `--admin-bind HOST:PORT` | `127.0.0.1:3000` | AGH admin UI bind address |
| `--cache-size BYTES` | profile `AGH_CACHE_SIZE` | Passed to AGH render |
| `--upstream URL` | DoT/DoH `dns.google` | Replaces default upstream |
| `--skip-bootstrap` | off | Do not build the first Master |
| `--no-agh-install` | off | Do not download or install AGH |
| `--migrate` | off | Allow adopting an existing AGH install |
| `--repair` | off | Repair an existing install |
| `--dry-run` | off | Print actions, change nothing |
| `-i`, `--interactive` | off | Guided wizard (also starts with no arguments on a terminal) |
| `-y`, `--non-interactive` | off | No prompts |
| `--destdir DIR` | none | Stage install under DIR. No services are started |

Passing a non-loopback `--listen-ip` without `--allow-client` is refused. `validate_config.py` also asserts this.

Admin credentials go to `/root/.ide-admin-credentials` (mode 0600) with keys `user=admin`, `password=` and `admin_ui=`.

## AdGuard Home settings written by the installer

Source: `installer/render_config.py`. The rendered file is `$AGH_DIR/AdGuardHome.yaml`. Schema version is `35`.

### Admin and access

| Key | Value | Why |
|-----|-------|-----|
| `http.address` | `127.0.0.1:3000` (`--admin-bind`) | Admin UI not exposed by default |
| `users` | `admin` with bcrypt hash | Generated admin password |
| `auth_attempts` | 5 | Limits password guessing |
| `block_auth_min` | 15 | Lockout minutes after failed attempts |
| `session_ttl` | 30d | Session lifetime |
| `dns.bind_hosts` | `[IDE_DNS_ADDR]` | DNS listen address |
| `dns.port` | 53 | Standard DNS port |
| `dns.allowed_clients` | from `--allow-client` | Client allow-list (open-resolver guard) |
| `dns.refuse_any` | true | Refuses `ANY` queries |
| `trusted_proxies` | `127.0.0.0/8`, `::1/128` | Loopback only |
| `pprof` | disabled | No profiling endpoint |

### Rate limiting and blocked queries

| Key | Value | Why |
|-----|-------|-----|
| `dns.ratelimit` | 60 (30 when exposed) | Per-client queries per second |
| `dns.ratelimit_subnet_len_ipv4` | 32 | Per-address limiting |
| `dns.ratelimit_subnet_len_ipv6` | 56 | Groups IPv6 by /56 |
| `dns.blocked_hosts` | `version.bind`, `id.server`, `hostname.bind` | Hides server identity queries |

The research notes (`research/part-A-dns-engines.md`, recommendation 4) suggest 20 requests per second with IPv4 /24 grouping. That is not what the renderer writes. The renderer values are listed here as the actual behaviour. See [PERFORMANCE_TUNING.md](PERFORMANCE_TUNING.md).

### Upstreams

| Key | Value | Why |
|-----|-------|-----|
| `dns.upstream_dns` | `tls://dns.google`, `https://dns.google/dns-query` | Encrypted default upstreams. Replaced by `--upstream` |
| `dns.bootstrap_dns` | `8.8.8.8`, `1.1.1.1` | Resolve upstream hostnames |
| `dns.fallback_dns` | Quad9 DoH and `tls://one.one.one.one` | Used if the primary upstreams fail |
| `dns.upstream_mode` | `load_balance` | Default AGH mode (see research) |
| `dns.fastest_timeout` | 1s | Ping timeout for fastest-address mode |
| `dns.upstream_timeout` | 3s | Per-upstream timeout |

### Cache

| Key | Value | Why |
|-----|-------|-----|
| `dns.cache_enabled` | true | Enables cache |
| `dns.cache_size` | `AGH_CACHE_SIZE` | Set by profile |
| `dns.cache_ttl_min` | 0 | No minimum TTL override |
| `dns.cache_ttl_max` | 0 | No maximum TTL override |
| `dns.cache_optimistic` | true | Serves stale answers while refreshing |
| `dns.cache_optimistic_answer_ttl` | 30s | TTL of a stale answer |
| `dns.cache_optimistic_max_age` | 12h | Longest age of a stale answer |

Optimistic caching trades freshness for availability during upstream outages. The 12 h maximum is the research-verified AGH default.

### DNS features

| Key | Value | Why |
|-----|-------|-----|
| `dns.edns_client_subnet` | enabled, no custom IP | Default; the research did not change it |
| `dns.enable_dnssec` | true | Rejects bogus answers. Some broken domains return SERVFAIL |
| `dns.aaaa_disabled` | false | IPv6 answers are served |
| `dns.handle_ddr` | true | Handles discovery-of-designated-resolver queries |
| `dns.serve_plain_dns` | true | Plain DNS on the listen address |
| `dns.serve_http3` | false | Not enabled |
| `dns.use_dns64` | false | Not enabled |
| `dns.hostsfile_enabled` | true | Uses the system hosts file |
| `dns.max_goroutines` | 300 | Concurrency cap |
| `dns.pending_requests.enabled` | true | Deduplicates concurrent identical queries |

### TLS (optional)

TLS is enabled only when `--tls-host`, `--tls-cert` and `--tls-key` are all given. It then sets `force_https` true and ports 443 (HTTPS) and 853 (DoT). IDE does not ship a certificate. `--doh` serves DoH on the listen address; `IDE_DOH` records whether port 443 is served.

### Filters, query log, statistics

| Key | Value | Why |
|-----|-------|-----|
| `filters[0].url` | `$AGH_DIR/userfilters/validated.txt` | The Master file |
| `filters[0].name` | `Intelligent-DNS-Engine Master` | Display name |
| `filters[0].id` | 1900000001 | Fixed id; matches `data/filters/1900000001.txt` |
| `whitelist_filters` | `[]` | No allow lists |
| `user_rules` | `[]` | No manual rules |
| `filtering.filtering_enabled` | true | Filtering on |
| `filtering.rewrites_enabled` | true | DNS rewrites on |
| `filtering.safebrowsing_enabled` | true | Safe-browsing lookups on |
| `filtering.parental_enabled` | false | Parental control off |
| `filtering.protection_enabled` | true | Protection on |
| `filtering.filters_update_interval` | 1 | Hours between AGH filter refreshes |
| `filtering.safe_search` | disabled | Not enabled |
| `filtering.safe_fs_patterns` | `$AGH_DIR/userfilters/*` | Files AGH may read for filters |
| `filtering.max_http_size` | 256MB | Filter download cap |
| `querylog.enabled` | true | Query log on, used by qlog-intel |
| `querylog.interval` | 30d | Query log retention |
| `querylog.size_memory` | 1000 | In-memory entries |
| `statistics.enabled` | true | Statistics on |
| `statistics.interval` | 30d | Statistics retention |
| `dhcp.enabled` | false | DHCP off |
| `clients.runtime_sources` | all true | Client identification sources |
| `log.max_size` | 100 | Log file size (MB) |
| `log.max_age` | 3 | Log file age (days) |

## Relay module (optional)

Active only when `IDE_NEXTDNS_ID` is set. The renderer adds an upstream for `youtube.com`, `youtube-nocookie.com`, `youtubei.googleapis.com`, `youtube.googleapis.com` and `googlevideo.com`, using `tls://<ID>.dns.nextdns.io` and `https://dns.nextdns.io/<ID>`. The relay does not block in-stream (SSAI) video ads, and its terms-of-service position is unverified. See [LIMITATIONS.md](LIMITATIONS.md).

`ide config show` prints `IDE_NEXTDNS_ID=<set>`. `ide config get IDE_NEXTDNS_ID` prints `<redacted>`.

## Commands

| Task | Command |
|------|---------|
| Show config | `sudo ide config show` |
| Read one key | `sudo ide config get IDE_DNS_ADDR` |
| Check config after edit | `sudo ide doctor` |
| Regenerate units after a profile change | `sudo bash installer/upgrade.sh` (see [LIMITATIONS.md](LIMITATIONS.md): not tested on a real host) |

Editing `ide.conf` does not reload services. Restart the affected unit after a change, for example `sudo systemctl restart ide-health.timer`.

---

## Tiếng Việt

# Cấu hình

Tài liệu này liệt kê mọi khóa cấu hình máy, giới hạn profile, cờ trình cài đặt và thiết lập AdGuard Home mà IDE ghi hoặc đọc. Giá trị là giá trị trong các file của repository; máy đang chạy có thể khác sau khi chỉnh sửa thủ công.

## File

| File | Ai ghi | Ai đọc | Mục đích |
|------|--------|--------|----------|
| `/etc/ide/ide.conf` | `install.sh` (và `migrate.sh`) | `ide-env.sh`, `idecfg.py`, mọi script | Giá trị máy và giới hạn profile |
| `profiles/lite.conf`, `balanced.conf`, `performance.conf` | repository | `install.sh`, nối vào `ide.conf` | Giới hạn profile |
| `profiles/vietnam.conf` | repository | `install.sh --vietnam` | Cờ overlay |
| `profiles/vietnam.exclude.txt` | repository | pipeline cập nhật | Loại trừ dịch vụ Việt Nam |
| `profiles/vietnam.sources.json` | repository | `install.sh --vietnam` | Nguồn overlay Việt Nam |
| `config/sources.json` | repository và `discover-sources.py --promote` | pipeline cập nhật | Danh mục nguồn |
| `config/policy.json` | repository | pipeline cập nhật | Tuổi tối thiểu và nhóm theo nguồn |
| `config/sources-registry.json` | khám phá | khám phá, cách ly | Trạng thái khám phá (không phải file người dùng sửa) |
| `config/qlog-state.json` | `qlog-intel.py` | `qlog-intel.py` | Trạng thái query log |
| `config/qlog-fp.txt` | người vận hành | `qlog-intel.py` | Danh sách dương tính giả (thắng mọi ứng viên) |
| `config/psl.dat` | `install.sh` (tải Public Suffix List) | `psl.py` | Danh sách hậu tố; nếu thiếu thì dùng heuristic |
| `config/top20k.txt` | `install.sh` (tải bảng xếp hạng Tranco) | `bootstrap.sh`, các cổng kiểm tra | Tập tên miền phổ biến; bootstrap bắt buộc có |
| `/root/.ide-admin-credentials` | `install.sh` | người vận hành | Tên đăng nhập và mật khẩu quản trị, quyền 0600 |

## `/etc/ide/ide.conf`

### Khóa do `install.sh` ghi

| Khóa | Mặc định | Ý nghĩa |
|------|----------|---------|
| `IDE_HOME` | `/opt/intelligent-dns-engine` (`--prefix`) | Thư mục gốc của engine |
| `AGH_DIR` | `/opt/AdGuardHome` (`--agh-dir`) | Thư mục AdGuard Home |
| `IDE_DNS_ADDR` | `127.0.0.1` (`--listen-ip`) | Địa chỉ lắng nghe DNS |
| `IDE_IFACE` | tự động (`ip route get 1.1.1.1`) | Giao diện mạng |
| `IDE_TLS_HOST` | không đặt (`--tls-host`) | Tên máy cho chứng chỉ DoT/DoH |
| `IDE_DOH` | `1` nếu địa chỉ lắng nghe là loopback hoặc có `--doh`, ngược lại `0` | Có phục vụ DoH (443/TCP) hay không. `healthcheck.sh` và `tls.sh` chỉ kiểm tra cổng 443 khi giá trị này là `1`. Không đặt được coi là `1` (hành vi cũ) |
| `IDE_NEXTDNS_ID` | không đặt (`--nextdns-id`) | ID profile NextDNS tùy chọn. Bật module relay |
| `IDE_BACKUP_DIR` | `/var/backups/ide` | Thư mục gốc sao lưu |

File `.conf` của profile được nối sau các khóa này. `vietnam.conf` được nối khi có `--vietnam`.

### Giới hạn governor và tác vụ

| Khóa | lite | balanced | performance | Ý nghĩa |
|------|------|----------|-------------|---------|
| `IDE_MIN_MEM_KB` | 330000 | 450000 | 900000 | `MemAvailable` tối thiểu (kB) |
| `IDE_MAX_PSI` | 10 | 10 | 15 | PSI bộ nhớ `some avg10` tối đa |
| `IDE_MAX_LOAD_PER_CPU` | 1.5 | 1.5 | 2 | Tải tối đa trên mỗi CPU |
| `IDE_MIN_DISK_MB` | 1024 | 2048 | 4096 | Dung lượng đĩa trống tối thiểu trên `IDE_HOME` (MB) |
| `LIMIT_UPDATE_MEM` / `LIMIT_UPDATE_CPU` | 312M / 45% | 512M / 60% | 1G / 100% | Giới hạn unit cập nhật |
| `LIMIT_DISCOVER_MEM` / `LIMIT_DISCOVER_CPU` | 250M / 30% | 350M / 40% | 600M / 60% | Giới hạn khám phá |
| `LIMIT_QUALITY_MEM` / `LIMIT_QUALITY_CPU` | 260M / 35% | 400M / 50% | 700M / 80% | Giới hạn chất lượng nguồn |
| `LIMIT_QLOG_MEM` / `LIMIT_QLOG_CPU` | 200M / 25% | 300M / 35% | 500M / 50% | Giới hạn qlog-intel |
| `STAGE_GOMEMLIMIT` | 155MiB | 256MiB | 512MiB | Giới hạn bộ nhớ Go cho bước staging |

`IDE_MAX_STEAL` (mặc định 20) và `IDE_MAX_SWAPIN` (mặc định 200) là giá trị mặc định trong `governor.py`; các file profile không đặt chúng.

### Sức khỏe, khóa và lập lịch

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `IDE_UPSTREAMS` | `tls://dns.google https://dns.google/dns-query` | Danh sách upstream cách nhau bằng khoảng trắng. Ghi đè mặc định, tương tự `install.sh --upstream` lặp lại. Dùng IP trực tiếp như `tls://8.8.8.8` khi DNS thường hoặc hostname resolver bị chặn |
| `IDE_LOCK_WAIT` | 600 | Số giây `migrate.sh`, `upgrade.sh` và `restore.sh` chờ `update.lock` |
| `IDE_HEALTH_FAILS` | 3 | Số lần lỗi liên tiếp trước khi xét đến restart |
| `IDE_HEALTH_MAX_RESTARTS` | 3 | Số lần restart tối đa mỗi giờ (cầu dao) |
| `IDE_HEALTH_COOLDOWN` | 600 | Số giây giữa hai lần restart |
| `IDE_AGH_MAX_RSS_KB` | 450000 | RSS của AdGuard Home vượt mức này thì lỗi `memory` dẫn đến restart |
| `IDE_HEALTH_MIN_MEM_KB` | 102400 | Ngưỡng bộ nhớ (kB) do `engine/healthclass.sh` dùng |
| `IDE_DEFER_WARN` | 6 | Số lần hoãn liên tiếp trước khi `ide doctor` cảnh báo |

### Lưu giữ và sao lưu

| Khóa | lite | balanced | performance | Ý nghĩa |
|------|------|----------|-------------|---------|
| `IDE_KEEP_STAGING_DAYS` | 2 | 3 | 5 | Thư mục staging cũ hơn số ngày này có thể bị xóa |
| `IDE_MAX_STAGING_MB` | 100 | 250 | 600 | Giới hạn dung lượng staging |
| `IDE_KEEP_REVS` | 5 | 6 | 8 | Số bản `filters/rev.*` được giữ |
| `IDE_BACKUP_KEEP` | 6 | 8 | 14 | Số bản sao lưu được giữ |

`retention.py` không bao giờ xóa `serving`, `previous`, `current`, `pending` hoặc `rejected`.

### Khóa khác

| Khóa | Mặc định | Ý nghĩa |
|------|----------|---------|
| `AGH_CACHE_SIZE` | giá trị profile; `33554432` nếu không đặt | Kích thước cache DNS của AGH (byte) |
| `IDE_QLOG_LIVE_CHECKS` | 80 | Số kiểm tra trực tiếp tối đa mỗi lần chạy qlog-intel |
| `IDE_LOCK_HELD` | không đặt | `ide-run.sh` đặt `1` cho tác vụ nặng. `bootstrap.sh` bỏ qua khóa riêng khi có |
| `IDE_CONF` | `/etc/ide/ide.conf` | Ghi đè đường dẫn file cấu hình |
| `IDE_DOH` | `1` | Không đặt được coi là `1` |

## Profile

Chọn bằng `--profile`. Nếu không có, `install.sh` chọn theo RAM: dưới 1500 MiB là `lite`, dưới 4000 MiB là `balanced`, còn lại là `performance`.

| Profile | Máy dự kiến | Trạng thái xác minh |
|---------|-------------|---------------------|
| `lite` | 2 vCPU, khoảng 952 MiB RAM | Đã đo trên loại máy này (xem [PERFORMANCE_TUNING.md](PERFORMANCE_TUNING.md)) |
| `balanced` | 1.5 đến 4 GiB | Chỉ có giá trị; chưa đo riêng |
| `performance` | trên 4 GiB | Chỉ có giá trị; chưa đo riêng |

Mọi profile chỉ chạy một tác vụ nặng tại một thời điểm.

### Overlay Việt Nam

`--vietnam` nối `profiles/vietnam.conf` và thêm nguồn id 647 (ABPVN Viet Nam) cùng danh sách loại trừ `zdn.vn`, `zalo.me`, `zaloapp.com`.

## Cờ `install.sh`

| Cờ | Mặc định | Ý nghĩa |
|----|----------|---------|
| `--profile lite\|balanced\|performance` | theo RAM | Profile |
| `--vietnam` | tắt | Áp dụng overlay Việt Nam |
| `--prefix DIR` | `/opt/intelligent-dns-engine` | Thư mục gốc engine |
| `--agh-dir DIR` | `/opt/AdGuardHome` | Thư mục AGH |
| `--listen-ip IP` | `127.0.0.1` | Địa chỉ lắng nghe DNS. Địa chỉ không loopback cần `--allow-client` |
| `--allow-client CIDR` | không có | Mạng client được phép. Có thể lặp lại |
| `--tls-host NAME` | không có | Tên máy cho TLS. Cần `--tls-cert` và `--tls-key` |
| `--tls-cert FILE`, `--tls-key FILE` | không có | Chứng chỉ và khóa của người vận hành (không kèm theo) |
| `--doh` | tắt | Phục vụ DoH trên địa chỉ lắng nghe. Cần `--tls-host`, `--tls-cert` và `--tls-key`. Khi đó giao diện quản trị cũng gắn vào địa chỉ lắng nghe; xem [LIMITATIONS.md](LIMITATIONS.md) |
| `--nextdns-id ID` | không có | Bật module relay NextDNS |
| `--admin-bind HOST:PORT` | `127.0.0.1:3000` | Địa chỉ giao diện quản trị AGH |
| `--skip-bootstrap` | tắt | Không xây Master đầu tiên |
| `--no-agh-install` | tắt | Không tải và cài AGH |
| `--migrate` | tắt | Cho phép nhận quản lý cài đặt AGH có sẵn |
| `--repair` | tắt | Sửa cài đặt đã có |
| `--dry-run` | tắt | In hành động, không thay đổi gì |
| `-i`, `--interactive` | tắt | Trình hướng dẫn (cũng tự chạy khi không có tham số trong terminal) |
| `-y`, `--non-interactive` | tắt | Không hỏi |
| `--destdir DIR` | không có | Cài vào DIR để staging. Không khởi động dịch vụ |

Truyền địa chỉ lắng nghe không phải loopback mà không có `--allow-client` sẽ bị từ chối.

## Thiết lập AdGuard Home do trình cài đặt ghi

Nguồn: `installer/render_config.py`. File render là `$AGH_DIR/AdGuardHome.yaml`, schema `35`.

Các nhóm chính và lý do:

- **Truy cập quản trị**: giao diện bind `127.0.0.1:3000`, đăng nhập bằng bcrypt, 5 lần thử sai thì khóa 15 phút, phiên sống 30 ngày. Chỉ loopback được tin cậy làm proxy.
- **Giới hạn tốc độ**: `ratelimit` 60 (30 khi bị phơi bày), nhóm IPv4 theo /32 và IPv6 theo /56. Đây là giá trị thực tế của renderer; khuyến nghị nghiên cứu ghi 20 yêu cầu/giây với nhóm /24 không khớp với mã.
- **Upstream**: DoT và DoH tới `dns.google` mặc định; `bootstrap_dns` 8.8.8.8 và 1.1.1.1; fallback Quad9 DoH và `one.one.one.one`; chế độ `load_balance`.
- **Cache**: bật, kích thước theo profile, cache tối ưu (optimistic) với TTL trả lời 30 s và tuổi tối đa 12 giờ. Đánh đổi: có thể trả lời cũ khi upstream lỗi.
- **Tính năng DNS**: DNSSEC bật (có thể gây SERVFAIL với một số tên miền lỗi), `refuse_any` bật, `blocked_hosts` chặn các truy vấn nhận diện máy chủ.
- **Bộ lọc**: một filter duy nhất là Master tại `$AGH_DIR/userfilters/validated.txt`, id 1900000001. Không có quy tắc người dùng và không có danh sách cho phép.
- **Nhật ký truy vấn và thống kê**: bật, giữ 30 ngày. Query log là đầu vào của qlog-intel.
- **TLS**: chỉ bật khi có đủ `--tls-host`, `--tls-cert`, `--tls-key`. IDE không kèm chứng chỉ. `--doh` phục vụ DoH trên địa chỉ lắng nghe; `IDE_DOH` ghi nhận cổng 443 có được phục vụ hay không.

## Module relay (tùy chọn)

Chỉ hoạt động khi đặt `IDE_NEXTDNS_ID`. Renderer thêm upstream cho các miền YouTube và googlevideo qua `tls://<ID>.dns.nextdns.io`. Relay không chặn quảng cáo chèn trong luồng video (SSAI), và vị thế về điều khoản dịch vụ chưa được xác minh. Xem [LIMITATIONS.md](LIMITATIONS.md).

## Lệnh

| Việc | Lệnh |
|------|------|
| Xem cấu hình | `sudo ide config show` |
| Đọc một khóa | `sudo ide config get IDE_DNS_ADDR` |
| Kiểm tra sau khi sửa | `sudo ide doctor` |

Sửa `ide.conf` không tự nạp lại dịch vụ. Khởi động lại unit bị ảnh hưởng sau khi thay đổi.
