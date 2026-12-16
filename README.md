<p align="center"><img src="docs/assets/logo.svg" alt="Intelligent-DNS-Engine" width="760"></p>

<p align="center">
<img src="docs/assets/badge-version.svg" alt="version"> <img src="docs/assets/badge-status.svg" alt="status"> <img src="docs/assets/badge-adguardhome.svg" alt="AdGuard Home"> <img src="docs/assets/badge-localci.svg" alt="local CI"> <img src="docs/assets/badge-integration.svg" alt="integration"> <img src="docs/assets/badge-license.svg" alt="license">
</p>

<p align="center"><b>English</b> | <a href="README.vi.md">Tiếng Việt</a></p>

**Intelligent-DNS-Engine** turns [AdGuard Home](https://github.com/AdguardTeam/AdGuardHome) into a self-managed, ad- and tracker-blocking DNS server that runs well on a 1 GiB VPS. It builds its own blocklist from public sources, removes redundant rules only when it can prove the result is identical, tests every build against the real AdGuard Home engine before publishing, reloads it without restarting DNS, rolls back by itself, backs itself up, and installs with one command.

| | |
|---|---|
| **Version** | `1.0.0-rc.5` - **release candidate**, not a stable release |
| **AdGuard Home** | official binary `v1.0.2`, pinned in `installer/versions.env`, downloaded over HTTPS and verified against the vendor `checksums.txt` |
| **Release** | [v1.0.0-rc.5 pre-release](https://github.com/laivannha0202/Intelligent-DNS-Engine/releases/tag/v1.0.0-rc.5) (private repository: sign in to GitHub to open it) |
| **Architectures** | `x86_64` tested; `arm64` only emulated (see [Testing](#15-testing-and-validation)) |
| **Operating systems tested** | Ubuntu 20.04, 22.04, 24.04 (full install under systemd). Debian, other distributions: **not tested** |
| **Resources** | validated on **2 vCPU / 952 MiB RAM**; the installer refuses below 700 MiB RAM or 3 GiB free disk; typical AdGuard Home RSS 175-183 MiB with a 577k-rule Master |
| **CI** | zero-cost **local CI** (no GitHub Actions). Latest recorded result: see [Testing](#15-testing-and-validation) |

---

## 1. Quick installation

> Everything below was checked against the code in this repository. Run it on the **server** (Ubuntu with systemd). Replace the example addresses (`203.0.113.10`, `198.51.100.0/24`, `dns.example.com`) with your own.

**1. Get the code at the release tag** (the repository is private: GitHub asks for a username and a *read-only fine-grained token*; never put the token in the URL):

```bash
git clone --branch v1.0.0-rc.5 --depth 1 https://github.com/laivannha0202/Intelligent-DNS-Engine.git
cd Intelligent-DNS-Engine
# or with a read-only deploy key:
# GIT_SSH_COMMAND='ssh -i ~/.ssh/ide_deploy -o IdentitiesOnly=yes' \
#   git clone --branch v1.0.0-rc.5 --depth 1 git@github.com:laivannha0202/Intelligent-DNS-Engine.git
```

**2. Check what you got:**

```bash
cat VERSION                       # 1.0.0-rc.5
git describe --tags --exact-match # v1.0.0-rc.3
```

*Optional - verify the published archives* (SHA-256 of every release asset; the token is read from the environment, never printed):

```bash
GITHUB_TOKEN=YOUR_READ_ONLY_TOKEN bash tools/fetch-release.sh v1.0.0-rc.3 /tmp/ide-release
```

**3. Dry run** (prints the plan, changes nothing, needs no root):

```bash
bash installer/install.sh --dry-run -y
```

**4. Install**

```bash
sudo bash installer/install.sh                 # guided: asks a few questions, shows the plan, asks to confirm
sudo bash installer/install.sh -y              # automatic: profile chosen from RAM, DNS for this machine only
```

The installer detects RAM/CPU/disk/ports, picks a profile, downloads and verifies AdGuard Home, builds and tests the first Master **before** AdGuard Home starts, installs systemd timers, runs a health check and prints what to do next. Re-running the same version changes nothing; any failure rolls the installation back.

**Profiles and options**

```bash
sudo bash installer/install.sh -y --profile lite          # < 1.5 GiB RAM  (cache 32 MiB)
sudo bash installer/install.sh -y --profile balanced      # 1.5 - 4 GiB    (cache 64 MiB)
sudo bash installer/install.sh -y --profile performance   # > 4 GiB        (cache 128 MiB)
sudo bash installer/install.sh -y --vietnam               # add the Vietnam overlay (ABPVN list + Vietnamese-service exclusions)
```

**Serve other devices** (home/office network, VPN). There is **no open resolver by default**: a non-loopback address is refused unless you also list the networks that may query it. The installer does not change your firewall; open 53/tcp+udp only to those networks yourself.

```bash
sudo bash installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24 --allow-client 192.0.2.7
```

**Encrypted DNS (DoT, DoQ, optional DoH)** with *your own* certificate for a hostname that points to the server. DoT and DoQ listen on port 853; add `--doh` to also serve DoH on 443 (the admin web UI shares that HTTPS listener, so restrict port 443 in your firewall):

```bash
sudo bash installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24 \
  --tls-host dns.example.com \
  --tls-cert /etc/letsencrypt/live/dns.example.com/fullchain.pem \
  --tls-key  /etc/letsencrypt/live/dns.example.com/privkey.pem  [--doh]
```

**Open the admin interface** (it listens on `127.0.0.1:3000` only; use an SSH tunnel from your computer):

```bash
ssh -L 3000:127.0.0.1:3000 YOUR_USER@YOUR_SERVER       # then browse http://127.0.0.1:3000
sudo cat /root/.ide-admin-credentials                  # random password; change it after the first login
```

**Check that DNS works** (on the server, or from an allowed client with `@203.0.113.10`):

```bash
sudo ide doctor
dig @127.0.0.1 example.com +short                      # a real address
dig @127.0.0.1 pagead2.googlesyndication.com +short    # 0.0.0.0  (blocked)
```

**Upgrade** (one transaction: verified backup first, never restarts AdGuard Home, any failure rolls back every file, unit and timer state; after a hard kill run `sudo bash installer/upgrade.sh --rollback`):

```bash
git fetch --depth 1 origin tag NEW_TAG && git checkout NEW_TAG
sudo bash installer/upgrade.sh
```

**Migrate an existing installation** (for example the Phase-5 layout under `/opt/adguard-optimization`; the first command is a dry run):

```bash
sudo bash installer/migrate.sh                         # plan only
sudo bash installer/migrate.sh --apply                 # one transaction: verified backup, staged files, journalled apply; any failure rolls everything back; AdGuard Home is not restarted
sudo bash installer/migrate.sh --rollback              # only after a hard kill (power loss, SIGKILL) left a journal
```

**Backup and restore** (backups live in `/var/backups/ide`; backups are private; restore is a dry run unless `--apply`, and into `/` it also needs `--yes` or typing `restore`):

```bash
sudo ide backup                                        # recovery backup; --secrets = full private backup (TLS key, query log)
sudo ide verify-backup /var/backups/ide/ide-YYYYMMDDTHHMMSSZ
sudo ide restore /var/backups/ide/ide-YYYYMMDDTHHMMSSZ [--only engine|adguard|systemd|revisions|secrets] [--apply --yes]
```

Disaster recovery on a wiped host: `sudo bash installer/install.sh -y --skip-bootstrap`, then `sudo ide restore DIR --apply --yes`, then `sudo systemctl restart AdGuardHome` and `sudo ide doctor` (this exact sequence is exercised by `tools/restore-test.sh`).

**Uninstall** (keeps your data and AdGuard Home by default):

```bash
sudo bash installer/uninstall.sh                       # removes units and the `ide` command
sudo bash installer/uninstall.sh --purge --remove-agh  # also deletes engine data, configuration and AdGuard Home
sudo bash installer/install.sh --repair                # re-apply after a keep-data uninstall
```

Never run a remote script piped into a shell: use the steps above.

---

## 2. Key features

| Area | What you get |
|---|---|
| **Ad / tracker blocking** | 21 curated sources (22 with the Vietnam overlay) merged into one Master (~577k rules on the validated host) with exact and *provable* semantic deduplication; exceptions, modifiers, regex and `badfilter` are never touched; AdGuard Home's native CNAME check covers cloaked trackers |
| **DNS / CDN** | AdGuard Home upstreams with `load_balance`, optimistic cache, DNSSEC, ECS forwarding (client /24, so CDNs map by the client's location), DoT / DoQ / DoH on your own certificate; benchmark tools for UDP, TCP, DoT and DoH |
| **Automation** | timers: Master update 4x/day, health check every 5 min, query-log intelligence daily, source discovery weekly, source health weekly, source quality monthly, retention daily, backup weekly, health report daily |
| **Safety** | every build must pass publish, semantic-equivalence (real AdGuard Home engine), false-positive and resource gates; native reload without restart; automatic rollback to Last Known Good; install, upgrade, migration and restore are **journalled transactions with full rollback**; downloads connect only to the validated address (no DNS rebinding, proxies ignored, size/time caps); a failing source keeps serving its last good copy with backoff; AdGuard Home is restarted only for failures a restart can fix, with a circuit breaker |
| **Low resource** | no permanent extra daemon (systemd oneshot timers only); resource governor defers background work under memory/load/swap/disk pressure; one heavy task at a time; per-task CPU/RAM limits; bounded staging/log/backup disk use |
| **Management** | one CLI, `ide`; backup/restore/verify; drift detection; source lifecycle (quarantine, review, restore, remove) |
| **Portable** | one installer for Ubuntu 20.04/22.04/24.04 x86_64 with profiles Lite / Balanced / Performance and a Vietnam overlay |

## 3. Architecture

How the pieces fit - and which part is AdGuard Home and which part is this project:

| Layer | Provided by |
|---|---|
| **AdGuard Home DNS core** (resolver, cache, DoH/DoT/DoQ, rule matching, web UI) | the **official AdGuard Home binary**, unmodified and pinned; this project does not fork or rebuild it |
| **Filtering pipeline** (download, deduplicate, gate, publish, confirm, roll back) | Intelligent-DNS-Engine (`engine/`) |
| **Global Source Discovery**, **Semantic Deduplication**, **Query Log Intelligence** | Intelligent-DNS-Engine |
| **Resource Governor**, **Automatic Recovery**, **Automatic Management** (timers, retention, backup, drift, health report) | Intelligent-DNS-Engine |
| **Portable Installer** and the `ide` CLI | Intelligent-DNS-Engine (`installer/`, `engine/ide`) |

```mermaid
flowchart LR
  subgraph Sources["Public sources"]
    S1["21 blocklists<br/>config/sources.json"]
    S2["Discovery: GitHub / GitLab / Codeberg"]
  end
  subgraph Pipeline["Filtering pipeline (timer, one at a time)"]
    G0["Governor + lock<br/>ide-run.sh"] --> D1["Conditional download<br/>safefetch (SSRF-safe)"]
    D1 --> D2["Exact + semantic dedup"]
    D2 --> D3["Gates: publish, semantic equivalence,<br/>false positives, resources"]
    D3 --> D4["Publish file + pending"]
  end
  S1 --> D1
  S2 -. "promote max 1 per run" .-> S1
  D4 --> AGH
  subgraph AGH["AdGuard Home (official binary)"]
    A1["DNS 53 / DoT / DoQ / DoH"] --- A2["Cache + upstreams + Master"]
  end
  H["Health timer (5 min)"] -->|"confirm or reject"| D4
  H -. "reject: restore Last Known Good" .-> A2
  Q["Query-log intelligence<br/>(read-only)"] --> A2
  B["Backup / retention / drift / report"] --- Pipeline
  C["Clients"] --> A1
```

```mermaid
flowchart TD
  T["systemd timers"] --> R["ide-run.sh"]
  R --> GV{"Resource governor<br/>RAM, PSI, load, steal, swap, disk"}
  GV -- "low resources" --> DEF["exit 75: deferred to the next tick"]
  GV -- ok --> L{"update.lock free?"}
  L -- busy --> DEF
  L -- yes --> TASK["task (nice, ionice, CPU/RAM limits)"]
  HC["health check"] -. "own lock, never blocked" .-> AGH2["AdGuard Home"]
```

## 4. Technologies

AdGuard Home (official, pinned) | Python 3 standard library + PyYAML | bash | systemd timers and cgroup limits | curl, dig, openssl | Tranco ranking and the Public Suffix List (downloaded at install time, not redistributed). No Docker, database, Redis, monitoring stack or resident ML model.

## 5. System requirements

| | Minimum | Validated |
|---|---|---|
| CPU | 1 vCPU | 2 vCPU (AMD EPYC) |
| RAM | 700 MiB (installer blocks below) | 952 MiB, idle available 414-444 MiB |
| Disk | 3 GiB free (installer blocks below) | 45 GB, 12 % used |
| OS | Linux with systemd, Python >= 3.8 | Ubuntu 20.04 / 22.04 / 24.04 x86_64 |
| Network | outbound HTTPS (sources, AdGuard Home download); port 53 free on the listen address | - |
Ubuntu 20.04 is past standard support: it works, but choose 22.04 or 24.04 for a new Internet-facing server.

## 6. Installation profiles

| Profile | RAM | AdGuard cache | Background task limits (update) | Notes |
|---|---|---|---|---|
| `lite` | < 1.5 GiB | 32 MiB | 312 MiB / 45 % CPU | the validated host class |
| `balanced` | 1.5 - 4 GiB | 64 MiB | 512 MiB / 60 % CPU | values extrapolated, not separately measured |
| `performance` | > 4 GiB | 128 MiB | 1 GiB / 100 % CPU | values extrapolated, not separately measured |
| `--vietnam` | overlay | - | - | adds the ABPVN Vietnam list and never-auto-block exclusions for Vietnamese services; combine with any profile |
Profiles are plain files in `profiles/`; host values live in `/etc/ide/ide.conf`.

## 7. Performance benchmark

Measured from a Windows client in Vietnam to a resolver on a Tokyo VPS (3 rounds, 70 hostnames, `performance/dns_transport_bench.py`). Median / P95 ms; failure rate <= 0.5 %. **One client, one network: indicative, not a ranking.**

| Resolver / transport | warm, new connection | warm, reused connection | cold (unique NXDOMAIN) |
|---|---|---|---|
| This server, UDP | 83 / 120 | - | 148 / 183 |
| This server, TCP | 85 / 126 | 78 / 110 | 148 / 178 |
| This server, DoT | 205 / 259 | 80 / 110 | 271 / 304 |
| This server, DoH (HTTP/1.1) | 83 / 118 | 80 / 112 | 147 / 207 |
| Google 8.8.8.8 (UDP / DoT / DoH) | 36 / 76 / 42 | - / 30 / 44 | 33 / 84 / 40 |
| Cloudflare 1.1.1.1 (UDP / DoT / DoH) | 33 / 111 / 33 | - / 29 / 32 | 37 / 118 / 37 |

- The ~80 ms is the VN-to-Tokyo round trip, not engine overhead (warm-cache median on the server itself is under 0.5 ms). Reusing a connection makes DoT/DoH as fast as UDP.
- ECS is forwarded: the upstream sees the client's own /24, so CDN answers are mapped by client location.
- CDN-answer quality (TCP connect to the answered address, 70 hosts): VPS 57.5 ms vs 44-46 ms through other paths; equal or better for Google, Meta and Vietnamese services, worse for Apple, Microsoft, streaming and gaming. Suggestive only (2 rounds); nothing was changed because of it.
- Not measured: DoQ, HTTP/2 and HTTP/3 (no QUIC stack in the standard library), other clients and networks.
**rc.3 measurements (2026-12-16, Tokyo VPS and the same client):**
- Upstreams from the VPS, 300 long-tail names: median Google 15.7 ms, Cloudflare 16.6 ms, Quad9 82.9 ms over plain UDP (P95 307 / 766 / 502 ms); over DoT Google 15.9, Cloudflare 10.7, Quad9 12.8 ms, and a private Cloudflare Gateway 16.9 ms with 4 false positives in 700 valid hosts and 2.4x worse CDN mapping. Google stays the default; no fallback change.
- ECS: with the client's /24 forwarded the CDN answers are closer: median TCP connect 66.4 -> 44.2 ms over 70 hosts (Meta 68.6 -> 25.6, ByteDance 68.9 -> 27.4). Apple, Microsoft, gaming and streaming names return the same addresses either way (~57-69 ms): DNS cannot improve them from Tokyo.
- Cache: 12,038 distinct names in 21.7 h; a 10,000-entry cache already reaches the 90.5 % ceiling, the observed hit ratio is 75.6 %. No cache change recommended.
- Full Master rebuild under the production limits (MemoryMax 312 MiB, CPU 45 %): peak 250 MiB, 3 min 26 s, and DNS answers kept a 0.54 ms median (0 failures in 1,027 probes) - on a 12-core test host, so timings are indicative only.
Details and method: [FINAL_PERFORMANCE_REPORT](docs/reports/FINAL_PERFORMANCE_REPORT.md), [PERFORMANCE_TUNING](docs/PERFORMANCE_TUNING.md).

## 8. Advanced ad blocking

- **Coverage design:** banner/display/mobile/in-app ads, trackers, telemetry, malware/phishing feeds, device (Smart-TV, push) lists, pop-up lists, encrypted-DNS bypass domains, Vietnamese lists, plus converted EasyList/EasyPrivacy/AdGuard/uBlock *plain-host* rules.
- **CNAME cloaking:** AdGuard Home checks every CNAME target natively. Measured on a real 130,917-query log: 99 of 100 names whose CNAME target is blocked were already blocked live.
- **Query Log Intelligence v2** (read-only): classifies unblocked names as critical / legitimate / confirmed / suspicious / unknown from independent signals (CNAME to blocked or tracker family, multi-list consensus, sibling of a tracker family, rotating subdomain pattern, first-seen history). Frequency or keywords are never a signal. **It never changes the Master by itself.**
- **Source evaluation:** 11 candidate lists were measured against the live Master and real traffic; none was added (no marginal value, or collisions with banks/CDNs/apps). Method: `tools/evaluate_sources.py`.
- **Honest limits:** DNS cannot remove cosmetic, scriptlet, path-based, first-party or in-stream (server-side inserted) video ads, nor anti-adblock overlays. No TLS interception and no CA is ever installed. Real-device ad removal has **not** been measured yet (kit: [`tests/DEVICE_TEST_KIT.md`](tests/DEVICE_TEST_KIT.md)).
- YouTube/Reddit: an optional NextDNS-relay module (`--nextdns-id`) exists; no claim of complete blocking is made.

## 9. Automatic update

| Timer | When | Does |
|---|---|---|
| `ide-master-update` | 05, 11, 17, 23 h UTC (+ random delay) | conditional download, dedup, gates, publish; AdGuard Home reloads natively |
| `ide-health` | every 5 min | healthcheck; confirms or rejects the pending Master; restarts AdGuard Home only after 3 consecutive failures |
| `ide-qlog-intel`, `ide-report` | daily | read-only analysis, health report |
| `ide-discover` / `ide-source-watch` | weekly | find candidate sources (promotes at most 1 per run, still gated) / check sources |
| `ide-quality` | monthly | score sources, retire proven-redundant ones |
| `ide-retention` / `ide-backup` | daily / weekly | bounded disk use / configuration backup |
All use `Persistent=true` with a random delay and one shared lock, so a reboot does not start everything at once.

## 10. Management commands

| Command | Purpose |
|---|---|
| `sudo ide status` / `sudo ide doctor` / `ide health` / `ide report` | state, full diagnosis, DNS check, health report |
| `sudo ide update` | build, test and publish the Master now |
| `sudo ide discover` / `ide quality` / `ide qlog` | source discovery, quality review, query-log candidates |
| `sudo ide source list\|quarantine\|review\|restore\|remove` | source lifecycle |
| `sudo ide backup` / `ide verify-backup DIR` / `ide restore DIR` | backup, verify, restore |
| `sudo ide rollback` | re-publish the previous Master through the normal safe path |
| `ide drift [--accept]` / `ide retention [--apply]` | configuration drift, disk retention |
| `ide config show` / `ide logs` / `ide benchmark` / `ide version` | configuration (secrets hidden), journal, benchmarks, version |

## 11. Configuration

Host values are in `/etc/ide/ide.conf` (written by the installer, mode 0640): `IDE_HOME`, `AGH_DIR`, `IDE_DNS_ADDR`, `IDE_IFACE`, `IDE_TLS_HOST`, `IDE_DOH`, `IDE_NEXTDNS_ID`, `IDE_BACKUP_DIR` and the profile limits. Sources: `config/sources.json`, per-source refresh age: `config/policy.json`, your own blocking rules: `config/custom-block.txt` (evidence required), exclusions: `config/p3-exclude.txt`. Full reference: [CONFIGURATION](docs/CONFIGURATION.md).

## 12. Upgrade and migration

See the commands above and [MIGRATION_GUIDE](docs/MIGRATION_GUIDE.md). Upgrades never restart AdGuard Home; migration of an existing Phase-5 host was applied to the production host on 2026-12-16 with `1.0.0-rc.5` (two earlier attempts with rc.3/rc.4 aborted in the backup stage and rolled back by themselves; see `docs/reports/FINAL_PRODUCTION_MIGRATION_REPORT.md`).

## 13. Backup and restore

[BACKUP_RESTORE](docs/BACKUP_RESTORE.md): consistent, checksummed backups with retention; verification rejects tampering and unsafe archive paths; restore is a dry run unless `--apply`, extracts into a staging directory, validates it, takes a pre-restore backup, journals every file and rolls back on failure; `--root DIR` restores into an isolated directory.

## 14. Troubleshooting

[TROUBLESHOOTING](docs/TROUBLESHOOTING.md). First steps: `sudo ide doctor`, `ide status`, `ide logs`, `sudo ide report`. Exit code 75 from a timer means "deferred because resources were low or another task held the lock" - not a failure.

## 15. Testing and validation

Quality gate: **local CI** (`tools/local-ci.sh`, `tools/local-ci.ps1`) plus a **real-install integration test** (`tools/integration-test.sh`). GitHub Actions is not used and its workflows (`.github/workflows/`) are optional files that have never run.

| Check | Result |
|---|---|
| **Strict local CI** at product commit `ed12220` (12 steps: compile, 54 unit tests, config/YAML validation, actionlint, shell syntax, shellcheck, 32 sandbox checks, 19+ installer tests, licence check, secret/privacy/denylist scan, release verification) | Ubuntu **20.04 (the production OS) 12/12**; Ubuntu 22.04 and 24.04 12/12 (at the preceding commit, product code differs only by the `ide doctor` watchdog rule); Windows PowerShell 5.1 **8/8** |
| **Integration test, Ubuntu 20.04** (real install on a disposable systemd host: install, DNS/blocking, backup, update, injected source faults, rollback, upgrade, restore, migration, uninstall/repair/purge, encrypted DNS) | full run **77/80**; the 3 failures were the new fetch-state assertions, which wrongly assumed the live upstream lists do not change within an hour (test fixed, see report). After the fixes the affected blocks were re-run on the final code: fetch-state 5/5, **upgrade 20/20, backup/restore + disaster recovery 42/42, transactional migration 23/23** (failure injected at every stage, SIGKILL + `--rollback`) |
| **Compatibility, Ubuntu 22.04 and 24.04** | fresh install + DNS + `ide doctor`, upgrade 20/20, restore + disaster recovery 42/42 on both (24.04 on the final code; 22.04 before the doctor change); the earlier full integration of rc.2 (85/85 on 20.04/22.04/24.04) is kept for the unchanged parts |
| **Resource regression** (full Master rebuild under the production cgroup limits, Ubuntu 22.04 on a 32 GiB host) | completed, peak 250 MiB of the 312 MiB limit, 3 min 26 s; DNS kept answering (1,027 probes, 0 failures) |
| **Reproducible build** | release archive built from the tagged commit on a different host (see the release report) |
| **Production host** | migrated from Phase 5 to `1.0.0-rc.5` on 2026-12-16 (AdGuard Home not restarted); acceptance in progress, scheduled jobs not yet all observed |
| **ARM64** | emulated only in rc.1: not a hardware test; Debian, cloud images, PowerShell 7 and DoQ clients are untested |

Logs, tool versions and commit SHAs: [`docs/reports/ci-evidence/`](docs/reports/ci-evidence) and [FINAL_LOCAL_CI_REPORT](docs/reports/FINAL_LOCAL_CI_REPORT.md). Integration hosts are WSL2 distributions with systemd (shared host kernel, 32 GiB RAM): they prove installer/engine behaviour per Ubuntu release, not behaviour under 1 GiB of RAM. **Not tested:** Debian, ARM64 hardware, cloud images, PowerShell 7, DoQ clients, device-level ad removal.

## 16. Limitations

- DNS-level only: no cosmetic/scriptlet/path/first-party/in-stream ad blocking; no TLS interception; no open proxy.
- Encrypted DNS needs your own certificate (none is shipped). The installer does not touch the firewall. DoQ is configured by AdGuard Home on UDP 853 but has no client test here.
- `--doh` makes the admin web UI reachable on the same HTTPS address: restrict port 443.
- The first scheduled runs on production (Master update 23:16 UTC on 2026-12-16, weekly/monthly jobs) have not yet been observed; stability is not yet demonstrated. A transaction killed with SIGKILL needs a manual `--rollback` (the journal tells you).
- ECS forwards the client's /24 to the upstream (this is what makes CDN answers closer); disable it only if you prefer that privacy to the speed.
- Release candidate: weekly/monthly timers (discovery, quality, source watch) have not yet been observed running on their own schedule.
- Full list: [LIMITATIONS](docs/LIMITATIONS.md).

## 17. License and third-party credits

No project license has been chosen yet: all rights reserved by the repository owner ([LICENSE.md](LICENSE.md)). AdGuard Home is GPL-3.0 and is downloaded, not redistributed; the compiled Master blocklist is **not** redistributed (each host builds its own). Source lists, registries, the Tranco ranking and the Public Suffix List keep their own terms: [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES.md). Research notes: [research/](research).

## Documentation

[Quick start](docs/QUICK_START.md) | [Installation guide](docs/INSTALLATION_GUIDE.md) | [Architecture](docs/ARCHITECTURE.md) | [Configuration](docs/CONFIGURATION.md) | [Performance tuning](docs/PERFORMANCE_TUNING.md) | [Source management](docs/SOURCE_MANAGEMENT.md) | [Deduplication](docs/DEDUPLICATION.md) | [Backup & restore](docs/BACKUP_RESTORE.md) | [Migration](docs/MIGRATION_GUIDE.md) | [Troubleshooting](docs/TROUBLESHOOTING.md) | [Testing guide](docs/TESTING_GUIDE.md) | [Limitations](docs/LIMITATIONS.md) | [Security](SECURITY.md) | [Contributing](CONTRIBUTING.md) | [Reports](docs/reports)
