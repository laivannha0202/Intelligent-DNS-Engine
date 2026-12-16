# Vietnam CDN intelligence

**Result: keep Google upstreams with ECS forwarding exactly as configured. ECS is worth 22 ms at the median for a client in Vietnam; no other upstream or per-service policy improved any category. No staging policy is proposed.**

## Method (`performance/ecs_ab.py`)
1. On the VPS (Tokyo) resolve 70 hostnames of the project's host sets (`performance/hostsets/`, 10 categories) with A queries to an upstream **twice**: without ECS and with the client's real /24 as ECS (the subnet is a command-line argument, never stored in the repository; only the resulting addresses are kept).
2. On the client in Vietnam TCP-connect (port 443, 3 rounds, median) to **every** address of both answer sets and take each host's best address.
This isolates the quality of the *answer* from resolver latency. TCP connect time is a proxy for path RTT, not for download speed or TTFB. One client, one ISP, one afternoon (2026-12-16).

## Result: Google 8.8.8.8 from Tokyo, median best-connect ms over hosts
| Category | hosts | without ECS | **with ECS** | identical answer sets |
|---|---|---|---|---|
| Meta | 7 | 68.6 | **25.6** | 0/7 |
| ByteDance (TikTok, CapCut) | 7 | 68.9 | **27.4** | 3/7 |
| Communication (Telegram, Discord, Zoom...) | 6 | 63.7 | **36.3** | 5/6 |
| Vietnam services | 8 | 13.1 | **7.9** | 7/8 |
| Google | 8 | 25.1 | 25.7 | 5/8 |
| Microsoft | 6 | 70.5 | 66.7 | 4/6 |
| Apple | 6 | 67.5 | 68.9 | 4/6 |
| Streaming | 7 | 56.3 | 58.8 | 6/7 |
| Gaming | 8 | 66.5 | 67.9 | 8/8 |
| CDN infrastructure | 7 | 57.0 | 57.7 | 6/7 |
| **All** | 70 | **66.4** | **44.2** | 48/70 |
ECS made 23 hosts faster by more than 5 ms and 9 slower by more than 5 ms.

## Other upstreams (same method, ECS sent to each)
| Upstream | all hosts without ECS | all hosts with ECS | note |
|---|---|---|---|
| Google 8.8.8.8 | 66.4 | **44.2** | |
| Quad9 ECS endpoint 9.9.9.11 | 67.6 | 46.8 | Apple 131, Microsoft 85, Gaming 171 with ECS: clearly worse than Google there |
| Cisco OpenDNS 208.67.222.222 | 66.1 | 66.0 | ignores ECS in practice (58/69 identical sets) |
| Cloudflare 1.1.1.1 | 67.0 | 65.8 | does not forward ECS by design |
Google is first or tied in every category.

## What this means for the earlier "weak" categories
Apple, Microsoft, Streaming, Gaming and CDN-infrastructure names return the **same** addresses with or without ECS (the authoritative servers do not map by ECS for this client, or Google does not forward it to them) and sit at 57-69 ms: these are the Tokyo/Singapore-class paths. DNS cannot improve them from a Tokyo VPS; only a resolver located in Vietnam could, which is excluded (no new VPS, no proxy). Rows are reported as **NO IMPROVEMENT POSSIBLE BY DNS** rather than tuned.
The rc.2 baseline "CDN median via VPS 57.5 ms vs 44-46 ms elsewhere" is explained: other paths (e.g. the client asking Google directly) get a Vietnam-mapped answer; through the VPS ECS recovers most of that gap (66.4 -> 44.2 ms in this run).

## Decisions
| Item | Decision |
|---|---|
| ECS (`edns_client_subnet.enabled: true`, `use_custom: false`) | **keep**; never set a fixed subnet (it would mis-map other users) |
| Upstream | keep Google DoT + DoH |
| Per-service upstream routing | none (no category gained from a different upstream) |
| Subnet privacy | the real /24 is forwarded to Google by design of ECS; documented in `docs/LIMITATIONS.md` |
Not measured: TTFB, throughput, IPv6/AAAA path, mobile networks, other ISPs, other days.
