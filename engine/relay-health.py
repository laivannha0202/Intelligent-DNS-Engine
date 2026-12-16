#!/usr/bin/python3
"""Relay endpoint health + routing drift check. Read-only: logs, never edits config."""
import json,socket,ssl,subprocess,time,urllib.request,os
import idecfg
os.umask(0o077);os.chdir(idecfg.HOME)
KNOWN=idecfg.RELAY_KNOWN_IPS
if not idecfg.NEXTDNS_ID:
    print('relay module not configured (IDE_NEXTDNS_ID unset); nothing to check');raise SystemExit(0)
RELAYED=['www.youtube.com','m.youtube.com','rr1---sn-npoeenl7.googlevideo.com','youtubei.googleapis.com','youtube.googleapis.com','www.reddit.com','gql-fed.reddit.com']
# Hosts deliberately routed to the DEFAULT upstream because NextDNS did not relay them on 2026-12-15.
DIRECT=['music.youtube.com','tv.youtube.com','studio.youtube.com','accounts.youtube.com','s.youtube.com','i.ytimg.com','yt3.ggpht.com','oauth.reddit.com','gql.reddit.com','i.redd.it','old.reddit.com','styles.redditmedia.com','youtu.be']
def dig(n):
    o=subprocess.run(['dig','+short','+time=3','+tries=1','@'+idecfg.DNS_ADDR,n,'A'],capture_output=True,text=True).stdout.split()
    return [x for x in o if x.replace('.','').isdigit()]
def nextdns(n):
    r=urllib.request.Request('https://dns.nextdns.io/%s?name=%s&type=A'%(idecfg.NEXTDNS_ID,n),headers={'accept':'application/dns-json'})
    d=json.load(urllib.request.urlopen(r,timeout=8));return [a['data'] for a in d.get('Answer',[]) if a['type']==1]
def tls(ip,host):
    t0=time.perf_counter()
    try:
        s=socket.create_connection((ip,443),timeout=4);tc=(time.perf_counter()-t0)*1000
        c=ssl.create_default_context();w=c.wrap_socket(s,server_hostname=host);w.close()
        return {'tcp_ms':round(tc,1),'tls_ms':round((time.perf_counter()-t0)*1000,1),'ok':True}
    except Exception as e:return {'ok':False,'err':str(e)[:60]}
KFILE='config/relay-known.json'
if not KNOWN:   # trust-on-first-use: learn the relay address set once, alert on later changes
    if os.path.exists(KFILE):KNOWN=set(json.load(open(KFILE)))
    else:
        learned=set()
        for n in RELAYED[:3]:
            try:learned|=set(nextdns(n))
            except Exception:pass
        if learned:
            json.dump(sorted(learned),open(KFILE,'w'));KNOWN=learned;print('learned relay address set',len(learned))
st={'ts':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'relay':{},'drift':[],'alerts':[]}
for n in RELAYED:
    ips=dig(n)
    if not ips:st['alerts'].append('no answer '+n);continue
    if KNOWN and not set(ips)<=KNOWN:st['alerts'].append('relay IP set changed for %s: %s'%(n,ips))
    h=tls(ips[0],n);st['relay'][n]={'ip':ips[0],**h}
    if not h['ok']:st['alerts'].append('relay unreachable %s %s'%(n,ips[0]))
for n in DIRECT:
    try:
        if set(nextdns(n))&KNOWN:st['drift'].append(n);st['alerts'].append('DRIFT: %s is now relayed by NextDNS but routed to default'%n)
    except Exception as e:st['alerts'].append('nextdns probe failed %s'%n)
open('logs/relay-health.json','w').write(json.dumps(st,indent=1))
with open('logs/relay-health.log','a') as f:f.write(json.dumps({'ts':st['ts'],'alerts':st['alerts'],'tls_ms':{k:v.get('tls_ms') for k,v in st['relay'].items()}})+'\n')
print('ALERTS:' if st['alerts'] else 'ok',*st['alerts'],sep='\n')
