# Part B - Filter engine research (remote read only)

Scope: 19 repos resolved from the assignment list (the assignment text said 20; only 19 names resolved in my list), plus 4 extra repos found by search. All facts come from files read remotely (raw.githubusercontent.com, GitHub HTML pages, `git ls-remote`, published JSON). No clones, no GitHub API retry loops (API hit 403 rate limit once; not retried). No code executed. Local `semdedup` source is absent from the workspace, so every comparison to it is `unverified`.

Notes on the extra repos: the search returned GitHub repos only; no GitLab/Codeberg repo was found that matched the topic better, so this is a platform deviation.

## 0. Summary

- The most reusable algorithms are in HostlistCompiler (`Deduplicate`, `Compress`, `RemoveModifiers`, `Validate`). Its `Compress` already does parent-domain coverage removal, which overlaps with our `semdedup`. It also has two behaviours we should not copy blindly: IP addresses in hosts lines are discarded, and hosts lines are widened to `||host^`.
- Source-quality signals: dead-domain checks (DeadDomainsLinter, 217heidai) and overlap statistics (blocklist-insight, dns-toolkit, packettale) are useful as **report-only** signals. None of them should auto-remove a source or a domain without review.
- Licensing is the main constraint on redistribution. FilterLists marks `permitsDistribution = false` for all 46 licences in its data, so a compiled Master should not be redistributed unless every included list's licence is verified to allow it.

## 1. Q1 - HostlistCompiler transformations

Source: `AdguardTeam/HostlistCompiler` @ `671c5512245b1f8b2e84de3eab11fdc2d5507354` (branch `master`, not `main`). Files read: `src/transformations/deduplicate.js` (53 lines), `src/transformations/compress.js` (179), `src/transformations/remove-modifiers.js` (103), `src/transformations/validate.js` (790, read via README only), `src/rule.js` (451), `README.md` (Transformations section).

| Transformation | What the code does (verified by reading) | Compared with our `semdedup` (unverified, no local source) |
|---|---|---|
| Deduplicate (`deduplicate.js`) | Exact string match, case-sensitive, no canonicalisation. Iterates backwards, so the **last** occurrence is kept. Comments and blank lines directly preceding a removed duplicate are removed. Comments are never treated as duplicates. | We presumably do exact dedup too; the difference to verify is whether we are case-insensitive and whether we keep first or last occurrence. Keep-last is irrelevant for block-only lists, but it matters if rules are ordered. |
| Compress (`compress.js`) | Converts `/etc/hosts` lines, bare domains and `||host^` (regex `^\|\|([a-z0-9-.]+)\^$/i`, no options, not `@@`) into `||host^`. Lookup key is lowercased, first casing kept. Second pass drops a rule if **any** parent label (excluding itself, including TLD) is present as a compressible block rule anywhere in the list, regardless of order. Exceptions and rules with options pass through unchanged. | This is the same idea as our parent-coverage removal (`semdedup`). Verify that ours is also order-independent and skips option rules. |
| RemoveModifiers (`remove-modifiers.js`) | Removes `third-party`, `3p`, `document`, `doc`, `all`, `popup`, `network`. Removes `frame`/`subdocument` only when the rule also has `document`/`doc`/`all`, never for `@@`, `$badfilter`, or badfilter targets (`collectBadfilterTargets`). | Not part of semdedup. Only relevant if we use ABP-style sources. |
| Validate (`validate.js`, README only) | Removes `$domain=`, unsupported modifiers, too-short rules, whole-TLD and public-suffix `||` rules, IP addresses (unless `ValidateAllowIp`). Keeps `||popunder.`, `||countly-`, `||*.example.org`. | Public-suffix rejection is a safe extra check. |

Verified safety points on Compress:
- Exceptions (`@@`) are never inserted into the parent set, so an exception cannot cause a child block to be dropped incorrectly. Example: `||example.org^`, `@@||sub.example.org^`, `||sub.example.org^` compresses to `||example.org^`, `@@||sub.example.org^`, which keeps the same effective result.
- Rules with options are never compressed.

