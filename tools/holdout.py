"""Lab only: compare Master decisions, never select rules. Supply independent files outside the release.
Usage: IDE_HOME=... AGH_DIR=... python3 tools/holdout.py MASTER RANK_CSV FUNCTIONAL_TXT [OBSERVATIONS_JSON]
Optional per-host observations: local_reason (AGH query-log reason), upstream_sinkhole (verified direct comparison).
"""
import collections
import csv
import json
import sys
from pathlib import Path
from urllib.parse import urlencode


def classify(reason, observation):
    if reason.startswith('Filtered'):
        return 'MASTER'
    if observation.get('local_reason', '').startswith('Filtered'):
        return 'OTHER_LOCAL_OR_CNAME'
    if observation.get('upstream_sinkhole') is True:
        return 'UPSTREAM_EVIDENCE'
    return 'NO_MASTER_MATCH'


def main():
    master, ranks, services, *extra = [Path(p).resolve() for p in sys.argv[1:]]
    observations = json.loads(extra[0].read_text()) if extra else {}
    protected = {h.lower() for line in services.read_text().splitlines() for h in line.partition('#')[0].split()}
    with ranks.open() as f:
        ranked = {h.lower() for r, h in csv.reader(f) if r.isdigit() and 2001 <= int(r) <= 20000}
    if not protected or not ranked:
        raise ValueError('empty holdout')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
    from stage import api, server, memory, Deferred
    # Keep names exercised by the pipeline out of the independent panel.
    known = set(Path('config/valid.txt').read_text().split())
    with open('config/p2/valid.tsv') as f:
        known.update(row[1].lower() for row in csv.reader(f, delimiter='\t'))
    with open('config/top20k.txt') as f:
        known.update(h.lower() for r, h in csv.reader(f) if r.isdigit() and int(r) <= 3000)
    independent = ranked - known - protected
    if not independent:
        raise ValueError('no independent names')
    failed = False
    with server([master]) as _:
        for label, names in [('protected', protected), ('independent', independent)]:
            counts = collections.Counter()
            for i, host in enumerate(sorted(names)):
                if i % 128 == 0 and memory() < 165:
                    raise Deferred('low memory in holdout')
                reason = api('filtering/check_host?' + urlencode({'name': host}))['reason']
                counts[classify(reason, observations.get(host, {}))] += 1
                if reason.startswith('NotFilteredWhiteList'):
                    counts['exception_hits'] += 1
            print(label, len(names), dict(counts))
            if label == 'protected' and counts['MASTER']:
                failed = True
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
