# Ultra-lightweight resource engineering

| Measurement | Result | Where |
|---|---|---|
| Production AdGuard Home | RSS 195.8 MiB, MemAvailable 425-436 MiB, load 0.08, no OOM in 14 days, swap 57 MiB used | VPS, read-only |
| New resident daemons added by rc.3 | **0** (only timers/oneshot units; the health tick is a timer) | design |
| Full Master rebuild under the production unit limits (MemoryMax 312 MiB, MemoryHigh 249 MiB, CPU 45 %, Nice 15) | **completed** (exit 0), cgroup peak **250 MiB**, wall 3 min 26 s, CPU 89.7 s; the job sat at MemoryHigh so the kernel reclaimed/swapped (90,913 swap-outs) instead of killing it | `tools/resource-test.sh` on Ubuntu 22.04 (WSL2, 32 GiB host: memory figures are valid, timings are not representative of 2 vCPU) |
| DNS during that rebuild | 1,027 probes, 0 failures, median 0.54 ms, P95 0.82, P99 1.0 ms (cached names, loopback) | same |
| Scheduler | governor before and after the lock, unreadable metric defers, qlog-intel serialised with the update (peaks ~150 MiB + ~220 MiB would not fit together beside AdGuard Home) | `tests/sandbox.sh` |
| Memory behaviour of new code | backup: tar streaming; verify/restore: tar member lists only (<=200k members cap); retention: single-pass deque; fetch: streamed to disk with caps | code review |
Not measured: PSS, the new scripts on the real 952 MiB host (nothing was run on production), concurrent heavy tasks under artificial CPU/disk pressure, long soak. The memory/CPU targets in the plan are production acceptance criteria and **cannot be confirmed before migration**.
