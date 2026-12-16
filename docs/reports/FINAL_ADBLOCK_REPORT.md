# Final ad-blocking report (Phases 6C and 6D)

Status: **no new blocklist was added**: every candidate failed the project rule (marginal value + zero protected collisions + licence + RAM budget). Real-device effectiveness is **not measured** (no device access; kit provided).

## Candidate evaluation (`tools/evaluate_sources.py`, dev machine, never on the DNS host)
Master (577,179 rules, 575,842 distinct domains) vs candidates; "protected" = valid corpus, operator exclusions, top-5,000 ranked sites; household queries = aggregate counts (domains only) from 141,000 real queries (74,567 allowed, 66,345 blocked = 47 % block rate).
| Candidate | domains | already covered | new | growth | protected collisions | household queries newly blockable | verdict |
|---|---|---|---|---|---|---|---|
| AdGuard cname-trackers (trackers) | 298,182 | 283,545 | 14,637 | +2.5 % | **155** (bank/retail first-party subdomains) | 0 | reject: no value, breaks first-party services |
| AdGuard cname-trackers (ads) | 15,303 | 14,814 | 489 | +0.08 % | 16 (news-site click subdomains) | 220 (0.30 %) | watch: tiny gain, collisions need review |
| StevenBlack unified | 90,754 | 61,261 | 29,493 | +5.1 % | 852 | 87 (consent/telemetry hosts) | reject |
| 1Hosts Lite | 102,259 | 69,362 | 32,897 | +5.7 % | 2,198 (CDN/DKIM names) | 186 | reject |
| hostsVN | 18,629 | 18,629 | 0 | 0 | 0 | 0 | nothing to add (already covered) |
| HaGeZi popupads (pop-up/pop-under) | 70,969 | 70,777 | 192 | +0.03 % | 2 | 8 | not worth a source: 99.7 % already covered |
| HaGeZi multi | 177,627 | 177,401 | 226 | +0.04 % | 3 | 8 | redundant with Pro++ |
| HaGeZi native.tiktok / samsung | 542 / 194 | 541 / 193 | 1 / 1 | ~0 | 0 | 0 | redundant |
| HaGeZi native.winoffice | 400 | 384 | 16 | ~0 | 8 | 75 (Microsoft telemetry used by Office/Windows) | reject: breaks apps |
| Perflyst android-tracking | 80 | 67 | 13 | ~0 | 4 | 3 | redundant |
Licences (research Part B/C): the evaluated lists are GPL-3.0 / MIT / MPL-2.0 / unverified; none was added, so none is redistributed or fetched at runtime.
**Result:** the current 21-source Master already covers pop-up lists (99.7 %), Vietnamese lists (100 %), CNAME-disguised ads (96.8 %) and mobile/device lists; the remaining candidates add either nothing the household traffic touches or collisions with services that must keep working.

## Query-log intelligence v2 (read-only)
Classes critical / legitimate / confirmed / suspicious / unknown; frequency and keywords never a signal; PSL-based domains; CNAME chain; shared-CDN protection; rotating-subdomain pattern; first-seen history; operator false-positive list; live re-check against the resolver. On the real log: 100 CNAME-signal names -> 99 already blocked natively by AdGuard Home's CNAME check (empirical confirmation that no custom uncloaking engine is needed), 1 suspicious left. Nothing is ever auto-applied.

## Source lifecycle and intake safety (Phase 6D)
Quarantine -> Review -> Restore/Remove (`ide source`), SSRF-safe fetching (`safefetch.py`), conditional downloads, size/syntax/scope/budget/licence gates, atomic publish with automatic rollback (the rejected-candidate path was exercised end to end in the integration test: pending moved to `rejected`, Last Known Good restored, DNS healthy).

## What DNS cannot do (unchanged limits)
Cosmetic/scriptlet/path/first-party ads, in-stream (SSAI) video ads, anti-adblock overlays; YouTube/Reddit relay remains optional and makes no completeness claim.

## Four separate numbers
| Measure | Result |
|---|---|
| Domain-blocking coverage (DNS level) | gate panels on the live Master: blind 176 ad / 180 tracker / 114 threat, marginal 81 / 83 / 56 blocked; 13 of 13 canonical ad hosts sink on the VPS |
| Real-world ad removal on devices | **not measured** (`tests/DEVICE_TEST_KIT.md` awaits the owner) |
| False positives | 0 of 1,235 valid-corpus hosts blocked by the candidate build |
| Not DNS-solvable | see above |
**Operational finding:** DNS clients that use the home router resolver are **not filtered** today (0 of 13 ad hosts blocked via the router, 13 of 13 via the VPS). Ad-blocking effectiveness for those devices is nil until the router's upstream is fixed by the owner.
