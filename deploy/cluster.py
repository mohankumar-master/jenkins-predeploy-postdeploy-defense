"""Stages LOAD and DEPLOY. load(): import the approved image into the container runtime of every worker, one node after another or in
parallel. deploy(): run the service as an active primary on one worker and, with standby=True, as a warm standby on a second worker that
replicates the primary's order log continuously. Services: 'shop' (NodePort 30080, active pod only) and 'shop-primary' (replication)."""
import io, json, subprocess, sys, tarfile, time, threading, urllib.request
NS = 'dfn'; NODES = ('node-a', 'node-b', 'node-c'); K = ['k3s', 'kubectl', '-n', NS]
def kc(*a, inp=None): return subprocess.run(K + list(a), input=inp, capture_output=True, text=True)
SOCK = '/run/docker/containerd/containerd.sock'
def _import(n, data, err):
    r = subprocess.run(['docker', 'exec', '-i', n, 'k3s', 'ctr', '-n', 'k8s.io', 'images', 'import', '-'], input=data, capture_output=True)
    if r.returncode: err.append((n, r.stderr[-200:]))
def delta(archive, node):
    """OCI archive without the blobs that the node's content store already holds (content-addressed delta)"""
    have = set(subprocess.run(['docker', 'exec', node, 'k3s', 'ctr', '-n', 'k8s.io', 'content', 'ls', '-q'], capture_output=True, text=True).stdout.split())
    src = tarfile.open(fileobj=io.BytesIO(archive)); buf = io.BytesIO(); out = tarfile.open(fileobj=buf, mode='w')
    for m in src:
        if m.isfile() and m.name.startswith('blobs/sha256/') and 'sha256:' + m.name.rsplit('/', 1)[1] in have: continue
        out.addfile(m, src.extractfile(m) if m.isfile() else None)
    out.close(); return buf.getvalue()
def load(tag, mode='optimized'):
    """baseline: docker save, full archive imported node after node; optimized: containerd export, per-node delta, imported in parallel"""
    t0 = time.time(); err = []; sent = {}; fb = []
    if mode == 'baseline':
        arc = subprocess.run(['docker', 'save', tag], capture_output=True, check=True).stdout; ts = time.time() - t0
        for n in NODES: _import(n, arc, err); sent[n] = len(arc)
    else:
        arc = subprocess.run(['ctr', '-a', SOCK, '-n', 'moby', 'images', 'export', '--platform', 'linux/amd64', '-', f'docker.io/{tag}'], capture_output=True, check=True).stdout; ts = time.time() - t0
        def one(n):
            d = delta(arc, n); sent[n] = len(d); e = []; _import(n, d, e)
            if e: sent[n] = len(arc); fb.append(n); _import(n, arc, err)      # fallback: full archive
        th = [threading.Thread(target=one, args=(n,)) for n in NODES]; [x.start() for x in th]; [x.join() for x in th]
    if err: sys.exit(f'load failed: {err}')
    return dict(load_s=time.time() - t0, export_s=ts, image_bytes=len(arc), sent_bytes=sent, fallback=fb)
def dep(tag, node, role, active):
    slot = node[-1]
    pod = dict(nodeSelector={'kubernetes.io/hostname': node}, terminationGracePeriodSeconds=1,
               securityContext=dict(sysctls=[dict(name='net.ipv4.tcp_syncookies', value='1')]),
               containers=[dict(name='shop', image=f'docker.io/{tag}', imagePullPolicy='Never',
                                env=[dict(name='ROLE', value=role), dict(name='NODE', valueFrom=dict(fieldRef=dict(fieldPath='spec.nodeName')))],
                                ports=[dict(containerPort=8080), dict(containerPort=9090)], readinessProbe=dict(httpGet=dict(path='/ready', port=8080), periodSeconds=1, failureThreshold=1),
                                resources=dict(requests=dict(cpu='100m', memory='64Mi'), limits=dict(cpu='500m', memory='256Mi')))])
    return dict(apiVersion='apps/v1', kind='Deployment', metadata=dict(name=f'shop-{slot}', labels=dict(app='shop')),
                spec=dict(replicas=1, selector=dict(matchLabels=dict(app='shop', slot=slot)),
                          template=dict(metadata=dict(labels=dict(app='shop', slot=slot, active='true' if active else 'false')), spec=pod)))
