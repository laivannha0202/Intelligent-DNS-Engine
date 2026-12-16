# Maximum DNS performance engineering

**Result: NO IMPROVEMENT FOUND that justifies a production change. The current configuration (Google upstreams over DoT/DoH, load_balance, ECS, optimistic cache, DNSSEC, pending-request coalescing) is the best of the options measured.** Nothing was applied to production. Every number below is a measurement from 2026-12-16 unless marked historical; raw result files are kept outside the repository (they contain a client address and the production host name).

## 1. Where the latency comes from (client in Vietnam -> VPS in Tokyo)
| Component | Measured | Evidence |
|---|---|---|
| Client <-> VPS network RTT | ~80 ms (UDP query median 81.8 ms, 280 samples) | `dns_transport_bench.py`, client to VPS UDP/53 |
| Resolver processing + cache hit | **0.48 ms median** inside the VPS (88,511 cached answers in 21.7 h) | AdGuard Home query log, field `Elapsed` |
| Upstream, popular names | Google 3.0 ms (UDP), 11.6 ms (DoT, new connection), 3.2 ms (DoT reused), DoH 4-5 ms | VPS -> resolver, 70 names x 3 rounds, below |
| Upstream, long-tail names (cache miss) | median **15.7 ms** (Google), 16.6 ms (Cloudflare), 82.9 ms (Quad9); P95 307 / 766 / 502 ms | `performance/longtail_ab.py`, 300 Tranco names rank 100k-1M, 278 paired, UDP, DO bit set |
| Real traffic that missed the cache | median 57.3 ms, P95 189 ms (28,856 queries) | query log; includes AAAA/HTTPS types, CNAME chains and DNSSEC records, so it is slower than the single-A benchmark |
| TLS handshake | DoT new connection costs ~120 ms more than a reused one from Vietnam (199.7 vs 74.7 ms median) | client benchmark |
Not a latency of this project: CDN connect time (see the CDN report) and any figure below 1 ms measured on the VPS itself are **not** what a Vietnamese user sees; the user always pays the ~80 ms path.

## 2. Upstream benchmark from the Tokyo VPS (70 hostnames, A, 3 rounds, resolver order shuffled)
Median of per-round medians, ms. Failure rate 0 % except Quad9 DoH.
| Resolver | UDP warm | DoT warm (new conn) | DoT warm (reused) | DoH warm (new) | DoH warm (reused) | cold NXDOMAIN probe (UDP) |
|---|---|---|---|---|---|---|
| Google 8.8.8.8 / dns.google | 3.0 | 11.6 | 3.2 | 5.1 | 4.3 | 8.7 |
| Cloudflare 1.1.1.1 | 2.5 | 45.3 (unexplained outlier, not investigated) | 1.9 | 4.4 | 3.3 | 6.7 |
| Quad9 9.9.9.9 | 1.6 | 3.5 | 1.7 | **100 % failure in this tool** (cause not investigated: no conclusion about Quad9 DoH) | - | 6.3 |
Reading: all three are within a few ms for popular names; the choice only matters for the long tail (table in section 1), where Google and Cloudflare tie at the median and Google has the better tail. Quad9 is ~5x slower at the median there. No upstream beat Google on any metric that matters, so **no change**. A parallel/fastest mode would double upstream traffic for no measurable gain.
Limits: one VPS, one afternoon, "cold" is not guaranteed (other users may have cached a name), HTTP/2 and HTTP/3 not measured (stdlib client speaks HTTP/1.1 only), DoQ not measured (no QUIC stack in the standard library).

