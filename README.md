# Intelligent-DNS-Engine

A self-managed DNS filtering engine built on AdGuard Home, for low-RAM Linux servers (validated on a 2 vCPU / 952 MiB host). It builds its own blocklist (the "Master") from a public source catalogue, validates every build through several gates, and only then lets AdGuard Home load it. Nothing is served until it passes validation, and the previous Master is kept as a fallback.

The Master Blocklist output is not redistributed. Each host builds its own from `config/sources.json`.

Version: `1.0.0-rc.1` (release candidate; not a stable release). `v0.5.0` is the sanitized Phase 5 baseline.

## Quick links

- [Quick start](docs/QUICK_START.md)
- [Installation guide](docs/INSTALLATION_GUIDE.md): verified release, DNS clients, router, Android, iOS/iPadOS, Windows, macOS
- [Migration guide](docs/MIGRATION_GUIDE.md): adopting an existing AdGuard Home
- [Backup and restore](docs/BACKUP_RESTORE.md)
- [Testing guide](docs/TESTING_GUIDE.md): local CI, integration test, release build
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Performance benchmark](performance/README.md)
- Vietnamese version of this page: [README.vi.md](README.vi.md)

## What it does

- Downloads the source lists in `config/sources.json` (HTTPS only, conditional requests, size caps, per-source minimum age in `config/policy.json`).
- Removes exact duplicates and provably redundant rules (`engine/semdedup.py`); never touches exceptions, modifiers, regex or `badfilter` targets.
- Runs the Master through publish, semantic and daily gates before publishing it to AdGuard Home.
- Confirms the Master with a health timer and promotes it, or rolls back to the previous one.
- Runs a resource governor so heavy jobs are deferred under memory, load, steal, swap or disk pressure.
- Provides backup, verification, restore, drift detection, retention and a health report through the `ide` CLI.
- Discovers candidate sources weekly; at most one is promoted per run (`discover-sources.py --promote`), and it still passes every update gate.
- Optional: query-log intelligence (read-only candidate report) and a NextDNS relay module for selected YouTube/Reddit hosts.

## What it does not do

- No blocking of cosmetic, scriptlet, path-based or first-party in-page ads.
- No blocking of in-stream (server-side inserted) video ads.
- No TLS interception, no CA installation, no open proxy.

## Status

