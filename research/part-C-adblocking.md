# Part C - Ad blocking research (remote read only)

Scope: 5 questions on ad blocking for the Intelligent-DNS-Engine (AdGuard Home on a 952 MiB VPS).
Method: `git ls-remote` for HEAD SHAs; raw.githubusercontent.com, github.com HTML and `commits/master.atom` for files and activity.
The GitHub API was rate-limited (403, remaining 0) partway through, so issue counts and some README/LICENSE files are `unverified`.
Tested column: **not executed - remote read only** for every row. No code was run; no clones; no VPS contact.

## Summary

| Q | Answer (evidence in sections below) |
|---|---|
| 1 CNAME uncloaking | AdGuard Home checks CNAME targets natively against its rules (`internal/dnsforward/filter.go`). No custom uncloaking code is needed; add a CNAME-tracker list. uBO does it only in Firefox. |
| 2 DNS vs browser | Measured rule shares that DNS cannot express: uAssets filters 70.9% cosmetic/scriptlet; uAssets privacy 18.4%; EasyList general (block+hide files) 93.3%. Path, `$redirect`, `$removeparam`, `$replace` and anti-adblock rules are not DNS-expressible. |
| 3 YouTube | One repo targets YouTube ads at DNS level: kboghdady/youTube_ads_4_pi-hole (16,256 domains). It cannot block SSAI ads or sponsors on DoH/hard-coded-DNS devices. Keep it as an optional module, default off. |
| 4 Vietnamese lists | abpvn (GPL-3.0, active) and hostsVN (MIT, active). Filter format of abpvn not read; verify before importing to AdGuard Home. |
| 5 Evaluation method | Not researched from sources. Proposed method in section 5 is `[INFERENCE]`. |

## 1. Per-repo table

Commit feed date = newest entry in `commits/master.atom` (fetched); API = GitHub API metadata read before the limit hit.

