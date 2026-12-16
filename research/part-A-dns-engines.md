# Part A: DNS engines survey (remote source reading)

Scope: 16 repos, read remotely (raw.githubusercontent.com at pinned SHAs, `git ls-remote`). Focus: AdGuard Home (AGH) upstream selection, caching, ECS, DNSSEC, DoH/DoT/DoQ/HTTP3, benchmarks.

Tested column for every row: **not executed - remote read only**.

Status legend: `verified` = read in a file at the pinned SHA; `unverified` = not read or could not be fetched.

Note on fetch failures: the GitHub API hit its unauthenticated rate limit (60 req/h, shared IP) mid-session. Tree listings for smartdns, sdns, mosdns (partial), routedns and pdns were lost. Items depending on them are marked `unverified`. No retry loop was run.

## 1. Pinned revisions

| # | Repo | HEAD SHA (ls-remote) | License (LICENSE file) | Last commit (committer date) | Status |
|---|------|----------------------|------------------------|------------------------------|--------|
| 1 | AdguardTeam/AdGuardHome | 16b274dc17dddf2219cfb8bf20f5e2be68cc006e | GPL-3.0 (`LICENSE.txt`) | 2026-12-15 | verified |
| 2 | AdguardTeam/dnsproxy | 14469f875a974fffc63f7725a6c43c7c5128f4a3 | Apache-2.0 | 2026-12-15 | verified |
| 3 | 0xERR0R/blocky | 786b55a43ba034ba40d71fd389e1e9f165cda3dd | Apache-2.0 | 2026-12-14 | verified |
| 4 | semihalev/sdns | cff3ae78bcac427f7492364695d0e49fe3c8b055 | MIT | 2026-12-05 | verified (license, date); source unverified |
| 5 | DNSCrypt/dnscrypt-proxy | 18d40342524d8f662509c2c42a5ec281425ddff1 | ISC | 2026-12-12 | verified |
| 6 | folbricht/routedns | 6999f104ae68a1498884a68a698f0e091e695d29 | BSD-3-Clause | 2026-12-15 | verified (license, date); source unverified |
| 7 | IrineSistiana/mosdns | 9cfb7ce985599c087cb7ccfb1531d0c0f4021242 | GPL-3.0 | 2026-02-27 (least active) | verified |
| 8 | pymumu/smartdns | 9d5b8d3ca36084ddeff2a4edeb9a425d4e410bbf | GPL-3.0 | 2026-12-15 | verified (conf); C source unverified |
| 9 | NLnetLabs/unbound | bb1fdb1c50bdfda3c5f75d1c57dbf6225e7061f9 | BSD-style (NLnet Labs) | 2026-12-14 | verified (`doc/example.conf.in`) |
| 10 | PowerDNS/pdns | 5020084ff73c5b6c8c2eb49c2bfe0ee08f052b27 | GPL-2.0 (`COPYING`) | 2026-12-15 | license verified; source unverified |
| 11 | Tantalor93/dnspyre | 58f6abca6fe83dadc578a8514e881fc500467c55 | MIT | 2026-10-31 | verified |
| 12 | openhoangnc/sift | f6d7555aac058c4d1533022a3cbc2664d1172ace | GPL-3.0 | 2026-10-12 | verified (README) |
| 13 | koroblabs/ferrite-server | 326268158caeac4fb9875a90657ab90471bba961 | MIT | 2026-11-20 | verified (README). Old name `syntlyx/ferrite-server` redirects here |
| 14 | Turtlecute33/adblocktest | a07a5e53939f13fd8fbd87dc9d2633b8eff0c1db | CC BY-NC-SA 4.0 (non-commercial) | 2026-12-10 | verified |
| 15 | acchuang/netcheck | 5843fd9f94048d8276536cf24bc8d558771d4431 | Apache-2.0 | 2026-11-27 | verified |
| 16 | 78tacos/dns-bench | 3c3813e8bd468cf83e0593cebee89d7c546884a7 | MIT | 2026-12-06 | verified |
| - | semigodking/redsocks | afca1de29e36005d7f90c7b003abd5b3efc20964 | unverified | unverified | Not DNS (TCP redirector). Out of scope |

