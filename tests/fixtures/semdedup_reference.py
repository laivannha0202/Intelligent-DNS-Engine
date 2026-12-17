# Frozen copy of engine/semdedup.py as shipped in v1.0.0-rc.5 (list-based). Used only as the reference oracle in tests/test_semdedup_stream.py.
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

def run(files,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    texts=[Path(f).read_text(encoding='utf-8').splitlines() for f in files]
    # pass 1: facts
    badf=set();excd=set()
    for lines in texts:
        for l in lines:
            m=BADF.match(l.strip())
            if m:
                d=norm_domain(m[1])
                if d:badf.add(d)
            m=EXC_HOST.match(l.strip())
            if m:
                d=norm_domain(m[1])
                if d:excd.add(d)
    exc_cover=set()                                           # every ancestor-or-self of an exception host
    for e in excd:
        exc_cover.add(e);exc_cover.update(ancestors(e))
    plain=set()
    for lines in texts:
        for l in lines:
            k,_=canonical(l)
            if k and k[0]=='P' and k[1] and k[1] not in badf:plain.add(k[1])
    def cover(d):
        """Return a kept plain ancestor-or-self covering d, else None."""
        if d in plain:return d
        for a in ancestors(d):
            if a in plain:return a
        return None
    removed=[];kept_files=[];seen=set();stats={'exact_duplicate':0,'canonicalized':0,'subdomain_of_plain_parent':0,'hosts_covered_by_adblock_rule':0,'wildcard_covered_by_plain_parent':0}
    # topmost cover for chains: a rule is removable only if a *top-level kept* plain rule covers it; compute roots first
    roots={d for d in plain if not any(a in plain for a in ancestors(d))}
    for path,lines in zip(files,texts):
        keep=[]
        for l in lines:
            k,c=canonical(l)
            if k is None:keep.append(l);continue
            if c!=l.strip() and k[0] in 'PH':stats['canonicalized']+=1
            if k in seen:
                stats['exact_duplicate']+=1;removed.append((Path(path).name,l.strip(),'exact_duplicate','same canonical rule'));continue
            seen.add(k)
            if k[0]=='P' and k[1]:
                d=k[1]
                if d in badf:keep.append(c);continue
                anc=next((a for a in ancestors(d) if a in roots),None)
                if anc and d not in roots and anc not in badf:
                    stats['subdomain_of_plain_parent']+=1;removed.append((Path(path).name,c,'subdomain_of_plain_parent','||%s^'%anc));continue
                keep.append(c);continue
            if k[0]=='H' and k[2]:
                d=k[2]
                if k[1]=='0.0.0.0' and d not in badf:       # other sink IPs (127.0.0.1, ::) answer differently from an adblock rule: never merged
                    cv=cover(d)
                    if cv:
                        stats['hosts_covered_by_adblock_rule']+=1;removed.append((Path(path).name,c,'hosts_covered_by_adblock_rule','||%s^'%cv));continue
                keep.append(c);continue
            m=WILD.match(l.strip())
            if m:
                tail=m[1].split('*')[-1]
                if tail.startswith('.') and len(tail)>3:
                    t=norm_domain(tail[1:])
                    if t and t not in badf and cover(t):
                        stats['wildcard_covered_by_plain_parent']+=1;removed.append((Path(path).name,l.strip(),'wildcard_covered_by_plain_parent','||%s^'%cover(t)));continue
            keep.append(l.strip() if k[0]=='R' else c)
        (out/Path(path).name).write_text(''.join(x+'\n' for x in keep),encoding='utf-8');kept_files.append(len(keep))
    with (out/'SEMANTIC_REMOVED.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(['file','rule','reason','covered_by']);w.writerows(removed)
    (out/'SEMANTIC_REMOVED.txt').write_text(''.join(r[1]+'\n' for r in removed),encoding='utf-8')
    stats.update(input_lines=sum(len(t) for t in texts),output_lines=sum(kept_files),removed=len(removed),badfilter_domains=len(badf),exception_hosts=len(excd))
    (out/'SEMANTIC_STATS.json').write_text(json.dumps(stats,indent=1))
    return stats

if __name__=='__main__':
    print(json.dumps(run(sys.argv[2:],sys.argv[1]),indent=1))
