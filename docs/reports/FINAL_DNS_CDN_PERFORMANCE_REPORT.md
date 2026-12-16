# Final DNS / CDN performance report (Phase 6B)

Status: **research and tooling complete; no production DNS/cache/upstream change was made, because no measurement shows an improvement.** Phase 5 settings are retained: Google DoT/DoH upstreams, `load_balance`, 128 MiB optimistic cache, ECS on, DNSSEC on.

## What exists
| Item | Where | Status |
|---|---|---|
| Benchmark tools (Windows PowerShell 5.1, Python 3.8+ for Linux/macOS/Windows) | `performance/cdn-bench.ps1`, `performance/dns_bench.py`, `performance/hostsets/` (10 categories, 70 hostnames) | Implemented; run once from a Vietnam client |
| Separate phases: DNS A/AAAA first vs repeat, TCP connect, TLS handshake (certificate validated), HTTP status/TTFB/total, small-object throughput (labelled), loss/jitter/timeouts, AVG/median/P95/P99, failure rate | tools above | Implemented (PowerShell 7 not tested: `pwsh` not available) |
| DNS-interception check (plain UDP vs Google DoH) and ECS observation | tools above | Implemented; interception check only for resolvers 8.8.8.8/8.8.4.4 |
| Before/after compare mode with sample counts | `--compare` / `-Compare` | Implemented; no "after" exists to compare |
| Server-side latency evidence from real traffic | `ide report` (query-log P50/P95/P99 cold vs warm, cache hit %, block %) | Implemented |
| Upstream/cache research | `research/part-A-dns-engines.md` | Done (partly unverified, see report) |

## Measured
**Internal resolver latency (validated host, from the gate's isolated AdGuard Home instance, loopback):** warm-cache median 0.44-0.48 ms, P95 0.65-0.68 ms, P99 2.1-2.8 ms, 1,235-domain valid corpus plus 2,000 private-log names without regression. Phase 5 baseline: warm 0.314 ms, cold ~65 ms. Target "< 1 ms warm median": met.

**One client-side baseline from Vietnam (single run; not evidence of anything beyond tool function):** 23 hostnames (google, meta, vietnam sets) x 3 resolvers x 5 samples.
| Metric (median of per-host medians, ms) | system | Google 8.8.8.8 | Cloudflare 1.1.1.1 |
|---|---|---|---|
| DNS A first | 0.3 | 30.0 | 32.3 |
| DNS A repeat | 0.3 | 30.6 | 30.9 |
| DNS AAAA first | all failed (23/23) | 38.6 | 31.7 |
| TCP connect | 35.8 | 36.4 | 42.7 |
| TLS handshake | 37.0 | 35.0 | 34.9 |
| HTTP TTFB | 118.4 | 130.0 | 122.3 |
Reading: the system resolver is a local caching forwarder (0.3 ms) so it cannot be compared on DNS time with remote resolvers; TCP/TLS/TTFB differences between resolvers are within the spread expected from CDN selection and are **not** a ranking. 15 of 115 HTTP samples per resolver failed (HTTP error status or timeout; same count for all resolvers, so not resolver-related). The Python AAAA path through the system resolver failed on this machine (environment issue, not investigated). Interception check: Google over UDP/53 matched Google over DoH for 22 of 23 hosts (1 answer mismatch, expected for geo-dependent CDN answers). ECS observed by Google: the client's /24 egress prefix.

## Not done (and why)
- **VPS-vs-ISP-resolver comparison from Vietnam:** plain DNS from the home network to the VPS is intercepted/blocked (documented in Phase 3), and the tools measure plain UDP/53 only. A DoT/DoH client mode is needed before this comparison can be made. Not implemented.
- **Multi-window before/after benchmark** (several times of day, several days): requires a candidate configuration that differs from production; none passed the "evidence first" bar, so none was deployed.
- **Service-specific CDN routing for Google/Meta/ByteDance/Apple/Microsoft/Vietnamese services/streaming/gaming:** research found no native AdGuard Home mechanism that improves CDN choice beyond upstream/ECS selection, and no measurement supports adding per-service rules. No routing rules were added ("no thousands of rules without benefit").
- Adaptive/latency-aware upstream selection, circuit breaker, hysteresis: AdGuard Home's `load_balance` (RTT-weighted, 10 s failure penalty) already covers the weighted/failure-aware behaviour natively; a separate daemon is not justified on 952 MiB.
- DoH HTTP/3 and DoQ upstreams: available as AdGuard Home options (`use_http3_upstreams`); not enabled because nothing shows a gain; Phase 2 transport tests remain the last evidence.
- Prefetch of popular domains and TTL forcing: not done (CDN staleness risk, extra upstream load, no measured benefit).

## Recommendations (research-backed, unapplied)
1. Add a DoT/DoH client mode to the benchmark so VPS and public resolvers are measured by the same method from Vietnam.
2. Run the benchmark weekly at low rate (script/timer), three time windows, and compare with `--compare` before changing any upstream.
3. Re-evaluate `use_http3_upstreams` and ECS handling only with that data.