## 2. AdGuard Home and dnsproxy (primary focus)

### 2.1 AGH facts (verified)

| Item | Value | Source (SHA 16b274d) |
|------|-------|----------------------|
| Config schema | 35 | `internal/configmigrate/configmigrate.go:5` (`LastSchemaVersion uint = 35`) |
| Upstream mode default | `load_balance` | `internal/home/config.go` (~line 175) |
| Optimistic cache answer TTL | 30 s | `internal/home/config.go` (`CacheOptimisticAnswerTTL`) |
| Optimistic cache max age | 12 h | `internal/home/config.go` (`CacheOptimisticMaxAge`) |
| Fastest-ping timeout | 1 s | `internal/home/config.go` (`defaultFastestTimeout`) |
| DNSSEC | on by default | `internal/home/config.go` (`EnableDNSSEC true`) |
| Rate limit | 20 req/s per client; IPv4 /24, IPv6 /56 | `internal/home/config.go` |
| HTTP/3 upstream | opt-in via `UseHTTP3Upstreams`, passed as `aghnet.UpstreamHTTPVersions` | `internal/dnsforward/dnsforward.go` (~lines 322-361, 592-620, 812-815) |

AGH passes its config into dnsproxy in `internal/dnsforward/dnsforward.go`, including `UpstreamMode: srvConf.UpstreamMode` and `FastestPingTimeout`.

### 2.2 dnsproxy algorithms (verified, SHA 14469f8)

| Topic | Behavior | File |
|-------|----------|------|
| Modes | `load_balance`, `parallel`, `fastest_addr` | `proxy/upstreammode.go` |
| Dispatch | single upstream: `p.exchange`; `parallel`: `upstream.ExchangeParallel`; `fastest_addr` with A/AAAA: `p.fastestAddr.ExchangeFastest`, else fall through | `proxy/exchange.go` (`exchangeUpstreams`) |
| load_balance order | weighted random order via `sampleuv.NewWeighted(p.calcWeights(ups), p.randSrc)`, `w.Take()` until success | `proxy/exchange.go` |
| load_balance weights | weight = 1/mean(RTT µs) over cumulative `upstreamRTTStats`; no decay; unseeded entries get weight 1 | `proxy/exchange.go` |
| Failure penalty | on failure, records `defaultTimeout` = 10 s as the RTT | `proxy/proxy.go`, `proxy/exchange.go` |
| parallel | returns first non-SERVFAIL reply; returns first SERVFAIL only if no other reply succeeds; `ExchangeAll` waits for all | `upstream/parallel.go` |
| fastest_addr | queries all upstreams (`ExchangeAll`), collects A/AAAA IPs, then TCP-pings ports 80 and 443 (`pingWaitTimeout` 1 s), falls back to `replies[0]` | `internal/fastip/fastest.go` |
| fastest_addr cache | IP cache entries TTL 600 s (`fastestAddrCacheTTLSec`), packed expire(4B)/status(1B)/latency(2B), bytecache 64 KB | `internal/fastip/cache.go` |
| Request coalescing | pending-request map keyed by `msgToKey` or `msgToKeyWithSubnet` (ECS-aware); waiters get a clone | `proxy/pending.go` |
| Optimistic refresh | `resolveOnce` dedupes background refresh via `syncutil.Map` keyed by hex key; `context.WithoutCancel` | `proxy/optimisticresolver.go` |
| Cache | bytecache, default 64 KB; packed items; expired items served only while `optimisticMaxAge` allows, with TTL `optimisticTTL`; `cacheMinTTL`/`cacheMaxTTL`; `ServFailMaxCacheTTL`; separate ECS subnet cache | `proxy/cache.go` |
| ECS cache rule | if upstream ECS scope does not match, the reply is not cached | `proxy/proxycache.go` (`cacheResp`) |
| DoH | max 2 conns/host, max 2 idle; idle timeout 5 min; read-idle 30 s; HTTP/3 via quic-go; QUIC TokenStore | `upstream/doh.go` |
| DoT | pooled conns, FILO slice (source TODO notes staleness); dial timeout 10 s | `upstream/dot.go` |
| DoQ | single cached `*quic.Conn`; reuses a buffer pool; retries on a bad cached conn | `upstream/doq.go` |
| Timeouts | `Options.Timeout` (zero disables); `Bootstrap` resolver | `upstream/upstream.go` |

