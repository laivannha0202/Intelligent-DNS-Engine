"""Public Suffix List helper (registrable domain).  Uses config/psl.dat when present (downloaded by the installer, MPL-2.0 data, not redistributed);
falls back to a conservative heuristic for common ccTLD second-level suffixes.  Stdlib only."""
import os

_RULES = None
_FALLBACK = {'co', 'com', 'net', 'org', 'gov', 'edu', 'ac'}


def _load(path):
    exact, wild, exc = set(), set(), set()
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('//'):
                    continue
                line = line.split()[0]
                if line.startswith('!'):
                    exc.add(line[1:])
                elif line.startswith('*.'):
                    wild.add(line[2:])
                else:
                    exact.add(line)
    except OSError:
        return None
    return exact, wild, exc


def load(path):
    global _RULES
    _RULES = _load(path)
    return _RULES is not None


def registrable(domain):
    """Return eTLD+1 of domain (ASCII/punycode, lowercase) or the domain itself if it is a public suffix."""
    d = domain.strip('.').lower()
    labels = d.split('.')
    if len(labels) < 2:
        return d
    if _RULES is None:
        if len(labels) > 2 and labels[-2] in _FALLBACK and len(labels[-1]) == 2:
            return '.'.join(labels[-3:])
        return '.'.join(labels[-2:])
    exact, wild, exc = _RULES
    n = len(labels)
    suffix_len = 1                                   # the implicit '*' rule
    for i in range(n):
        cand = '.'.join(labels[i:])
        if cand in exc:
            suffix_len = n - i - 1
            break
        if cand in exact:
            suffix_len = max(suffix_len, n - i)
        parent = '.'.join(labels[i + 1:])
        if parent and parent in wild and (n - i) > suffix_len:
            suffix_len = n - i
    if suffix_len >= n:
        return d
    return '.'.join(labels[-(suffix_len + 1):])