| Repo (URL) | HEAD SHA | License | Activity | Files read | Algorithm / format | Deps | Pros | Cons | Applicability | Resource cost | Tested |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gorhill/uBlock (github.com/gorhill/uBlock) | 0bfe527faaf1 | GPL-3.0 (API; `LICENSE.txt` read) | API pushed; feed unverified | `src/js/static-net-filtering.js`, `src/js/background.js`, `src/js/traffic.js`, `LICENSE.txt` | Browser content blocker; static network filters + scriptlets | Browser only | Reference filter engine; `$cname` option; CNAME uncloak flags | Not DNS; CNAME resolver code not located | Reference for syntax only | Browser | not executed - remote read only |
| uBlockOrigin/uAssets (github.com/uBlockOrigin/uAssets) | d3c7ddc8943d | GPL-3.0 (API) | API pushed | `filters/filters.txt`, `filters/privacy.txt`, `README.md` | uBO filter syntax (ABP-like + `##+js()`) | Browser | Large, maintained; scriptlets | Browser-only features ($redirect, $removeparam, scriptlets) | Source for browser-parity analysis; not directly for AGH | Browser | not executed - remote read only |
| AdguardTeam/AdguardFilters (github.com/AdguardTeam/AdguardFilters) | 99602e21ab26 | GPL-3.0 (API) | API pushed | `README.md`; tree listing (MobileFilter, SpywareFilter, MailTrackingFilter) | AdGuard syntax, multi-filter | AdGuard apps | Official AGH companion | Not a single hosts list; `CNAMEtrackers` path not found | Source for AGH filters | Medium (AGH) | not executed - remote read only |
| AdguardTeam/AdGuardSDNSFilter (github.com/AdguardTeam/AdGuardSDNSFilter) | 2ccc54f7c567 | GPL-3.0 (LICENSE read) | API pushed | `LICENSE`, `README.md` | AdGuard syntax (DNS) | None | DNS-oriented, official | README has no CNAME mention | Candidate AGH source | Low-Medium | not executed - remote read only |
| AdguardTeam/AdGuardHome (github.com/AdguardTeam/AdGuardHome) | 16b274dc17dd | GPL-3.0 (API; LICENSE not fetched) | API pushed | `internal/dnsforward/filter.go`, `internal/dnsforward/process.go`, `internal/dnsforward/dnsforward.go`, `internal/filtering/filtering.go`, `internal/filtering/hosts.go` | Rule matching + native CNAME target check | Go | Native CNAME check (Q1) | RAM: not measured on our VPS | Core engine | Unverified (not measured) | not executed - remote read only |
| AdguardTeam/dnsproxy (github.com/AdguardTeam/dnsproxy) | 14469f875a97 | Apache-2.0 (LICENSE read) | API pushed | `README.md`, `LICENSE` | DNS proxy/upstreams (no filtering) | Go | Upstream/DoH helper | No CNAME-cloaking in README | Upstream layer only | Low | not executed - remote read only |
| AdguardTeam/cname-trackers (github.com/AdguardTeam/cname-trackers) | (not in ls-remote list; repo HTTP 200) | MIT-style text (LICENSE read; "Copyright 2021 Adguard Software Ltd") | feed 2026-12-14 | `README.md`, `LICENSE` | CNAME-cloaked tracker domains as a list | None | Dedicated CNAME tracker list | README: browsers cannot uncloak; list must be consumed by a resolver | Strong fit for AGH (Q1) | Low (list) | not executed - remote read only |
| nextdns/cname-cloaking-blocklist | n/a | unverified | n/a | HTTP 404 (github.com) | n/a | n/a | n/a | Repo not found at this URL | Do not use until found | n/a | not executed - remote read only |
| easylist/easylist (github.com/easylist/easylist) | 60f5665193a7 | GPLv3 + second licence (easylist.to licence page read; API null) | API pushed; feed unverified | `easylist/easylist_general_block.txt`, `easylist/easylist_general_hide.txt`, `README.md` | ABP filter syntax | Browser; AGH can import network rules | Widely used | Mostly cosmetic; DNS covers network part only | Partial via DNS | Browser | not executed - remote read only |
| abpvn/abpvn (github.com/abpvn/abpvn) | c4d147a0aaea | GPL-3.0 (API; README and LICENSE read) | feed 2026-12-16 (active) | `abpvn_README.md`, `LICENSE` | ABP filter syntax [unverified: filter body not read] | Browser | Vietnamese; active | Filter format not read | Candidate for Vietnamese coverage | Unverified | not executed - remote read only |
| bigdargon/hostsVN (github.com/bigdargon/hostsVN) | be42ea69ce4b | MIT (API) | feed 2026-12-06 (active) | `README.md` | hosts file | None | Hosts format fits AGH directly | Created 2018 per README; coverage unverified | Candidate for Vietnamese coverage | Low | not executed - remote read only |
| DandelionSprout/adfilt (github.com/DandelionSprout/adfilt) | 5c5c07ff78ff | NOASSERTION (API); not verified | API pushed | README: HTTP 404 on main and master | unverified | unverified | unverified | README unavailable | Not usable until verified | unverified | not executed - remote read only |
| StevenBlack/hosts (github.com/StevenBlack/hosts) | 6b3191951e26 | MIT (API) | API pushed | `readme.md` | hosts file (ad/malware) | None | Simple, widely used | Hosts only; blocks `s.youtube.com` (per README) | Good base list for AGH | Low | not executed - remote read only |
| AdAway/adaway.github.io (github.com/AdAway/adaway.github.io) | 40757f166b5d | NOASSERTION (API); `LICENSE.md` read: site GPLv3+, blocklist CC BY 3.0 | API pushed | `README.md`, `LICENSE.md` | hosts file | None | Clear license split | Mobile-focused | Optional mobile source | Low | not executed - remote read only |
| Perflyst/PiHoleBlocklist (github.com/Perflyst/PiHoleBlocklist) | ad5020ba0e0a | MIT (`LICENSE` read) | feed 2026-09-09 | `README.md`, `LICENSE` | hosts/regex lists (Smart TV, Fire TV, Session Replay, Android tracking, regex.list) | None | Device lists (TV, Fire TV) | Device-specific, not general ads | Optional device module | Low | not executed - remote read only |
| badmojr/1Hosts (github.com/badmojr/1Hosts) | 7a4588e87bcf | MPL-2.0 (API) | feed 2026-09-03 | `README.md` | hosts/AdGuard formats (Lite/Pro/Xtra) | None | Tiers; CNAME blocking (per README) | README lists tier options; license not read in file | Good candidate with AGH | Low-Medium | not executed - remote read only |
| notracking/hosts-blocklists (github.com/notracking/hosts-blocklists) | 2ab426e80698 | unverified (API null) | **archived=true** (API, pushed 2023-06-26) | `README.md` | hosts file | None | - | Archived; README: A/AAAA/CNAME NXDOMAIN removal | Do not add | Low | not executed - remote read only |
| mitchellkrogza/Phishing.Database (github.com/mitchellkrogza/Phishing.Database) | bafa969a5db5 | MIT (API) | feed 2026-12-13 | `README.md` | phishing domain list | None | Security-focused | Not ad list | Security add-on | Low | not executed - remote read only |
| Spam404/lists (github.com/Spam404/lists) | b5df4f5a4e76 | unverified (API null) | API pushed 2025-09-17 | README: HTTP 404 on main and master | unverified | unverified | unverified | README unavailable | Not usable until verified | unverified | not executed - remote read only |
| digitrob/DigitDNS (github.com/digitrob/DigitDNS) | e29236f4bcf6 | AGPL-3.0 (`LICENSE` read; API NOASSERTION) | API pushed | `README.md`, `LICENSE` | Self-hosted DNS server: ad blocking, DoH, DNS rewrites, chain resolution (README) | [unverified] | Architecture reference; CNAME loop checks (README) | Not an ad list; AGPL-3.0 | Architecture reference only | unverified | not executed - remote read only |
| UglyRacoon/eurodns (github.com/UglyRacoon/eurodns) | 96048df547dc | MIT (API) | API pushed 2026-09-13; feed empty | `README.md` | Smart DNS + SNI proxy (geo-unblock, not ads) | Self-hosted | Shows Smart DNS design | Not ad blocking; ToS unverified | Relevant to relay design only | Medium | not executed - remote read only |
| kboghdady/youTube_ads_4_pi-hole (github.com/kboghdady/youTube_ads_4_pi-hole) | 3a2e643a55d1 | unverified (API null) | feed 2026-12-12 | `yt_kb_README.md`, `youtubelist.txt` (ref), `ignore.list`, `youtube.sh` (ref) | Hostname list (16,256 domains per README) | Pi-hole/AGH | YouTube DNS ads | Cannot block SSAI; privacy option (see Q3) | Optional YouTube module | Low | not executed - remote read only |
| hagezi/dns-blocklists (github.com/hagezi/dns-blocklists) | not in ls-remote list | GPL-3.0 (`LICENSE` read) | unverified | `LICENSE`, `FAQ.md` (CNAME section), `README.md` | Multi-tier lists; CNAME optimization; native.* device lists | None | Many device lists; CNAME-optimized | CNAME-optimized lists need chain-following DNS | Strong candidate with AGH | Medium-High (not measured) | not executed - remote read only |

