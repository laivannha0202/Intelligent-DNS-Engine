# Final portability report

| Target | Status | Evidence |
|---|---|---|
| Ubuntu 20.04 x86_64 (validated host) | Preflight, dry-run, staged install, sandbox behaviour tests, pipeline dry-run all executed | `FINAL_REGRESSION_TEST_REPORT.md` |
| Ubuntu 22.04 / 24.04 x86_64 | Written for; CI matrix for preflight, dry-run, staged install defined; **not executed yet** | `.github/workflows/ci.yml` |
| Debian 11-13 | preflight recognises them; **untested** | - |
| Linux ARM64 | installer selects the vendor `linux_arm64` build and verifies its checksum; **untested** (free private-repo CI has no ARM runner) | `installer/install.sh` |
| Oracle VPS, ordinary VPS, home server, mini PC | same code path; no host-specific constant remains (private IP, public IP, interface, TLS name, relay profile all come from `/etc/ide/ide.conf`) | privacy scan, parameterisation tests |
| TV box running Linux | not evaluated | - |

Official support statement: only **Ubuntu 20.04 x86_64** is verified today. Ubuntu 20.04 is past standard support; keep it for compatibility, do not choose it for a new Internet-facing server.

## Profiles
`lite` (<1.5 GiB RAM, validated sizing), `balanced`, `performance`, plus the `--vietnam` overlay. Only `lite` sizing matches measurements; `balanced`/`performance` values are extrapolations and are labelled as such. The Vietnam overlay contains no host-specific value (adds the ABPVN list and exclusions for Vietnamese services); CDN/upstream tuning for Vietnam is deliberately left to `ide benchmark` on the target host.

## Dependencies on the target
`curl dig openssl python3(>=3.8) python3-yaml tar flock sha256sum` plus `apache2-utils` or `python3-bcrypt` for the admin password hash; the installer installs missing ones with `apt-get` (not in `--destdir`/`--dry-run`). Systemd required; cgroup v1 or v2 (IOWeight is not applied on v1).

## Scenario matrix
| Scenario | Handling | Tested |
|---|---|---|
| Fresh install | `install.sh` | staged only |
| Re-install same version | no-op | yes (staged) |
| Existing AdGuard Home | refuse unless `--migrate`/`migrate.sh` | refusal yes |
| Upgrade | `upgrade.sh` (backup, copy, re-render, doctor, auto-restore of scripts) | no |
| Port conflict | preflight blocks plain-DNS port use on the chosen address | yes (real host: ports reported) |
| Low-memory profile | `lite` | host is lite |
| Uninstall | `uninstall.sh` keeps data unless `--purge` | no |
