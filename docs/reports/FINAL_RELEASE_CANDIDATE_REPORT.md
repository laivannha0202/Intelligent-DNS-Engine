# Release candidate v1.0.0-rc.3

| Item | Value |
|---|---|
| Tag / commit | `v1.0.0-rc.3` -> `7ac154e` (annotated; `v1.0.0-rc.1` `d38b0d1` and `v1.0.0-rc.2` `872127b` unchanged) |
| Product code tested | commit `ed12220` (documentation, evidence, version and reports were added afterwards) |
| Release | https://github.com/laivannha0202/Intelligent-DNS-Engine/releases/tag/v1.0.0-rc.3 - **pre-release**, repository still **Private**, no GitHub Actions |
| Assets | `intelligent-dns-engine-v1.0.0-rc.3.tar.gz` (377,803 B), `.zip` (516,559 B), `SHA256SUMS`, `MANIFEST.json`, `RELEASE_NOTES.md` |
| tar.gz sha256 | `593395f3e5ee0731aa5a717b885526c07f8278ce3cf35ef9dfa900469d14489d` - **identical** when built on the Oracle VPS (Ubuntu 20.04, production OS) and on Ubuntu 20.04 WSL2 |
| zip | differs between hosts (zip metadata); the published zip is the VPS-built one and is covered by `SHA256SUMS` |
| Build on the VPS | `tools/build-release.sh`: 0.70 s wall, 13.5 MiB peak RSS, niced; `tools/verify-release.sh --rebuild`: 1.7 s, 12 MiB, "rebuild from commit is byte-identical" - no pressure on a 952 MiB host. Source reached the VPS as a git bundle (no GitHub credential is stored on the server) |
| Download check | `tools/fetch-release.sh v1.0.0-rc.3` against the private release: all four checksums OK, VERSION matches |
| Scans | privacy scan 0 hits, private-value denylist over files and full history 0 hits, gitleaks 8.30.1 no leaks, licence inventory 0 errors; archive contains no keys, credentials, production address/host name, NextDNS id, query logs or blocklist |
| Tests | see `FINAL_LOCAL_CI_REPORT.md` (Ubuntu 20.04 strict CI 12/12 + integration 77/80 with the 3 harness failures fixed and re-run green, upgrade 20/20, restore/DR 42/42, migration 23/23; 24.04 and 22.04 compatibility; Windows 8/8) |
| Untested | ARM64 hardware, Debian, DoQ client, device-level ad removal, anything on production |
| Breaking changes | `restore --only master` -> `--only revisions`; restore into `/` needs `--yes`; first update after upgrading rebuilds the Master once |
| Still a release candidate because | production runs Phase 5, the new code has never run on the VPS, access-protection decision is open, no 7-14 day stabilisation |
