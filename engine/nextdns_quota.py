"""NextDNS Free quota ESTIMATE from the local AdGuard Home query log (no network, no API, no credentials).

What is counted: log entries answered by an upstream whose address contains `nextdns` and that were NOT served from AdGuard Home's cache.
What is NOT visible here (so the figure is a lower bound, never an official number):
  - retries/duplicates AdGuard Home does not log separately,
  - queries from other devices that use the same NextDNS profile directly,
  - queries NextDNS counts for the DoH canary probes of relay-health (a few per day, added as a constant).
Hourly buckets are recomputed from the log on every run, so overlapping runs never double count; the oldest, partially covered hour is skipped.
State: config/nextdns-quota-state.json (bucket counters only, no names, no client addresses)."""
import datetime as dt
import json
import os

LIMIT = int(os.environ.get('IDE_NEXTDNS_LIMIT', '300000'))        # NextDNS Free: 300,000 queries / month (verify at nextdns.io/pricing)
RESET_DAY = int(os.environ.get('IDE_NEXTDNS_RESET_DAY', '1'))     # billing-cycle start; calendar-month default, adjust to the account's real cycle
LEVELS = ((100, 'exceeded'), (95, 'critical'), (85, 'warning'), (70, 'info'))
KEEP_DAYS = 62


def hourly_counts(lines):
    """lines: iterable of JSON query-log lines -> ({hour: n_nextdns_upstream}, first_ts)."""
    out, first = {}, None
    for line in lines:
        try:
            x = json.loads(line)
        except ValueError:
            continue
        t = x.get('T', '')[:13]
        if len(t) < 13:
            continue
        if first is None or t < first:
            first = t
        if 'nextdns' in (x.get('Upstream') or '').lower() and not x.get('Cached'):
            out[t] = out.get(t, 0) + 1
    return out, first


def merge(state, counts, first_hour, last_hour):
    """Replace buckets inside the fully covered span; keep older buckets untouched."""
    b = state.setdefault('hours', {})
    for h in [h for h in b if first_hour < h <= last_hour]:
        del b[h]
    for h, n in counts.items():
        if first_hour < h <= last_hour:
            b[h] = n
    cut = (dt.datetime.fromisoformat(last_hour + ':00') - dt.timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%dT%H')
    for h in [h for h in b if h < cut]:
        del b[h]
    return state


def cycle_start(now, reset_day=RESET_DAY):
    day = min(max(reset_day, 1), 28)
    s = now.replace(day=day, hour=0, minute=0, second=0, microsecond=0)
    if s > now:
        s = (s.replace(day=1) - dt.timedelta(days=1)).replace(day=day)
    return s


def estimate(state, now, limit=LIMIT, reset_day=RESET_DAY):
    start = cycle_start(now, reset_day)
    nxt = (start.replace(day=28) + dt.timedelta(days=4)).replace(day=min(max(reset_day, 1), 28))
    used = sum(n for h, n in state.get('hours', {}).items() if h >= start.strftime('%Y-%m-%dT%H'))
    days_seen = len({h[:10] for h in state.get('hours', {}) if h >= start.strftime('%Y-%m-%dT%H')})
    elapsed = max((now - start).total_seconds() / 86400, 1e-9)
    # daily average over days that actually have data in the cycle (a log that starts mid-cycle must not dilute the average)
    avg = used / days_seen if days_seen else 0.0
    pct = 100.0 * used / limit if limit else 0.0
    remaining = max(limit - used, 0)
    exhaust = None
    if avg > 0 and used < limit:
        exhaust = (now + dt.timedelta(days=remaining / avg)).strftime('%Y-%m-%d')
    projection = used + avg * max((nxt - now).total_seconds() / 86400, 0)
    level = next((name for lim, name in LEVELS if pct >= lim), 'ok')
    return {'kind': 'ESTIMATED (local query log; not an official NextDNS figure; lower bound)', 'cycle_start': start.strftime('%Y-%m-%d'),
            'cycle_reset': nxt.strftime('%Y-%m-%d'), 'limit': limit, 'used_est': used, 'remaining_est': remaining, 'used_pct': round(pct, 1),
            'daily_avg_est': round(avg), 'days_with_data': days_seen, 'cycle_days_elapsed': round(elapsed, 1),
            'projected_cycle_total': round(projection), 'projected_pct': round(100.0 * projection / limit, 1) if limit else 0.0,
            'exhaustion_date_est': exhaust, 'level': level, 'coverage_note': 'only days present in the local query log are counted' if days_seen < elapsed else ''}


def run(log_path, state_path, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        state = json.load(open(state_path))
    except (OSError, ValueError):
        state = {}
    if os.path.exists(log_path):
        with open(log_path, errors='replace') as f:
            counts, first = hourly_counts(f)
        if first:
            last_hour = now.strftime('%Y-%m-%dT%H')
            # current hour is still filling: count up to the previous full hour only
            last_hour = (now - dt.timedelta(hours=1)).strftime('%Y-%m-%dT%H')
            merge(state, counts, first, last_hour)
    est = estimate(state, now)
    tmp = state_path + '.tmp'
    json.dump(state, open(tmp, 'w'))
    os.replace(tmp, state_path)
    return est
