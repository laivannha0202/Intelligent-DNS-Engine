# Deep ad-blocking review

**Status: PARTIAL.** Re-measured coverage and classified the gap; no rule or source was added (nothing met the acceptance criteria). No browser-based pop-up/redirect/anti-adblock study and no device test was possible in this environment.

## Coverage re-measured (2026-12-16, client in Vietnam -> production resolver, A queries, proper answer parsing)
| Corpus (`config/p2`) | hosts | sinked (`0.0.0.0`) | answered | NXDOMAIN/empty/error | blocked share of resolving hosts |
|---|---|---|---|---|---|
| "blind" (ads, trackers, threats, 200 each) | 600 | 472 | 71 | 57 | 86.9 % |
| "marginal" (harder) | 600 | 252 | 262 | 86 | 49.0 % |
| valid (must NOT be blocked) | 1,155 | 0 real false positives (1 sink = `nextdoor.com`, an upstream-published `0.0.0.0`) | 1,113 | 41 | - |
Earlier subsets (176/200 and 81/200) used 200 hosts each and are consistent with these larger samples.

## Gap analysis of what is NOT blocked
| Corpus | Unblocked by category | Largest groups | Reading |
|---|---|---|---|
| blind | ad 13, tracker 15, threat 42 | apple.com (4), firebaseio.com (4), aaplimg.com (2), now.sh (2), zendesk.com (2) | threat feeds list shared platforms (`firebaseio.com`, `now.sh`, `zendesk.com`, `web.app`) - blocking them would break legitimate apps; apple.com/aaplimg.com are Apple telemetry/CDN names the project deliberately protects |
| marginal | ad 68, tracker 96, threat 75 | apple.com (15), web.app (8), aaplimg.com (5), live.com (3), blogspot.com, trafficmanager.net | same pattern: shared hosting/CDN/vendor names that carry legitimate traffic; listed by ShadowWhisperer Tracking, HaGeZi Apple Tracker, OISD Big, CERT Polska, Peter Lowe |
Decision per the acceptance rules (evidence, no protected collision, marginal benefit, rollback): **no addition**. The unblocked remainder is dominated by shared infrastructure (cannot be blocked by name without collateral damage) and by Apple names where blocking breaks updates/iCloud. The independent holdout idea stands: these corpora are never used to tune rules.

## Other items
- CNAME: handled natively by AdGuard Home; rc.1 measured 99/100 candidate names already blocked. Not re-run (needs a fresh query-log sample).
- Pop-up/redirect, anti-adblock, rewarded/interstitial in-app ads: DNS-level coverage depends on the list sources; not studied in a browser sandbox. Link shorteners and affiliate networks are intentionally not blocked.
- Disabled exception lists (`ubou`, `ubq`) no longer influence the Master (hardening report #8).
- Not claimed: removal of cosmetic, in-stream or server-side-inserted ads; replacement of uBlock Origin.
