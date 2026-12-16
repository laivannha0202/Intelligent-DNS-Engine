# Global open-source research report

Method: remote reading only (raw files, repository web pages, `git ls-remote` for commit SHAs). No repository was cloned to the production host; nothing was executed from the researched projects. All three parts were produced by read-only research agents and then spot-checked by the maintainer against the code of this project.
Detailed per-repository tables (URL, HEAD SHA, licence, files read, algorithm, dependencies, pros, cons, applicability, resource cost, test status) are in:

| Part | Scope | File |
|---|---|---|
| A | DNS engines, cache/upstream design, benchmark methodology | `research/part-A-dns-engines.md` |
| B | Blocklist compilation, deduplication, discovery registries, source-quality tools, licensing | `research/part-B-filter-engine.md` |
| C | Advanced ad blocking, CNAME uncloaking, YouTube/Reddit, device/regional lists, evaluation method | `research/part-C-adblocking.md` |

## Coverage and honesty
- The unauthenticated GitHub API (60 requests/hour, shared by all research agents on one IP) was exhausted during the work. Items that could not be verified are marked `unverified` in each part; no value was filled in from memory.
- Not covered (unverified): smartdns C source, sdns resolver internals, routedns strategies, pdns serve-stale, DNSSEC validation internals of dnsproxy, issue-tracker health counts, the YouTube Terms-of-Service clause, the AdGuard `cname-trackers`/hagezi HEAD SHAs, abpvn filter body format.
- Every "tested" column reads *not executed - remote read only*, except where this project ran its own experiments (listed below).
- The prompt's starting list was used as a start, not as a verified source list; repository existence/maintenance is recorded per repository in the parts.

## What the research changed in the design (decisions)
| Finding (evidence in parts) | Decision |
|---|---|
| AdGuard Home checks CNAME targets natively (`internal/dnsforward/filter.go`, `filterDNSResponse`) | No custom uncloaking engine. Confirmed empirically here: of 100 query-log names whose CNAME target is on the Master, 99 were already blocked natively by the live resolver. `qlog_intel.py` re-checks live and only reports names the resolver does not block. |
| dnsproxy `load_balance` is weighted-random by mean RTT with a 10 s failure penalty; `parallel` sends each query to every upstream; `fastest_addr` pings answered IPs | Keep `load_balance`; no routine `parallel`/`fastest_addr`; no extra daemon (smartdns/mosdns/blocky) is justified on this host. |
| Optimistic cache already native (30 s answer TTL, 12 h max age) | Keep native cache; no prefetcher, no TTL forcing. |
| HostlistCompiler Compress removes children of plain parents; ignores IP in hosts lines and widens `0.0.0.0 host` to subdomain blocking | `semdedup.py` stays stricter: removes `0.0.0.0 host` only when an adblock rule already covers it, never merges other sink IPs, never touches exceptions/modifiers/regex/badfilter. |
| Dead-domain / NXDOMAIN-heavy lists are valid sources (documented false positives in DeadDomainsLinter-style checks) | Dead-domain results are never used to drop a source automatically. |
| FilterLists marks distribution as not permitted for every licence in its model; many list licences are GPL-3.0 with a redistribution clause, others unverified | The compiled Master is **not** redistributed. The repository ships the source catalogue + compiler pipeline; each host builds its own Master. |
| uAssets `filters.txt` is ~71 % cosmetic/scriptlet by rule count; EasyList ~93 % hide/block-general | DNS cannot be presented as complete ad blocking; documented in `docs/LIMITATIONS.md`. |
| YouTube: only DNS-level list projects exist (e.g. a 16k-domain list); in-stream (SSAI) ads cannot be stopped by DNS; ToS position unverified | NextDNS relay stays an optional module (`IDE_NEXTDNS_ID`), off by default, no claim of full YouTube/Reddit blocking. |
| Additional lists (StevenBlack MIT, 1Hosts MPL-2.0, hostsVN MIT, Perflyst MIT, AdGuard cname-trackers) are candidates | **Not added** to production: the project rule is "measure before adding" (overlap/unique contribution/false positives/memory). They are recorded as candidates for `ide discover`/manual evaluation. |

## Experiments run by this project (not remote reads)
1. Real query-log analysis (130,917 entries): qlog-intel v2, 15 s, 148 MiB peak RSS on the validated host; 100 CNAME-signal names -> 99 natively blocked, 1 remains.
2. Full pipeline dry-run on the validated host with the parameterized engine (see FINAL_REGRESSION_TEST_REPORT.md).
3. One baseline resolver benchmark from a client in Vietnam (see FINAL_DNS_CDN_PERFORMANCE_REPORT.md).

## Prioritised recommendations carried forward
From part A: keep native `load_balance`/optimistic cache/DNSSEC; weekly low-rate benchmark of upstreams (script, not daemon); verify AdGuard Home `LastSchemaVersion` before upgrading the binary.
From part B: report-only dead-domain checks; offline overlap analysis on a dev machine for source selection; HostlistsRegistry `configuration.json` as the reproducible source map with conditional GET; verified-licence gate before any redistribution; keep the stack stdlib-only.
From part C: AdGuard `cname-trackers` and one HaGeZi CNAME-optimised tier are the evidence-backed candidates for CNAME coverage (to be measured first); device lists as optional modules; hostsVN before abpvn only after format check; measure every candidate before adding.
