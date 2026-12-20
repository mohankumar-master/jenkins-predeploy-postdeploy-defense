"""Online response runs: the pd-monitor job (Isolation Forest + random forest, latency-tuned dispatch, warm migration) protects the
service while each attack family runs under benign load; records detection, response, residual symptoms, client impact and lost writes."""
import json, random, sys, threading, time, pathlib, os, urllib.request, subprocess
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import japi, attacks as A
sys.path.insert(0, str(A.ROOT / 'postdeploy')); sys.path.insert(0, str(A.ROOT / 'respond')); import telemetry as T, actions
from client import run as client_run
RES = pathlib.Path(os.environ.get('RESULTS', '/work8/results'))
def running(job): return [b['number'] for b in japi.get(f'/job/{job}/api/json?tree=builds[number,building]')['builds'] if b['building']]
def residual(sec=5):
    a = A.active(); s = T.Stream(a['ip']); time.sleep(sec); r = s.next(); r['node'] = a['node']; return r
def one(tag, fam, level, rep, seed, disp='fast', mig='warm'):
    for n in running('pd-monitor'): japi.stop('pd-monitor', n)
    actions.restore(); A.C.deploy(tag, 'node-a', 'node-b' if mig == 'warm' else None, check=True); A.C.smoke(); A.flush()
    mon = japi.number(japi.start('pd-monitor', DISPATCH=disp, MIG=mig, MAX_EVENTS='3')); time.sleep(12)
    ip = A.C.cip(); acked = []
    th = threading.Thread(target=client_run, args=(ip, 80, 20, 75, dict(item=0.6, order=0.4), str(RES / f'cl_resp_{fam}_{level}_{rep}.jsonl'), seed, 3.0, acked), daemon=True); th.start()
    time.sleep(10); t_on = time.time(); pr = A.launch(fam, level, 40, seed); ev = None
    while time.time() - t_on < 60:
        E = [json.loads(l) for l in open(RES / 'events.jsonl')] if (RES / 'events.jsonl').exists() else []
        E = [e for e in E if e['t_confirm'] > t_on and 't_done' in e]
        if E: ev = E[0]; break
        time.sleep(0.5)
    time.sleep(3); res = residual() if ev else None
    rem = 40 - (time.time() - t_on)
    if rem > 0: time.sleep(rem)
    [A.stop(p) for p in pr]; t_off = time.time(); th.join(60)
    try:
        fin = json.loads(urllib.request.urlopen(f'http://{A.C.cip()}/export', timeout=10).read()); hs = {r[5] for r in fin}; lost = sum(1 for h in acked if h not in hs)
    except Exception as e: lost = None
    resp = next((json.loads(l) for l in open(RES / 'responses.jsonl') if ev and json.loads(l).get('event') == ev['id']), None) if ev else None
    rec = dict(family=fam, level=level, rep=rep, monitor=mon, t_onset=t_on, t_attack_end=t_off, event=ev, response=resp, residual=res, acked=len(acked), lost=lost)
    open(RES / 'response_runs.jsonl', 'a').write(json.dumps(rec) + '\n')
    print(fam, level, rep, ev and ev['family'], resp and resp.get('action'), ev and round(ev['t_confirm'] - t_on, 2), lost, flush=True)
    for n in running('pd-monitor'): japi.stop('pd-monitor', n)
if __name__ == '__main__':
    tag, reps = sys.argv[1], int(sys.argv[2]); rnd = random.Random(21); k = 0
    for rep in range(reps):
        o = list(A.INT); rnd.shuffle(o)
        for f in o: one(tag, f, 'high' if rep % 2 == 0 else 'low', rep, 900 + k); k += 1; time.sleep(3)
    actions.restore(); print('RESPONSE DONE', flush=True)