Observed weaknesses (from code reading, not executed):
1. `isEtcHostsRule` does not check the address field. `1.2.3.4 x` and `127.0.0.1 x` both become `||x^`. The IP redirect semantics are lost. Our code must not copy this.
2. Hosts-style `0.0.0.0 example.org` becomes `||example.org^`, which also blocks subdomains. [INFERENCE] AdGuard's hosts syntax is exact-match; this widening was not verified against AdGuard docs in this session. Treat as a risk.
3. [INFERENCE] The parent check does not look at `$badfilter` rules. A badfilter on a child could be dropped with its target rule, which would change behaviour. Not executed; verify before relying on it.

**Safe extra reductions we can add (verify each on our data before enabling):**
- Remove `||a.b.c^` when `||b.c^` (or any parent) is present as a plain block rule. Already in Compress; keep it.
- Drop rules with `$badfilter` targets only when the target is an exact match. Do not remove the badfilter line itself.
- Public-suffix / TLD-only `||` rules: remove, following `validate.js` README.
- Never touch `@@` lines, never compress rules with options.
- Do not convert IP hosts lines to blocks without checking the address (unless we intend to treat the address as irrelevant).

## 2. Q2 - FilterLists data model and HostlistsRegistry schema

### 2a. FilterLists (`collinbarrett/FilterLists` @ `ff4ac64d201c3dd25000e15cd351e8df4ef9c59f`, `main`)

Files read: `services/Directory/data/*.json` (raw). README and docs URLs returned 404 on `main` and `master`; API docs and swagger returned 404; `api.filterlists.com` returned 301. Endpoint specifics are `unverified`.

| Entity (data file) | Key fields | Count (rows) |
|---|---|---|
| FilterList | id, name, description, homeUrl, issuesUrl, forumUrl, donateUrl, policyUrl, submissionUrl, emailAddress, chatUrl, onionUrl, descriptionSourceUrl, licenseId, syntaxId, isDeleted | 2366 |
| FilterListViewUrl | id, filterListId, url, primariness | 3000 |
| License | id, name, permitsCommercialUse, permitsDistribution, permitsModification | 46 |
| Syntax | id, name (e.g., 1 Hosts, 2 Domains, 3 Adblock Plus, 4 uBlock Origin Static, 6 AdGuard, 16 Domains with wildcards, 20 dnsmasq, 24 Unbound, 25 RPZ, 26 BIND) | 53 |
| Tag / FilterListTag | id, name / filterListId, tagId | 50 / 3525 |
| Maintainer / FilterListMaintainer | id, name / link rows | 1674 links |
| Software / SoftwareSyntax | id, name / link rows | - |
| Fork, Merge, Dependent | relationships between lists | 13 forks, 76 merges, 9 dependents |

`permitsDistribution` is `false` for all 46 licences. Notable: CC BY-NC-ND 4.0 false on all three; MIT and GPLv3 `permitsCommercialUse` true, `permitsDistribution` false; All Rights Reserved and "Varies by Source" false on all. Full table in the FilterLists data file `License.json` (not copied here).

Use for us: FilterLists is a directory of URLs, not a source of list content. Use it to discover candidate lists and their licences. It does not grant redistribution rights.

### 2b. HostlistsRegistry (`AdguardTeam/HostlistsRegistry` @ `4d203f60cdaa3c79b7112dfe9d48a198e8c26803`, `main`, GPL-3.0)

Correction to the assignment: there is **no** `filter.yml`. Files read: `README.md`, `filters/general/filter_1_DnsFilter/configuration.json`, `metadata.json`, `/tags/metadata.json` (names only), published `assets/filters.json` (66 filters, 4 groups).

Per-filter folder `filters/{general,other,regional,security}/filter_<id>_<name>/`:

| File | Content |
|---|---|
| `metadata.json` | filterKey, filterId, groupId, name, description, timeAdded, homepage, deprecated, expires, displayNumber, environment (prod/dev), includeInApps, disabled, tags, trusted (for `$dnsrewrite`) |
| `configuration.json` | name, description, homepage, `sources[{name, source, type, transformations}]`, transformations |
| `revision.json` | build revision (not read) |
| `filter.txt` | compiled output |
| `locales/en/filters.json` | localised strings |

Tags: `lang:*`, `purpose:*`, `recommended`, `obsolete`.