## 2. Q1 - CNAME uncloaking

**AdGuard Home (native):**
- `internal/dnsforward/filter.go` `filterDNSResponse`: for each answer RR, `*dns.CNAME` sets `host = strings.TrimSuffix(a.Target, ".")` and calls `checkHostRules(host, TypeCNAME, setts)`. A/AAAA are checked by IP. HTTPS RRs go through `filterHTTPSRecords`. If filtered, `pctx.Res` is replaced with `genDNSFilterMessage`.
- `internal/dnsforward/process.go` calls it via `processFilteringAfterResponse` → `filterAfterResponse`, only when the response came from upstream and protection is on.
- `internal/filtering/filtering.go` (`processRewrites`, `handleRewriteLoop`) handles DNS rewrite loops only. It is not the tracker-list logic.
- Conclusion: AGH matches CNAME targets against its rules after the upstream answer. A tracker list containing the cloaked target blocks the subdomain.
- Limits: needs the upstream to return the CNAME chain (a flattening upstream hides it). Detection happens after the upstream query.

**uBlock Origin:**
- `src/js/background.js`: `cnameUncloakEnabled: true` (line ~108), `cnameIgnore1stParty`, `cnameIgnoreExceptions`, `cnameIgnoreRootDocument` (lines ~63–67), `dnsResolveEnabled: true`, `dnsCacheTTL: 600`.
- `src/js/static-net-filtering.js`: `$cname` network option (lines ~95, ~3583, ~3990).
- Resolver location: `unverified` (`src/js/traffic.js` does not contain it).
- Per `cname-trackers` README and hagezi FAQ §12: uBO uncloaking works in Firefox (API-based); Chromium/Safari extensions cannot resolve CNAMEs.

