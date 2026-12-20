"""Stage VULN: inventory of installed Debian and Python packages, matched against Ubuntu and PyPA advisories (OSV snapshots in
data/advisories) with NVD CVSS vectors and the CISA KEV catalogue. The optimized pipeline keeps a pickled advisory index and
caches results by the hash of the package inventory."""
import json, gzip, re, collections, functools, hashlib, os, pickle, subprocess, sys, time, pathlib
def order(c): return -1 if c=='~' else 0 if c=='' else ord(c) if c.isalpha() else ord(c)+256
def vpart(a,b):
    while a or b:
        x=re.match(r'\D*',a).group(); y=re.match(r'\D*',b).group(); a,b=a[len(x):],b[len(y):]
        for i in range(max(len(x),len(y))):
            p=order(x[i:i+1]); q=order(y[i:i+1])
            if p!=q: return -1 if p<q else 1
        x=re.match(r'\d*',a).group(); y=re.match(r'\d*',b).group(); a,b=a[len(x):],b[len(y):]
        if int(x or 0)!=int(y or 0): return -1 if int(x or 0)<int(y or 0) else 1
    return 0
@functools.lru_cache(None)
def vcmp(a,b):
    sp=lambda v:(int(v.split(':',1)[0]) if ':' in v else 0,*( (lambda r:(r.rsplit('-',1)+['0'])[:2])(v.split(':',1)[-1])))
    x,y=sp(a),sp(b)
    if x[0]!=y[0]: return -1 if x[0]<y[0] else 1
    return vpart(x[1],y[1]) or vpart(x[2],y[2])

class DB:
    def __init__(s):
        s.u=collections.defaultdict(list)
        for r,p,c,i,f,pr in json.load(gzip.open(ADV/'ubuntu.json.gz')): s.u[r,p].append((c,i,f,pr))
        s.n={x[0]:x for x in json.load(gzip.open(ADV/'nvd.json.gz'))}; s.kev={v['cveID']:v['dateAdded'] for v in json.load(open(ADV/'kev.json'))['vulnerabilities']}
        s.py=collections.defaultdict(list)
        for n,i,c,vs,w in json.load(gzip.open(ADV/'pypa.json.gz')):
            if not w: s.py[re.sub(r'[-_.]+','-',n)].append((c or i,set(vs)))
    def match(s,rel,pk):
        f={}
        for k,b,src,v in pk:
            if k=='deb':
                for c,i,fx,pr in s.u.get((rel,src),()):
                    if not c.startswith('CVE'): continue
                    if (i=='0' or vcmp(v,i)>=0) and (fx is None or vcmp(v,fx)<0): f.setdefault((c,src),[k,v,fx,pr,[]])[4].append(b)
            else:
                for c,vs in s.py.get(src,()):
                    if v in vs: f.setdefault((c,src),[k,v,None,None,[]])[4].append(b)
        return f
W=dict(AV=dict(N=.85,A=.62,L=.55,P=.2),AC=dict(L=.77,H=.44),UI=dict(N=.85,R=.62),PR=dict(N=(.85,.85),L=(.62,.68),H=(.27,.5)),I=dict(H=.56,L=.22,N=0))
def parse(v): return dict(x.split(':') for x in v.split('/')[1:]) if v else None
def cvss(v):
    """exploitability, impact subscore and base score of a CVSS v3.x vector"""
    m=parse(v); sc=m['S']=='C'; E=8.22*W['AV'][m['AV']]*W['AC'][m['AC']]*W['PR'][m['PR']][sc]*W['UI'][m['UI']]
    iss=1-(1-W['I'][m['C']])*(1-W['I'][m['I']])*(1-W['I'][m['A']]); imp=7.52*(iss-.029)-3.25*(iss-.02)**15 if sc else 6.42*iss
    import math; up=lambda x: math.ceil(round(x*1e5)/1e4)/10
    return E,imp,0.0 if imp<=0 else up(min((1.08 if sc else 1)*(imp+E),10))
ADV = pathlib.Path(__file__).resolve().parents[1] / 'data' / 'advisories'; CDIR = pathlib.Path(os.environ.get('VULN_CACHE', '/work8/cache'))
def inventory(tag):
    cmd = 'cat /etc/os-release; echo @@DPKG@@; cat /var/lib/dpkg/status; echo @@PIP@@; ls -d /usr/lib/python3/dist-packages/*.dist-info /usr/local/lib/python3*/dist-packages/*.dist-info 2>/dev/null'
    out = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'sh', tag, '-c', cmd], capture_output=True, text=True).stdout
    osr, rest = out.split('@@DPKG@@', 1); st, pipl = rest.split('@@PIP@@', 1); pk = []
    rel = dict(re.findall(r'^(\w+)="?([^"\n]*)', osr, re.M)).get('VERSION_ID', '')
    for s in st.split('\n\n'):
        if 'Status: install ok installed' not in s: continue
        g = dict(re.findall(r'^(\w[\w-]*): (.*)$', s, re.M)); src = g.get('Source', g['Package']); m = re.match(r'(\S+)(?: \((.+)\))?', src)
        pk.append(('deb', g['Package'], m[1], m[2] or g['Version']))
    for l in pipl.split():
        n = os.path.basename(l)[:-10]; name, ver = n.rsplit('-', 1); pk.append(('py', name, re.sub(r'[-_.]+', '-', name.lower()), ver))
    return rel, pk, hashlib.sha256(out.encode()).hexdigest()
def load_db(fast):
    pk = CDIR / 'advdb.pickle'
    if fast and pk.exists(): return pickle.load(open(pk, 'rb'))
    db = DB()
    if fast: CDIR.mkdir(parents=True, exist_ok=True); pickle.dump(db, open(pk, 'wb'))
    return db
def scan(tag, fast=False):
    t0 = time.time(); rel, pk, h = inventory(tag); t_inv = time.time() - t0; rc = CDIR / 'vuln-results.json'
    cache = json.load(open(rc)) if fast and rc.exists() else {}
    if h in cache: r = cache[h]; r.update(tag=tag, cached=True, seconds=time.time() - t0, inventory_seconds=t_inv); return r
    db = load_db(fast); f = db.match(rel, pk); F = []
    for (c, src), x in f.items():
        n = db.n.get(c); vec = n[3] if n else None; kev = c in db.kev
        F.append(dict(cve=c, package=src, installed=x[1], fixed=x[2], cvss=cvss(vec)[2] if vec else None, kev=kev))
    crit = [x for x in F if x['fixed'] and (x['kev'] or (x['cvss'] or 0) >= 9.0)]
    r = dict(tag=tag, release=rel, packages=len(pk), n_findings=len(F), n_fixable=sum(1 for x in F if x['fixed']), blocking=[x['cve'] for x in crit][:50], block=bool(crit), cached=False)
    if fast: cache[h] = dict(r); json.dump(cache, open(rc, 'w'))
    r.update(seconds=time.time() - t0, inventory_seconds=t_inv); return r
if __name__ == '__main__':
    r = scan(sys.argv[1], len(sys.argv) > 2 and sys.argv[2] == 'fast'); json.dump(r, open('vuln.json', 'w'), indent=1)
    print(json.dumps({k: r[k] for k in r if k != 'blocking'}), len(r['blocking']))
