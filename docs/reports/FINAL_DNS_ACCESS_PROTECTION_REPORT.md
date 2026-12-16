# DNS service sharing and access protection

> **OWNER DECISION 2026-12-16 (supersedes section 3 and 6 as a to-do): access protection is DEFERRED.** The home router's WAN address changes often, so an IP allow-list would lock the owner out. Therefore: `allowed_clients` stays as it is (empty), no ClientID is required, port 53 stays open, no iptables/firewall/Oracle security-list/NSG/router/SSH change, DNS IPv4/DoH/DoT/DoQ endpoints unchanged. **The open-resolver and exposed-admin-UI risk is accepted for now and stays recorded here for separate handling later.** The rc.3 internal protections (SSRF and DNS-rebinding protection, governor, backups, rollback, self-healing) are unaffected and remain in the release.

**Verdict on the PRODUCTION host (Phase 5, unchanged by this work): it behaves as an open recursive resolver and its admin UI is reachable from the Internet.** Evidence below; nothing was changed because firewall, AdGuard Home access policy and router changes need your explicit approval. New installs of this project do not behave this way (loopback by default, `--allow-client` mandatory for any other address).

## 1. What was verified (read-only, small traffic, 2026-12-16)
| Check | Method | Result |
|---|---|---|
| AdGuard Home access lists | `AdGuardHome.yaml` (counts only) | `allowed_clients`: **0 entries**, `disallowed_clients`: 0 -> any client address is served |
| Bind | yaml + `ss` | DNS on the private interface address (UDP/TCP 53, 853); web/DoH listener `http.address` host = all interfaces (TCP 3000, 443) |
| Host firewall | `iptables -S INPUT` (UFW inactive) | ACCEPT rules for 53 (global rate limit 100 pps UDP / 200 pps TCP, then DROP), 853, 443, 80, 3000 and 22 (fail2ban chain) with **no source restriction** |
| Reachability from an arbitrary Vietnamese address (my client, not on any allow-list) | UDP query for an external name | **answered (NOERROR, 2 A records)** |
| Same | TCP connect | 53, 443, 853, 3000, 22 **open**; 80 refused |
| Admin UI | `GET /` on 3000 and 443 | `302 /login.html` on both (login required; port 3000 is plain HTTP, `force_https` is on) |
| Encrypted DNS use | 207,917 logged queries | **0 DoH/DoT/DoQ** clients; everything is plain DNS from some source address |
Oracle's cloud-side security list/NSG was **not** read (no access); the iptables/ACCEPT rules plus the successful external probe show the end-to-end result: reachable.

## 2. Risk
- Open resolver: abusable for reflection/amplification (mitigated by `refuse_any: true`, AdGuard `ratelimit: 60` per client subnet and the global 100 pps iptables limit, which is per host, not per source, so one abuser can starve legitimate users) and for free recursion; hosting providers act on abuse reports.
- Admin UI exposed: one password hash, AdGuard's login throttling; no second factor. DoH (443) and the UI share one HTTPS listener in AdGuard Home, so exposing DoH exposes the login page. No path-level control exists in the product; a firewall cannot tell `/dns-query` from `/login.html`.
- Plain HTTP on 3000 redirects to login; credentials entered there would be sent over HTTP if someone ignores the redirect.

## 3. Options (none applied; all need your decision)
| Option | Effect | Cost / risk |
|---|---|---|
| A. Fill `allowed_clients` with your fixed addresses/CIDRs (AdGuard Home native) | closes plain DNS and encrypted DNS for everyone else | breaks users with dynamic IPs until they are added; works for DoT/DoH/DoQ too (ClientIDs) |
| B. Per-user ClientIDs in `allowed_clients` + encrypted DNS only | roaming/dynamic-IP users authenticate by a secret ClientID: DoH path `/dns-query/<id>` (inside TLS), DoT/DoQ via SNI `<id>.host` (**visible on the wire**) | a ClientID is a bearer secret, not strong authentication; leaks if shared; revocable by editing the list |
| C. iptables: restrict 3000 (and 53 plain) to known sources; keep 443/853 | removes the plain-HTTP UI and most reflection surface | needs firewall change approval; dynamic IP users must use 443/853 |
| D. Bind the UI to loopback (`http.address 127.0.0.1:3000`) and use an SSH tunnel | UI invisible on 3000 | DoH on 443 still serves the login page (same listener) |
| E. Per-source rate limiting (`ratelimit` is per /32 already; replace the global iptables limit with `hashlimit` per source) | one source cannot starve others | firewall change |
Recommended sequence if you agree: B+A (ClientIDs for roaming users, CIDRs for fixed ones), then C for 3000 and plain 53 with `hashlimit`, keep D optional. A change of `allowed_clients` takes effect after an AdGuard Home restart/reload and can lock you out if your own address is missing; the plan must keep an SSH path and a rollback (the migration backup contains the current `AdGuardHome.yaml`).