**Lists:**
- AdGuard `cname-trackers`: exists (github.com returns 200); README and LICENSE read; newest commit 2026-12-14.
- NextDNS `cname-cloaking-blocklist`: 404. Treat as not found.
- hagezi: no standalone CNAME list confirmed. Its "CNAME optimization" (FAQ §12) removes domains whose CNAME target is also on the same Multi tier list. FAQ says network-wide DNS filters follow the chain, so this only works if the DNS filter follows CNAMEs.

**Implication for this project:** AGH already does the check. Add the `cname-trackers` list (or a hagezi Multi tier) to AGH. Do not write custom uncloaking code. Use one CNAME-optimized tier at a time, since each list is optimized only against itself (hagezi FAQ §12).

## 3. Q2 - Rules DNS cannot express

Counts from the fetched files (comments and blanks excluded, grep-based). These are **rule counts**, not traffic shares.

| File | Total rules | Cosmetic/scriptlet | Scriptlets `##+js(` | `$redirect=` | `$removeparam` | Anti-adblock mentions |
|---|---|---|---|---|---|---|
| uAssets `filters/filters.txt` | 5,886 | 4,172 (70.9%) | 2,366 | 0 | 4 | 79 |
| uAssets `filters/privacy.txt` | 1,805 | 333 (18.4%) | 313 | 3 | 224 | 0 |
| EasyList `easylist_general_block.txt` (network) + `easylist_general_hide.txt` (cosmetic) | 979 network + 13,628 cosmetic | 13,628 (93.3% of 14,607) | n/a | n/a | n/a | 5 (block file) |

- Path-level network rules (after the domain) and response-body rules (`$replace`, e.g. `||bild.de^$doc,replace=...` in uAssets) cannot be expressed in DNS. The uBO wiki (`Static-filter-syntax`) lists `$cname`, `$redirect`, `$removeparam`, `$replace`, and `##+js()`.
- Anti-adblock: 79 mentions in uAssets `filters.txt` (scripts that detect ad blockers, e.g. bild.de adBlockWall replace rule and scriptlet). DNS can only block the detector domain, and only if it is separate from the site. Not measured.
- Conclusion: DNS blocking covers the network part only. Cosmetic and scriptlet rules are browser-only. Using AGH is acceptable only if the goal is network-level blocking.

## 4. Q3 - YouTube

- **kboghdady/youTube_ads_4_pi-hole** (`yt_kb_README.md`): hostname list of 16,256 domains (per README), updated 2026-12-12 (README and commit feed agree). Works with Pi-hole v5/v6, AdGuard Home, pfBlockerNG, Technitium, Blocky, OPNsense (README).
- **What it does:** blocks known YouTube ad hostnames network-wide, reducing pre-roll and mid-roll ads (README).
- **What it does not do:** block all ads (same `googlevideo.com` domain; README). Cannot block SSAI-injected ads. Cannot remove in-app sponsors on DoH or hard-coded-DNS devices (README). Warns that StevenBlack hosts block `s.youtube.com` (needs `pihole allow`).
- **Privacy:** Option 2 shares `googlevideo.com` hostnames seen in the last 24 hours through a Google Form. Options `--no-share` and `SHARE_LOGS=false` exist (README). Treat as privacy-sensitive; do not enable by default.
- **Other YouTube references:** uAssets `filters.txt` has 37 lines mentioning YouTube, including scriptlets such as `trusted-replace-xhr-response` for `adPlacements` (browser-only). `filters/privacy.txt` has 14. EasyList general block has 1. eurodns README mentions `youtube.com`/`googlevideo.com` only for Smart DNS unblocking. 1Hosts has one incidental mention. abpvn/hostsVN have none in their READMEs.
- **Issue tracker:** `unverified` (GitHub API 403; HTML page has issue IDs but no readable titles).
- **Google/YouTube ToS on ad blocking:** `unverified`. The youtube.com/t/terms page returned JS-only content with no readable clause. Do not rely on any ToS claim; treat as a legal risk to review manually.

