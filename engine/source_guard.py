"""Select a complete, verified input set before building shared rule indexes."""
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import ssl
import time
import sys
import urllib.error
from pathlib import Path

import safefetch


class Rejected(ValueError):
    """An attributable content error, never a local I/O or programming error."""


class Unavailable(Exception):
    pass


def checksum(path):
    with path.open('rb') as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(131072), b''):
            h.update(chunk)
        return h.hexdigest()


def rules(path):
    with path.open(encoding='utf-8-sig') as stream:
        for n, line in enumerate(stream, 1):
            s = line.strip()
            if not s or s.startswith(('!', '#', '[Adblock')):
                continue
            if (len(s) > 8192 or any(x in s for x in ('##', '#@#', '#$#', '\x00'))
                    or ('/' in s.split('$')[0] and not s.lstrip('@').startswith(('/', '://')))
                    or not re.fullmatch(r'(?:@@)?(?:[|.*:/~-]|[A-Za-z0-9_])[^<>]*', s)
                    or s.lower().startswith(('error ', 'not found', 'bad gateway', 'http://', 'https://'))
                    or (any(c.isspace() for c in s) and not s.startswith(('0.0.0.0 ', '127.0.0.1 ', ':: ', '/', '@@/', '0.0.0.0\t', '127.0.0.1\t', '::\t')) and '$' not in s)):
                raise Rejected('unsupported syntax at line %d' % n)
            yield s


_PUBLISHABLE = re.compile(r'(?:\|\|((?:[A-Za-z0-9_-]{1,63}\.)+[a-zA-Z0-9-]{2,63})\^|0\.0\.0\.0\s+((?:[A-Za-z0-9_-]{1,63}\.)+[a-zA-Z0-9-]{2,63}))')
_SHARED = {'co.uk','com.vn','com.au','co.jp','github.io','appspot.com','cloudfront.net','amazonaws.com','azurewebsites.net','pages.dev','googleapis.com','workers.dev'}


def check_delta(rule, adding, private=None):
    match = _PUBLISHABLE.fullmatch(rule) if len(rule) <= 270 else None
    if not match:
        raise Rejected('review syntax changes')
    if adding:
        host = (match[1] or match[2]).lower()
        if host in _SHARED:
            raise Rejected('shared suffix')
        if private and host in private[0 if match[1] else 1]:
            raise Rejected('private-review')


def _private_hosts(log):
    # Only the staging DNS gate can verify the final effective decision.
    # Catch direct conflicts early without recording any query names.
    exact = set()
    if not log.exists():
        return None
    with log.open(encoding='utf-8') as stream:
        for line in stream:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue  # AdGuard may still be appending the last record.
            host = entry.get('QH', '').lower().rstrip('.')
            if not entry.get('Result', {}).get('IsFiltered') and re.fullmatch(r'[a-z0-9_.-]{1,253}', host):
                exact.add(host)
                if len(exact) == 2000:
                    break
    suffixes = exact.copy()
    for host in exact:
        while host.count('.') > 1:
            host = host.partition('.')[2]
            suffixes.add(host)
    return suffixes, exact


def _omit_reviewed(path, hashes):
    """Drop only individually reviewed blocking rules, never exceptions."""
    omitted = 0
    tmp = path.with_suffix('.filtered')
    with path.open('rb') as src, tmp.open('wb') as dest:
        for line in src:
            rule = line.strip()
            if rule and not rule.startswith((b'@@', b'!', b'#', b'[')) and hashlib.sha256(rule).hexdigest() in hashes:
                omitted += 1
            else:
                dest.write(line)
    tmp.replace(path)
    return omitted


class Turnover(Rejected):
    pass