## 3. Cache (from 127,310 non-blocked real queries over 21.7 h)
| Finding | Value |
|---|---|
| Observed cache hit ratio of non-blocked queries | 75.6 % (96,232 hits) |
| Unique (name, type) keys in 21.7 h | **12,038** |
| Hit ratio a TTL-ignoring LRU would reach | 89.6 % with 5,000 entries, 90.5 % with 10,000 and above (identical up to 160,000) |
| Configured `cache_size` | 128 MiB (production), 32 MiB (installer lite profile) |
Interpretation: the working set is ~12 k keys (a few MiB); even 16 MiB is far above it and the gap between 75.6 % observed and 90.5 % ceiling is TTL expiry of short-TTL names, which a bigger cache cannot fix. Raising `cache_ttl_min` would trade that gap for stale CDN answers and is **rejected** (CDN correctness). Shrinking the cache does not reduce RSS because AdGuard Home allocates entries as they arrive. Decision: **keep production at 128 MiB**, keep the lite profile at 32 MiB (adequate by this analysis). The 16/32/48/64 MiB staging A/B proposed in the plan was replaced by this replay because the replay answers the question from real traffic without starting a second ~220 MiB staging instance on a 952 MiB host.

## 4. Coalescing, prefetch, connection reuse, adaptive upstream, DNSSEC
| Topic | Finding | Decision |
|---|---|---|
| Request coalescing | `pending_requests.enabled: true` in the production configuration and in the generated installer configuration | native, keep |
| Popular-domain prefetch | optimistic cache serves expired entries and refreshes them (answer TTL 30 s, max age 12 h); only ~12 k distinct keys/day | no separate prefetcher (rejected: new loop, no measurable benefit) |
| Connection reuse | reused DoT/DoH queries cost 1.7-4.3 ms vs 3.5-45 ms with a new connection (VPS -> upstream) | AdGuard Home pools upstream connections natively; nothing to add. Client-side reuse is a client setting |
| Adaptive upstream | no upstream measured better; `load_balance` kept; an upstream controller would add a daemon or timer for no gain | rejected |
| DNSSEC | `enable_dnssec: true` kept. Its latency effect was **not isolated** in this round (the long-tail test sends DO=1 like production) | keep; not measured separately |
| kernel/sysctl tuning | not touched (no evidence of a network-stack bottleneck: swap quiet, PSI avg300 0.08, load 0.08) | none |

## 5. Transport verification (end to end, not "port is open")
`tests/tls_probe.py` (used by the integration test) sends a real DNS query and checks transaction id, RCODE 0, an A record and the certificate chain/hostname over **DoT** and **DoH (POST, wire format)**; both pass on Ubuntu 20.04/22.04/24.04 in rc.2 and again in this release. DoQ: the UDP/853 listener is verified, no client exists in the toolchain, so **DoQ is configured but not tested**. UDP/TCP/53 are measured by the benchmark tools. Blocked-answer checks (`0.0.0.0`) are made on every path by the benchmark's path analysis.
Production observation: **all 207,917 logged client queries used plain DNS**; DoT/DoH/DoQ endpoints exist but no logged client used them in the window.

## 6. Client-side regression snapshot (client in Vietnam -> VPS, 2 rounds, 70 hosts)
| Transport | warm median ms | reused-connection median ms | failures |
|---|---|---|---|
| VPS UDP | 81.8 | - | 0 % |
| VPS TCP | 192.9 (new connection) | 83.0 | 0.7 % on reused |
| VPS DoT | 199.7 (new) | 74.7 | 0 % |
| VPS DoH (HTTP/1.1) | 103.6 (new) | 106.6 | 1.4 % on reused |
| Google 8.8.8.8 from the client | 101.7 | - | 20 % of the 10 cold probes timed out |
Compared with the rc.2 report (UDP 83, DoT reused 80, DoH 80-83): UDP and DoT are unchanged within noise; DoH reused is slower in this single run (106 vs 80) and had 2 failures of 140; one run is not evidence of a regression, repeat before drawing a conclusion. The client's direct path to 8.8.8.8 is now ~100 ms and lossy because the home router intercepts plain DNS (see the access report), so it is not a valid "public resolver from Vietnam" reference any more.

## 7. What was not done
PowerShell 7 benchmark run, HTTP/2 and HTTP/3 DoH, DoQ, DNSSEC on/off A/B, multi-day measurement windows, and a user-run mobile-network test. Scripts for the first three are in `performance/`; the rest need a QUIC-capable client.
