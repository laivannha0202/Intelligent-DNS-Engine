# Real-device ad-blocking test kit

DNS-level tests prove that a name is blocked; they do **not** prove that an ad disappeared from a page or an app. This kit separates the two.
Nothing in it has been executed by the project maintainers yet: results must be recorded per device before any effectiveness claim is made.

## 0. Preconditions (per device)
- Device uses the engine as its only DNS (Private DNS / DoH / DoT / router DHCP). Record how, and the OS/app versions.
- Disable VPNs, "Private Relay", browser secure-DNS pointing elsewhere, and ad-blocking extensions for the DNS-only runs (otherwise the result is not attributable to DNS).
- `ide report` shows the resolver is healthy; note the Master revision (`ide status`).

## 1. Layer A - name resolution (automatable from any client)
Run `dig @RESOLVER <name> A +short` (or `nslookup`) for: 20 known ad hosts, 20 tracker hosts, 10 CNAME-cloaked trackers, 10 mobile-SDK hosts, 20 services that must keep working (bank, payment, OTP/SMS provider, OS update, push, app store, login, video CDN).
Record: blocked (0.0.0.0/::), answered, NXDOMAIN, SERVFAIL, timeout. Expected: 0 false positives among the "must work" set.

## 2. Layer B - browser pages (per browser)
Use public ad-test pages (for example the page maintained at github.com/Turtlecute33/adblocktest and similar). For each page record the pass/fail rows it reports, separately from your own visual check.
Also visit 10 ad-heavy news/portal pages you normally use: count visible ad slots before (resolver bypassed) and after (engine DNS). Screenshots are the evidence; DNS cannot remove first-party or cosmetic ads.

## 3. Layer C - apps (per app, per OS)
For each app (news, game, social, video, streaming) run the same 3-minute scripted session on both DNS settings. Record: ads shown (count), app errors, login/payment/OTP success, push notification delivery, video start time and buffering events.

## 4. Mandatory functional checks (must all pass before enabling widely)
Login, payment, OTP/SMS, push notifications, app update, streaming playback, social media, banking apps, Smart-TV apps, Windows/macOS update, captive portals.

## 5. Result sheet (CSV columns)
`date,device,os_version,client_dns_method,app_or_site,layer,test,expected,observed,pass(1/0),false_positive(1/0),false_negative(1/0),notes`

## 6. Report separately
Domain blocking coverage (Layer A) | real-world ad effectiveness (Layers B/C) | false positives | false negatives | what DNS cannot do (cosmetic, scriptlets, path filters, first-party and in-stream video ads).

## Platforms to cover
iPhone, iPad, Android, Windows, macOS, Linux, Smart TV, IoT devices, browsers, mobile apps. Not covered by any measurement until a result sheet exists.
