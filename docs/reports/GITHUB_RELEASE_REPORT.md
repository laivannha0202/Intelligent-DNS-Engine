# GitHub / release report

| Item | State |
|---|---|
| Repository | `laivannha0202/Intelligent-DNS-Engine`, **Private** (verified: unauthenticated web 404, API `private: true`) |
| CI model | **Local CI only**; GitHub Actions is not used and is not a release condition. The three workflows are kept as optional files; they have never run (account-level `startup_failure`, deliberately not investigated) and no result is claimed for them |
| `v0.5.0` | annotated tag, sanitized Phase 5 baseline (commit `da13cc0`), pushed |
| `v1.0.0-rc.1` | see "Release" below |
| Release artifacts | built locally by `tools/build-release.sh`, verified by `tools/verify-release.sh --rebuild`; attached to a GitHub **pre-release** created through the API (not through a workflow) |
| Cost | none |

## Pre-push gates (final tree and full history)
gitleaks 8.30.1 (pinned, checksum verified), `tools/privacy_scan.py`, private-value denylist over files and all commits, `tools/license_check.py` (every source has a row in `THIRD_PARTY_LICENSES.md`; no Master list or archive tracked; corpora flagged for licence review). Master blocklist is not redistributed. No project licence selected (`LICENSE.md`: all rights reserved pending the owner).