Status is per feature. "Tested" lists only what was actually run; see [Limitations](#limitations).

Testing is done by the local CI (`tools/local-ci.sh`, `tools/local-ci.ps1`) and the integration test (`tools/integration-test.sh`). GitHub Actions is not used and is not a release condition: the workflows in `.github/workflows/` are optional and have never run.

| Feature | Status | Where it was tested | Production vs staging |
|---|---|---|---|
| Installer: preflight, `--dry-run`, refusal paths | Implemented | Ubuntu 20.04 x86_64 host; integration test on 20.04, 22.04, 24.04 (WSL2) | Not run on a production host |
| Installer: `--destdir` staged install (run twice, idempotent) | Implemented | Ubuntu 20.04 x86_64 | Staging only |
| Fresh install end to end (bootstrap, AdGuard Home download and start, first Master build) | Implemented | Integration test on 20.04, 22.04, 24.04 (WSL2, systemd): PASS 58/58 | Not run on a production host |
| Install repair (`install.sh --repair`) and rollback of files, YAML, credentials and config | Implemented | Integration test (WSL2) | Not run on a production host |
| Master update pipeline and gates | Implemented | Full dry run with the parameterised scripts on the production host under production limits: exit 0 in 372 s, 28,424 names compared with the real engine, 0 mismatches, 0 of 1,235 valid hosts blocked, no OOM. A scheduled Phase 5 update at 05:31 UTC was published and the native refresh was confirmed without restart | Production host |
| Semantic dedup (`semdedup.py`) | Implemented, 9 unit tests | Python 3.8 and 3.15 | Logic only |
| Safe fetch (`safefetch.py`), 6 unit tests | Implemented | Python 3.8 and 3.15 | Logic only |
| Query-log intelligence (`qlog-intel`) | Implemented, 13 unit tests, read-only | Run against a real 130,917-entry query log | Production log, read-only |
| Backup, verify, restore, tamper detection | Implemented | `/tmp` sandbox, Ubuntu 20.04; integration test (WSL2) | Sandbox |
| Source lifecycle: quarantine, review, restore, remove (`ide source`) | Implemented | Fixture tests (13), Python 3.8 and 3.15 | Logic only |
| Retention and drift detection | Implemented | `/tmp` sandbox, Ubuntu 20.04; integration test (WSL2) | Sandbox |
| Resource governor and `ide-run` lock | Implemented | `/tmp` sandbox, Ubuntu 20.04; integration test (low-memory deferral, WSL2) | Sandbox |
| Health report (`report.py`) | Implemented | Integration test (`report`, WSL2) | Not run on a production host |
| Source discovery and quality (`discover-sources.py`, `source-quality.py`) | Implemented | Not in the test list | Not tested |
| `upgrade.sh` | Implemented | Integration test: failed upgrade rolled back, healthy upgrade (WSL2) | Not run on a production host |
| `uninstall.sh` | Implemented | Integration test: keep-data uninstall, repair, purge (WSL2) | Not run on a production host |
| `migrate.sh` | Implemented | Integration test: dry run and `--apply` on a Phase-5-style fixture (WSL2) | Not run with `--apply` on a production host |
| NextDNS relay (optional) | Implemented, optional | Not tested | Not tested |
| Benchmarks `performance/dns_bench.py`, `performance/dns_transport_bench.py` | Implemented | Python run; PowerShell 7 path not tested; DoQ not measured | Measured VN client to Tokyo VPS (see [PERFORMANCE_TUNING.md](docs/PERFORMANCE_TUNING.md)) |
| Local CI (`tools/local-ci.sh`, `tools/local-ci.ps1`) | Implemented; the primary gate | Run by the maintainer | Not applicable |
| Integration test (`tools/integration-test.sh`), 58 checks | Implemented | PASS 58/58 on Ubuntu 20.04.5, 22.04.5, 24.04.5 under WSL2 with systemd (x86_64). Not bare metal or cloud images | Disposable hosts only |
| ARM64 | Emulated only | qemu-user in an Ubuntu 22.04 aarch64 chroot, no systemd: unit tests, sandbox, installer tests, staged install with the real arm64 AdGuard Home v1.0.2 binary | Not tested on hardware |
| GitHub Actions workflows (`ci.yml`, `integration.yml`, `release.yml`) | Optional, never run | Account reports `startup_failure`; cause not investigated | Not a gate |
| Debian | Not tested | - | Not tested |

Unit test count: 41 (stdlib `unittest`: 13 `test_qlog_intel.py`, 6 `test_safefetch.py`, 9 `test_semdedup.py`, 13 `test_source_lifecycle.py`). Other checks: 23 behavioural checks in `tests/sandbox.sh`, the installer tests in `tests/installer_test.sh` (need network for Tranco and PSL), and 58 integration checks per distro.

## Local CI and release

Run the full local check suite from the repository root:

```bash
tools/local-ci.sh                 # Linux, WSL or Git Bash; add --strict to fail on skipped steps
tools/local-ci.ps1 -Wsl Ubuntu    # Windows PowerShell; runs the Linux steps in a WSL distro
```

Output goes to `ci-logs/<UTC>/` with per-step logs, `results.tsv`, `result.json` and `SUMMARY.md` (commit, tree state, OS and tool versions). The last line is `LOCAL CI PASS` or `LOCAL CI FAIL`. See [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md) for the step list.

Releases are built locally:

```bash
tools/build-release.sh [--allow-dirty]    # writes dist/: tar.gz, zip, MANIFEST.json, RELEASE_NOTES.md, SHA256SUMS
tools/verify-release.sh [dist] [--rebuild]
```

A GitHub Release, if created, is uploaded manually from `dist/`.

## Repository layout

| Path | Contents |
|---|---|
| `engine/` | Runtime scripts (copied to `$IDE_HOME/scripts`) and the `ide` CLI |
| `installer/` | `install.sh`, `preflight.sh`, `upgrade.sh`, `uninstall.sh`, `migrate.sh`, `render_config.py`, `render_units.py`, `versions.env` |
| `systemd/` | Unit templates (`*.in`) and timers |
| `profiles/` | `lite`, `balanced`, `performance` profiles and the `vietnam` overlay |
| `config/` | Source catalogue, policy, custom rules, exclusions, templates |
| `performance/` | Benchmark tools (`dns_bench.py`, `dns_transport_bench.py`, `cdn-bench.ps1`) and host sets |
| `tests/` | Unit tests, `sandbox.sh` and `installer_test.sh` |
| `tools/` | Local CI (`local-ci.sh`, `local-ci.ps1`), integration test (`integration-test.sh`), release build and verification (`build-release.sh`, `verify-release.sh`), config validation, privacy and licence scans, candidate-source evaluation (`evaluate_sources.py`) |
| `research/` | Research notes |
| `.github/workflows/` | `ci.yml`, `integration.yml` (manual), `release.yml`: optional, never run, not a release condition |

Host-specific values live only in `/etc/ide/ide.conf`.

## Limitations

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for operational issues. Known limits:

- DNS cannot block cosmetic, scriptlet, path-based, first-party or in-stream video ads.
- DoQ, DoH and DoT need your own certificate; none is shipped.
- Ubuntu 20.04 is past standard support. It is allowed for compatibility and is not recommended for new Internet-facing deployments.
- Integration results come from WSL2 (shared kernel and network namespace), not from bare metal or cloud images. Debian and real ARM64 hardware are not tested.
- The corpora `config/p2/blind.tsv` and `config/p2/marginal.tsv` are labelled domain samples derived from third-party lists; licence review is pending before any public release.
- No project licence has been chosen; `LICENSE.md` says all rights are reserved pending the owner's decision.
- Terms-of-service implications of the NextDNS relay are unverified.

## Documentation conventions

Docs are concise and task-oriented. Commands use placeholders: `203.0.113.10` (example address), `example.com`, `YOUR_HOST`, `/opt/intelligent-dns-engine`.
