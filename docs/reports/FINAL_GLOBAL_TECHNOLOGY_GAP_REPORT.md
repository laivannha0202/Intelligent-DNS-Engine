# Global technology research and gap analysis

Scope and honesty: this is a **targeted** review of 20 well-known projects, not a scan of GitHub. Facts in the first table (licence SPDX id, archived flag, last push, latest release) were read from the GitHub REST API on **2026-12-16** (`GET /repos/{r}` and `/releases/latest`); "NOASSERTION" means GitHub could not classify the licence file, "-" means the repository publishes no GitHub release. Mechanism descriptions come from each project's documentation as known to the author and were **not** re-fetched in this session (marked "docs"). Two research sub-agents were used first; their output contained wrong licences and unverifiable claims and was discarded rather than used.

## 1. Verified repository facts
| Project | Repo | Licence | Last push | Latest release (date) | Archived |
|---|---|---|---|---|---|
| AdGuard Home | AdguardTeam/AdGuardHome | GPL-3.0 | 2026-12-15 | v1.0.2 (2026-12-07) | no |
| AdGuard dnsproxy | AdguardTeam/dnsproxy | Apache-2.0 | 2026-12-15 | v0.87.1 (2026-12-07) | no |
| Blocky | 0xERR0R/blocky | Apache-2.0 | 2026-12-16 | v0.38.0 (2026-12-04) | no |
| Pi-hole FTL / core | pi-hole/FTL, pi-hole/pi-hole | NOASSERTION | 2026-12-14 / 12-13 | v6.9 / v6.6 (2026-11-11) | no |
| Unbound | NLnetLabs/unbound | BSD-3-Clause | 2026-12-14 | release-1.26.3 (2026-12-09) | no |
| SmartDNS | pymumu/smartdns | GPL-3.0 | 2026-12-16 | Release48.5 (2026-11-20) | no |
| CoreDNS | coredns/coredns | Apache-2.0 | 2026-12-15 | v1.15.0 (2026-10-21) | no |
| Knot Resolver (GitHub mirror) | CZ-NIC/knot-resolver | NOASSERTION | 2026-12-16 | - | no |
| AdGuard HostlistsRegistry | AdguardTeam/HostlistsRegistry | GPL-3.0 | 2026-12-16 | - | no |
| AdGuard HostlistCompiler | AdguardTeam/HostlistCompiler | GPL-3.0 | 2026-12-09 | v3.0.0 (2026-11-17) | no |
| HaGeZi DNS blocklists | hagezi/dns-blocklists | GPL-3.0 | 2026-12-16 | rolling (2026-12-16) | no |
| EasyList / EasyPrivacy | easylist/easylist | none detected by GitHub (check the list headers) | 2026-12-16 | - | no |
| uBlock Origin uAssets | uBlockOrigin/uAssets | GPL-3.0 | 2026-12-16 | - | no |
| FilterLists | collinbarrett/FilterLists | MIT | 2026-12-16 | - | no |
| StevenBlack hosts | StevenBlack/hosts | MIT | 2026-12-13 | 3.16.137 (2026-12-13) | no |
| ABPVN | abpvn/abpvn | GPL-3.0 | 2026-12-16 | - | no |
| hostsVN | bigdargon/hostsVN | MIT | 2026-12-06 | - | no |
| AdGuard DNS filter | AdguardTeam/AdGuardSDNSFilter | GPL-3.0 | 2026-12-16 | - | no |
| AdGuard filters | AdguardTeam/AdguardFilters | GPL-3.0 | 2026-12-16 | - | no |
OISD (oisd.nl), dnsmasq (thekelleys.org.uk) and The Firebog are not GitHub-hosted projects: licence/version **unverified** here.
All 19 repositories are actively maintained (pushes within 10 days; none archived). Licence consequence for this project: every GPL-3.0 list is downloaded on the operator's host, never redistributed in a release (already the project's policy).

## 2. DNS engines: mechanisms vs what this project already has (docs)
| Mechanism (source) | In AdGuard Home v1.0.2? | In this project | Cost | Verdict |
|---|---|---|---|---|
| Optimistic cache / serve-stale (AdGuard Home; Unbound serve-expired; dnsmasq no) | yes (`cache_optimistic`, answer TTL 30 s, max age 12 h) | enabled on production and in the installer | none | **Adopted already** |
| Pending-request coalescing (dnsproxy/AdGuard Home) | yes (`pending_requests.enabled`) | enabled on production and in the installer | none | **Adopted already** |
| Upstream selection: load_balance / parallel / fastest_addr (AdGuard Home; SmartDNS probes) | yes | `load_balance` | parallel multiplies upstream traffic | **Reject** extra: measurement shows no upstream is slower than another in a way that justifies it (see performance report) |
| ECS forwarding (AdGuard Home; Unbound/knot need modules) | yes | enabled (client subnet) | slight cache fragmentation | **Adopted already**; measured benefit 66 -> 44 ms (CDN report) |
| Prefetch of expiring popular names (Unbound `prefetch`, Knot prefetch module) | partly (optimistic refresh) | via optimistic cache | a separate prefetcher would be a new loop | **Reject**: optimistic cache already refreshes on use; working set is only ~12 k names/day |
| Connection pooling / reuse for DoT/DoH upstreams (dnsproxy) | yes | native | none | **Adopted already** |
| Disk-shared cache between workers (Knot Resolver) | no | n/a | resident daemon | **Reject** (single process, 12 k keys) |
| Plugin-style selective caching (CoreDNS cache) | no | n/a | resident daemon | **Reject** |
| Running a second resident resolver (Unbound, Blocky, SmartDNS, Pi-hole FTL) for these features | - | - | +RAM, second attack surface | **Reject** by the project's rules; mechanisms studied only |
| RFC 8767 serve-stale semantics | yes (optimistic) | yes | - | **Adopted already** |

## 3. Filtering technology
| Mechanism | Where | In this project | Verdict |
|---|---|---|---|
| Hostlist compile/transform pipeline (HostlistCompiler: dedup, validate, compress, `!#include`) | Node.js tool | own Python pipeline with exact + semantic reduction **proved against the real AdGuard engine** | **Reject** adding a Node runtime; keep own pipeline |
| Subdomain pruning + TLD validation (HaGeZi tooling idea) | docs | semantic reduction covers parent/child coverage; PSL + Tranco protect shared suffixes | **Adopted already** (own implementation) |
| Registry metadata for lists (HostlistsRegistry, FilterLists) | JSON/API | `config/sources.json`, discovery reads registries | **Adopted already** |
| Source health: conditional GET + ETag, stale detection, quarantine | own | present; this release adds per-source failure counters + backoff + last-good reuse | **Done in rc.3** |
| Provenance per rule (which source produced it) | docs | `sources.json` per revision + overlap matrix | **Adopted already** |
| Supply-chain: pinned fetch address, size caps, HTTPS only | own | this release pins the validated address in the updater too (was `curl`) | **Done in rc.3** |
| Honouring `enabled: false` | own bug | two exception lists (`ubou`, `ubq`) marked disabled were still downloaded and applied | **Fixed in rc.3** |
| Adding more lists (11 candidates measured earlier) | - | none added: no marginal value or collisions | unchanged |
Conclusion: **no new technology worth adding.** The measurable gaps were defects in the project's own code (transactions, fetch pinning, flag handling, restart policy), all addressed in rc.3.
