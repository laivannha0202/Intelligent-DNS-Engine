# Router and real-device validation

**Status: PARTIAL. No phone, TV or second PC was available to the tooling; no device-level ad-removal result exists.** The kit for you to run is `tests/DEVICE_TEST_KIT.md`.

## What could be checked from the Windows development machine (2026-12-16)
| Finding | Evidence |
|---|---|
| This machine has **two different DNS configurations**: the Ethernet adapter points at the VPS, the Wi-Fi adapter points at the home router (IPv4 and the router's IPv6 address) | `Get-DnsClientServerAddress` |
| The active path (default route via the LAN gateway on Wi-Fi) uses the router resolver: a unique marker name resolved through the system resolver **never reached the VPS query log** (0 hits) | marker test |
| The router resolver now **filters**: `dns.google` and `filters.adtidy.org` resolved to `0.0.0.0`/`::` through it | `nslookup`, WSL `getent` |
| The router **intercepts plain DNS sent to other resolvers**: `dig @9.9.9.9 dns.google` returned `0.0.0.0` although dns.google is a real address (so the answer did not come from 9.9.9.9); TLS-encrypted DoH to `8.8.8.8:443` (IP-literal) was not intercepted and answered normally | `dig` from WSL vs DoH JSON through an IP-literal connection |
| Earlier in this project (rc.1 work, same day) the router returned real addresses for 13/13 ad hosts; it now blocks DoH-resolver hostnames, so its configuration **changed** since then (not by this project) | comparison of two measurements |
Consequences: (1) "which resolver a device uses" must be verified per device and per adapter, not per household; (2) a device on this Wi-Fi is protected by the router's lists, not by the VPS Master; (3) software that resolves resolver hostnames through the router (including this project's own test hosts) can fail for reasons unrelated to the VPS - the integration tests were run with IP-literal upstreams (`--upstream tls://8.8.8.8`) and two pinned host names for that reason.
Nothing on the router, the adapters or Windows was changed.

## Not done (needs devices)
Functional checks of banking/payment/OTP/captcha/login/Zalo/Messenger/TikTok/YouTube/Shopee/App Store/Play/Windows Update/gaming/streaming with the VPS as the only resolver; Android Private DNS and iOS DNS profile; Smart-TV; browser Secure-DNS override; IPv6 DNS. Distinguish when you run them: DNS block coverage (measured: see the baseline report), ad request blocking, device-visible ad removal (not measured), cosmetic and in-stream video ads (DNS cannot remove them).
