"""Online post-deployment monitor (runs as the pd-monitor Jenkins job). Each second it reads the telemetry of the active pod, applies the
Isolation Forest gate and, after K consecutive anomalous seconds, the random-forest family classifier, then dispatches the response:
'fast' starts the pd-respond job (zero quiet period, no workspace checkout), 'std' starts pd-respond-std (default quiet period and
checkout), 'inline' runs the response inside this build. After a response the monitor re-attaches to the active pod."""
import argparse, base64, json, os, pickle, sys, time, urllib.parse, urllib.request, uuid, pathlib, subprocess
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT / 'postdeploy'), str(ROOT / 'deploy'), str(ROOT / 'respond')]
import numpy as np, telemetry as T, cluster as C
from models import Detector, vec
def jreq(path, data=None):
    a = 'Basic ' + base64.b64encode(f"{os.environ['JUSER']}:{os.environ['JTOKEN']}".encode()).decode()
    return urllib.request.urlopen(urllib.request.Request(os.environ.get('JENKINS_URL', 'http://127.0.0.1:8080') + path, data=data, headers={'Authorization': a}, method='POST' if data is not None else 'GET'), timeout=10)
def dispatch(job, params, quiet):
    q = jreq(f'/job/{job}/buildWithParameters?' + urllib.parse.urlencode(dict(params, **({'delay': '0sec'} if quiet == 0 else {}))), b'').headers['Location']
    t_trig = time.time()
    while True:
        j = json.load(jreq(urllib.parse.urlparse(q).path + 'api/json'))
        if j.get('executable'): num = j['executable']['number']; break
        time.sleep(0.1)
    while True:
        b = json.load(jreq(f'/job/{job}/{num}/api/json?tree=building,result,timestamp,duration'))
        if not b['building']: return dict(build=num, t_trigger=t_trig, build_start=b['timestamp'] / 1000, build_duration=b['duration'] / 1000, result=b['result'])
        time.sleep(0.2)
def active():
    for _ in range(100):
        a = [x for x in C.pods().values() if x['active'] == 'true' and not x['deleting'] and x['ready']]
        if a: return a[0]
        time.sleep(0.2)
def main():
    p = argparse.ArgumentParser(); p.add_argument('--dispatch', default='fast'); p.add_argument('--mig', default='warm'); p.add_argument('--max-events', type=int, default=50)
    p.add_argument('--model', default=str(ROOT / 'data' / 'detector.pkl')); p.add_argument('--out', default=os.environ.get('RESULTS', '/work8/results')); a = p.parse_args()
    det = pickle.load(open(a.model, 'rb')); n_ev = 0; pod = active(); st = T.Stream(pod['ip']); win = []; armed_at = time.time() + 5
    print(f'monitoring {pod["name"]} on {pod["node"]}', flush=True)
    while n_ev < a.max_events:
        time.sleep(max(0, 1 - (time.time() - st.prev['t'])))
        try: r = st.next()
        except Exception: pod = active(); st = T.Stream(pod['ip']); win = []; continue
        x = vec(r); win = (win + [x])[-det.K:]
        if time.time() < armed_at or len(win) < det.K: continue
        X = np.array(win); an = det.anomalous(X)
        if not an.all(): continue
        fam = det.family(X); ev = dict(id=uuid.uuid4().hex[:10], t_confirm=time.time(), family=fam, node=pod['node'], pod=pod['name'], podip=pod['ip'], dispatch=a.dispatch, mig=a.mig,
                                       scores=[round(float(v), 4) for v in det.g.score_samples(det.sc.transform(X))], features={k: round(v, 2) for k, v in r.items() if k != 't'})
        print('confirmed', fam, 'on', pod['node'], flush=True)
        prm = dict(FAMILY=fam, NODE=pod['node'], PODIP=pod['ip'], EVENT=ev['id'], MIG=a.mig)
        if a.dispatch == 'inline':
            import actions
            ev['t_trigger'] = time.time(); res = actions.respond(fam, pod['node'], pod['ip'], a.mig); th = res.pop('_thread', None); res.update(event=ev['id'], jenkins_build=os.environ.get('BUILD_NUMBER'))
            open(f'{a.out}/responses.jsonl', 'a').write(json.dumps(res) + '\n')
        else: ev.update(dispatch(('pd-respond' if a.dispatch == 'fast' else 'pd-respond-std'), prm, 0 if a.dispatch == 'fast' else None))
        ev['t_done'] = time.time(); open(f'{a.out}/events.jsonl', 'a').write(json.dumps(ev) + '\n'); n_ev += 1
        pod = active(); st = T.Stream(pod['ip']); win = []; armed_at = time.time() + 8
        print('re-attached to', pod['name'], 'on', pod['node'], flush=True)
if __name__ == '__main__': main()