Published indexes (no auth):
- `https://adguardteam.github.io/HostlistsRegistry/assets/filters.json` (fetched: 66 filters; keys include deprecated, description, displayNumber, downloadUrl, expires, filterId, filterKey, groupId, homepage, languages, name, subscriptionUrl, tags, timeAdded, timeUpdated, version).
- `https://adguardteam.github.io/HostlistsRegistry/assets/filter_<id>.txt` (downloadUrl pattern).
- `filters_apps.json`, `services.json`, `filters_apps_i18n.json` (not read in detail).

Conditional requests (verified):
- Raw GitHub `https://raw.githubusercontent.com/AdguardTeam/HostlistsRegistry/main/filters/general/filter_1_DnsFilter/configuration.json` returns ETag `"7711bc3727dd01786ef63a620a4e9caf7a8735e7ef34e431888f78ce71f643f5"` with `Cache-Control: max-age=300`. `If-None-Match` with that ETag returned **304** (verified).
- ETag behaviour of the GitHub Pages `filters.json` index: `unverified` (not tested).

Sample `configuration.json` (filter_1): source `https://adguardteam.github.io/AdGuardSDNSFilter/Filters/filter.txt` with transformations `RemoveComments, Deduplicate, Compress`; source-level `ValidateAllowIp`.

Folder names in `general`: filter_1_DnsFilter, filter_24_1Hosts_Lite, filter_27_OISD_Blocklist_Big, filter_33_StevenBlack, filter_34_HageziMultiNormal, filter_3_PeterLoweFilter, filter_48_HageziMultiPro, filter_49_HageziUltimate, filter_4_DanPollocksList, filter_51_HageziPro++, filter_53_AWAvenueAdsRule, filter_59_DnsPopupsFilter, filter_5_OISD_Blocklist_Small, filter_69_ShadowWhispererTrackingList, filter_70_1Hosts_Xtra.

Use for us: `configuration.json` gives the exact source URLs and transformation chain for each AdGuard list, so we can reproduce a list with the same chain. `metadata.json` gives `expires`, `deprecated`, `timeUpdated` for freshness checks. Use conditional GET (If-None-Match) on raw `configuration.json` / `metadata.json` before re-downloading; check `Cache-Control`.

## 3. Q3 - Source-quality signals

| Signal | Tool / evidence (file read) | Method | Safe to automate? |
|---|---|---|---|
| Dead domains (NXDOMAIN) | DeadDomainsLinter `README.md`, `src/dnscheck.js`, `src/urlfilter.js`, `src/linter.js` (file list read on GitHub) | Checks each domain against an AdGuard DNS snapshot (`urlfilter.adtidy.org`, last 24 h); double-checks with DNS query (`--dnscheck` default true). Modes: `--show`, `--auto`, `--export`, `--import`, `--ignore`, `--commentout`. Rules are fixed in place. | **Report-only.** Its README warns the snapshot can give false positives for rarely visited domains and recommends `--dnscheck=false` only for lists with few dead domains. Never auto-drop a source from it. |
| Dead domains (DNS resolve, batch) | 217heidai/adblockfilters `README.md` (Chinese): resolves each domain via 3 domestic and 3 foreign DNS services; removes domains that no longer resolve; states many upstream lists contain many non-resolving domains | Multi-resolver resolve-check, then remove | Report-only for us; the removal step depends on resolver quorum and needs review. |
| Overlap / unique contribution | blocklist-insight `insight.py` (read, 200 lines in cached copy; full set-cover read): per-list domain sets via regex `\b((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})\b`, then greedy set-cover (`solve_set_cover`) with target coverage 99.5%. Reports per list: unique_contribution, redundant_domains, redundancy_pct. | Offline, reads an `adlists.txt` list | **Yes, offline and report-only.** Run on a dev machine, not on the VPS. The script also fetches a random User-Agent from `assets.staticnetcontent.com`; do not run that on the VPS. |
| Overlap stats | dns-toolkit (`README.md`, Go CLI, overlap detection; `release/1.0.0` branch is file-based, `main` is DB-based v2 in development), packettale/dns-blocklist README (overlap statistics per feed) | Set overlap | **Yes, report-only.** |
| Freshness | HostlistsRegistry `metadata.json` (expires, deprecated, timeUpdated); packettale README (source dates, verified dates, "a dash means the date could not be verified"); dns-blocklist-catalog README (health check, 92 lists: 81 active, 1 stale, 10 deprecated) | Metadata and HTTP checks | **Yes.** Conditional GET; do not treat a missing date as stale without a second signal. |
| False-positive cross-check | fabriziosalmi/blacklists README (public false-positive cross-check; whitelist of 2,065 entries; Toulouse 1 Capitole reference list used) | Check against a reference list | **Report-only**; needs human review. |

