"""Post-deployment responses.
isolate: Kubernetes NetworkPolicy on the active pod. When one source dominates the connection-tracking table of the hosting node, only that
source is excluded (attacker-scoped policy); when the sources are spoofed or spread, ingress is restricted to the cluster and known clients.
migrate(warm): fence the primary, promote the standby after a final delta of the replicated log, switch the service label, verify, then
recreate a standby on the remaining worker. migrate(cold): fence the primary, export its log, start a new pod on another worker, import, switch."""
import collections, json, os, subprocess, sys, threading, time, urllib.request, urllib.error, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'deploy'))
import cluster as C
ACTION = {'httpflood': 'isolate', 'slowloris': 'isolate', 'portscan': 'isolate', 'synflood': 'isolate', 'miner': 'migrate', 'beacon': 'migrate'}
ALLOW = ['172.17.0.1/32', '10.42.0.0/16', '192.0.2.0/24']
def npid(n): return subprocess.run(['docker', 'inspect', '-f', '{{.State.Pid}}', n], capture_output=True, text=True).stdout.strip()
def offenders(node, podip):
    c = collections.Counter()
    out = subprocess.run(['nsenter', '-t', npid(node), '-n', 'conntrack', '-L', '-p', 'tcp'], capture_output=True, text=True).stdout
    for l in out.splitlines():
        if 'TIME_WAIT' in l or 'CLOSE' in l: continue
        f = {}
        for x in l.split():
            if '=' in x:
                k, v = x.split('=', 1)
                if k in ('src', 'dst', 'dport') and k not in f: f[k] = v
        if (f.get('dport') == '30080' or f.get('dst') == podip) and not f['src'].startswith('10.42.'): c[f['src']] += 1
    return c
def post(url, timeout=2.0):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, b'', method='POST'), timeout=timeout).read())
def isolate(node, podip, **_):
    c = offenders(node, podip); tot = sum(c.values()); top = c.most_common(3)
    if tot and top[0][1] >= 20 and top[0][1] / tot >= 0.5:
        bad = [s for s, n in top if n / tot >= 0.2]; scope = 'attacker'
        rule = [{'from': [{'ipBlock': {'cidr': '0.0.0.0/0', 'except': [f'{s}/32' for s in bad]}}]}]
    else:
        bad = []; scope = 'lockdown'; rule = [{'from': [{'ipBlock': {'cidr': x}} for x in ALLOW]}]
    np_ = dict(apiVersion='networking.k8s.io/v1', kind='NetworkPolicy', metadata=dict(name='pd-isolate'),
               spec=dict(podSelector=dict(matchLabels=dict(app='shop')), policyTypes=['Ingress'], ingress=rule))
    r = C.kc('apply', '-f', '-', inp=json.dumps(np_))
    p = subprocess.run(['pgrep', '-f', 'gunicorn.*shop:app'], capture_output=True, text=True).stdout.split(); closed = 0
    for s in bad:                                                  # close established sockets of the excluded sources in the pod
        for pid in p:
            if podip + '/' in subprocess.run(['nsenter', '-t', pid, '-n', 'ip', '-4', '-o', 'addr'], capture_output=True, text=True).stdout:
                closed += subprocess.run(['nsenter', '-t', pid, '-n', 'ss', '-Htn', 'dst', s], capture_output=True, text=True).stdout.count('\n')
                subprocess.run(['nsenter', '-t', pid, '-n', 'ss', '-K', '-tn', 'dst', s], capture_output=True); break
    return dict(action='isolate', scope=scope, excluded=bad, flows=tot, sockets_closed=closed, ok=r.returncode == 0)
def wait_serving(node, limit=20):
    u = f'http://{C.cip()}/stats'; t0 = time.time()
    while time.time() - t0 < limit:
        try:
            s = json.loads(urllib.request.urlopen(u, timeout=0.5).read())
            if s['node'] == node and s['active']: return time.time()
        except Exception: pass
        time.sleep(0.02)
def reprotect(tag, nodes_in_use):
    spare = [n for n in C.NODES if n not in nodes_in_use][0]; t0 = time.time()
    C.apply([C.dep(tag, spare, 'standby', False)]); C.kc('rollout', 'status', f'deployment/shop-{spare[-1]}', '--timeout=120s'); return spare, time.time() - t0