**Verdict (Q3):** Keep the NextDNS-relay design only as an optional module, default off. The community list helps on regular DNS only, and its opt-in data sharing conflicts with the project's privacy philosophy. Do not ship it as the core YouTube solution.

## 5. Q4 - Vietnamese lists

| List | License | Latest activity | Format | Verdict |
|---|---|---|---|---|
| abpvn/abpvn | GPL-3.0 (API; README mentions LICENSE, read) | feed 2026-12-16 | ABP syntax (README link; filter body not read) | Active. Verify format before AGH import. |
| bigdargon/hostsVN | MIT (API) | feed 2026-12-06 | hosts file (README) | Active; hosts format fits AGH. Verify coverage. |

- Neither README lists rule counts that I could verify. Coverage is `unverified`.

## 6. Q5 - Evaluation method (`[INFERENCE]`, not researched)

Proposed to measure whether a list set is worth adding; all steps are small and bounded:
1. **Coverage:** sample 500 domains from the list under test and 500 from a fixed set of known ad/tracker domains. Run `dig @127.0.0.1 <domain>` against AGH with each list alone and in combination. Report block rate.
2. **False positives:** keep an allowlist of ~100 popular domains used by the target devices. Count blocked allowlisted domains per list. Any breakage blocks inclusion.
3. **CNAME check:** use a fixed set of 20 cloaked subdomains (from `cname-trackers` README examples). Confirm they are blocked via AGH query log.
4. **Resource cost:** `systemctl show <agh-unit> -p MemoryCurrent` before and after each list. Budget is `[INFERENCE]`: keep AGH within a small fraction of the 952 MiB VPS.
5. **Stability:** rerun after a week to check list churn.

Not executed here. Each run should finish in seconds.

## 7. Recommendations (prioritized, max 8)

1. **Use AGH's native CNAME check.** Add AdGuard `cname-trackers` (MIT-style, updated 2026-12-14) as a list. Do not write custom uncloaking. Reason: `filter.go` `filterDNSResponse`.
2. **Add one CNAME-optimized hagezi Multi tier, not two.** Reason: hagezi FAQ §12; each optimized list only works with its own targets. Confirm the tier's license (GPL-3.0 LICENSE read) fits the project.
3. **Base lists:** StevenBlack (MIT) and 1Hosts (MPL-2.0) are safe hosts-format candidates. Do not add notracking (archived 2023-06-26).
4. **Device module:** add Perflyst (MIT) Smart TV and Fire TV lists as an optional module. Add hagezi `native.*` lists only for devices you own.
5. **Vietnamese:** add hostsVN (MIT, hosts format) first. Add abpvn only after reading its filter body and confirming AGH can import the format.
6. **YouTube:** keep kboghdady as an optional module, default off, with sharing disabled (`--no-share`). Do not present it as full ad blocking.
7. **Do not add** sources with unverified licenses or unavailable READMEs: DandelionSprout/adfilt, Spam404/lists, kboghdady (license null, though the README is clear). Verify first.
8. **Measure before adding:** run section 6 steps 1–4 on each candidate list. Record results in this folder, not as a claim.

## 8. Unverified items (consolidated)

- GitHub issue counts and titles (API rate limit).
- AdGuard `CNAMEtrackers` path inside AdguardFilters (not found in the tree listing).
- nextdns/cname-cloaking-blocklist (404).
- uBO CNAME resolver file (not located in fetched source).
- DandelionSprout/adfilt and Spam404/lists READMEs (404 on main and master).
- Licenses: easylist (API null; easylist.to licence page partially read), kboghdady (API null), Spam404 (null), notracking (null), DandelionSprout (NOASSERTION), AdAway (NOASSERTION; LICENSE.md read).
- YouTube ToS clause on ad blocking.
- Resource cost of AGH with any of these lists (not measured).
- abpvn filter body and rule counts.
