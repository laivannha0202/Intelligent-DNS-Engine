# Final portability report

| Target | What was run | Result |
|---|---|---|
| Ubuntu 20.04.5 x86_64 (Python 3.8.10) | local CI (10 steps), integration (69 checks, real install under systemd), earlier sandbox + staged install + pipeline dry-run on the real production host | PASS |
| Ubuntu 22.04.5 x86_64 (3.10.12) | local CI, integration (69 checks) | PASS |
| Ubuntu 24.04.5 x86_64 (3.12.3) | local CI, integration (69 checks) | PASS (one earlier run flaked, see reliability report) |
| ARM64 (aarch64) | **emulated** (qemu-user, Ubuntu 22.04 aarch64 chroot, no systemd): 41 unit tests, 23 sandbox checks, installer tests, staged install with the real arm64 AdGuard Home v1.0.2 (checksum verified, `--version` executed) | PASS for those steps; **no full install, no services**; not tested on hardware |
| Windows 11 (tools only) | `tools/local-ci.ps1` (PowerShell 5.1), benchmarks | PASS |
| Debian 11-13 | preflight recognises them | **not tested** |
| Real cloud images / bare metal / TV box | - | **not tested** |
| PowerShell 7 | - | **not tested** |

All integration environments are WSL2 distros (host kernel 6.18, shared network namespace, 32 GiB RAM). They prove installer/engine/systemd behaviour on each userland; they do not prove behaviour under 1 GiB RAM or on different kernels.
Support statement for v1.0.0-rc.1: **Ubuntu 20.04 / 22.04 / 24.04 x86_64 with systemd**. Ubuntu 20.04 is past standard support: kept for compatibility, not recommended for new Internet-facing servers. ARM64 and Debian: unverified.

## Profiles
`lite` (validated sizing on a 2 vCPU / 952 MiB host), `balanced`, `performance` (extrapolated), `--vietnam` overlay (installer test: overlay merged, exclusions applied, no host-specific value). Profile selection is automatic from RAM (<1500 MiB lite, <4000 balanced).

## Scenario matrix (integration unless noted)
| Scenario | Result |
|---|---|
| Fresh install | PASS (AdGuard download + checksum, first Master with all gates, 10 timers, DNS answers, ad host blocked) |
| Reinstall same version | no-op, no file changed |
| Upgrade (healthy) / upgrade failing verification | PASS / rolled back (scripts, units, version) |
| Migration (Phase-5-style fixture) | PASS (`--apply` in the disposable environment); production only dry-run |
| Existing AdGuard Home | refused without `--migrate`/`--repair` |
| Port conflict | refused, nothing created (and this installation's own AdGuard Home is not a conflict) |
| Low memory | background work deferred (exit 75) |
| Uninstall keep-data / `--repair` / purge | PASS |
| Failure during install | rolled back (3 injection points) |
