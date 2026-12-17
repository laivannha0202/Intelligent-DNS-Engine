# Installation guide

This guide covers installing Intelligent-DNS-Engine on a Linux VPS, pointing your devices at it, and the requirements for encrypted DNS. For the shortest path see [QUICK_START.md](QUICK_START.md).

Do not run `curl ... | bash`. Install from a tagged release, verify the checksum, read the script, then run it.

## Requirements and preflight

`installer/preflight.sh` (run by `install.sh`) checks:

| Check | Result |
|---|---|
| RAM below 700 MiB | blocks |
| Free disk below 3072 MiB | blocks |
| Python below 3.8 | blocks |
| No systemd | blocks |
| Port 53 already in use on the listen address | blocks |
| No swap | warns |
| Ubuntu 20.04 | warns (allowed, not recommended for new public hosts) |
| OS not in the tested list | warns |

Tested: Ubuntu 20.04, 22.04, 24.04. Debian is not tested. The integration test passed 85/85 on Ubuntu 20.04.5, 22.04.5 and 24.04.5 under WSL2 with systemd (x86_64); ARM64 is emulated only (see [Status](../README.md#15-testing-and-validation)).

Port 53 detection ignores this installation's own AdGuard Home listener, so re-running or repairing an install is not blocked by it.

Profile is chosen from RAM unless you pass `--profile`:

| RAM | Profile | AdGuard Home cache |
|---|---|---|
| below 1500 MiB | `lite` | 32 MiB |
| below 4000 MiB | `balanced` | 64 MiB |
| 4000 MiB or more | `performance` | 128 MiB |

The `lite` profile was measured on a 2 vCPU / 952 MiB host: AdGuard Home RSS about 175–183 MiB with a 577,697-rule Master, idle `MemAvailable` about 414–444 MiB.

## 1. Get a verified release

Pick a tag from the repository's releases (for example `v1.0.0-rc.2`). Releases are built locally with `tools/build-release.sh`, which writes `intelligent-dns-engine-<tag>.tar.gz`, a `.zip`, `MANIFEST.json`, `RELEASE_NOTES.md` and `SHA256SUMS` to `dist/`, built with `git archive` from the tagged commit, so only tracked files are included. A GitHub Release, if one is created, is uploaded manually from `dist/`. Verify a build with `tools/verify-release.sh [dist] [--rebuild]`.

The repository is private. Clone the tag (HTTPS shown; the SSH URL works the same way):

```bash
git clone --branch v1.0.0-rc.2 --depth 1 https://github.com/laivannha0202/Intelligent-DNS-Engine.git
cd Intelligent-DNS-Engine
git describe --tags --exact-match        # must print v1.0.0-rc.2
cat VERSION                              # must print 1.0.0-rc.2
```

Authenticate with one of these, never by putting a token in the URL:

- HTTPS: git asks for your GitHub username and, as the password, a read-only fine-grained token with Contents: Read on this repository. Use a git credential helper or your OS keychain (`git config --global credential.helper ...`) if you do not want to be prompted each time.
- SSH with a read-only deploy key, for example:

```bash
GIT_SSH_COMMAND='ssh -i /path/to/YOUR_DEPLOY_KEY -o IdentitiesOnly=yes' \
  git clone --branch v1.0.0-rc.2 --depth 1 git@github.com:laivannha0202/Intelligent-DNS-Engine.git
```

Optional: if a GitHub Release exists for the tag, `tools/fetch-release.sh` downloads its assets, verifies `SHA256SUMS`, and checks that `VERSION` inside the archive equals the tag. It reads the token from the environment and never prints it:

```bash
read -rs GITHUB_TOKEN && export GITHUB_TOKEN     # paste the token; nothing is echoed
bash tools/fetch-release.sh v1.0.0-rc.2 /tmp/ide-release
unset GITHUB_TOKEN
```

Copy the verified tree to the server (`YOUR_HOST` is your server):

```bash
scp -r Intelligent-DNS-Engine YOUR_USER@YOUR_HOST:/tmp/
ssh YOUR_USER@YOUR_HOST
sudo mkdir -p /opt/src && sudo cp -r /tmp/Intelligent-DNS-Engine /opt/src/
cd /opt/src/Intelligent-DNS-Engine
```

## 2. Dry run

```bash
sudo ./installer/install.sh --dry-run --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

`--dry-run` runs preflight and prints the plan without changing the system.

To stage files without starting services, use `--destdir`. It writes to a directory you choose, starts nothing, skips the systemd check in preflight, and can be run twice with identical results:

```bash
sudo ./installer/install.sh --destdir /tmp/ide-stage --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24 -y
```

## 3. Install

```bash
sudo ./installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

### Installer flags

Guided mode: `-i` or `--interactive` starts a wizard. It also starts by itself when you run `install.sh` with no arguments in a terminal. The wizard asks for the profile, the Vietnam overlay, whether this machine alone or other devices may query (other devices need a listen address and at least one allowed client CIDR), encrypted DNS (hostname, certificate, key, and optional DoH), and an optional NextDNS id. It prints the installation plan and asks you to confirm. `-y` skips all prompts.

| Flag | Default | Meaning |
|---|---|---|
| `--profile lite\|balanced\|performance` | chosen from RAM | Resource profile |
| `--vietnam` | off | Adds the ABPVN source (id 647) and Vietnamese-service exclusions |
| `--prefix DIR` | `/opt/intelligent-dns-engine` | Engine install location (`IDE_HOME`) |
| `--agh-dir DIR` | `/opt/AdGuardHome` | AdGuard Home location (`AGH_DIR`) |
| `--listen-ip IP` | `127.0.0.1` | DNS listen address |
| `--allow-client CIDR` | none | Client network allowed to query. Repeatable. Required for a non-loopback `--listen-ip` |
| `--admin-bind ADDR:PORT` | `127.0.0.1:3000` | Admin UI bind address |
| `--tls-host NAME` | none | Hostname for DoH/DoT/DoQ. Give it with `--tls-cert` and `--tls-key`; exit 64 otherwise |
| `--tls-cert FILE` | none | Certificate chain for `--tls-host`. Must be readable |
| `--tls-key FILE` | none | Private key for `--tls-host`. Must be readable |
| `--doh` | off | Serve DoH on the listen address. Needs the three TLS options. See below |
| `--nextdns-id ID` | none | Enables the optional NextDNS relay module |
| `--skip-bootstrap` | off | Do not build the first Master |
| `--no-agh-install` | off | Do not install AdGuard Home (it must already exist) |
| `--migrate` | off | Adopt an existing AdGuard Home; see [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md) |
| `--repair` | off | Re-apply files to an existing install |
| `--dry-run` | off | Plan only |
| `-i`, `--interactive` | off | Guided wizard (also starts with no arguments on a terminal) |
| `-y`, `--non-interactive` | off | No prompts |
| `--destdir DIR` | none | Stage files without starting services |

Behaviour to know:

- The installer refuses to overwrite an existing AdGuard Home without `--migrate`.
- The installer refuses a non-loopback `--listen-ip` without `--allow-client`. There is no open resolver by default.
- Without `--doh`, a non-loopback `--listen-ip` gets DoT (853/TCP) and DoQ (853/UDP) on that address, while DoH (443) stays on `127.0.0.1`. With `--doh`, the admin web UI also binds the listen address (`--admin-bind` becomes `<listen-ip>:3000` unless you pass `--admin-bind` yourself), and AdGuard Home serves DoH and the web UI on the same HTTPS listener. Restrict port 443 (and 3000) in your firewall. The admin password is still required.
- `/etc/ide/ide.conf` records `IDE_DOH=1` when the listen address is loopback or `--doh` is given, otherwise `IDE_DOH=0`. The healthcheck tests port 443 only when `IDE_DOH=1`.
- Installing the same `VERSION` again is a no-op. A different `VERSION` should go through `upgrade.sh`.
- `--repair` re-applies engine files and units, keeping the existing `ide.conf`, `AdGuardHome.yaml` and Master. Use the original installation paths. After a keep-data uninstall (`VERSION.uninstalled` exists), reinstall needs `--repair`.
- The pinned AdGuard Home version is in `installer/versions.env` (currently `v1.0.2`). It is downloaded over HTTPS and checked against the vendor `checksums.txt`.
- The Tranco ranking and the Public Suffix List are downloaded at install time and are not redistributed.
- The first Master is built by `engine/bootstrap.sh` before AdGuard Home first starts. An undo stack rolls back changes if the install fails.
- The installer log is `/var/log/ide-install.log`.
- The admin password is random and written to `/root/.ide-admin-credentials` (mode 0600).

### TLS options are checked

`install.sh` checks the TLS options before it changes anything:

- `--tls-host`, `--tls-cert` and `--tls-key` must be given together. Otherwise the installer exits with status 64.
- The certificate and key files must be readable (not checked with `--dry-run`). Otherwise the installer exits with status 64.
- `--doh` without the three TLS options exits with status 64.

Check afterwards; `enabled: true` should appear under `tls:`:

```bash
sudo ide config get IDE_TLS_HOST
sudo ide config get IDE_DOH
grep -A3 '^tls:' /opt/AdGuardHome/AdGuardHome.yaml
```

Certificates are yours. The project does not ship or generate them.

### Installed locations

| Path | Contents |
|---|---|
| `/opt/intelligent-dns-engine` (`IDE_HOME`) | Scripts (`scripts/`), `config/`, `filters/`, `staging/`, `logs/`, `reports/` |
| `/opt/AdGuardHome` (`AGH_DIR`) | `AdGuardHome.yaml`, `userfilters/validated.txt` (the Master) |
| `/etc/ide/ide.conf` | Host values (IDE_HOME, AGH_DIR, IDE_DNS_ADDR, IDE_IFACE, IDE_TLS_HOST, IDE_NEXTDNS_ID, IDE_BACKUP_DIR, limits) |
| `/var/backups/ide` | Backups (`IDE_BACKUP_DIR`) |
| `/root/.ide-admin-credentials` | Admin password (0600) |

## 4. Verify

```bash
ide status
ide doctor
ide health
dig @203.0.113.10 pagead2.googlesyndication.com +short   # 0.0.0.0 when the Master is active
```

`ide doctor` retries the DNS healthcheck three times before reporting a failure, so one transient failure does not fail the check.

The admin UI is reachable only from the server itself by default. Use an SSH tunnel:

```bash
ssh -L 3000:127.0.0.1:3000 YOUR_USER@YOUR_HOST
# then open http://127.0.0.1:3000 on your workstation
```

## 5. Firewall

The project does not configure a firewall. Open the DNS port only to the clients you allow, for example with `ufw`:

```bash
sudo ufw allow from 198.51.100.0/24 to any port 53 proto udp
sudo ufw allow from 198.51.100.0/24 to any port 53 proto tcp
sudo ufw allow from 198.51.100.0/24 to any port 853 proto tcp   # only if DoT is enabled
sudo ufw allow from 198.51.100.0/24 to any port 853 proto udp   # only if DoQ is enabled
sudo ufw allow from 198.51.100.0/24 to any port 443 proto tcp   # only if DoH is enabled
```

Do not open 53 to the whole Internet. Keep the admin port (3000) closed to the network.

## 6. Encrypted DNS (DoH, DoT, DoQ)

Requirements, all of which are yours to provide:

- A DNS hostname you control (for example `dns.example.com`) that resolves to the server.
- A certificate and private key valid for that hostname, readable by the AdGuard Home process.
- Reachable ports: 443/TCP for DoH, 853/TCP for DoT, 853/UDP for DoQ. DoH is reachable from clients only with `--doh` and a non-loopback `--listen-ip`. DoQ is configured but has not been tested with a client.
- Installation with `--tls-host dns.example.com --tls-cert FILE --tls-key FILE`. Add `--doh` to serve DoH on the listen address.

Endpoints once TLS is enabled:

| Protocol | Endpoint |
|---|---|
| DoH | `https://dns.example.com/dns-query` |
| DoT | `dns.example.com` (port 853) |
| DoQ | `quic://dns.example.com` (port 853 UDP) |

Client configuration below is from general platform documentation. The project has not tested any client step in this section; check your device's current settings screen.

## 7. Router

Set the DNS server in the router's LAN or DHCP settings to your server address (`203.0.113.10`). Devices then get it on their next DHCP lease (renew the lease or reconnect to see the change).

Also:

- The router's own queries and the clients must be inside the `--allow-client` CIDR.
- If your ISP sends IPv6 DNS through router advertisements, IPv6 clients can bypass the resolver. Either configure IPv6 DNS the same way or disable IPv6 DNS on those clients.
- Some devices use hard-coded DNS or their own encrypted DNS. These bypass the resolver; the project cannot block that.
- Measured in one home setup: the router's own resolver returned real addresses for 13 of 13 ad hosts, while the VPS returned sinks for 13 of 13. The router path is not filtered. Pointing the router at the VPS is an owner action; check the router's DNS setting.

## 8. Android (Private DNS)

Android's "Private DNS" uses DoT and needs a hostname with a valid certificate.

1. Complete section 6 (TLS on `dns.example.com`).
2. On the device: Settings → Network & internet → Private DNS → "Private DNS provider hostname" → enter `dns.example.com`.
3. Check: open a site on the blocklist in Chrome, or run a DNS test app against `dns.example.com`.

Private DNS applies to the device on any network. The DoT port 853 must be reachable from the device.

## 9. iPhone and iPad (iOS / iPadOS)

Two options, neither tested by the project:

- **Plain DNS on one Wi-Fi network**: Settings → Wi-Fi → (network) info icon → Configure DNS → Manual → add `203.0.113.10`. This only works if the phone is inside an allowed client CIDR and can reach port 53 on the server. It does not apply on mobile data.
- **Encrypted DNS (DoH/DoT)**: install a DNS settings configuration profile that points to `https://dns.example.com/dns-query` (DoH) or `dns.example.com` (DoT). Create the profile yourself, for example with a profile generator you trust. The project does not ship a profile. Profiles apply on all networks.

Limits: iOS and iPadOS cannot use a plain DNS server on mobile data through the Wi-Fi setting, and some apps ignore system DNS.

## 10. Windows 11 (DoH)

Windows 11 can use DNS over HTTPS for a server you choose. This requires the DoH endpoint from section 6 and a certificate trusted by Windows.

1. Settings → Network & internet → (Ethernet or Wi-Fi) → Hardware properties → DNS server assignment → Edit.
2. Set to Manual, IPv4 on. Preferred DNS: `203.0.113.10`. Preferred DNS encryption: On (manual template), template `https://dns.example.com/dns-query`.
3. Check with `nslookup pagead2.googlesyndication.com` (expect `0.0.0.0`).

Windows falls back to unencrypted DNS if the template is unreachable, depending on the "Allow fallback" setting. Verify the setting you chose.

## 11. macOS

- **Plain DNS**: System Settings → Network → (Wi-Fi) → Details → DNS → add `203.0.113.10`.
- **Encrypted DNS**: install a DNS settings configuration profile (DoH `https://dns.example.com/dns-query` or DoT `dns.example.com`) that you create yourself. The project does not ship a profile.

Check with `dscacheutil -q host -a name pagead2.googlesyndication.com` after flushing the cache, or with `dig`.

## 12. Custom rules and allowlist

### Block rules

Add operator-verified rules to `config/custom-block.txt` in the repository's installed copy (`$IDE_HOME/config/custom-block.txt`). Lines starting with `!` or `#` are comments. The file is read by `engine/deduplicate.py` as a source (id 1900000099) and goes through all update gates. Apply it with:

```bash
sudo ide update
```

Recommendation: add a rule only with evidence, such as a query-log entry or a reproduced problem, and write the evidence in a comment above the rule.

### Rules in the AdGuard Home UI

Do not add rules in the AdGuard Home UI. The publish gate requires `user_rules` and `whitelist_filters` to be empty and stops with `review production drift` otherwise.

### Allowlist: what actually applies

This version has no operator allowlist applied to the served Master. The files below have specific, narrower roles:

| File | Used by | Effect |
|---|---|---|
| `config/p3-exclude.txt` | `engine/deduplicate.py` | Names listed here (a registrable domain, or an exact host) are kept out of hosts-style lists converted from `convert: plain` sources. It does not remove rules from adblock-format sources |
| `filters/custom-allow.txt` | `engine/qlog_intel.py` (and backed up) | Names listed here are never suggested as candidates by query-log intelligence. It does not allow anything in the Master. The file is not created by the installer |
| `config/qlog-fp.txt` | `engine/qlog_intel.py` | Operator false-positive history. Listed names are suppressed permanently from candidates |
| `config/qlog-exclude-clients.txt` | `engine/deduplicate.py`, `engine/qlog_intel.py` | Client IPs excluded from usage evidence (for example benchmark hosts). If absent, the installer's self addresses are used |

If a legitimate site is blocked by a source list, you must change the source set (`config/sources.json`) or use `config/p3-exclude.txt` for hosts-style sources, then run `sudo ide update`. Document the evidence in the commit message.

## 13. Automatic and manual updates

The Master updates on a schedule, and you can trigger it yourself:

```bash
sudo ide update
```

The update runs through `engine/ide-run.sh --heavy` and the shared `update.lock`. If the governor defers it, the command exits 75 (see [TROUBLESHOOTING.md](TROUBLESHOOTING.md)).

Timers (`systemd/*.timer`; all are `Persistent=true` with a random delay):

| Timer | Schedule (UTC) | Task |
|---|---|---|
| `ide-health` | every 5 min | `health-tick.sh`, not blocked by the update lock |
| `ide-master-update` | 05, 11, 17, 23:15 +≤20 min | Build and publish the Master |
| `ide-qlog-intel` | daily 03:40 +≤15 min | Read-only query-log report |
| `ide-source-watch` | Sunday 03:30 +≤30 min | Watch sources |
| `ide-discover` | Monday 02:20 +≤60 min | Discover sources and promote at most one (`--promote`) |
| `ide-quality` | 1st of month 04:10 +≤45 min | Source quality, retires proven-redundant sources (`--apply`) |
| `ide-retention` | daily 06:50 +≤30 min | Bounded disk use (`--apply`) |
| `ide-backup` | Sunday 01:30 +≤30 min | Backup |
| `ide-report` | daily 07:10 +≤20 min | Health report |
| `ide-relay-health` | every 30 min | No-op unless `IDE_NEXTDNS_ID` is set |

Heavy tasks share `update.lock`, so update, discovery, quality, retention and backup never run at the same time. Health checks use their own lock.

Logs:

```bash
ide logs                       # engine logs
ide logs ide-master-update     # one unit
systemctl list-timers 'ide-*'
```

Reports are written to `$IDE_HOME/reports/`.

## 14. Benchmark

```bash
ide benchmark --help
```

`ide benchmark` runs `performance/dns_bench.py`. `performance/dns_transport_bench.py` measures UDP, TCP, DoT and DoH latency. DoQ is not measured in the project's runs. See [performance/README.md](../performance/README.md) for the flags and the host sets. The PowerShell 7 path (`performance/cdn-bench.ps1`) is not tested.

## 15. Rollback

```bash
sudo ide rollback
```

Re-publishes `filters/previous` as the Master and reloads AdGuard Home natively. It refuses to run while a candidate is pending (`filters/pending`), and waits for the update lock (exit 75 if busy).

## 16. Backup, restore and upgrade

See [BACKUP_RESTORE.md](BACKUP_RESTORE.md) before upgrading.

Upgrade from a newer release tag (verify it first, as in section 1):

```bash
cd /opt/src/intelligent-dns-engine-NEW
sudo ./installer/upgrade.sh
```

`upgrade.sh` takes a backup, installs the engine files, re-renders units, runs `ide doctor`, and restores the scripts, units and `VERSION` if it fails. The integration test (WSL2, Ubuntu 20.04, 22.04 and 24.04) covers a failed upgrade that rolls back and a healthy upgrade. It has not been run on a production host.

## 17. Uninstall

```bash
cd /opt/src/intelligent-dns-engine
sudo ./installer/uninstall.sh
```

Data is kept by default. `--purge` removes engine data; `--remove-agh` also removes AdGuard Home. The integration test (WSL2) covers keep-data uninstall, repair and purge. It has not been run on a production host. Uninstall marks the install with `VERSION.uninstalled`; a reinstall then needs `install.sh --repair`. Take a backup first.

---

## Tiếng Việt

Hướng dẫn này bao gồm cài đặt Intelligent-DNS-Engine trên VPS Linux, trỏ thiết bị về máy chủ, và yêu cầu cho DNS mã hóa. Cách nhanh nhất xem [QUICK_START.md](QUICK_START.md).

Không chạy `curl ... | bash`. Cài từ bản phát hành có tag, kiểm tra checksum, đọc script rồi mới chạy.

## Yêu cầu và kiểm tra trước

`installer/preflight.sh` (do `install.sh` chạy) kiểm tra:

| Kiểm tra | Kết quả |
|---|---|
| RAM dưới 700 MiB | chặn |
| Đĩa trống dưới 3072 MiB | chặn |
| Python dưới 3.8 | chặn |
| Không có systemd | chặn |
| Cổng 53 đã bị chiếm trên địa chỉ lắng nghe | chặn |
| Không có swap | cảnh báo |
| Ubuntu 20.04 | cảnh báo (cho phép, không khuyến nghị cho máy mới hướng Internet) |
| Hệ điều hành không nằm trong danh sách đã kiểm thử | cảnh báo |

Đã kiểm thử: Ubuntu 20.04, 22.04, 24.04. Chưa kiểm thử Debian. Integration test đạt 85/85 trên Ubuntu 20.04.5, 22.04.5 và 24.04.5 dưới WSL2 có systemd (x86_64); ARM64 chỉ giả lập (xem [Trạng thái](../README.vi.md#15-kiểm-thử-và-xác-thực)).

Kiểm tra cổng 53 bỏ qua listener AdGuard Home của chính bản cài đặt này, nên chạy lại hoặc sửa chữa cài đặt không bị nó chặn.

Hồ sơ được chọn theo RAM nếu không truyền `--profile`:

| RAM | Hồ sơ | Bộ nhớ đệm AdGuard Home |
|---|---|---|
| dưới 1500 MiB | `lite` | 32 MiB |
| dưới 4000 MiB | `balanced` | 64 MiB |
| từ 4000 MiB trở lên | `performance` | 128 MiB |

Hồ sơ `lite` được đo trên máy 2 vCPU / 952 MiB: RSS của AdGuard Home khoảng 175–183 MiB với Master 577.697 quy tắc, `MemAvailable` khi nhàn rỗi khoảng 414–444 MiB.

## 1. Lấy bản phát hành đã xác minh

Chọn một tag từ mục releases của kho mã (ví dụ `v1.0.0-rc.2`). Bản phát hành được build cục bộ bằng `tools/build-release.sh`, ghi vào `dist/` gồm `intelligent-dns-engine-<tag>.tar.gz`, `.zip`, `MANIFEST.json`, `RELEASE_NOTES.md` và `SHA256SUMS`, dựng bằng `git archive` từ commit có tag, nên chỉ chứa tệp đã được theo dõi. GitHub Release, nếu được tạo, được tải lên thủ công từ `dist/`. Xác minh bản build bằng `tools/verify-release.sh [dist] [--rebuild]`.

Kho mã là riêng tư. Clone đúng tag (HTTPS được hiển thị; URL SSH dùng tương tự):

```bash
git clone --branch v1.0.0-rc.2 --depth 1 https://github.com/laivannha0202/Intelligent-DNS-Engine.git
cd Intelligent-DNS-Engine
git describe --tags --exact-match        # phải in v1.0.0-rc.2
cat VERSION                              # phải in 1.0.0-rc.2
```

Xác thực bằng một trong các cách sau, không bao giờ đặt token vào URL:

- HTTPS: git hỏi tên người dùng GitHub và, làm mật khẩu, một token fine-grained chỉ đọc có Contents: Read trên kho này. Dùng git credential helper hoặc trình quản lý khóa của hệ điều hành (`git config --global credential.helper ...`) nếu không muốn bị hỏi mỗi lần.
- SSH với deploy key chỉ đọc, ví dụ:

```bash
GIT_SSH_COMMAND='ssh -i /path/to/YOUR_DEPLOY_KEY -o IdentitiesOnly=yes' \
  git clone --branch v1.0.0-rc.2 --depth 1 git@github.com:laivannha0202/Intelligent-DNS-Engine.git
```

Tùy chọn: nếu đã có GitHub Release cho tag, `tools/fetch-release.sh` tải tài sản, kiểm tra `SHA256SUMS` và kiểm tra `VERSION` trong tệp nén khớp với tag. Script đọc token từ biến môi trường và không in ra:

```bash
read -rs GITHUB_TOKEN && export GITHUB_TOKEN     # dán token; không hiển thị
bash tools/fetch-release.sh v1.0.0-rc.2 /tmp/ide-release
unset GITHUB_TOKEN
```

Sao chép cây đã xác minh lên máy chủ (`YOUR_HOST` là máy chủ của bạn):

```bash
scp -r Intelligent-DNS-Engine YOUR_USER@YOUR_HOST:/tmp/
ssh YOUR_USER@YOUR_HOST
sudo mkdir -p /opt/src && sudo cp -r /tmp/Intelligent-DNS-Engine /opt/src/
cd /opt/src/Intelligent-DNS-Engine
```

## 2. Chạy thử (dry run)

```bash
sudo ./installer/install.sh --dry-run --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

`--dry-run` chạy kiểm tra trước và in kế hoạch mà không thay đổi hệ thống.

Để đặt tệp vào một thư mục mà không khởi động dịch vụ, dùng `--destdir`. Lệnh ghi vào thư mục bạn chọn, không khởi động gì, bỏ qua kiểm tra systemd trong kiểm tra trước, và chạy hai lần cho kết quả giống nhau:

```bash
sudo ./installer/install.sh --destdir /tmp/ide-stage --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24 -y
```

## 3. Cài đặt

```bash
sudo ./installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

### Tham số của trình cài đặt

Chế độ hướng dẫn: `-i` hoặc `--interactive` mở trình hướng dẫn. Trình hướng dẫn cũng tự chạy khi bạn chạy `install.sh` không có tham số trong terminal. Nó hỏi hồ sơ, lớp phủ Việt Nam, máy này một mình hay thiết bị khác được truy vấn (thiết bị khác cần địa chỉ lắng nghe và ít nhất một CIDR client được phép), DNS mã hóa (tên máy, chứng chỉ, khóa, và DoH tùy chọn), và NextDNS id tùy chọn. Trình hướng dẫn in kế hoạch cài đặt và yêu cầu xác nhận. `-y` bỏ qua mọi câu hỏi.

| Tham số | Mặc định | Ý nghĩa |
|---|---|---|
| `--profile lite\|balanced\|performance` | chọn theo RAM | Hồ sơ tài nguyên |
| `--vietnam` | tắt | Thêm nguồn ABPVN (id 647) và loại trừ dịch vụ Việt Nam |
| `--prefix DIR` | `/opt/intelligent-dns-engine` | Vị trí cài engine (`IDE_HOME`) |
| `--agh-dir DIR` | `/opt/AdGuardHome` | Vị trí AdGuard Home (`AGH_DIR`) |
| `--listen-ip IP` | `127.0.0.1` | Địa chỉ lắng nghe DNS |
| `--allow-client CIDR` | không có | Mạng client được phép truy vấn. Lặp lại được. Bắt buộc khi `--listen-ip` không phải loopback |
| `--admin-bind ADDR:PORT` | `127.0.0.1:3000` | Địa chỉ gắn giao diện quản trị |
| `--tls-host NAME` | không có | Tên máy cho DoH/DoT/DoQ. Phải đi kèm `--tls-cert` và `--tls-key`; nếu không, thoát với mã 64 |
| `--tls-cert FILE` | không có | Chuỗi chứng chỉ cho `--tls-host`. Phải đọc được |
| `--tls-key FILE` | không có | Khóa riêng cho `--tls-host`. Phải đọc được |
| `--doh` | tắt | Phục vụ DoH trên địa chỉ lắng nghe. Cần ba tùy chọn TLS. Xem bên dưới |
| `--nextdns-id ID` | không có | Bật mô-đun chuyển tiếp NextDNS tùy chọn |
| `--skip-bootstrap` | tắt | Không dựng Master đầu tiên |
| `--no-agh-install` | tắt | Không cài AdGuard Home (phải đã có sẵn) |
| `--migrate` | tắt | Tiếp nhận AdGuard Home đang có; xem [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md) |
| `--repair` | tắt | Áp dụng lại tệp cho một cài đặt có sẵn |
| `--dry-run` | tắt | Chỉ lập kế hoạch |
| `-i`, `--interactive` | tắt | Trình hướng dẫn (cũng tự chạy khi không có tham số trong terminal) |
| `-y`, `--non-interactive` | tắt | Không hỏi |
| `--destdir DIR` | không có | Đặt tệp vào thư mục, không khởi động dịch vụ |

Hành vi cần biết:

- Trình cài đặt từ chối ghi đè AdGuard Home đang có nếu không có `--migrate`.
- Trình cài đặt từ chối `--listen-ip` không phải loopback nếu không có `--allow-client`. Mặc định không có bộ phân giải mở.
- Khi không có `--doh`, `--listen-ip` không phải loopback nhận DoT (853/TCP) và DoQ (853/UDP) trên địa chỉ đó, còn DoH (443) vẫn ở `127.0.0.1`. Với `--doh`, giao diện quản trị cũng gắn vào địa chỉ lắng nghe (`--admin-bind` thành `<listen-ip>:3000`, trừ khi bạn tự truyền `--admin-bind`), và AdGuard Home phục vụ DoH và giao diện quản trị trên cùng một listener HTTPS. Hãy giới hạn cổng 443 (và 3000) bằng tường lửa. Mật khẩu quản trị vẫn bắt buộc.
- `/etc/ide/ide.conf` ghi `IDE_DOH=1` khi địa chỉ lắng nghe là loopback hoặc có `--doh`, ngược lại ghi `IDE_DOH=0`. Healthcheck chỉ kiểm tra cổng 443 khi `IDE_DOH=1`.
- Cài lại cùng `VERSION` là không làm gì. `VERSION` khác nên dùng `upgrade.sh`.
- `--repair` áp dụng lại tệp engine và unit, giữ `ide.conf`, `AdGuardHome.yaml` và Master hiện có. Dùng đúng đường dẫn cài đặt ban đầu. Nếu đã gỡ cài đặt và giữ dữ liệu (có `VERSION.uninstalled`), cài lại cần `--repair`.
- Phiên bản AdGuard Home được ghim trong `installer/versions.env` (hiện là `v1.0.2`). Tệp được tải qua HTTPS và kiểm tra với `checksums.txt` của nhà cung cấp.
- Danh sách xếp hạng Tranco và Public Suffix List được tải khi cài và không được phân phối lại.
- Master đầu tiên do `engine/bootstrap.sh` dựng trước khi AdGuard Home khởi động lần đầu. Ngăn xếp hoàn tác sẽ khôi phục thay đổi nếu cài đặt thất bại.
- Nhật ký cài đặt: `/var/log/ide-install.log`.
- Mật khẩu quản trị ngẫu nhiên, ghi vào `/root/.ide-admin-credentials` (quyền 0600).

### Tùy chọn TLS được kiểm tra

`install.sh` kiểm tra các tùy chọn TLS trước khi thay đổi gì:

- `--tls-host`, `--tls-cert` và `--tls-key` phải được truyền cùng nhau. Nếu không, trình cài đặt thoát với mã 64.
- Tệp chứng chỉ và khóa phải đọc được (không kiểm tra khi `--dry-run`). Nếu không, trình cài đặt thoát với mã 64.
- `--doh` mà thiếu ba tùy chọn TLS sẽ thoát với mã 64.

Kiểm tra sau khi cài; `enabled: true` phải xuất hiện dưới `tls:`:

```bash
sudo ide config get IDE_TLS_HOST
sudo ide config get IDE_DOH
grep -A3 '^tls:' /opt/AdGuardHome/AdGuardHome.yaml
```

Chứng chỉ thuộc về bạn. Dự án không cung cấp hay tạo chứng chỉ.

### Vị trí đã cài

| Đường dẫn | Nội dung |
|---|---|
| `/opt/intelligent-dns-engine` (`IDE_HOME`) | Script (`scripts/`), `config/`, `filters/`, `staging/`, `logs/`, `reports/` |
| `/opt/AdGuardHome` (`AGH_DIR`) | `AdGuardHome.yaml`, `userfilters/validated.txt` (Master) |
| `/etc/ide/ide.conf` | Giá trị của máy (IDE_HOME, AGH_DIR, IDE_DNS_ADDR, IDE_IFACE, IDE_TLS_HOST, IDE_NEXTDNS_ID, IDE_BACKUP_DIR, giới hạn) |
| `/var/backups/ide` | Bản sao lưu (`IDE_BACKUP_DIR`) |
| `/root/.ide-admin-credentials` | Mật khẩu quản trị (0600) |

## 4. Kiểm tra

```bash
ide status
ide doctor
ide health
dig @203.0.113.10 pagead2.googlesyndication.com +short   # 0.0.0.0 khi Master đang hoạt động
```

`ide doctor` thử lại kiểm tra DNS ba lần trước khi báo lỗi, nên một lỗi tạm thời không làm hỏng kết quả.

Mặc định giao diện quản trị chỉ truy cập được từ chính máy chủ. Dùng đường hầm SSH:

```bash
ssh -L 3000:127.0.0.1:3000 YOUR_USER@YOUR_HOST
# sau đó mở http://127.0.0.1:3000 trên máy của bạn
```

## 5. Tường lửa

Dự án không cấu hình tường lửa. Chỉ mở cổng DNS cho các client được phép, ví dụ với `ufw`:

```bash
sudo ufw allow from 198.51.100.0/24 to any port 53 proto udp
sudo ufw allow from 198.51.100.0/24 to any port 53 proto tcp
sudo ufw allow from 198.51.100.0/24 to any port 853 proto tcp   # chỉ khi bật DoT
sudo ufw allow from 198.51.100.0/24 to any port 853 proto udp   # chỉ khi bật DoQ
sudo ufw allow from 198.51.100.0/24 to any port 443 proto tcp   # chỉ khi bật DoH
```

Không mở cổng 53 cho toàn Internet. Giữ cổng quản trị (3000) đóng với mạng.

## 6. DNS mã hóa (DoH, DoT, DoQ)

Yêu cầu, tất cả do bạn cung cấp:

- Một tên miền DNS bạn kiểm soát (ví dụ `dns.example.com`) trỏ về máy chủ.
- Chứng chỉ và khóa riêng hợp lệ cho tên miền đó, tiến trình AdGuard Home đọc được.
- Các cổng truy cập được: 443/TCP cho DoH, 853/TCP cho DoT, 853/UDP cho DoQ. Client chỉ truy cập được DoH khi có `--doh` và `--listen-ip` không phải loopback. DoQ đã được cấu hình nhưng chưa kiểm thử với client.
- Cài đặt với `--tls-host dns.example.com --tls-cert FILE --tls-key FILE`. Thêm `--doh` để phục vụ DoH trên địa chỉ lắng nghe.

Điểm cuối khi TLS đã bật:

| Giao thức | Điểm cuối |
|---|---|
| DoH | `https://dns.example.com/dns-query` |
| DoT | `dns.example.com` (cổng 853) |
| DoQ | `quic://dns.example.com` (cổng 853 UDP) |

Các bước cấu hình client dưới đây lấy từ tài liệu chung của từng nền tảng. Dự án chưa kiểm thử bước client nào trong phần này; hãy đối chiếu với màn hình cài đặt hiện tại của thiết bị.

## 7. Router

Đặt DNS server trong cài đặt LAN hoặc DHCP của router thành địa chỉ máy chủ (`203.0.113.10`). Thiết bị sẽ nhận khi gia hạn DHCP (gia hạn lease hoặc kết nối lại để thấy thay đổi).

Lưu ý thêm:

- Router và các client phải nằm trong CIDR `--allow-client`.
- Nếu nhà mạng gửi DNS IPv6 qua router advertisement, client IPv6 có thể đi vòng qua bộ phân giải. Hoặc cấu hình DNS IPv6 tương tự, hoặc tắt DNS IPv6 trên các client đó.
- Một số thiết bị dùng DNS cố định hoặc DNS mã hóa riêng sẽ đi vòng qua bộ phân giải. Dự án không thể chặn điều đó.
- Đã đo trong một mạng gia đình: bộ phân giải của chính router trả địa chỉ thật cho 13/13 host quảng cáo, trong khi VPS trả về sink cho 13/13. Đường đi qua router không được lọc. Trỏ router về VPS là việc của chủ sở hữu; kiểm tra cài đặt DNS của router.

## 8. Android (Private DNS)

"Private DNS" của Android dùng DoT và cần một tên máy với chứng chỉ hợp lệ.

1. Hoàn tất mục 6 (TLS trên `dns.example.com`).
2. Trên thiết bị: Cài đặt → Mạng và Internet → Private DNS → "Private DNS provider hostname" → nhập `dns.example.com`.
3. Kiểm tra: mở một trang trong danh sách chặn trên Chrome, hoặc chạy ứng dụng kiểm tra DNS với `dns.example.com`.

Private DNS áp dụng cho thiết bị trên mọi mạng. Cổng DoT 853 phải truy cập được từ thiết bị.

## 9. iPhone và iPad (iOS / iPadOS)

Hai cách, dự án chưa kiểm thử cách nào:

- **DNS thường trên một mạng Wi-Fi**: Cài đặt → Wi-Fi → biểu tượng thông tin của mạng → Configure DNS → Manual → thêm `203.0.113.10`. Chỉ hoạt động nếu điện thoại nằm trong CIDR client được phép và truy cập được cổng 53 của máy chủ. Không áp dụng khi dùng dữ liệu di động.
- **DNS mã hóa (DoH/DoT)**: cài hồ sơ cấu hình DNS trỏ tới `https://dns.example.com/dns-query` (DoH) hoặc `dns.example.com` (DoT). Bạn tự tạo hồ sơ, ví dụ bằng một trình tạo hồ sơ đáng tin cậy. Dự án không cung cấp hồ sơ. Hồ sơ áp dụng trên mọi mạng.

Giới hạn: iOS và iPadOS không dùng được DNS thường qua cài đặt Wi-Fi khi đang dùng dữ liệu di động, và một số ứng dụng bỏ qua DNS của hệ thống.

## 10. Windows 11 (DoH)

Windows 11 có thể dùng DNS over HTTPS với máy chủ bạn chọn. Cần điểm cuối DoH ở mục 6 và chứng chỉ mà Windows tin cậy.

1. Cài đặt → Mạng và Internet → (Ethernet hoặc Wi-Fi) → Thuộc tính phần cứng → Phân bổ máy chủ DNS → Chỉnh sửa.
2. Chọn Manual, bật IPv4. Preferred DNS: `203.0.113.10`. Mã hóa DNS ưu tiên: On (manual template), mẫu `https://dns.example.com/dns-query`.
3. Kiểm tra với `nslookup pagead2.googlesyndication.com` (kỳ vọng `0.0.0.0`).

Windows có thể chuyển sang DNS không mã hóa nếu mẫu không truy cập được, tùy cài đặt "Allow fallback". Hãy kiểm tra cài đặt bạn đã chọn.

## 11. macOS

- **DNS thường**: Cài đặt hệ thống → Mạng → (Wi-Fi) → Chi tiết → DNS → thêm `203.0.113.10`.
- **DNS mã hóa**: cài hồ sơ cấu hình DNS (DoH `https://dns.example.com/dns-query` hoặc DoT `dns.example.com`) do bạn tự tạo. Dự án không cung cấp hồ sơ.

Kiểm tra bằng `dscacheutil -q host -a name pagead2.googlesyndication.com` sau khi xóa cache, hoặc bằng `dig`.

## 12. Quy tắc tùy chỉnh và danh sách cho phép

### Quy tắc chặn

Thêm quy tắc đã được người vận hành xác minh vào `config/custom-block.txt` trong bản đã cài (`$IDE_HOME/config/custom-block.txt`). Dòng bắt đầu bằng `!` hoặc `#` là chú thích. `engine/deduplicate.py` đọc tệp này như một nguồn (id 1900000099) và mọi cổng cập nhật đều áp dụng. Áp dụng bằng:

```bash
sudo ide update
```

Khuyến nghị: chỉ thêm quy tắc khi có bằng chứng, ví dụ một dòng nhật ký truy vấn hoặc một sự cố đã tái hiện, và ghi bằng chứng vào dòng chú thích phía trên quy tắc.

### Quy tắc trong giao diện AdGuard Home

Không thêm quy tắc trong giao diện AdGuard Home. Cổng xuất bản yêu cầu `user_rules` và `whitelist_filters` phải rỗng, nếu không sẽ dừng với `review production drift`.

### Danh sách cho phép: thực tế áp dụng thế nào

Phiên bản này không có danh sách cho phép của người vận hành áp dụng cho Master đang phục vụ. Các tệp dưới đây có vai trò hẹp hơn:

| Tệp | Dùng bởi | Tác dụng |
|---|---|---|
| `config/p3-exclude.txt` | `engine/deduplicate.py` | Tên miền được liệt kê (một tên miền gốc hoặc một host chính xác) bị loại khỏi danh sách kiểu hosts được chuyển từ nguồn `convert: plain`. Không xóa quy tắc của nguồn kiểu adblock |
| `filters/custom-allow.txt` | `engine/qlog_intel.py` (và được sao lưu) | Tên miền được liệt kê không bao giờ được đề xuất là ứng viên bởi phân tích nhật ký truy vấn. Không cho phép gì trong Master. Tệp không do trình cài đặt tạo |
| `config/qlog-fp.txt` | `engine/qlog_intel.py` | Lịch sử dương tính giả của người vận hành. Tên được liệt kê bị loại khỏi ứng viên vĩnh viễn |
| `config/qlog-exclude-clients.txt` | `engine/deduplicate.py`, `engine/qlog_intel.py` | IP client bị loại khỏi bằng chứng sử dụng (ví dụ máy đo hiệu năng). Nếu không có, dùng địa chỉ của chính máy chủ |

Nếu một trang hợp lệ bị chặn bởi một danh sách nguồn, bạn phải đổi tập nguồn (`config/sources.json`) hoặc dùng `config/p3-exclude.txt` cho nguồn kiểu hosts, rồi chạy `sudo ide update`. Ghi bằng chứng vào thông điệp commit.

## 13. Cập nhật tự động và thủ công

Master cập nhật theo lịch, và bạn cũng có thể kích hoạt:

```bash
sudo ide update
```

Cập nhật chạy qua `engine/ide-run.sh --heavy` và `update.lock` dùng chung. Nếu bộ điều tiết hoãn tác vụ, lệnh thoát với mã 75 (xem [TROUBLESHOOTING.md](TROUBLESHOOTING.md)).

Bộ hẹn giờ (`systemd/*.timer`; tất cả đều `Persistent=true` và có độ trễ ngẫu nhiên):

| Bộ hẹn giờ | Lịch (UTC) | Tác vụ |
|---|---|---|
| `ide-health` | mỗi 5 phút | `health-tick.sh`, không bị khóa cập nhật chặn |
| `ide-master-update` | 05, 11, 17, 23:15 +≤20 phút | Dựng và xuất bản Master |
| `ide-qlog-intel` | hằng ngày 03:40 +≤15 phút | Báo cáo nhật ký truy vấn, chỉ đọc |
| `ide-source-watch` | Chủ nhật 03:30 +≤30 phút | Theo dõi nguồn |
| `ide-discover` | Thứ Hai 02:20 +≤60 phút | Khám phá nguồn và thăng cấp tối đa một nguồn (`--promote`) |
| `ide-quality` | ngày 1 hằng tháng 04:10 +≤45 phút | Chất lượng nguồn, loại nguồn dư thừa đã được chứng minh (`--apply`) |
| `ide-retention` | hằng ngày 06:50 +≤30 phút | Giới hạn dung lượng đĩa (`--apply`) |
| `ide-backup` | Chủ nhật 01:30 +≤30 phút | Sao lưu |
| `ide-report` | hằng ngày 07:10 +≤20 phút | Báo cáo sức khỏe |
| `ide-relay-health` | mỗi 30 phút | Không làm gì trừ khi đặt `IDE_NEXTDNS_ID` |

Các tác vụ nặng dùng chung `update.lock`, nên cập nhật, khám phá, chất lượng, dọn dẹp và sao lưu không bao giờ chạy đồng thời. Kiểm tra sức khỏe dùng khóa riêng.

Nhật ký:

```bash
ide logs                       # nhật ký engine
ide logs ide-master-update     # một unit
systemctl list-timers 'ide-*'
```

Báo cáo được ghi vào `$IDE_HOME/reports/`.

## 14. Đo hiệu năng

```bash
ide benchmark --help
```

`ide benchmark` chạy `performance/dns_bench.py`. `performance/dns_transport_bench.py` đo độ trễ UDP, TCP, DoT và DoH. DoQ chưa được đo trong các lần chạy của dự án. Xem [performance/README.md](../performance/README.md) để biết tham số và các tập máy chủ. Đường PowerShell 7 (`performance/cdn-bench.ps1`) chưa được kiểm thử.

## 15. Quay lui (rollback)

```bash
sudo ide rollback
```

Đưa `filters/previous` trở lại làm Master và nạp lại AdGuard Home theo cách tự nhiên. Lệnh từ chối chạy khi đang có bản ứng viên chờ (`filters/pending`), và chờ khóa cập nhật (thoát với mã 75 nếu bận).

## 16. Sao lưu, khôi phục và nâng cấp

Xem [BACKUP_RESTORE.md](BACKUP_RESTORE.md) trước khi nâng cấp.

Nâng cấp lên tag mới hơn (xác minh trước, như mục 1):

```bash
cd /opt/src/intelligent-dns-engine-NEW
sudo ./installer/upgrade.sh
```

`upgrade.sh` sao lưu, cài các tệp engine, dựng lại unit, chạy `ide doctor`, và khôi phục script, unit và `VERSION` nếu thất bại. Integration test (WSL2, Ubuntu 20.04, 22.04 và 24.04) bao phủ trường hợp nâng cấp lỗi được rollback và nâng cấp thành công. Chưa chạy trên máy production.

## 17. Gỡ cài đặt

```bash
cd /opt/src/intelligent-dns-engine
sudo ./installer/uninstall.sh
```

Mặc định giữ dữ liệu. `--purge` xóa dữ liệu engine; `--remove-agh` xóa cả AdGuard Home. Integration test (WSL2) bao phủ gỡ cài đặt giữ dữ liệu, sửa chữa và purge. Chưa chạy trên máy production. Gỡ cài đặt đánh dấu bản cài đặt bằng `VERSION.uninstalled`; cài lại khi đó cần `install.sh --repair`. Hãy sao lưu trước.
