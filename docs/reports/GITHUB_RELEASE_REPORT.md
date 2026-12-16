# GitHub release report

| Item | State |
|---|---|
| Repository | `laivannha0202/Intelligent-DNS-Engine`, default branch `main` |
| Visibility | **Private** (set on 2026-12-16 with the owner's approval; verified: unauthenticated web 404, API `"private": true`) |
| Pushed | `main` (head `d4435a9`; release-candidate content from `f531589`) and tag `v0.5.0` (annotated, commit `da13cc0`, the sanitized Phase 5 baseline). Remote has only `main` and that tag |
| `v1.0.0-rc.1` | not tagged (rule: tag only after CI and the integration run are green) |
| Branch model | single `main` (one maintainer); `develop`/feature branches optional |
| CI | `ci.yml` (python 3.8/3.10/3.12, shell, sandbox tests, secrets, installer dry-run + staged install on 22.04/24.04), `integration.yml` (manual fresh install), `release.yml` (tag -> source archive + SHA256SUMS -> GitHub pre-release). Actions pinned to commit SHAs; default permission `contents: read`; `contents: write` only in the release job; no repository secrets; no SSH or deployment to any server |
| Cost | GitHub-hosted Linux runners; integration workflow is manual only |
| Release artifact | `git archive` of tracked files only; sha256 manifest; no Master blocklist, no backups, no configuration with private values |

## Pre-push gates (all run on the final tree)
- Local denylist of private values (host IPs, relay profile ID, personal host name, key file name) over files and over full git history: 0 hits.
- Generic privacy scan (private IPs outside documentation ranges, key blocks, token patterns): 0 hits.
- gitleaks 8.30.1 (pinned, checksum verified) over working tree and full history: no leaks.
- Licence review: `THIRD_PARTY_LICENSES.md`; Master not redistributed; no project licence selected (`LICENSE.md` = all rights reserved pending owner). `config/p2/blind.tsv`/`marginal.tsv` flagged for review before any public release.

## CI status: blocked at the account/repository level
Every push (the full `ci.yml` and, as a control, a minimal one-step workflow on a throw-away branch) ended as `startup_failure` with no job created and no log. `actionlint` 1.7.12 reports no problems in the three workflows, Actions is enabled with `allowed_actions: all`. The control run shows the cause is not the workflow content; it points at GitHub-side Actions availability for this private repository (billing/quota/policy of the account), which cannot be read through the API. The throw-away branch was deleted.
Action needed from the owner: open the repository's Actions tab and Settings -> Billing, resolve the message shown there, then re-run `ci` and trigger `integration (manual)`. No paid service was enabled by this work.

## Next
1. Resolve the Actions startup failure; re-run `ci`; fix findings.
2. Run `integration (manual)`.
3. `git tag -a v1.0.0-rc.1 -m ... && git push origin v1.0.0-rc.1` (the `release` workflow builds the archive + SHA256SUMS and publishes a pre-release).
