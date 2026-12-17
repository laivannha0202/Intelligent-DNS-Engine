#!/usr/bin/python3
import contextlib,os,sys,time,json,tempfile,subprocess as sp,shutil,statistics,socket,struct,urllib.request,urllib.parse,random,csv,math
from pathlib import Path
import yaml
import idecfg
root=Path(idecfg.HOME);os.chdir(root);os.umask(0o077)
prod=Path(idecfg.AGH);binary=prod/'AdGuardHome'
valid=Path('config/valid.txt').read_text().split()
ads=['pagead2.googlesyndication.com','googleads.g.doubleclick.net','ads.mopub.com','ads.applovin.com','ads.unityads.com','app-measurement.com','ads.inmobi.com','ads.yahoo.com']
class Deferred(RuntimeError):
 """Not enough free memory to run a staging instance safely. This is a DEFERRAL (exit 75, retried at the next timer tick; nothing is published), not a failure."""
def _hook(t,v,tb):
 if issubclass(t,Deferred):print('DEFERRED (low memory):',v,file=sys.stderr,flush=True);os._exit(75)
 sys.__excepthook__(t,v,tb)
sys.excepthook=_hook
def memory():return int(next(l.split()[1] for l in open('/proc/meminfo') if l.startswith('MemAvailable:')))//1024
def api(path):
 with urllib.request.urlopen('http://127.0.0.1:18391/control/'+path,timeout=4) as r:return json.load(r)
@contextlib.contextmanager
def server(lists=(),mb=4,ecs=False,mode='load_balance',target=None,minimum=0,optimistic=True,upstreams=None,fallback=None):
 if memory()<300:raise Deferred('RAM guard: MemAvailable %d MiB < 300 MiB before starting a staging instance'%memory())
 with tempfile.TemporaryDirectory(dir=root/'filters') as td:
  w=Path(td);d=w/'data/filters';d.mkdir(parents=True);c=yaml.safe_load((prod/'AdGuardHome.yaml').read_text());c['users']=[];c['clients']['persistent']=[];c['http']['address']='127.0.0.1:18391';c['tls']={'enabled':False};c['http']['pprof']={'enabled':bool(os.environ.get('STAGE_PPROF')),'port':16060};c['dhcp']['enabled']=False;c['statistics']['enabled']=False;c['querylog'].update(enabled=not lists,file_enabled=False,dir_path='');c['log']['file']='';c['filtering'].update(filters_update_interval=0,safebrowsing_enabled=False,parental_enabled=False,safe_fs_patterns=[str(w/'*')]);c['filters']=[];c['whitelist_filters']=[];c['user_rules']=[]
  dns=c['dns'];dns.update(bind_hosts=['127.0.0.1'],port=15392,cache_size=mb*1048576,upstream_mode=mode,ratelimit=0);dns['edns_client_subnet']['enabled']=ecs
  dns.update(cache_ttl_min=minimum,cache_optimistic=optimistic)
  if upstreams is not None:dns.update(upstream_dns=upstreams,fallback_dns=fallback or [])
  if target:
   dns.update(upstream_dns=[target],fallback_dns=[],cache_enabled=False,use_http3_upstreams=target.startswith('h3://'))
  if lists:
   dns.update(upstream_dns=['127.0.0.1:15393'],fallback_dns=[],bootstrap_dns=['127.0.0.1:15393'])
  for i,path in enumerate(lists,1):
   dest=d/(str(i)+'.txt');shutil.copyfile(path,dest);source=w/('source%d.txt'%i);shutil.copyfile(path,source);c['filters'].append(dict(id=i,url=str(source),enabled=True,name=str(i)))
  cfg=w/'AdGuardHome.yaml';cfg.write_text(yaml.safe_dump(c,sort_keys=False));args=[str(binary),'-w',td,'-c',str(cfg),'--no-check-update'];
  with (w/'run.log').open('w') as log:
   sp.run(args+['--check-config'],stdout=log,stderr=log,check=True,timeout=10)
   start=time.monotonic();p=sp.Popen(args,cwd=td,stdout=log,stderr=log,env=dict(os.environ,GOMAXPROCS='1',GOMEMLIMIT=os.environ.get("STAGE_GOMEMLIMIT","155MiB"),GOGC=os.environ.get("STAGE_GOGC","25")))   # GOGC 25: ~35 MiB lower peak while loading ~600k rules (lab 174 -> 138 MiB HWM), +0.3 s
   try:
    while time.monotonic()-start<45:
     if memory()<170:raise Deferred('RAM guard: MemAvailable %d MiB < 170 MiB while a staging instance was starting'%memory())
     if p.poll() is not None:raise RuntimeError('staging process exited early')
     try:
      if api('status')['running']:break
     except OSError:pass
     time.sleep(.06)
    else:raise TimeoutError('startup')
    if lists:
     status=api('filtering/status');counts=[f.get('rules_count',0) for f in status['filters']];print('loaded',counts,flush=True)
     if len(counts)!=len(lists) or not all(counts):raise ValueError('filter load')
    yield p,round(time.monotonic()-start,3)
   finally:
    if p.poll() is None:p.terminate()
    try:p.wait(5)
    except sp.TimeoutExpired:p.kill();p.wait()
def rss(p):return int(next(l.split()[1] for l in open('/proc/%d/status'%p.pid) if l.startswith('VmHWM:')))//1024
def query(host,port=15392,addr='127.0.0.1',qt=1):
 ident=os.urandom(2);q=ident+bytes.fromhex('01000001000000000000')+b''.join(bytes([len(x)])+x.encode() for x in host.split('.'))+struct.pack('!BHH',0,qt,1)
 with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
  s.settimeout(4);s.connect((addr,port));t=time.perf_counter();s.send(q)
  try:a=s.recv(4096)
  except socket.timeout:return (4000,-1,0)
  if a[:2]!=ident or len(a)<12:raise ValueError('packet')
  return (round((time.perf_counter()-t)*1000,3),a[3]&15,int.from_bytes(a[6:8],'big'))
def summary(values):
 v=sorted(values);return [round(statistics.mean(v),3),statistics.median(v),v[math.ceil(.95*len(v))-1],v[math.ceil(.99*len(v))-1]]
def cache():
 hosts=['www.google.com','www.youtube.com','www.facebook.com','vnexpress.net','shopee.vn','zalo.me','www.apple.com','www.microsoft.com']
 with open('reports/CACHE.csv','w') as f:
  out=csv.writer(f);out.writerow('MiB ECS mode round avg median p95 p99 fail cached HWM_MiB'.split())
  for size,ecs,mode in [(n,False,'load_balance') for n in (4,16,32,64,128)]+[(128,True,'load_balance'),(128,False,'parallel'),(128,False,'fastest_addr')]:
   with server(mb=size,ecs=ecs,mode=mode) as (p,_):
    for i in range(2):
     samples=[]
     for h in hosts:
      samples.append(query(h));time.sleep(.22 if not i else .06)
     data=api('querylog?limit=8')['data'];row=[size,ecs,mode,i,*summary([s[0] for s in samples]),sum(r!=0 or not n for _,r,n in samples),sum(bool(x.get('cached')) for x in data),rss(p)];print(*row,flush=True);out.writerow(row);f.flush()
if __name__=='__main__':cache()
