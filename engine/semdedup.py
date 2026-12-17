#!/usr/bin/python3
"""Semantic rule reducer for AdGuard-syntax DNS filter lists.

Removes ONLY rules whose effect is provably contained in another rule that is kept:
  * exact duplicates after canonicalisation (case, trailing dot, IDN->punycode, whitespace)
  * plain `||child.example.com^` when a plain, unmodified ancestor `||example.com^` is kept
  * hosts-format `0.0.0.0 host` when `||host^` or a plain ancestor is kept (adblock rules are a superset: they match host + subdomains)
  * wildcard `||a*.example.com^` (tail begins at a label boundary) when `||example.com^` or an ancestor is kept
Never touched: exceptions (@@), rules with modifiers ($...), regex, cosmetic/unsupported, anything whose domain is the target of
a $badfilter rule. Exception interplay is not special-cased: an exception matches the same names whichever block rule matched, and the
differential gate (semantic-gate.py) proves identical filtering decisions through the real AdGuard Home engine.
Regex rules: only exact duplicates are removed. Every removal is logged with the covering rule.
Usage: semdedup.py OUT_DIR file1.txt [file2.txt ...]   (output keeps file names, order and group membership)"""
import csv,json,re,sys
from pathlib import Path

PLAIN=re.compile(r'^\|\|([^\s/$*|^]+)\^$')
HOSTS=re.compile(r'^(0\.0\.0\.0|127\.0\.0\.1|::1?)\s+(\S+)$')
WILD=re.compile(r'^\|\|([^\s/$|^]*\*[^\s/$|^]*)\^$')
EXC_HOST=re.compile(r'^@@\|\|([^\s/$*|^]+)\^')
BADF=re.compile(r'^(?:@@)?\|\|([^\s/$*|^]+)\^?.*\$.*\bbadfilter\b')

def norm_domain(d):
    d=d.strip().lower().rstrip('.')
    if not d.isascii():
        try:d=d.encode('idna').decode('ascii')
        except UnicodeError:return None
    return d

def ancestors(d):
    p=d.split('.')
    return ['.'.join(p[i:]) for i in range(1,len(p)-1)]       # proper ancestors, never a bare TLD

def canonical(line):
    s=line.strip()
    if not s:return None,None
    m=PLAIN.match(s)
    if m:
        d=norm_domain(m[1]);return ('P',d),'||%s^'%d if d else s
    m=HOSTS.match(s)
    if m:
        d=norm_domain(m[2]);ip=m[1]
        return ('H',ip,d),'%s %s'%(ip,d) if d else s
    return ('R',s),s

def _lines(path):
    """Stream a rule file line by line (no whole-file copy in RAM). Source files are ASCII rule lines, so '\n' framing equals str.splitlines()."""
    with open(path,encoding='utf-8',newline='') as f:
        for l in f:
            yield l.rstrip('\n').rstrip('\r') if l.endswith(('\n','\r')) else l

def run(files,out):
    """Streaming implementation: the input files are read three times instead of being held as lists; kept rules and removal logs are
    written as they are decided; domain strings shared between the index sets are interned, so peak memory is roughly one copy of the
    plain-domain index instead of several. Output is byte-identical to the previous list-based implementation (tests/test_semdedup.py)."""
    intern=sys.intern
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    # pass 1: facts
    badf=set();excd=set()
    for path in files:
        for l in _lines(path):
            t=l.strip()
            m=BADF.match(t)
            if m:
                d=norm_domain(m[1])
                if d:badf.add(intern(d))
            m=EXC_HOST.match(t)
            if m:
                d=norm_domain(m[1])
                if d:excd.add(intern(d))
    plain=set()
    for path in files:
        for l in _lines(path):
            k,_=canonical(l)
            if k and k[0]=='P' and k[1] and k[1] not in badf:plain.add(intern(k[1]))
    def cover(d):
        """Return a kept plain ancestor-or-self covering d, else None."""
        if d in plain:return d
        for a in ancestors(d):
            if a in plain:return a
        return None
    stats={'exact_duplicate':0,'canonicalized':0,'subdomain_of_plain_parent':0,'hosts_covered_by_adblock_rule':0,'wildcard_covered_by_plain_parent':0}
    # topmost cover for chains: a rule is removable only if a *top-level kept* plain rule covers it; compute roots first
    roots={d for d in plain if not any(a in plain for a in ancestors(d))}
    seenP=set();seenH=set();seenR=set()                       # one set per rule kind instead of tuple keys
    n_removed=n_in=n_kept=0
    with (out/'SEMANTIC_REMOVED.csv').open('w',newline='',encoding='utf-8') as cf,(out/'SEMANTIC_REMOVED.txt').open('w',encoding='utf-8',newline='') as tf:
        w=csv.writer(cf);w.writerow(['file','rule','reason','covered_by'])
        def drop(name,rule,reason,by):
            nonlocal n_removed
            n_removed+=1;w.writerow([name,rule,reason,by]);tf.write(rule+'\n')
        for path in files:
            name=Path(path).name
            with (out/name).open('w',encoding='utf-8',newline='') as of:
                def keep(x):
                    nonlocal n_kept
                    n_kept+=1;of.write(x+'\n')
                for l in _lines(path):
                    n_in+=1
                    k,c=canonical(l)
                    if k is None:keep(l);continue
                    if c!=l.strip() and k[0] in 'PH':stats['canonicalized']+=1
                    if k[0]=='P':key=k[1];seen=seenP
                    elif k[0]=='H':key=(k[1],k[2]);seen=seenH
                    else:key=k[1];seen=seenR
                    if key in seen:
                        stats['exact_duplicate']+=1;drop(name,l.strip(),'exact_duplicate','same canonical rule');continue
                    seen.add(intern(key) if isinstance(key,str) else key)
                    if k[0]=='P' and k[1]:
                        d=k[1]
                        if d in badf:keep(c);continue
                        anc=next((a for a in ancestors(d) if a in roots),None)
                        if anc and d not in roots and anc not in badf:
                            stats['subdomain_of_plain_parent']+=1;drop(name,c,'subdomain_of_plain_parent','||%s^'%anc);continue
                        keep(c);continue
                    if k[0]=='H' and k[2]:
                        d=k[2]
                        if k[1]=='0.0.0.0' and d not in badf:       # other sink IPs (127.0.0.1, ::) answer differently from an adblock rule: never merged
                            cv=cover(d)
                            if cv:
                                stats['hosts_covered_by_adblock_rule']+=1;drop(name,c,'hosts_covered_by_adblock_rule','||%s^'%cv);continue
                        keep(c);continue
                    m=WILD.match(l.strip())
                    if m:
                        tail=m[1].split('*')[-1]
                        if tail.startswith('.') and len(tail)>3:
                            t=norm_domain(tail[1:])
                            if t and t not in badf and cover(t):
                                stats['wildcard_covered_by_plain_parent']+=1;drop(name,l.strip(),'wildcard_covered_by_plain_parent','||%s^'%cover(t));continue
                    keep(l.strip() if k[0]=='R' else c)
    stats.update(input_lines=n_in,output_lines=n_kept,removed=n_removed,badfilter_domains=len(badf),exception_hosts=len(excd))
    (out/'SEMANTIC_STATS.json').write_text(json.dumps(stats,indent=1))
    return stats

if __name__=='__main__':
    print(json.dumps(run(sys.argv[2:],sys.argv[1]),indent=1))
