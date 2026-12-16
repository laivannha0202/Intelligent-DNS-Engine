# Final advanced ad-blocking report (Phase 6C)

Status: **analysis tooling and research done; no new blocklist was added to production; real-device effectiveness NOT measured.**

## Coverage by design
| Area | What was done | Evidence |
|---|---|---|
| Query-log intelligence v2 | Multi-signal classifier (`engine/qlog_intel.py`): critical / legitimate / confirmed / suspicious / unknown; strong, medium, weak signals; frequency and keywords never a signal; PSL-based registrable domains; IDN/punycode flag; rotating-subdomain pattern; first-seen history (state file); operator false-positive list; live re-check against the local resolver | 13 unit tests; run on a real 130,917-entry log: 15 s, 148 MiB peak RSS |
| CNAME / first-party tracking | AdGuard Home checks CNAME targets natively; the log analysis confirmed it: 99 of 100 names with a blocked CNAME target were already blocked live; 1 remained suspicious | research part C (`filter.go`), empirical run |
| Shared-CDN protection | Names on shared infrastructure (CloudFront, Akamai, GitHub Pages, ...) are capped at "suspicious"; CNAME into an unblocked shared CDN is not evidence | `SHARED` set + tests |
| Anti-adblock detection | Research only: DNS can block detection domains/scripts but cannot remove in-page overlays; no rule changes | part C |
| YouTube / Reddit | NextDNS relay remains an **optional** module (`IDE_NEXTDNS_ID`), default off; relay health check is a no-op when unset and learns its address set on first use; no claim of full ad blocking; in-stream (SSAI) ads are outside DNS | part C, code |
| Source candidates | Evidence-backed candidates recorded (AdGuard cname-trackers, one HaGeZi CNAME-optimised tier, StevenBlack, 1Hosts, hostsVN, Perflyst device lists); none enabled before the measure-first rule is applied | part C recommendations |
| Cross-platform tests | `tests/DEVICE_TEST_KIT.md`: layered procedure and result sheet for iPhone/iPad/Android/Windows/macOS/Linux/Smart TV/IoT/browsers/apps | kit exists, **no results recorded** |

## Four separate numbers requested by the plan
| Measure | Result |
|---|---|
| Domain-blocking coverage (DNS-level) | Gate panels on the production Master (hosts from third-party lists, 600 per panel across ad/tracker/threat): blind panel blocked 176 ad, 180 tracker, 114 threat; marginal panel 81 / 83 / 56. The candidate build (3 threat feeds updated) held or improved each panel (+1 marginal threat). These are *list-derived* panels, not page results. |
| Real-world advertising effectiveness | **Not measured** (no device runs). |
| False positives | 0 of 1,235 valid-corpus hosts blocked by the candidate; 0 private-log delta. |
| False negatives | Not measurable at the page level; one `suspicious` candidate remains in the real log (not applied, no evidence rule met). |
| Not solvable by DNS | Cosmetic/scriptlet/path/first-party ads, SSAI video ads, anti-adblock overlays, push-notification content already allowed by the OS. |

## Not done
Auto-adding rules from the query log (forbidden by design: evidence + staging required); IDN homograph detection beyond punycode flagging; SDK-relationship graph and multi-source reputation scoring beyond the existing consensus file; device tests (see kit); measuring candidate lists' unique contribution/false positives/RAM (needs a dev-machine run).
