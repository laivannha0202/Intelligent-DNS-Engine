# Intelligent-DNS-Engine

A self-managed DNS filtering engine built on AdGuard Home, for low-RAM Linux servers (validated on a 2 vCPU / 952 MiB host). It builds its own blocklist (the "Master") from a public source catalogue, validates every build through several gates, and only then lets AdGuard Home load it. Nothing is served until it passes validation, and the previous Master is kept as a fallback.

The Master Blocklist output is not redistributed. Each host builds its own from `config/sources.json`.

Version: `1.0.0-rc.1` (release candidate; not a stable release). `v0.5.0` is the sanitized Phase 5 baseline.

## Quick links

- [Quick start](docs/QUICK_START.md)
- [Installation guide](docs/INSTALLATION_GUIDE.md): verified release, DNS clients, router, Android, iOS/iPadOS, Windows, macOS
- [Migration guide](docs/MIGRATION_GUIDE.md): adopting an existing AdGuard Home
- [Backup and restore](docs/BACKUP_RESTORE.md)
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

| Feature | Status | Where it was tested | Production vs staging |
|---|---|---|---|
| Installer: preflight, `--dry-run`, refusal paths | Implemented | Ubuntu 20.04 x86_64 | Not run on a fresh production host |
| Installer: `--destdir` staged install (run twice, idempotent) | Implemented | Ubuntu 20.04 x86_64 | Staging only |
| Fresh install end to end (bootstrap and AdGuard Home start) | Implemented | Not tested | Not tested |
| Master update pipeline and gates | Implemented | Full dry run with the parameterised scripts on the production host under production limits: exit 0 in 372 s, 28,424 names compared with the real engine, 0 mismatches, 0 of 1,235 valid hosts blocked, no OOM. Publish/confirm/rollback are unchanged Phase 5 code (not part of a dry run) | Production host (dry run) |
| Semantic dedup (`semdedup.py`) | Implemented, 9 unit tests | Python 3.8 and 3.15 | Logic only |
| Safe fetch (`safefetch.py`), 6 unit tests | Implemented | Python 3.8 and 3.15 | Logic only |
| Query-log intelligence (`qlog-intel`) | Implemented, 13 unit tests, read-only | Run against a real 130,917-entry query log | Production log, read-only |
| Backup, verify, restore, tamper detection | Implemented | `/tmp` sandbox, Ubuntu 20.04 | Sandbox |
| Source lifecycle: quarantine, review, restore, remove (`ide source`) | Implemented | Fixture tests (13), Python 3.8 and 3.15 | Logic only |
| Retention and drift detection | Implemented | `/tmp` sandbox, Ubuntu 20.04 | Sandbox |
| Resource governor and `ide-run` lock | Implemented | `/tmp` sandbox, Ubuntu 20.04 | Sandbox |
| Health report (`report.py`) | Implemented | Not in the test list | Not tested |
| Source discovery and quality (`discover-sources.py`, `source-quality.py`) | Implemented | Not in the test list | Not tested |
| `upgrade.sh` | Implemented | Not tested on a real host | Not tested |
| `uninstall.sh` | Implemented | Not tested on a real host | Not tested |
| `migrate.sh` | Implemented (dry run) | Not tested with `--apply` on a real host | Not tested |
| NextDNS relay (optional) | Implemented, optional | Not tested | Not tested |
| Benchmark `performance/dns_bench.py` | Implemented | Python run; PowerShell 7 path not tested | Not tested |
| CI (`.github/workflows/ci.yml`) | Written, pinned | Not run yet | Not run |
| Ubuntu 22.04 / 24.04, Debian, ARM64 | Preflight lists them | Not tested | Not tested |

Unit test count: 41 (stdlib `unittest`: 13 `test_qlog_intel.py`, 6 `test_safefetch.py`, 9 `test_semdedup.py`, 13 `test_source_lifecycle.py`) plus 23 behavioural checks in `tests/sandbox.sh`.

## Repository layout

| Path | Contents |
|---|---|
| `engine/` | Runtime scripts (copied to `$IDE_HOME/scripts`) and the `ide` CLI |
| `installer/` | `install.sh`, `preflight.sh`, `upgrade.sh`, `uninstall.sh`, `migrate.sh`, `render_config.py`, `render_units.py`, `versions.env` |
| `systemd/` | Unit templates (`*.in`) and timers |
| `profiles/` | `lite`, `balanced`, `performance` profiles and the `vietnam` overlay |
| `config/` | Source catalogue, policy, custom rules, exclusions, templates |
| `performance/` | Benchmark tools and host sets |
| `tests/`, `tools/` | Unit tests; config validation and privacy scan |
| `research/` | Research notes |
| `.github/workflows/` | `ci.yml`, `integration.yml` (manual), `release.yml` |

Host-specific values live only in `/etc/ide/ide.conf`.

## Limitations

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for operational issues. Known limits:

- DNS cannot block cosmetic, scriptlet, path-based, first-party or in-stream video ads.
- DoQ, DoH and DoT need your own certificate; none is shipped.
- Ubuntu 20.04 is past standard support. It is allowed for compatibility and is not recommended for new Internet-facing deployments.
- The corpora `config/p2/blind.tsv` and `config/p2/marginal.tsv` are labelled domain samples derived from third-party lists; licence review is pending before any public release.
- No project licence has been chosen; `LICENSE.md` says all rights are reserved pending the owner's decision.
- Terms-of-service implications of the NextDNS relay are unverified.

## Documentation conventions

Docs are concise and task-oriented. Commands use placeholders: `203.0.113.10` (example address), `example.com`, `YOUR_HOST`, `/opt/intelligent-dns-engine`.
