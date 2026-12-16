# Final global filter engine report (Phase 6D)

| Capability | Phase 5 | v1.0.0-rc.1 | Evidence |
|---|---|---|---|
| Exact + semantic deduplication | in production | unchanged algorithm; now unit tested | 9 `semdedup` tests (child/parent, case, IDN, exceptions, modifiers, regex, badfilter, hosts, wildcard, TLD) |
| Differential semantic gate (real AdGuard Home engine) | in production | unchanged | candidate dry-run: 28,424 names compared, 0 mismatches |
| Source-fetch protection (SSRF) | curl `--proto =https`, no redirects; discovery used plain `urllib` (followed redirects, any scheme) | `safefetch.py`: https/443 only, no credentials, global-unicast addresses only, connection pinned to validated IP, redirects re-validated, size cap, no content-encoding; used by discovery and URL-validated before each updater download | 6 unit tests (schemes, private/special IPv4/IPv6/mapped, credentials/port/whitespace, localhost, redirect-to-metadata) |
| Source lifecycle | discovered -> rejected/watch/qualified -> promotable -> active; quarantine after failed build; quality retirement | adds explicit **Production -> Quarantine -> Review -> Restore/Remove** (`ide source`) with size/syntax/scope/budget/licence gates, lock, pending guard, backups, manifest rewrite, audit log | 13 fixture tests incl. quarantine-discovered |
| Gates on a build | integrity, syntax, volume, shared-suffix, valid-corpus FP, semantic regression, performance, health | unchanged | dry-run passed (below) |
| Optional sources | all-or-nothing profile ids | A/B diagnostic profiles skip absent sources, so `--vietnam` overlay is truly optional | `deduplicate.py` change; staged install with/without overlay |
| Discovery rate limits | ETag/age checks for lists; raise on 403/429; per-run caps | unchanged; no token support; GitLab/Codeberg 429 handling unchanged | not re-run in this phase (first timer-driven run is scheduled Mon) |

## Candidate dry-run result (parameterized engine, production host, production limits)
`update-blocklists.sh --dry-run` from a read-only mirror: sources changed 3 (threat feeds), 18 reused; raw 736,678 -> unique 605,531 (exact duplicates 131,147); semantic reducer removed 28,352 provably covered rules (11,282 children of plain parents, 17,005 covered hosts lines, 62 wildcards, 3 exact, 7 canonicalised) -> 577,179; candidate vs live delta +1,119 / -1,637 rules; semantic gate: 28,424 names, **0 mismatches**, blocked-in-sample identical 18,620/18,620; valid corpus false blocks 0/1,235; elapsed 372 s; staging RSS 216-221 MiB; exit 0; nothing published.

## Not done / limits
- Lifecycle states "Evaluated", "Staging", "Approved" are not separate persisted states (discovery records an evaluation timestamp; staging is a build step); documented in `docs/SOURCE_MANAGEMENT.md`.
- GitHub token support, resume-from-checkpoint of an interrupted discovery run, and registry-schema-aware discovery (HostlistsRegistry `configuration.json`) were researched but not implemented.
- Source-quality scoring is the Phase 5 implementation; no new scoring dimensions were added in this phase.
