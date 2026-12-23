<p align="center"><img src="docs/assets/logo.svg" alt="Intelligent-DNS-Engine" width="760"></p>

<p align="center">
<img src="docs/assets/badge-version.svg" alt="version"> <img src="docs/assets/badge-status.svg" alt="status"> <img src="docs/assets/badge-adguardhome.svg" alt="AdGuard Home"> <img src="docs/assets/badge-license.svg" alt="license">
</p>

<p align="center">
<b>Self-hosted ad- and tracker-blocking DNS for a small VPS.</b><br>
Builds its own blocklist, tests it before publishing, and rolls back by itself.
</p>

<p align="center"><b>English</b> | <a href="README.vi.md">Tiếng Việt</a></p>

<p align="center">
<a href="#features">Features</a> · <a href="#quick-start">Quick start</a> · <a href="#usage">Usage</a> · <a href="#how-it-works">How it works</a> · <a href="#requirements">Requirements</a> · <a href="#performance">Performance</a> · <a href="#documentation">Documentation</a>
</p>

---

Intelligent-DNS-Engine manages an official, unmodified [AdGuard Home](https://github.com/AdguardTeam/AdGuardHome) binary. It adds the filtering pipeline, safety checks, automation and an installer around it.

> [!NOTE]
> `1.0.0-rc.10` is a **release candidate**, not a stable release. Read the [limitations](#limitations) before relying on it.

## Features

- **Blocking.** 21 curated sources (22 with the Vietnam overlay) for ads, trackers, telemetry, malware and phishing, merged into one list of about 577k rules.
- **Safe deduplication.** Rules are removed only when the result is provably identical. Exceptions, modifiers, regex and `badfilter` are never touched.
- **Gated publishing.** Every build is tested against the real AdGuard Home engine, then reloaded without restarting DNS. A failed check restores the last good list.
- **Automation.** systemd timers update the list four times a day, check health every 5 minutes, and handle backups, retention and source review.
- **Encrypted DNS.** DoT, DoQ and optional DoH with your own certificate.
- **Small footprint.** No Docker, database or extra resident daemon. Validated on 2 vCPU and 952 MiB RAM.
- **Transactional operations.** Install, upgrade, migration and restore roll back on failure.

## Quick start

You need a Linux server with systemd (Ubuntu 22.04 or 24.04 recommended), at least 700 MiB RAM and 3 GiB free disk.

```bash
git clone --branch v1.0.0-rc.10 --depth 1 https://github.com/laivannha0202/Intelligent-DNS-Engine.git
cd Intelligent-DNS-Engine
bash installer/install.sh --dry-run -y    # prints the plan, changes nothing
sudo bash installer/install.sh            # guided install
```

Check that it works:

```bash
sudo ide doctor
dig @127.0.0.1 example.com +short                      # a real address
dig @127.0.0.1 pagead2.googlesyndication.com +short    # 0.0.0.0 (blocked)
```

## Usage

### Serve other devices

By default only the server itself can query. A public listen address is refused unless you name the client networks. The installer does not change your firewall.

```bash
sudo bash installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

### Encrypted DNS

DoT and DoQ use port 853. `--doh` also serves DoH on 443, which shares the listener with the admin UI, so restrict that port in your firewall.

```bash
sudo bash installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24 \
  --tls-host dns.example.com \
  --tls-cert /etc/letsencrypt/live/dns.example.com/fullchain.pem \
  --tls-key  /etc/letsencrypt/live/dns.example.com/privkey.pem --doh
```

### Admin interface

It listens on `127.0.0.1:3000` only. Open an SSH tunnel, browse to `http://127.0.0.1:3000`, and change the generated password after the first login.

```bash
ssh -L 3000:127.0.0.1:3000 YOUR_USER@YOUR_SERVER
sudo cat /root/.ide-admin-credentials    # run on the server
```

### Commands

| Command | Purpose |
|---|---|
| `sudo ide status` · `sudo ide doctor` · `ide health` · `ide report` | State, diagnosis, DNS check, health report |
| `sudo ide update` | Build, test and publish the list now |
| `sudo ide rollback` | Publish the previous list again |
| `sudo ide source list\|quarantine\|review\|restore\|remove` | Manage sources |
| `sudo ide backup` · `ide verify-backup DIR` · `ide restore DIR` | Backup and restore |
| `ide drift` · `ide config show` · `ide logs` · `ide benchmark` | Drift, configuration, journal, benchmarks |

### Upgrade and uninstall

```bash
git fetch --depth 1 origin tag NEW_TAG && git checkout NEW_TAG
sudo bash installer/upgrade.sh      # backs up first, rolls back on failure

sudo bash installer/uninstall.sh    # keeps your data and AdGuard Home
```

For existing installations see the [migration guide](docs/MIGRATION_GUIDE.md).

### Configuration

Host settings live in `/etc/ide/ide.conf`. The installer picks a profile from the available RAM: `lite` (below 1.5 GiB), `balanced` (1.5 to 4 GiB) or `performance` (above 4 GiB). Only `lite` has been measured. Add `--vietnam` for the Vietnamese list and exclusions.

Set `IDE_AUTO_RECOVERY=1` to let scheduled updates isolate incompatible new rules instead of rejecting a whole source. See [source management](docs/SOURCE_MANAGEMENT.md). All settings are listed in [configuration](docs/CONFIGURATION.md).

## How it works

```mermaid
flowchart LR
  S["Public blocklists"] --> D["Safe download"]
  D --> U["Deduplicate"]
  U --> G{"Gates:<br/>equivalence, false positives,<br/>resources"}
  G -- pass --> A["AdGuard Home<br/>DNS / DoT / DoQ / DoH"]
  G -- fail --> K["Keep last good list"]
  H["Health check"] -. "roll back on failure" .-> A
  C["Clients"] --> A
```

Each host downloads the sources and builds its own list. A resource governor defers background work when memory, load, swap or disk is under pressure. Details are in [architecture](docs/ARCHITECTURE.md) and [deduplication](docs/DEDUPLICATION.md).

## Requirements

| | Minimum | Validated |
|---|---|---|
| CPU | 1 vCPU | 2 vCPU |
| RAM | 700 MiB | 952 MiB |
| Disk | 3 GiB free | 45 GB |
| OS | Linux with systemd, Python 3.8+ | Ubuntu 20.04, 22.04, 24.04 on x86_64 |
| Network | Outbound HTTPS, free port 53 | |

Ubuntu 20.04 is past standard support; do not choose it for a new server. ARM64 has only been emulated. Other distributions are untested.

## Performance

One Windows client in Vietnam against a server in Tokyo, median latency with a warm cache. This is indicative, not a ranking.

| Transport | New connection (ms) | Reused connection (ms) |
|---|---|---|
| UDP | 83 | |
| TCP | 85 | 78 |
| DoT | 205 | 80 |
| DoH | 83 | 80 |

Most of this is the network round trip: the warm-cache median on the server itself is under 0.5 ms. Public anycast resolvers answered faster from the same client (about 30 to 45 ms). See the [performance report](docs/reports/FINAL_PERFORMANCE_REPORT.md) and [tuning guide](docs/PERFORMANCE_TUNING.md).

## Limitations

- DNS blocking cannot remove cosmetic, first-party or in-stream video ads. There is no TLS interception.
- Ad removal on real devices has not been measured.
- Encrypted DNS needs your own certificate. DoQ has no client test.
- ECS sends the client's /24 to the upstream resolver for better CDN answers. Disable it if you prefer privacy.

The full list is in [limitations](docs/LIMITATIONS.md). What has and has not been tested is in the [testing guide](docs/TESTING_GUIDE.md).

## Documentation

| Getting started | Operating | Project |
|---|---|---|
| [Quick start](docs/QUICK_START.md) | [Configuration](docs/CONFIGURATION.md) | [Architecture](docs/ARCHITECTURE.md) |
| [Installation guide](docs/INSTALLATION_GUIDE.md) | [Backup and restore](docs/BACKUP_RESTORE.md) | [Testing guide](docs/TESTING_GUIDE.md) |
| [Migration](docs/MIGRATION_GUIDE.md) | [Troubleshooting](docs/TROUBLESHOOTING.md) | [Changelog](CHANGELOG.md) |

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING](CONTRIBUTING.md) first, and report vulnerabilities as described in [SECURITY](SECURITY.md).

## License

Project code and documentation are under the [MIT License](LICENSE.md). AdGuard Home (GPL-3.0) is downloaded separately. Third-party data keeps its [upstream terms](THIRD_PARTY_LICENSES.md).