Important: none of these signals proves that a domain is harmful or safe. Only the "dead domains" result is objective, and even that has false positives for rarely visited domains.

## 4. Q4 - Licensing

Verified licence = licence file or package metadata read in this session. README badge only = `unverified`.

| Repo | Licence (verified source) | Notes |
|---|---|---|
| AdguardTeam/HostlistCompiler | GPL-3.0 (`LICENSE`, full text) | Code. Public repo is a read-only mirror; active development is private (README). |
| AdguardTeam/HostlistsRegistry | GPL-3.0 (`LICENSE`, full text) | Metadata and configs; list content comes from upstream. |
| AdguardTeam/DeadDomainsLinter | MIT (`LICENSE`: "Copyright (c) 2023 AdGuard Software Ltd."; `package.json` `"license": "MIT"`) | Consistent. Mirror note as above. |
| hagezi/dns-blocklists | GPL-3.0 for the Lists (`README.md` line 840: "published under GPL-3.0 ... copy of the license ... has to accompany any redistribution"); `LICENSE` file = GPL-3.0 text | Explicit redistribution clause. Upstream sources in `sources.md` keep their own terms (`unverified` per source). |
| iamwaqargulzar/Pihole-Curated-Blocklist | GPL-3.0 (`LICENSE`, GPL-3.0 text; README "License and attribution") | Builder and output under GPL-3.0. Upstream data keeps its own terms. |
| Seple/Full_DNS_Block | GPL-3.0 (`LICENSE`) for the code. README: "All rights to these lists belong to their respective creators" | Lists are not redistributable by this licence alone. |
| zachlagden/Zachs-Lists | MIT (`LICENSE`, Copyright 2025 Zachariah Michael Lagden; README "License" section) | Data licences of 40+ sources: `unverified`. |
| somafix/dns-blocklist | MIT per README badge only; `LICENSE` file 404 on `main`/`master` | `unverified`. |
| phuchienngo/dns-blocklists | `unverified` (no LICENSE file found) | Do not redistribute output. |
| siosios/RPZ-Blocklists | `unverified` (no LICENSE file found); per-source licence map in `tools/list-mappings.csv` (README line 34) | Per-source licence is the right gate. |
| Elcapitanoe/AIO-FilterList | GPL-3.0 (`LICENSE`, GPL-3.0 text); README: "upstream filter lists keep their original licenses and terms" | Same issue as Full_DNS_Block: combined output includes upstream data. |
| lynxthecat/adblock-lean | GPL-2.0 (`LICENCE.md`, GPL v2 text) | Code. No list licence. Note GPL-2.0 vs GPL-3.0 incompatibility if mixed. |
| collinbarrett/FilterLists | MIT (`LICENSE`, Copyright 2020 Collin M. Barrett) | Code and metadata. Data `permitsDistribution` false for all licences (see 2a). |
| tmiland/dns-blocklist-catalog | MIT (`LICENSE`, Copyright 2026 Tommy Miland) | Catalog; no re-hosted content (README). |
| phani-kb/dns-toolkit | GPL-3.0 (`LICENSE`; README badge GPLv3) | Go CLI, not a list. |
| stevejenkins/blocklist-insight | MIT (`LICENSE`, Copyright 2026 Steve Jenkins) | Analysis tool. |
| LoganBarnett/dns-smart-block | **No licence** (`README.org` line 761 is a placeholder "[Your license here]"; no LICENSE file found) | Treat as all rights reserved. Do not use code. |
| alextorq/dns-filter | MIT per README "## License" section; no LICENSE file in repo tree | `unverified` file; README claim only. |
| Mokhles-BK/HannibaalDNS | Apache-2.0 (`LICENSE`, Apache License 2.0 text) | Code. |
| packettale/dns-blocklist (extra) | MIT (`LICENSE`); README line 45: each upstream list keeps its own terms; attribution in `NOTICE.md` | Code licence only. |
| fabriziosalmi/blacklists (extra) | GPL-3.0 (`LICENSE`); published `blacklist.txt` under **GPL-3.0-only** (`LICENSING.md`) | Project's own legal position; not legal advice. |
| 217heidai/adblockfilters (extra) | GPL-3.0 (`LICENSE`, GPL-3.0 text); README: no modification, only merge/dedupe | Code and generated dist. |
| dmachard/python-blocklist-aggregator (extra) | MIT (`LICENSE`) | Python module. |