def migrate(node, podip, mode='warm', **_):
    P = C.pods(); act = [s for s, x in P.items() if x['active'] == 'true' and not x['deleting']][0]; A = P[act]; T = dict(t0=time.time())
    tag = json.loads(C.kc('get', 'deployment', f'shop-{act}', '-o', 'json').stdout)['spec']['template']['spec']['containers'][0]['image'].split('docker.io/', 1)[-1]
    fence = post(f'http://{A["ip"]}:8080/drain'); T['t_fence'] = time.time()
    if mode == 'warm':
        stb = [s for s, x in P.items() if x['active'] == 'false' and x['ready'] and not x['deleting']]
        if not stb: mode = 'cold'
    if mode == 'warm':
        B = P[stb[0]]
        for i in range(5):                                           # the final pull can time out under load; promotion is retried
            try: pr = post(f'http://{B["ip"]}:8080/promote?src=http://{A["ip"]}:9090'); break
            except urllib.error.HTTPError: T['promote_retries'] = i + 1; time.sleep(0.1)
        T['t_promote'] = time.time()
        if not pr.get('ok') or pr['head'] != fence['head']: return dict(action='migrate', mode=mode, ok=False, err='promotion mismatch', **T)
        C.kc('label', 'pod', B['name'], 'active=true', '--overwrite'); C.kc('label', 'pod', A['name'], 'active=false', '--overwrite'); T['t_switch'] = time.time()
        target = B['node']; T['delta'] = pr['delta']; T['n'] = pr['n']
    else:
        log = urllib.request.urlopen(f'http://{A["ip"]}:9090/export', timeout=5).read(); T['t_export'] = time.time()
        used = {x['node'] for x in P.values() if not x['deleting']}; target = [n for n in C.NODES if n not in used][0]
        C.apply([C.dep(tag, target, 'restore', False)]); C.kc('rollout', 'status', f'deployment/shop-{target[-1]}', '--timeout=120s'); T['t_running'] = time.time()
        B = C.pods()[target[-1]]
        for i in range(20):                                          # the second listener may accept a moment after readiness
            try: r = json.loads(urllib.request.urlopen(urllib.request.Request(f'http://{B["ip"]}:9090/import', log, method='POST', headers={'Content-Type': 'application/json'}), timeout=5).read()); break
            except urllib.error.URLError:
                time.sleep(0.1); B = C.pods()[target[-1]]
        T['t_import'] = time.time()
        if r.get('n') != fence['n']: return dict(action='migrate', mode=mode, ok=False, err='import mismatch', **T)
        C.kc('label', 'pod', B['name'], 'active=true', '--overwrite'); C.kc('label', 'pod', A['name'], 'active=false', '--overwrite'); T['t_switch'] = time.time(); T['n'] = r['n']
    T['t_serving'] = wait_serving(target)
    v = json.loads(urllib.request.urlopen(f'http://{C.cip()}/verify', timeout=3).read()); T['t_verified'] = time.time()
    C.kc('delete', 'deployment', f'shop-{act}', '--wait=false')
    out = dict(action='migrate', mode=mode, ok=bool(v.get('ok')) and T['t_serving'] is not None, source=A['node'], target=target, verified_n=v.get('n'), drain_n=fence['n'], **T)
    if mode == 'warm':                                             # restore protection: a new standby on the remaining worker (outside the timed path)
        def rp():
            n, dt = reprotect(tag, {target, A['node']}); out.update(reprotect_node=n, reprotect_s=dt)
        th = threading.Thread(target=rp); th.start(); out['_thread'] = th
    return out
def respond(family, node, podip, mig_mode='warm'):
    t0 = time.time(); act = ACTION.get(family, 'isolate')
    r = isolate(node, podip) if act == 'isolate' else migrate(node, podip, mig_mode)
    r.update(family=family, t_action_start=t0, t_action_end=time.time()); return r
def restore():
    r = C.kc('delete', 'networkpolicy', 'pd-isolate', '--ignore-not-found')
    if 'deleted' in r.stdout: time.sleep(8)
if __name__ == '__main__':
    import argparse
    a = argparse.ArgumentParser(); a.add_argument('--family'); a.add_argument('--node'); a.add_argument('--podip'); a.add_argument('--event'); a.add_argument('--mig', default='warm')
    a.add_argument('--out', default=os.environ.get('RESULTS', '/work8/results') + '/responses.jsonl'); a = a.parse_args()
    if a.family not in ACTION: sys.exit(f'unknown attack family {a.family!r}: nothing done')
    r = respond(a.family, a.node, a.podip, a.mig); th = r.pop('_thread', None)
    if th: th.join()                                                 # re-protection runs after the timed path; wait so that it is recorded
    r.update(event=a.event, jenkins_build=os.environ.get('BUILD_NUMBER')); open(a.out, 'a').write(json.dumps(r) + '\n'); print(json.dumps(r))