### 2.3 AGH questions answered (verified)

| Question | Answer |
|----------|--------|
| Is upstream selection round-robin? | No. `load_balance` is weighted random order by mean RTT (`proxy/exchange.go`). |
| Does a failed upstream get penalised? | Yes: its RTT entry is set to 10 s (`proxy/exchange.go`, `proxy/proxy.go`). Weight recovers only through averaging; no decay. |
| Is ECS cached per subnet? | Yes, a separate subnet cache; uncertain scope is not cached (`proxy/proxycache.go`). |
| Is DNSSEC validated? | AGH defaults `EnableDNSSEC=true` (`internal/home/config.go`). Validation logic inside dnsproxy was not read: **unverified**. |
| Is HTTP/3 upstream supported? | Yes, DoH over quic-go (`upstream/doh.go`), opt-in in AGH (`UseHTTP3Upstreams`). |
| Does `parallel` double load? | Yes: all upstreams are queried per request (`upstream/parallel.go`). |

## 3. Other engines

| # | Repo | Algorithm / key source (verified unless noted) | Pros | Cons | Applicability to 952 MiB VPS | Tested |
|---|------|-----------------------------------------------|------|------|------------------------------|--------|
| 2 | dnsproxy | See section 2.2 | Used by AGH; Go; DoH/DoT/DoQ/H3 | Parallel mode multiplies load | Core engine already in use | not executed - remote read only |
| 3 | blocky | `resolver/parallel_best_resolver.go`: picks `parallelBestResolverCount = 2` random resolvers per query; `random` strategy uses 1 with retry. Failure time stored per upstream; weighted random chooser penalises upstreams with an error in the last 60 s (weight 60 minus minutes since error, floor 1), recovering after 1 h. Prefetch: `cache/prefetching/prefetching_cache.go`, defaults `prefetchExpires=2h`, `prefetchThreshold=5`, unlimited items (`config/caching.go`). Upstream `timeout` default 2 s, strategy default `parallel_best` (`config/upstreams.go`) | Clean failover; prefetch of popular names; Redis cache option (`cache/redis.go`) | Go + Redis optional, more RAM than dnsproxy alone | Ideas portable, not a drop-in for AGH | not executed - remote read only |
| 4 | sdns | `internal/cache/cache.go`: bounded concurrent map with proportional random eviction (up to two entries per over-capacity insert, from one segment); expiry index in `internal/cache/expiry.go` (256 buckets, 16 shards). Comment cites a 2026-07-28 incident about lock blocking. Resolver source (`resolver.go` path) not found: **unverified** | Lock-avoiding bounded cache design | Smaller user base; resolver logic unverified | Cache design reference only | not executed - remote read only |
| 5 | dnscrypt-proxy | Config fields `lb_strategy` and `lb_estimator` (`dnscrypt-proxy/config.go` lines 48-49, default `LBEstimator: true`). Estimators in `dnscrypt-proxy/estimators.go`: EWMA question-size estimator (`ewma.SimpleEWMA`, doubles on failure, halves when average shrinks). Strategy types in `dnscrypt-proxy/serversInfo.go`: P2, PN, PH, First, Random, WP2 (`rand.Intn` candidate selection; RTT EWMA decay constant 10.0) | Rich LB strategies; EWMA RTT | Go, larger config surface; DNSCrypt-focused | Reference for LB ideas | not executed - remote read only |
| 6 | routedns | Filenames suggested fallback/roundrobin/ratelimit/cache resolver types, but raw fetch of guessed paths failed. Only license and date verified. Strategy behavior: **unverified** | Composable resolver pipeline (per README; unverified) | Unverified | Not evaluated | not executed - remote read only |
| 7 | mosdns | `plugin/executable/sequence/fallback/fallback.go`: primary and secondary run concurrently; secondary starts after `threshold` ms (default 500 ms) or immediately on primary failure; `always_standby` option; 5 s per-branch deadline. `plugin/executable/cache/cache.go`: LRU backend (`pkg/cache`), default size 1024, `lazy_cache_ttl` serves expired answers and refreshes in background via singleflight, `expiredMsgTtl = 5` | Good model for "hedged" fallback and lazy cache; plugin pipeline | GPL-3.0; last commit 2026-02-27 | Concept reference; not used | not executed - remote read only |
| 8 | smartdns | `etc/smartdns/smartdns.conf` documents `speed-check-mode [ping\|tcp:port\|tcp-syn:port\|none]`, `serve-expired` (commented example yes), `serve-expired-ttl` (example 86400), `prefetch-domain`, `dualstack-ip-selection`, `rr-ttl-min`/`rr-ttl-max`, `cache-size`. C source paths not fetched: **unverified** | Mature speed-check and serve-expired options | C codebase unverified | Concept reference | not executed - remote read only |
| 9 | unbound | `doc/example.conf.in`: `msg-cache-size` 4m, `rrset-cache-size` 4m, `infra-host-ttl` 900 s, `prefetch: no` (default), `serve-expired: no` (default), `serve-expired-ttl: 86400`, `serve-expired-reply-ttl: 30`, `serve-expired-client-timeout: 1800`, `serve-original-ttl: no`, `cachedb` option | Mature, DNSSEC validating recursor; serve-expired and prefetch are off by default | C, separate recursor role; not a stub forwarder | Possible backend; needs separate tuning | not executed - remote read only |
| 10 | pdns recursor | Repo license verified (GPL-2.0). Tree listing blocked by rate limit; serve-stale/prefetch behavior: **unverified** | Mature recursor | Unverified | Not evaluated | not executed - remote read only |
| 11 | dnspyre | `pkg/dnsbench/benchmark.go`: `Concurrency` workers (closed loop), optional global `Rate` and per-worker `RateLimitWorker` (uses `go.uber.org/ratelimit`), `Count` or `Duration` (not both), `QperConn` (queries per connection), DoH `DohProtocol` 1.1/2/3, `SeparateWorkerConnections`, `WriteTimeout`/`ReadTimeout`/`ConnectTimeout`/`RequestTimeout`. Metrics via Prometheus histogram (`pkg/dnsbench/metrics.go`) | Flexible: UDP/TCP/DoT/DoH/DoQ-style, rate control | Load tool, not a resolver quality score | Use for load testing a target resolver; keep low concurrency on VPS | not executed - remote read only |
| 12 | sift | README: standalone ad/tracker blocker, one static binary (~10 MB); serves plain DNS, DoT, DoH, DoQ, HTTP/3; claims drop-in for AGH v0.107.79 config and `stats.db` (README claim, not verified in code) | Same config and query log as AGH (claimed) | GPL-3.0; claim unverified in code; Rust source files (`crates/sift-api/src/*`, doh.rs, http3.rs) listed but not read | Possible AGH alternative; not tested | not executed - remote read only |
| 13 | ferrite-server | README: Rust, single process, no root, per-device rules, WireGuard/SOCKS5/Tor routing. Source in `crates/api/src/*` not read | Per-device policy | Home-router focus; not VPS-oriented | Not a fit for the VPS | not executed - remote read only |
| 14 | adblocktest | `src/js/widget/ads.js` sets `window.s_test_ads = true`; `src/js/pagead.js` sets `window.s_test_pagead = true`. Method: loads ad-like scripts and checks whether their globals are set (blocked = not set). Browser test, not DNS | Quick browser-side check of ad blocking | Non-commercial license (CC BY-NC-SA 4.0) | Optional client-side check only | not executed - remote read only |
| 15 | netcheck | `src/client/dns-check.ts`: DoH queries via `dohQuery` (`shared/dns-wire.ts`), ECS probe domain `ECS_PROBE_DOMAIN`, DNSSEC test domains `sigok.ippacket.stream` / `sigfail.ippacket.stream`, polls a probe result until two identical non-empty reads (400 ms poll, 4 s max). Probe server in `probe-server/handler.ts` | Leak/ECS/DNSSEC check from a browser | Depends on an external test domain; Apache-2.0 | Diagnostic only | not executed - remote read only |
| 16 | dns-bench | `internal/bench/bench.go`: per resolver, uncached and cached names, TLD and DNSSEC probes; one warm-up query per name not scored; default timeout 2 s. `internal/rank/rank.go`: modes `reliability` (successes/attempts) and latency; score = reliability / ms for latency modes; NXDOMAIN rewrite penalty ×0.85; blended = mean of cached and uncached p50. `internal/stats/stats.go`: p50, p95, stddev with linear interpolation | Reliability-aware scoring; clear methodology | Small project; system resolver list | Good for picking an upstream on the VPS | not executed - remote read only |