Redistribution of a compiled Master:
- **Cannot be determined as "yes" for the whole bundle today.** Per-list licences are the gate. FilterLists marks distribution as not permitted for all licences in its data. CC BY-NC-ND and All Rights Reserved sources must be excluded from any redistributed file. Seple/Full_DNS_Block README says rights remain with creators.
- If every input is GPL-3.0 (for example, hagezi and AdGuard lists only), a GPL-3.0 compiled file is consistent with fabriziosalmi's stated position and hagezi's redistribution clause, provided the licence and attribution travel with the file.
- Safest: publish the compiler and a manifest of source URLs, and let the user compile locally. This is the same approach as the phuchienngo/zachs/packettale projects.

## 5. Per-repo table

Tested column for every row: **not executed - remote read only**. Resource cost is from README or code reading only; no measurement was taken, so each cost is `unverified`.

| # | Repo (URL) | HEAD SHA | License | Files read | Algorithm | Dependencies | Pros | Cons | Applicability to us | Resource cost | Tested |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | AdguardTeam/HostlistCompiler | 671c5512245b1f8b2e84de3eab11fdc2d5507354 | GPL-3.0 | `src/transformations/{deduplicate,compress,remove-modifiers,validate}.js`, `src/rule.js`, README | See Q1 | Node.js | Clear transformation chain; reference semantics | Compress widening and IP-ignoring issues; Node runtime | High (algorithm reference, not runtime) | `unverified` (Node footprint not measured) | not executed - remote read only |
| 2 | hagezi/dns-blocklists | 33f5659229d3dd99056d002a3d51587d200e07e5 | GPL-3.0 (lists explicit, README line 840) | README, `LICENSE` | Curated lists, multiple tiers | none | Explicit redistribution clause; many formats | Upstream sources vary | High (primary upstream) | n/a (static files) | not executed - remote read only |
| 3 | iamwaqargulzar/Pihole-Curated-Blocklist | 68fcd8717d354271dbcd36a9230c33382fb765d2 | GPL-3.0 | README, `LICENSE` | Normalize, exact dedup, redundant-subdomain removal, exception application; 96 sources to 491,761 rules (initial build) | Python presumed (`unverified`) | Measured stats in README; exception handling | Pi-hole v6 format; partitioned output | Medium (algorithm ideas) | `unverified` | not executed - remote read only |
| 4 | phuchienngo/dns-blocklists | e4f4fbc68becd8ef3550e060b0acfea43676e4a2 | `unverified` (no LICENSE) | README | Sorted dedup, lowercase, wildcard collapse, PSL-aware, allowlist removes domain and subdomains; SQLite | Python 3.12, uv, PSL, SQLite | PSL handling | No licence; SQLite is heavier than we want | Medium (PSL idea) | `unverified` | not executed - remote read only |
| 5 | Seple/Full_DNS_Block | 521bf47c89136e75e278b2a89540c570bf267008 | GPL-3.0 (code); lists: creators' rights | README, `LICENSE` | Aggregate, dedupe, remove redundant subdomains, allowlist | `unverified` | Simple | Algorithm not detailed | Low | `unverified` | not executed - remote read only |
| 6 | zachlagden/Zachs-Lists | 3f488364091e660e828f1c20a89f93dd3f856276 | MIT | README, `LICENSE` | Web app aggregating 40+ sources | React, Flask, Mongo, Rust | Full UI | Heavy stack; not a compiler | Low | High (stack) | not executed - remote read only |
| 7 | somafix/dns-blocklist | a3db9a691e3f6e99dcdb7d346007da3d26330963 | MIT badge only (`unverified` file) | README | Async fetch with failover among mirrors; outputs `0.0.0.0 domain` | Python 3.11+, aiohttp | Failover mirrors | hosts output | Medium (fetch failover) | `unverified` | not executed - remote read only |
| 8 | siosios/RPZ-Blocklists | 9e45590fec91843cd96fa3090e66829cc75edec0 | `unverified` (no LICENSE); per-source map in `tools/list-mappings.csv` | README | Hourly conversion to RPZ; change detection | Perl script, GitHub Actions | Per-source licence tracking | Perl; RPZ output | Medium (per-source licence model) | `unverified` | not executed - remote read only |
| 9 | Elcapitanoe/AIO-FilterList | 7f3142eee0c92bd26e3f6485f3846919080ddeb0 | GPL-3.0 (code); upstream keeps own terms | README, `LICENSE` | Sync upstreams, combine, dedupe | GitHub Actions | Keeps copies of upstreams | Very large output; licence mixing | Low | `unverified` | not executed - remote read only |
| 10 | lynxthecat/adblock-lean | 38131f9c153d2cbe0f462008217e379da50c7693 | GPL-2.0 (`LICENCE.md`) | README, `LICENCE.md` | Download, validate, dedupe, allowlist removal, dnsmasq conf-script compression, subdomain allow semantics | OpenWrt, dnsmasq 2.87+, gawk optional | Designed for low RAM; allowlist semantics documented | OpenWrt-only; GPL-2.0 | High (RAM-first ideas) | Stated as RAM-optimised; not measured (`unverified`) | not executed - remote read only |
| 11 | collinbarrett/FilterLists | ff4ac64d201c3dd25000e15cd351e8df4ef9c59f | MIT (code); data permits distribution: none | `services/Directory/data/*.json` | Directory of lists (see Q2) | .NET, SQL Server (backend, per GitHub page) | Rich metadata | README and API docs 404 | High (discovery and licence metadata) | n/a | not executed - remote read only |
| 12 | AdguardTeam/HostlistsRegistry | 4d203f60cdaa3c79b7112dfe9d48a198e8c26803 | GPL-3.0 | README, `configuration.json`, `metadata.json`, `assets/filters.json` | Metadata registry (see Q2) | none | Conditional GET verified (304) | Index ETag unverified | High | n/a | not executed - remote read only (304 check was a remote HTTP request) |
| 13 | tmiland/dns-blocklist-catalog | e67e297e3d0e768d336d42d46cc90e7d3f8d20aa | MIT | README, `LICENSE` | Catalog of 92 lists; health check; packs with risk/footprint/overlap | `unverified` | Overlap and health metrics | Catalog, not a compiler | High (source selection) | n/a | not executed - remote read only |
| 14 | phani-kb/dns-toolkit | a754510a018cfe2a502afe925e391158fd962a4b | GPL-3.0 | README, `LICENSE` (release/1.0.0 branch) | Download, process, resolve, consolidate, reverse lookup, overlap detection | Go | Overlap detection | Thin README; main branch in development | Medium | `unverified` | not executed - remote read only |
| 15 | stevejenkins/blocklist-insight | 1f210fdb79c9bcb6ba344b2ab2c95feb27db4dc2 | MIT | `insight.py` (full read), README | Greedy set-cover; report unique contribution and redundancy | Python 3; fetches a random UA from external site | Clear offline analysis | Advisory only; external UA fetch | High (offline source selection) | `unverified` | not executed - remote read only |
| 16 | AdguardTeam/DeadDomainsLinter | 96af97c3a7c9da94939e270c97d52dfdb45394a7 | MIT (verified: `LICENSE`, `package.json`) | README, `package.json`, `src/` listing | Snapshot check plus DNS recheck | Node 22.23.5+, pnpm | Uses AdGuard snapshot | False positives for rare domains | Medium (report-only) | `unverified` | not executed - remote read only |
| 17 | LoganBarnett/dns-smart-block | a35eff146c775fc148ef7c6edfcdc13e2f8bed79 | **No licence** (placeholder in README.org) | `README.org` (main branch) | LLM classification of domains from DNS logs; HTTP blocklist server | Python, LLM | Dynamic blocking idea | No licence; LLM dependency; not lightweight | Low | `unverified` | not executed - remote read only |
| 18 | alextorq/dns-filter | f9101a0bb591f1f24fb85ce054059f2d7a582a2a | MIT per README; no LICENSE file | README, `dns-filter.json` list | Go DNS filter with blocklist and logging | Go | Single binary | Heavier than needed | Low | `unverified` | not executed - remote read only |
| 19 | Mokhles-BK/HannibaalDNS | 9df167d39a7fc2d866ff16a5a0973b90ee39fd38 | Apache-2.0 (`LICENSE`) | README, `LICENSE` | Resolver with UDP/DoH/DoT, per-client profiles, blocklist registry | Python | Shows DNS engine architecture | Dashboard and anomaly detection are extra | Low | `unverified` | not executed - remote read only |
| X1 | fabriziosalmi/blacklists (extra) | 3c5bdab991a9835253282337930dbe752298cdcb | GPL-3.0 code; output GPL-3.0-only (`LICENSING.md`) | README, `LICENSING.md`, `LICENSE` | Aggregate, dedupe, sanitise, whitelist; per-source licence map | `unverified` | Explicit legal reasoning for redistribution; per-source attribution | Single combined output (no per-source lists) | High (licence model and FP cross-check) | `unverified` | not executed - remote read only |
| X2 | 217heidai/adblockfilters (extra) | 25c085f8c376c770cda972b2b9c863aeab2c8d90 | GPL-3.0 | README, `LICENSE` | Merge, dedupe, resolve-check (3+3 resolvers), remove non-resolving | GitHub Actions | Dead-domain removal via DNS | Chinese README; GitHub Releases hosting | Medium (dead-domain check idea) | `unverified` | not executed - remote read only |
| X3 | dmachard/python-blocklist-aggregator (extra) | 08baa877ef72a4c6dae5ade02f65e0cf4896280a | MIT | README, `LICENSE`, `blocklist_aggregator/blocklist.conf` (link only) | Aggregate, deduplicate, export to several formats | Python, venv | Small Python codebase | Algorithm not detailed | Medium (Python reference) | `unverified` | not executed - remote read only |
| X4 | packettale/dns-blocklist (extra) | 190cc731fe6d1c61281d4decb7ee44e81b49b941 | MIT (code); each upstream keeps own terms | README | Sorted, deduped feeds; overlap statistics; verified source dates; keeps last validated snapshot on failure | Node.js 24+ | Freshness and overlap stats; last-good-snapshot policy | Node 24 footprint | High (freshness and snapshot policy) | `unverified` | not executed - remote read only |