## 4. Installer behaviour (what is guaranteed for new installs)
- Default listen address is loopback; a non-loopback `--listen-ip` is **refused** without at least one `--allow-client` (exit 64) - tested in `tests/installer_test.sh` and the wizard tests.
- `--doh` is opt-in because it exposes the admin UI on the same listener (documented in the installer help, the plan screen and the docs).
- `ide doctor` prints `WARN open-resolver risk` when AdGuard Home listens on a non-loopback address with an empty `allowed_clients` - it will print this on the production host after migration (it is a warning, not a failure, so it does not block the migration).

## 5. Privacy settings observed
Query log and statistics retention 30 days, client IP logged (`anonymize_client_ip: false`), query log file ~80 MB. No change proposed: the log is what made the measurements in these reports possible and is root-only (0600). Backups never include the query log unless `--secrets` is used.

## 6. Proposed plan for your approval (nothing below has been applied)
### Evidence for the ClientID mechanism (tested 2026-12-16 on a disposable Ubuntu 24.04 host with the rc.3 installer, self-signed certificate, `allowed_clients` = one ClientID only)
| Query | Result |
|---|---|
| plain UDP/53 from an address that is not listed | **dropped** (no answer) |
| DoH `/dns-query` (no id) / `/dns-query/wrongid` | HTTP 200 with **REFUSED** (rcode 5) |
| DoH `/dns-query/<ClientID>` | answered (2 A records) |
| DoT with SNI `dns.test.local` (no id) | REFUSED |
| DoT with SNI `<ClientID>.dns.test.local` | answered |
So AdGuard Home's native `allowed_clients` enforces both CIDRs and ClientIDs. Limits that must be understood: the ClientID is a **bearer secret** (anyone who has it can use the resolver; revoke by editing the list); in DoT it travels in the SNI **in clear text** and needs a certificate that covers `*.your-host` (wildcard), whereas in DoH it travels inside TLS and works with the current certificate. The admin login page still shares the HTTPS listener, so it stays reachable on 443 even when DNS access is restricted (it needs its own protection: strong password, optionally the firewall rule below).
### Steps
1. Safety: `sudo ide backup` (contains the current `AdGuardHome.yaml`); keep one SSH session open; do it in a quiet period.
2. Build the list: your fixed addresses/CIDRs, the VPS's own addresses (loopback **and** its private address - the health check queries the resolver from the VPS itself), plus one random ClientID per roaming user/device (>= 16 hex characters). Apply with AdGuard Home's access settings (web UI "Settings > DNS settings > Access settings", or `POST /control/access/set`) so that **no restart is needed**; the YAML route needs a restart (a few seconds of DNS interruption).
3. Roaming users switch to the DoH URL `https://<your-host>/dns-query/<ClientID>` (works with the current certificate). Plain-DNS-only devices need a fixed address on the list.
4. Verify from an unlisted address: plain UDP no answer, `/dns-query` REFUSED, with ID answered; `ide doctor` shows no open-resolver warning; the 5-minute health tick stays `class=ok`.
5. Firewall (needs your approval, optional): drop port 3000 for everyone except your address, and replace the global 100 pps UDP limit by a per-source `hashlimit`. Oracle security lists are outside my access.
### Rollback
Remove the entries (UI/API) or restore `AdGuardHome.yaml` from the backup; delete the iptables rules added. Lockout protection: step 2 keeps your own address and the VPS's own addresses in the list, and SSH is not touched.
### Cost
None. Residual risk after the plan: the admin UI is still reachable on 443 (login only); DoT-with-ID needs a wildcard certificate that does not exist today.

## 7. Device-by-device impact if the plan is ever applied (for the later, separate decision)
| Device | Today | If `allowed_clients` is restricted or plain port 53 is closed |
|---|---|---|
| Home router / LAN devices behind it | plain DNS from a **changing WAN address** | locked out whenever the WAN address changes unless the router (or a small host behind it) speaks DoH/DoT with a ClientID; a router that only supports plain IPv4 DNS cannot be protected by an IP list at all |
| Windows PC | plain DNS (Ethernet adapter) or router DNS (Wi-Fi) | DoH with ClientID in Windows 11 DNS settings works; Windows 10 needs a stub/app |
| Android | plain or Private DNS (DoT hostname) | Private DNS accepts only a hostname: ClientID as a subdomain needs a **wildcard certificate**; otherwise use a DoH app (Intra, browser DoH) with the path ClientID |
| iOS | plain or DNS profile | a DoH profile with the ClientID path works |
| Remote people with dynamic IP | plain/DoH from anywhere | ClientID per person (revocable, bearer secret) |
| This project's own health check on the VPS | queries its own address | its addresses must be in the list or the health tick reports `upstream` |
Alternatives that need no IP list and no wildcard certificate: per-source rate limiting (reduces abuse, keeps everyone working), moving the admin UI behind an SSH tunnel (needs a firewall change), a WireGuard tunnel to the VPS (new component, rejected for now).
