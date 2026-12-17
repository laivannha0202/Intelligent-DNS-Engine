from pathlib import Path
import sys,re,json,yaml,os
import idecfg
os.chdir(idecfg.HOME);os.umask(0o077)
c=yaml.safe_load(open(idecfg.AGH+'/AdGuardHome.yaml'));f=c['filters']
if len(f)!=1 or not f[0]['enabled'] or f[0]['id']!=1900000001 or f[0]['url']!=idecfg.AGH+'/userfilters/validated.txt' or c['filtering']['filters_update_interval']!=1 or c['whitelist_filters'] or c['user_rules']:raise ValueError('review production drift')
folder=Path(sys.argv[1]);live=Path('filters/serving/master.txt')
sys.path.insert(0,str(Path(__file__).resolve().parent));import pubdiff
n_old,n_new,dup,added,removed=pubdiff.diff(live,folder/'master.txt',folder)   # bounded memory: sorted streams instead of two sets
print('lines',n_old,n_new,'delta',len(added),len(removed),flush=True)
if dup or not n_new or len(added)+len(removed)>n_old*.15:raise ValueError('volume/duplicates')
# Unsupported changes, including exception removals, require manual approval.
pat=re.compile(r'(?:(?:\|\|(?:[A-Za-z0-9_-]{1,63}\.)+[a-zA-Z0-9-]{2,63}\^)|(?:0\.0\.0\.0\s+(?:[A-Za-z0-9_-]{1,63}\.)+[a-zA-Z0-9-]{2,63}))')
allowed=set(open(folder/'semantic/SEMANTIC_REMOVED.txt').read().splitlines()) if (folder/'semantic/SEMANTIC_REMOVED.txt').exists() else set()
if any(not pat.fullmatch(line) or len(line)>270 for line in added|(removed-allowed)):raise ValueError('review syntax changes')
for line in added:
 h=line[2:-1] if line.startswith('||') else line.split()[1]
 if h.lower() in {'co.uk','com.vn','com.au','co.jp','github.io','appspot.com','cloudfront.net','amazonaws.com','azurewebsites.net','pages.dev','googleapis.com','workers.dev'}:raise ValueError('shared suffix')
# The updater cgroup also pays for the file cache. These private build outputs
# are cold until checksumming; keep the two Master inputs hot for the DNS gate.
if hasattr(os, 'posix_fadvise') and hasattr(os, 'POSIX_FADV_DONTNEED'):
 for subdir in ('sources/raw','sources','A','B','C','semantic/pre','semantic/post'):
  for path in (folder/subdir).glob('*.txt'):
   with path.open('rb') as built:
    os.fdatasync(built.fileno())
    os.posix_fadvise(built.fileno(),0,0,os.POSIX_FADV_DONTNEED)
