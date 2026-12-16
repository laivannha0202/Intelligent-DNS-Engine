# DNS service sharing and access protection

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