## 4. Benchmark method summary

| Tool | Load model | Metric | Use on this VPS |
|------|------------|--------|-----------------|
| dnspyre | closed loop (`Concurrency`) with optional rate cap | latency histogram, QPS | Load test only, with low concurrency |
| dns-bench | per-resolver sequential, warm-up then scored queries | p50/p95, reliability, blended score | Upstream ranking |
| adblocktest | browser page | ad script globals | Client check |
| netcheck | browser DoH queries | ECS, DNSSEC, observed resolvers | Client check |

## 5. Recommendations (max 8, prioritized)

| # | Type | Recommendation | Benefit | Risk |
|---|------|----------------|---------|------|
| 1 | native-config | Keep AGH `upstream_mode: load_balance` (default). Avoid `parallel` on this VPS: it sends every query to every upstream (`upstream/parallel.go`). | Lower upstream traffic and CPU | Slower recovery after an upstream fails (failure penalty is 10 s in RTT average) |
| 2 | native-config | Keep the AGH optimistic cache (30 s answer TTL, 12 h max age) enabled. | Lower latency for repeated names; survives upstream outage up to 12 h | Serves stale answers during outages |
| 3 | native-config | Keep DNSSEC on (AGH default). | Rejects bogus answers | Some broken domains return SERVFAIL |
| 4 | native-config | Keep rate limit 20 req/s per client with the default IPv4 /24 and IPv6 /56 subnet grouping. | Limits abuse as an open resolver | Legitimate NAT bursts may be dropped |
| 5 | native-config | Do not enable `fastest_addr` for routine use. It queries all upstreams and TCP-pings each answered IP (`internal/fastip/fastest.go`). | Lower latency for dual-stack CDNs | Extra upstream queries and a 1 s ping wait per miss |
| 6 | script | Run dns-bench (or dnspyre at low concurrency) on a systemd timer (weekly) against the chosen upstreams, and record p50/p95 and reliability. | Evidence-based upstream choice without a resident daemon | Test traffic to upstreams; keep the rate low |
| 7 | script | Add a systemd timer that checks AGH's HTTP status and the DoH endpoint, logging only on failure. | Early detection of a dead resolver | Needs a log path and a small alert policy |
| 8 | script | Track AGH config schema (35) before upgrades: verify `internal/configmigrate/configmigrate.go` `LastSchemaVersion` at the target tag before applying a new binary. | Avoids a broken config migration | Manual step |

## 6. Gaps and unverified items

- smartdns C source, sdns resolver, routedns strategies, pdns serve-stale, mosdns plugin tree beyond fallback and cache: **unverified** (GitHub API rate limit, guessed paths failed).
- DNSSEC validation logic inside dnsproxy: **unverified** (only the AGH default was read).
- sift and ferrite behavior: README claims only, not verified in source.
- All tests: **not executed - remote read only**. No builds or runs were performed.
