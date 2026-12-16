# performance/ - DNS and CDN-path latency benchmark

Measures, per host and per resolver, separate phases: DNS (A and AAAA), TCP connect,
TLS handshake, and HTTP GET `/` (status, TTFB, total time, small-object throughput).
Two tools share one methodology and one JSON/CSV schema (`intelligent-dns-bench/1`):

| Tool | Runs on | Dependencies |
|---|---|---|
| `cdn-bench.ps1` | Windows PowerShell 5.1 (tested); PowerShell 7 on Windows (not tested here) | none, no admin |
| `dns_bench.py` | Python 3.8+ on Windows, Linux, macOS (run here only on Python 3.15 / Windows; other versions and OSes untested) | stdlib only |

`cdn-bench.ps1` uses `Resolve-DnsName`, which is Windows-only. On Linux/macOS use `dns_bench.py`.

## Important limits

- DNS latency alone does not determine CDN or website performance. Do not read a DNS result as
  a CDN verdict.
- One run is not evidence. Use several rounds (`--rounds` / `-Rounds`), spread over time
  (`--pause` / `-Pause`), and compare runs.
- Results describe *this machine on this network at this time*. They say nothing about other networks.
- CDN answers depend on the resolver's location. Different resolvers may return different
  edge IPs, so DNS and TCP/TLS/HTTP numbers are not directly comparable between resolvers
  unless the same IP is used.

## Usage

PowerShell (Windows PowerShell 5.1):

```
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cdn-bench.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cdn-bench.ps1 -Resolver system,google=8.8.8.8,cf=1.1.1.1 -Samples 10 -Rounds 3 -Pause 600
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cdn-bench.ps1 -Compare before.json,after.json
```

Python:

```
python dns_bench.py
python dns_bench.py --resolver system --resolver google=8.8.8.8:53 --samples 10 --rounds 3 --pause 600
python dns_bench.py --categories google,streaming --out-dir ./out
python dns_bench.py --compare before.json after.json
```

Options (both tools): hostsets dir (`--hostsets` / `-HostSets`), categories (`--categories` /
`-Categories`), resolvers (`--resolver NAME=IP[:PORT]` or `system`, repeatable / `-Resolver`,
IP only in PowerShell), `--samples`/`-Samples` (default 10), `--rounds`/`-Rounds` (default 1),
`--pause`/`-Pause` (seconds), `--timeout`/`-TimeoutSec` (default 8), `--out-dir`/`-OutDir`
(default: the system temp dir under `intelligent-dns-bench`), `--compare`/`-Compare`.

Output: `<run_id>.json` (params, checks, per-sample records, summary) and `<run_id>.csv`
(one row per sample). The run id is `YYYYMMDDTHHMMSSZ-<random>`. The summary key is
`resolver|host|metric`. The run timestamp and resolver are recorded in every row.

## Hostsets

`hostsets/<category>.txt`: one public hostname per line, `#` comments allowed. Ten categories:
google, meta, bytedance, apple, microsoft, vietnam, streaming, communication, gaming, cdn-infra.
Hostnames were checked for A records before inclusion; they can change and should be re-checked.
Edit the files to test your own sites.

## Method

| Metric | Definition | Failure labels |
|---|---|---|
| `dns.A.first`, `dns.AAAA.first` | Sample 1 of a host and type | `nxdomain`, `timeout`, `dns_error`, `gai_error(N)` |
| `dns.A.repeat`, `dns.AAAA.repeat` | Samples 2..N | same |
| `tcp.connect` | TCP connect to port 443 at the address from sample 1 | `timeout`, `refused`, `os_error(N)` |
| `tls.handshake` | TLS handshake only, timed; certificate validation ON | `cert_error`, `tls_error`, `timeout` |
| `http.status` | Status of `GET /` (no redirects followed) | `http_4xx`, `http_5xx` |
| `http.ttfb` | Time from request sent to first response byte | as above |
| `http.total` | Time from request sent to end of read (max 1 MiB) | as above |
| `http.small_object_kibps` | Throughput over the read window, only if at least 16 KiB read | `read<16KiB` |

Phases run one after another (DNS for all, then TCP, then TLS, then HTTP), so no metric includes
another phase's time. A fresh TLS connection is opened for each HTTP sample.

`first` vs `repeat` is a label only: the OS and resolver caches may already hold the answer
before sample 1. Do not read a `first`/`repeat` gap as cache behaviour without more evidence.

Summary per key: `n`, `n_ok`, `fail_rate`, avg, median, p95, p99, min, max, stdev, jitter
(mean absolute difference between consecutive samples).

Compare: prints per-key deltas (after minus before) with sample counts. A warning is printed
if host sets differ or a row has fewer than 5 samples; such rows are not evidence.

## Checks

- **ECS** (`checks.ecs`): TXT query for `o-o.myaddr.l.google.com` via Google DoH. The answer
  shows the egress address Google sees for this machine. This is sent to `dns.google` only.
- **Interception** (`checks.interception`): compares UDP/53 A answers with Google DoH answers.
  Only for resolvers at 8.8.8.8 or 8.8.4.4 (Google DoH is the same-resolver reference).
  Other resolvers and `system` are recorded as `skipped`. Verdicts: `match`, `answer_mismatch`,
  `rcode_mismatch`, `suspicious_special_answer`, `src_mismatch`, `udp_error`, `doh_error`.
  `answer_mismatch` is a flag to inspect, not proof of interception: CDN answers vary by location.
  The PowerShell tool does not check the UDP source address (`src_check` is recorded as unavailable).

## Privacy

The only external traffic is: DNS queries to the resolvers you choose, the Google DoH endpoint
(`https://dns.google/resolve`), and GET requests to the listed hostnames. The ECS check reveals
this machine's egress IP to Google through the DoH server.

## Limitations

- `system` resolver: Python uses `getaddrinfo`, which cannot tell NODATA from NXDOMAIN and has no
  per-call timeout. Its AAAA errors show as `gai_error(N)`. Windows `Resolve-DnsName` gives
  more detail.
- `cdn-bench.ps1` accepts IP addresses only (no port), because it uses `Resolve-DnsName -Server`.
- PowerShell 7 compatibility is unverified: `pwsh` was not installed when this was written.
- Throughput is small-object only (up to 1 MiB). It is not a bandwidth test.
- Redirects are not followed; 3xx counts as OK with the status recorded.
- TLS is validated by the platform default trust store.
- Timing uses system clocks; no warm-up is performed.
- Results are not normalised across machines; compare only runs from the same machine.
