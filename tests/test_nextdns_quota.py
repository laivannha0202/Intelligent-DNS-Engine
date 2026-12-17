import datetime as dt, json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import nextdns_quota as nq

U = dt.timezone.utc


def line(t, up, cached=False):
    return json.dumps({'T': t, 'Upstream': up, 'Cached': cached})


class Quota(unittest.TestCase):
    def test_only_uncached_nextdns_upstream_counts(self):
        c, first = nq.hourly_counts([line('2026-12-10T10:00:01Z', 'https://dns.nextdns.io:443/x'),
                                     line('2026-12-10T10:05:00Z', 'https://dns.nextdns.io:443/x', True),
                                     line('2026-12-10T10:06:00Z', 'https://dns.google:443/dns-query'), 'garbage'])
        self.assertEqual(c, {'2026-12-10T10': 1})
        self.assertEqual(first, '2026-12-10T10')

    def test_overlapping_runs_do_not_double_count(self):
        st = {}
        for _ in range(3):
            nq.merge(st, {'2026-12-10T11': 5, '2026-12-10T12': 7}, '2026-12-10T10', '2026-12-10T13')
        self.assertEqual(sum(st['hours'].values()), 12)

    def test_partial_first_hour_is_skipped_and_old_buckets_survive(self):
        st = {'hours': {'2026-12-01T00': 100}}
        nq.merge(st, {'2026-12-10T10': 9, '2026-12-10T11': 4}, '2026-12-10T10', '2026-12-10T13')
        self.assertEqual(st['hours'], {'2026-12-01T00': 100, '2026-12-10T11': 4})

    def test_levels_projection_and_exhaustion(self):
        now = dt.datetime(2026, 12, 16, 12, tzinfo=U)
        st = {'hours': {'2026-12-%02dT10' % d: 10000 for d in range(1, 16)}}   # 150k in 15 days
        e = nq.estimate(st, now, limit=300000, reset_day=1)
        self.assertEqual(e['used_est'], 150000)
        self.assertEqual(e['level'], 'ok')
        self.assertEqual(e['cycle_reset'], '2027-01-01')
        self.assertGreater(e['projected_pct'], 100)             # 10k/day * 31 days
        self.assertEqual(e['exhaustion_date_est'], '2026-12-31')
        self.assertIn('ESTIMATED', e['kind'])
        for used, lvl in ((210000, 'info'), (255000, 'warning'), (285000, 'critical'), (300000, 'exceeded')):
            self.assertEqual(nq.estimate({'hours': {'2026-12-02T00': used}}, now, 300000)['level'], lvl)

    def test_cycle_start_before_reset_day_uses_previous_month(self):
        s = nq.cycle_start(dt.datetime(2026, 12, 3, tzinfo=U), 15)
        self.assertEqual(s.strftime('%Y-%m-%d'), '2026-11-15')

    def test_log_starting_mid_cycle_does_not_dilute_average(self):
        now = dt.datetime(2026, 12, 20, tzinfo=U)
        e = nq.estimate({'hours': {'2026-12-19T10': 6000}}, now, 300000)
        self.assertEqual(e['daily_avg_est'], 6000)
        self.assertTrue(e['coverage_note'])

    def test_run_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            lg, st = os.path.join(d, 'q.json'), os.path.join(d, 's.json')
            now = dt.datetime(2026, 12, 16, 12, 30, tzinfo=U)
            open(lg, 'w').write('\n'.join([line('2026-12-16T08:00:00Z', 'x'), line('2026-12-16T09:10:00Z', 'https://dns.nextdns.io/a'),
                                          line('2026-12-16T09:11:00Z', 'https://dns.nextdns.io/a'), line('2026-12-16T11:59:00Z', 'https://dns.nextdns.io/a')]))
            e = nq.run(lg, st, now)
            self.assertEqual(e['used_est'], 3)
            self.assertEqual(nq.run(lg, st, now)['used_est'], 3)