def services():
    sel = dict(app='shop', active='true')
    return [dict(apiVersion='v1', kind='Service', metadata=dict(name='shop'), spec=dict(type='NodePort', externalTrafficPolicy='Local', selector=sel, ports=[dict(port=80, targetPort=8080, nodePort=30080)])),
            dict(apiVersion='v1', kind='Service', metadata=dict(name='shop-primary'), spec=dict(selector=sel, ports=[dict(port=9090, targetPort=9090)]))]
def apply(objs): return kc('apply', '-f', '-', inp=json.dumps(dict(apiVersion='v1', kind='List', items=objs)))
def reset():
    kc('delete', 'networkpolicy', '--all'); kc('delete', 'deployment', '-l', 'app=shop', '--wait=true')
    for n in NODES: subprocess.run(['k3s', 'kubectl', 'uncordon', n], capture_output=True)
def ensure(tag):
    """re-import the image on workers whose runtime no longer holds it (kubelet image garbage collection removes unused images)"""
    miss = [n for n in NODES if f'docker.io/{tag}' not in subprocess.run(['docker', 'exec', n, 'k3s', 'ctr', '-n', 'k8s.io', 'images', 'ls', '-q'], capture_output=True, text=True).stdout.split()]
    if miss: load(tag, 'optimized')
    return miss
def deploy(tag, primary='node-a', standby='node-b', check=False):
    if check: ensure(tag)
    t0 = time.time(); reset(); objs = [dep(tag, primary, 'primary', True)] + ([dep(tag, standby, 'standby', False)] if standby else []) + services()
    r = apply(objs)
    if r.returncode: sys.exit('apply failed: ' + r.stderr[-300:])
    for d in [primary] + ([standby] if standby else []):
        r = kc('rollout', 'status', f'deployment/shop-{d[-1]}', '--timeout=120s')
        if r.returncode and ensure(tag):                              # the image was garbage-collected meanwhile: re-import and wait again
            r = kc('rollout', 'status', f'deployment/shop-{d[-1]}', '--timeout=120s')
        if r.returncode: sys.exit('rollout failed: ' + r.stderr[-300:])
    return time.time() - t0
def pods():
    """pods by slot; a pod that is being deleted never shadows a live pod of the same slot"""
    L = sorted(json.loads(kc('get', 'pods', '-l', 'app=shop', '-o', 'json').stdout)['items'], key=lambda p: 'deletionTimestamp' not in p['metadata'])
    return {p['metadata']['labels']['slot']: dict(name=p['metadata']['name'], ip=p['status'].get('podIP'), node=p['spec']['nodeName'], active=p['metadata']['labels'].get('active'),
            ready=all(c.get('ready') for c in p['status'].get('containerStatuses', [])), deleting='deletionTimestamp' in p['metadata'])
            for p in L}
def cip(name='shop'): return json.loads(kc('get', 'svc', name, '-o', 'json').stdout)['spec']['clusterIP']
def smoke():
    u = f'http://{cip()}'; t0 = time.time()
    for _ in range(60):
        try: urllib.request.urlopen(u + '/health', timeout=2).read(); break
        except Exception: time.sleep(0.5)
    urllib.request.urlopen(urllib.request.Request(u + '/order', b'{"item":"smoke","qty":1}', method='POST', headers={'Content-Type': 'application/json'}), timeout=5).read()
    if not json.loads(urllib.request.urlopen(u + '/verify', timeout=5).read()).get('ok'): sys.exit('smoke: log verification failed')
    return time.time() - t0
if __name__ == '__main__':
    tag, mode = sys.argv[1], sys.argv[2]                         # mode: baseline | optimized
    L = load(tag, mode); td = deploy(tag, standby='node-b' if mode == 'optimized' else None); ts = smoke()
    out = dict(tag=tag, mode=mode, **L, deploy_s=td, smoke_s=ts); json.dump(out, open('deploy.json', 'w')); print(json.dumps(out))