def validate(path, ref, converted=False, base=None, private=None, reviewed_turnover=0,
             omissions=None, mirrored=False):
    size = path.stat().st_size
    if not size:
        raise Rejected('empty source')
    if not converted and (not 256 < size < 33554432 or
                          (base and not .65 * base.stat().st_size < size < 1.55 * base.stat().st_size)):
        raise Rejected('size guard')
    if not ref:
        found = False
        for rule in rules(path):
            found = True
            if not ('.' in rule or rule.startswith(('/', '@@/', '||', '@@||'))):
                raise Rejected('unsupported source content')
        if not found:
            raise Rejected('empty source')
        return
    # Only one source at a time; the global masks do not exist yet. Never
    # materialize a symmetric difference or a second copy of matching rules.
    old = dict.fromkeys(rules(ref), False)
    if not old:
        raise Rejected('empty reference')
    added = set()
    limit = max(100, len(old) * .30)
    if reviewed_turnover:
        # A snapshot may use only its reviewed delta, never an unbounded waiver.
        if type(reviewed_turnover) is not int or not 0 < reviewed_turnover <= 100000:
            raise ValueError('invalid reviewed turnover')
        limit = max(limit, reviewed_turnover)
    if mirrored:
        limit = min(100000, len(old) * 1.10)
    for rule in rules(path):
        if rule in old:
            old[rule] = True
        else:
            if (rule.startswith(('@@', '/')) or '$' in rule or '*' in rule
                    or (rule.startswith('||') and '.' not in rule)):
                raise Rejected('manual review: new exception/regex/modifier/broad rule')
            try:
                check_delta(rule, True, private)
            except Rejected as exc:
                # Omit a small number of new blocks, never exceptions, modifiers
                # or removals. A malformed response still rejects the whole feed.
                if omissions is None or (str(exc) not in ('private-review', 'shared suffix')
                                         and not re.fullmatch(r'-[A-Za-z0-9.-]+\.[A-Za-z]{2,63}\^', rule)):
                    raise
                omissions.add(hashlib.sha256(rule.encode()).hexdigest())
                if len(omissions) > min(32, max(1, len(old) // 1000)):
                    raise Rejected('too many incompatible additions')
                continue
            added.add(rule)
            if len(added) > limit:
                raise Turnover('source turnover')
    removed = len(old) - sum(old.values())
    if mirrored and (removed > len(old) * .60 or not .85 * len(old) <= len(old) - removed + len(added) <= 1.15 * len(old)):
        raise Rejected('mirror replacement too large')
    if removed == len(old) and (not added or reviewed_turnover):
        raise Rejected('no retained rules')
    if reviewed_turnover and removed + len(added) != reviewed_turnover:
        raise Rejected('reviewed turnover mismatch')
    if removed + len(added) > limit:
        raise Turnover('source turnover: +%d -%d of %d' % (len(added), removed, len(old)))
    for rule, kept in old.items():
        if not kept:
            if rule.startswith('@@'):
                raise Rejected('manual review: removed exception')
            check_delta(rule, False)


def raw_exceptions(path, pattern):
    found = set()
    with path.open(encoding='utf-8-sig') as f:
        for line in f:
            if '\x00' in line or ('<' in line and re.search(r'<(?:!doctype\b|html\b|body\b)', line, re.I)):
                raise Rejected('unexpected raw content')
            if line.startswith('@@'):
                match = pattern.match(line.strip().lower())
                if match:
                    found.add(match[1])
    return found


def fetch(url, path, limit, headers):
    for attempt in range(3):
        delay = 0
        with path.open('wb') as out:
            try:
                code, head, _ = safefetch.request(url, maxbytes=limit, timeout=15, deadline=90,
                                                 headers=headers, dest=out)
            except safefetch.UnsafeURL as exc:
                if not isinstance(exc.__cause__, socket.gaierror):
                    raise
                error = 'DNS lookup failed'
            except ValueError as exc:
                if str(exc) not in ('too large', 'unexpected content-encoding'):
                    raise
                raise Rejected(str(exc)) from exc
            except (ConnectionError, TimeoutError, socket.timeout, ssl.SSLError, urllib.error.URLError,
                    http.client.HTTPException) as exc:
                error = type(exc).__name__
            else:
                head = {k.lower(): v for k, v in head.items()}
                if code == 304 and headers:
                    return None
                if code == 200:
                    if head.get('content-type', '').split(';')[0].strip().lower() in ('text/html', 'application/xhtml+xml'):
                        raise Rejected('unexpected HTML')
                    if 'content-length' in head and str(out.tell()) != head['content-length'].strip():
                        raise Rejected('incomplete response')
                    return head
                error = 'HTTP %d' % code
                if code not in (429, 500, 502, 503, 504):
                    break
                if str(head.get('retry-after', '')).isdigit():
                    delay = min(30, int(head['retry-after']))
        if attempt < 2:
            time.sleep(delay or (2, 6)[attempt])
    raise Unavailable(error)


class Selection:
    def __init__(self, stage, state, exception_pattern, agh):
        self.stage = stage
        self.state = state
        self.selected = {}
        self.prior = {}
        self.changed = set()
        self.pattern = exception_pattern
        self.agh = Path(agh)
        self.live = Path('filters/serving')
        self.manifest = {}
        self.snapshot = {}
        self.private = None
        self.auto = os.environ.get('IDE_AUTO_RECOVERY') == '1' and not os.environ.get('IDE_REVIEW_DIR')
        self.bulk = None
        omissions = Path('config/omitted-rules.json')
        self.omissions = json.loads(omissions.read_text()) if omissions.exists() else {}
        self.review = {}
        directory = os.environ.get('IDE_REVIEW_DIR')
        if directory:
            self.review_dir = Path(directory)
            self.review = json.loads((self.review_dir / 'manifest.json').read_text())
        if self.live.is_symlink() or self.live.exists():
            if not self.live.samefile('filters/current'):
                raise ValueError('serving/current mismatch')
            for line in (self.live / 'SHA256SUMS').read_text().splitlines():
                sha, name = line.split(None, 1)
                self.manifest[str(Path(name))] = sha
            self.verify(Path('fetch-state.json'))
            self.snapshot = json.loads((self.live / 'fetch-state.json').read_text())
            self.private = _private_hosts(self.agh / 'data/querylog.json')

    def verify(self, rel):
        if checksum(self.live / rel) != self.manifest.get(str(rel)):
            raise ValueError('FAILED_NO_LAST_GOOD: checksum mismatch ' + str(rel))

    def reject(self, sid, rel, reason, sha, content):
        st = self.prior[sid]
        now = time.time()
        count = st.get('fail_count', 0) + 1
        record = dict(st, last_fail=now, last_error=reason, fail_count=count,
                      backoff_until=now + min(86400, 3600 * 2**min(count, 5)),
                      status='STALE_SERVING_LAST_GOOD')
        if content:
            record.update(rejected_sha=sha, last_rejected=now, review='NEEDS_REVIEW', event='CONTENT_REJECTED')
        else:
            record['event'] = 'UNAVAILABLE'
        if not st.get('sha'):
            record['status'] = 'FAILED_NO_LAST_GOOD'
        if self.auto and content and st.get('sha'):
            # Retry content rejections on the next regular six-hour tick.
            record['backoff_until'] = min(record['backoff_until'], now + 5 * 3600)
        self.selected[sid] = record
        self.changed.discard(sid)
        print('source', sid, record['status'], reason, flush=True)
        # Persist only failures, never fresh validators, if a later gate aborts.
        (self.stage / 'failures.json').write_text(json.dumps({k: v for k, v in self.selected.items() if v.get('fail_count')}))
        if not st.get('sha'):
            raise ValueError('FAILED_NO_LAST_GOOD: ' + sid + ': ' + reason)
        shutil.copyfile(self.live / rel, self.stage / rel)

    def coordinate(self, sources, policy):
        # Check direct and derived advertising inputs together. A retry of a
        # converted list must not use yesterday's direct-list coverage index.
        if not self.auto or not self.snapshot:
            return set()
        now = time.time()
        group = {i for i in sources if policy[i].get('group') in
                 ('ads-tracking', 'converted-ads-tracking', 'exceptions')}
        for i in group:
            st = self.state.get(i, {})
            if st.get('backoff_until', 0) <= now and (
                    st.get('fail_count') or now - st.get('checked', 0) >= policy[i]['hours'] * 3240):
                return group
        return set()

    def _direct(self, sid, url, path, ref, base, review):
        omitted = set() if self.auto and ref else None
        try:
            validate(path, ref, base=base, private=self.private, omissions=omitted,
                     reviewed_turnover=review.get('turnover', 0) if review else 0)
        except Turnover:
            match = re.fullmatch(r'https://cdn\.jsdelivr\.net/gh/hagezi/dns-blocklists@latest/adblock/([a-z0-9.-]+\.txt)', url)
            if not self.auto or not match or self.bulk or omitted or self.omissions.get(sid):
                raise
        else:
            match = None
        if match:
            # Release the first validator's rule index before the second pass.
            mirror = self.stage / 'mirror.tmp'
            try:
                fetch('https://raw.githubusercontent.com/hagezi/dns-blocklists/main/adblock/' + match[1],
                      mirror, 16777216, {})
                if checksum(mirror) != checksum(path):
                    raise Rejected('turnover: official mirror mismatch')
            finally:
                if mirror.exists():
                    mirror.unlink()
            validate(path, ref, base=base, private=self.private, mirrored=True)
            self.bulk = sid
        if omitted:
            _omit_reviewed(path, omitted)
            print('source', sid, 'isolated new blocks:', len(omitted), flush=True)
        return len(omitted) if omitted else 0

    def isolate_bulk(self, sources):
        if not self.bulk:
            return
        # One large verified rotation per publication. Do not advance validators
        # or timestamps of the other candidates: they remain due next tick.
        for sid in sorted(self.changed - {self.bulk}):
            if sid not in self.snapshot:
                continue
            raw = sources[sid].get('convert') in ('plain', 'exceptions')
            rel = Path('sources') / ('raw' if raw else '') / (sid + '.txt')
            shutil.copyfile(self.live / rel, self.stage / rel)
            self.selected[sid] = self.prior[sid]
            self.changed.remove(sid)
        print('isolated mirror-verified rotation:', self.bulk, flush=True)

    def select(self, sid, spec, hours):
        raw = spec.get('convert') in ('plain', 'exceptions')
        rel = Path('sources') / ('raw' if raw else '') / (sid + '.txt')
        path = self.stage / rel
        ref = self.live / rel
        accepted = self.snapshot.get(sid, {})
        st = self.state.get(sid, {})
        if ref.exists() or accepted.get('sha') or str(rel) in self.manifest:
            if not ref.is_file() or checksum(ref) != accepted.get('sha'):
                raise ValueError('FAILED_NO_LAST_GOOD: ' + sid + ' serving checksum')
            if not raw and self.manifest.get(str(rel)) != accepted['sha']:
                raise ValueError('FAILED_NO_LAST_GOOD: ' + sid + ' revision checksum')
            if spec.get('convert') == 'plain':
                self.verify(Path('sources') / (sid + '.txt'))
            if st.get('sha') != accepted['sha']:
                st = accepted
        else:
            if st.get('status') == 'FAILED_NO_LAST_GOOD' and st.get('backoff_until', 0) > time.time():
                raise ValueError('FAILED_NO_LAST_GOOD in backoff: ' + sid)
            st = st if st.get('status') == 'FAILED_NO_LAST_GOOD' else {}
            ref = None
        if raw and accepted.get('retained_exceptions'):
            st = dict(st, retained_exceptions=accepted['retained_exceptions'])
        self.prior[sid] = st
        now = time.time()
        failed = st.get('fail_count', 0)
        review = self.review.get(sid)
        if review and (not ref or review['from'] != accepted['sha'] or review['url'] != spec['url']):
            raise ValueError('review baseline or URL mismatch: ' + sid)
        if ref and not review and (st.get('backoff_until', 0) > now or (not failed and now - st.get('checked', 0) < hours * 3600 * .9)):
            shutil.copyfile(ref, path)
            self.selected[sid] = dict(st, status='BACKOFF' if failed else 'HEALTHY')
            if failed:
                print('source', sid, 'BACKOFF', st.get('last_error'), flush=True)
            return
        headers = {}
        if st.get('etag'):
            headers['If-None-Match'] = st['etag']
        elif st.get('lm'):
            headers['If-Modified-Since'] = st['lm']
        sha = None
        retained = accepted.get('retained_exceptions', [])
        isolated = st.get('isolated_blocks', 0)
        try:
            limit = 33554432 if raw else 16777216
            if review:
                snapshot = self.review_dir / (sid + '.txt')
                if not snapshot.is_file() or snapshot.stat().st_size > limit:
                    raise ValueError('invalid review input: ' + sid)
                shutil.copyfile(snapshot, path)
                if checksum(path) != review['to']:
                    raise ValueError('review digest mismatch: ' + sid)
                head = {}  # Never reuse a validator for different bytes.
            else:
                head = fetch(spec['url'], path, limit, headers)
            if not raw and head is not None:
                isolated = 0
            if head is None:
                shutil.copyfile(ref, path)
                sha = st['sha']
            else:
                if not raw and self.omissions.get(sid):
                    count = _omit_reviewed(path, set(self.omissions[sid]))
                    if count:
                        print('source', sid, 'omitted reviewed rules:', count, flush=True)
                sha = checksum(path)
                if sha != st.get('sha'):
                    if raw:
                        minimum = 5000 if sid in ('ubof', 'ubop', 'ubob') else 20000
                        if not minimum < path.stat().st_size < 33554432:
                            raise Rejected('raw size guard')
                        exceptions = raw_exceptions(path, self.pattern)
                        if spec.get('convert') == 'exceptions' and not exceptions:
                            raise Rejected('empty exception source')
                        if ref:
                            previous = raw_exceptions(ref, self.pattern)
                            if self.auto and spec.get('convert') == 'plain':
                                # These are exclusions from plain-host extraction,
                                # never @@ rules added to the live allowlist.
                                retained = sorted((previous | set(retained)) - exceptions)
                                if len(previous ^ exceptions) > 10 or len(retained) > 100:
                                    raise Rejected('conversion exception budget')
                            elif exceptions != previous:
                                approvals = Path('config/reviewed-exceptions.json')
                                approved = json.loads(approvals.read_text()) if approvals.exists() else {}
                                if not previous < exceptions or approved.get(sid) != [accepted['sha'], sha]:
                                    raise Rejected('manual review: changed conversion exceptions')
                    else:
                        local = self.agh / 'data/filters' / ('%s.txt' % spec['id'])
                        isolated = self._direct(sid, spec['url'], path, ref, ref or (local if local.exists() else None), review)
                        if isolated:
                            sha = checksum(path)
                    if sha != st.get('sha'):
                        self.changed.add(sid)
        except (Rejected, UnicodeDecodeError, Unavailable) as exc:
            content = not isinstance(exc, Unavailable)
            if content and sha is None and str(exc) in ('unexpected HTML', 'incomplete response'):
                sha = checksum(path)
            self.reject(sid, rel, str(exc), sha, content)
            return
        result = dict(st, checked=now, last_ok=now, sha=sha, fail_count=0, backoff_until=0,
                      status='RECOVERED' if failed else ('UPDATED' if sid in self.changed else 'UNCHANGED'))
        for key in ('last_error', 'event', 'review'):
            result.pop(key, None)
        if raw:
            result['retained_exceptions'] = retained
        elif head is not None:
            result['isolated_blocks'] = isolated
        if head is not None:
            result.update(etag=head.get('etag', ''), lm=head.get('last-modified', ''))
        if sid in self.changed:
            result['last_update'] = now
        self.selected[sid] = result

    def check_converted(self, ids):
        retry = False
        for sid in ids:
            rel = Path('sources') / (sid + '.txt')
            ref = self.live / rel
            try:
                validate(self.stage / rel, ref if ref.exists() else None, converted=True,
                         private=self.private if sid in self.changed else None)
            except Rejected as exc:
                if sid not in self.changed:
                    raise  # cannot attribute a cross-source conversion failure
                self.reject(sid, rel.parent / 'raw' / rel.name, str(exc), self.selected[sid]['sha'], True)
                retry = True
        return retry


def commit_state(mode, stage):
    target = Path('config/fetch-state.json')
    current = json.loads(target.read_text()) if target.exists() else {}
    if mode == 'failures':
        current.update(json.loads((stage / 'failures.json').read_text()))
        result = current
    else:
        result = json.loads((stage / 'fetch-state.json').read_text())
        if mode == 'unchanged':
            # No new revision: keep validators paired with the bytes on disk.
            live = json.loads(Path('filters/serving/fetch-state.json').read_text())
            for sid, record in list(result.items()):
                if sid not in ('cb', 'sem') and record.get('sha') != live.get(sid, {}).get('sha'):
                    if sid in live:
                        prior = current.get(sid, {})
                        if prior.get('sha') != live[sid]['sha']:
                            prior = live[sid]
                        result[sid] = dict(prior, checked=record['checked'])
                    else:
                        del result[sid]
        elif mode == 'confirmed':
            with Path('config/source-history.jsonl').open('a') as history:
                for sid, record in result.items():
                    if record.get('sha') and record['sha'] != current.get(sid, {}).get('sha'):
                        history.write(json.dumps(dict(ts=time.time(), id=sid, sha=record['sha'])) + '\\n')
        else:
            raise ValueError(mode)
    temp = target.with_suffix('.json.new')
    temp.write_text(json.dumps(result, indent=1))
    temp.replace(target)


if __name__ == '__main__':
    commit_state(sys.argv[1], Path(sys.argv[2]))
