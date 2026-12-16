# Self-healing and autonomous maintenance

**Status: implemented and tested in isolation (sandbox + disposable hosts); NOT deployed to production.**
| Failure | Response in rc.3 | Test |
|---|---|---|
| AdGuard Home not running | restart after 3 consecutive ticks (15 min), recovery verified | sandbox |
| Running but silent | same | sandbox |
| Upstream SERVFAIL while the host is online / no Internet / certificate or transport problem / filter anomaly / ordinary low memory | **logged, never restarted** (a restart cannot fix them) | sandbox: 30 failing ticks, 0 restarts |
| Restart storms | max 3 per hour, 10 min apart, circuit opens and the tick exits 1 | sandbox |
| Bad filter update | existing native-refresh rollback to Last Known Good | integration (rejected candidate) |
| Source failure | last good copy kept, backoff | integration |
| Resource pressure | governor defers; streaks surfaced by `ide doctor` | sandbox |
| Disk growth | retention timer (locked) | sandbox |
| Interrupted install/upgrade/migration/restore | journal + `--rollback`; normal failures roll back automatically | tests |
| Drift | detected, never auto-reverted | existing |
Schedules (from the unit files; production uses the legacy `adguard-*` names): health 5 min, relay-health 30 min, master update 05/11/17/23 h, qlog daily, retention daily, report daily, backup weekly, discover weekly, source-watch weekly, quality monthly. Not done: automatic certificate renewal (out of scope), alerting channels (none, no paid/external service), a watchdog for the health tick itself beyond systemd's own timer.
