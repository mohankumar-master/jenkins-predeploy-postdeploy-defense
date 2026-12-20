"""End-to-end runs from a pd-ci submission to a completed migration, for the baseline and the optimized configuration: the ci build
deploys the clean image and arms the monitor, a cryptomining process is then started in the active pod, and the monitor dispatches the migration."""
import json, sys, threading, time, pathlib, os, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import japi, attacks as A
sys.path.insert(0, str(A.ROOT / 'respond')); import actions
from client import run as client_run
RES = pathlib.Path(os.environ.get('RESULTS', '/work8/results'))
def running(job): return [b['number'] for b in japi.get(f'/job/{job}/api/json?tree=builds[number,building]')['builds'] if b['building']]
def one(cfg, rep, fam='miner'):
    for n in running('pd-monitor'): japi.stop('pd-monitor', n)
    actions.restore(); rec = dict(config=cfg, rep=rep, family=fam, t_submit=time.time())
    num = japi.number(japi.start('pd-ci', VARIANT='c1-clean', CONFIG=cfg, ARM_MONITOR='true')); b = japi.wait('pd-ci', num)
    rec.update(ci_build=num, ci_result=b['result'], ci_start=b['timestamp'] / 1000, ci_end=(b['timestamp'] + b['duration']) / 1000,
               stages={s['name']: dict(start=s['startTimeMillis'] / 1000, dur=s['durationMillis'] / 1000) for s in japi.stages('pd-ci', num)['stages']})
    t0 = time.time()
    while not running('pd-monitor') and time.time() - t0 < 60: time.sleep(0.3)
    time.sleep(10); rec['t_armed'] = time.time(); ip = A.C.cip(); acked = []
    th = threading.Thread(target=client_run, args=(ip, 80, 20, 60, dict(item=0.6, order=0.4), str(RES / f'cl_e2e_{cfg}_{rep}.jsonl'), 1200 + rep, 3.0, acked), daemon=True); th.start()
    time.sleep(8); rec['t_onset'] = time.time(); pr = A.launch(fam, 'high', 40, rep); ev = None
    while time.time() - rec['t_onset'] < 60:
        E = [json.loads(l) for l in open(RES / 'events.jsonl')] if (RES / 'events.jsonl').exists() else []
        E = [e for e in E if e['t_confirm'] > rec['t_onset'] and 't_done' in e]
        if E: ev = E[0]; break
        time.sleep(0.5)
    [A.stop(p) for p in pr]; th.join(70)
    fin = json.loads(urllib.request.urlopen(f'http://{A.C.cip()}/export', timeout=10).read()); hs = {r[5] for r in fin}
    rec.update(event=ev, acked=len(acked), lost=sum(1 for h in acked if h not in hs),
               response=next((json.loads(l) for l in open(RES / 'responses.jsonl') if ev and json.loads(l).get('event') == ev['id']), None))
    open(RES / 'e2e.jsonl', 'a').write(json.dumps(rec) + '\n'); print(cfg, rep, b['result'], ev and ev['family'], rec['response'] and rec['response'].get('mode'), rec['lost'], flush=True)
    for n in running('pd-monitor'): japi.stop('pd-monitor', n)
if __name__ == '__main__':
    reps = int(sys.argv[1])
    for r in range(reps):
        for c in ('baseline', 'optimized'): one(c, r)
    print('E2E DONE', flush=True)