## 6. Recommendations (prioritised, max 8)

1. **Keep `semdedup` exact-dup plus parent-coverage removal, and add Compress's safety guards**: skip `@@`, skip rules with options, skip IP-only hosts lines (do not turn them into blocks). Verify ours is order-independent.
2. **Do not auto-drop sources or domains from dead-domain checks.** Use DeadDomainsLinter and 217heidai's resolve-check as report-only; false positives for rarely visited domains are documented.
3. **Run overlap analysis offline** (blocklist-insight greedy set-cover, or our own equivalent) on a dev machine to choose sources by unique contribution. Do not run its external User-Agent fetch on the VPS.
4. **Use HostlistsRegistry `configuration.json` as the reproducible source map** for AdGuard lists (URLs plus transformation chain). Refresh with conditional GET (`If-None-Match`, verified 304); do not re-download unchanged files.
5. **Gate every source on a verified licence before redistribution.** Exclude CC-NC/ND, All Rights Reserved, and no-licence sources (dns-smart-block) from any shipped file. Treat `unverified` licences as excluded until checked.
6. **Prefer publishing the compiler and a source manifest, not a compiled Master**, unless all inputs are verified GPL-3.0-compatible. Follow fabriziosalmi's documented position for GPL-3.0 output only if every input qualifies.
7. **Adopt packettale's last-good-snapshot policy** (keep last validated output on failure) and metadata-based freshness checks (`expires`, `deprecated`) from HostlistsRegistry before publishing.
8. **Keep the stack lightweight**: do not adopt Node, Go DB, Mongo, or SQL Server components (HostlistCompiler runtime, dns-toolkit main branch, Zachs-Lists, FilterLists backend). Re-implement the algorithms in Python stdlib or shell, verified against our own test data before use.

## 7. Open items (unverified)

- FilterLists API endpoints and README (404 on raw paths).
- Index ETag behaviour for `adguardteam.github.io/HostlistsRegistry/assets/filters.json`.
- Licences for: phuchienngo, siosios/RPZ, somafix, alextorq (no LICENSE file), lynxthecat (only code licence GPL-2.0 verified).
- Upstream data licences inside hagezi/iam/AIO/Zachs (per source).
- Resource costs for all tools (no measurement; remote read only).
- Local `semdedup` behaviour (source absent from workspace).
