# Final performance report (Phase 6B)

Measured 2026-12-16 from a Windows 11 client in Vietnam (wired + Wi-Fi), resolver on an Oracle Cloud VM in Tokyo. **No production change was made**: no candidate configuration beat the current one under the same conditions. Raw JSON/CSV stay in the maintainer's workspace (they contain addresses); figures below are aggregates.

## Corrections to earlier statements
- **UDP/53 and TCP/53 to the VPS are NOT blocked from this client** (earlier Phase 3 note was wrong or no longer true). All four transports (UDP, TCP, DoT, DoH) reach the VPS and a known ad host is answered `0.0.0.0` on every one of them, so the answers come from the engine, not from an interceptor.
- **The home router resolver (LAN gateway) is not filtered**: 13 of 13 known ad hosts were answered with real addresses through the router, versus 13 of 13 sinks when querying the VPS directly. Whatever the router sends to the VPS (confirmed earlier with tcpdump), the answers the router returns do not come from the filter for these names: it may use several upstreams in parallel, a cache, or a different upstream for part of its traffic. Not changed (router is out of scope); **needs the owner's check of the router DNS settings** (`all-servers`/parallel upstream, local cache, DNS rebinding/ISP options). The Windows Wi-Fi adapter uses the router; the Ethernet adapter uses the VPS directly.

## Transport benchmark (`performance/dns_transport_bench.py`)
70 hostnames x 3 rounds spaced 5 minutes, A records, 3 warm repeats, cold = unique NXDOMAIN probes. Median / P95 / P99 in ms, mean over rounds; failure rate <= 0.5 % everywhere.
| Resolver / transport | cold (new conn) | warm, new connection | warm, reused connection |
|---|---|---|---|
| VPS UDP | 148 / 183 / 183 | 83 / 120 / 143 | - |
| VPS TCP | 148 / 178 / 178 | 85 / 126 / 169 | 78 / 110 / 128 |
| VPS DoT | 271 / 304 / 304 | 205 / 259 / 335 | 80 / 110 / 148 |
| VPS DoH (HTTP/1.1) | 147 / 207 / 207 | 83 / 118 / 170 | 80 / 112 / 164 |
| Router UDP | 37 / 69 / 69 | 6 / 27 / 44 | - |
| Google UDP / DoT / DoH | 33 / 84 / 40 | 36 / 76 / 42 | DoT 30, DoH 44 |
| Cloudflare UDP / DoT / DoH | 37 / 118 / 37 | 33 / 111 / 33 | DoT 29, DoH 32 |
- Round-trip VN -> Tokyo is ~80 ms, so every VPS lookup costs ~80 ms (cache hit) and ~150 ms (cache miss, upstream via Google), versus ~35 ms for nearby anycast resolvers and ~6 ms for the router cache. This is geography, not engine overhead (warm median on the box itself is < 0.5 ms).
- New TLS/HTTPS connections per query are expensive (DoT total ~400 ms); a client that reuses the connection pays the same as plain UDP (~80 ms). DoH was measured over HTTP/1.1 only (stdlib); HTTP/2/3 and DoQ were **not measured** (no QUIC stack in the stdlib; `aioquic` not installed).
- Jitter and P99 are higher on public anycast resolvers (P99 up to ~1,000 ms on first-query outliers) than on the VPS (P99 143-170 ms): the VPS path is slower but steadier in this sample.
- Interception/path check: sink behaviour is identical on plain and encrypted paths for the VPS (no interception). ECS observed through the VPS path: the client's own /24 is forwarded to the upstream (CDN mapping by client location, not by Tokyo).

## CDN answer quality (`performance/dns_bench.py`, 70 hosts x 4 resolvers x 5 samples x 2 rounds)
TCP connect to the answered address (median ms), TTFB and failures for the same host set:
| | VPS | router | Google | Cloudflare |
|---|---|---|---|---|
| overall TCP connect | 57.5 | 46.4 | 44.5 | 45.9 |
| overall HTTP TTFB | 178 | 151 | 154 | 175 |
| Google services | 43.0 | 45.8 | 46.7 | 44.1 |
| Meta | 31.9 | 50.8 | 32.5 | 38.2 |
| Vietnamese services | 26.7 | 27.1 | 18.4 | 24.8 |
| TikTok/ByteDance | 53.3 | 34.0 | 37.1 | 39.8 |
| Apple | 78.2 | 37.3 | 58.5 | 44.6 |
| Microsoft | 69.9 | 64.9 | 55.7 | 51.5 |
| Streaming | 72.1 | 38.3 | 40.8 | 45.7 |
| Gaming | 78.5 | 49.8 | 64.1 | 46.6 |
| CDN infrastructure | 67.6 | 52.9 | 59.5 | 49.8 |
HTTP failures were 54-59 of 700 for every resolver (same hosts return error pages or time out: not resolver related).
**Reading:** answers obtained through the Tokyo VPS connect ~12 ms (~25 %) slower on median than answers from the other paths, with the gap concentrated in CDNs that do not map well from the resolver's ECS (Apple, Microsoft, streaming, gaming, Akamai-type infrastructure); Google, Meta and Vietnamese services are equal or better. The gap is suggestive, not conclusive: two rounds, first answered address only, 5 samples, one client.

## Decisions
| Question | Decision | Why |
|---|---|---|
| Change upstream (e.g. Cloudflare) or `fastest_addr`/`parallel` | no | the gap is in CDN mapping, not upstream speed; Cloudflare sends no ECS; `parallel` multiplies upstream load |
| Per-service upstream rules for Apple/Microsoft/streaming/gaming | **not added** | no alternative upstream was shown to map better *from the VPS*; a staging A/B from the client's location is needed first |
| ECS | keep enabled (client /24 is forwarded; verified) | disabling would map to Tokyo |
| Cache/TTL | unchanged | no evidence; no TTL forcing |
| DoQ/HTTP3 | not enabled | not measurable here; no benefit shown |
## Next experiment (needs approval, not run)
Run a staging AdGuard Home on the VPS with an alternative upstream for the six weak CDN groups, query it from the client over an SSH-forwarded TCP port, and compare CDN connect times with `dns_bench.py` in the same time windows. Only a consistent improvement in at least 3 windows should justify a production change, and then only after the owner approves.
