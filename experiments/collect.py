"""Telemetry collection without any response: benign sessions (steady, flash crowd, search-heavy) and six attack families at two
intensities, each recorded at 1 Hz from the active pod. Labels: 'benign' outside the attack interval, the family inside it."""
import json, random, sys, threading, time, pathlib, os
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import attacks as A
from client import run as client_run
sys.path.insert(0, str(A.ROOT / 'postdeploy')); import telemetry as T
RES = pathlib.Path(os.environ.get('RESULTS', '/work8/results'))
def session(name, family, level, kind, rep, seed, pre=20, dur=40, post=10):
    A.flush(); time.sleep(2); a = A.active(); ip = A.C.cip(); st = T.Stream(a['ip']); rows = []
    th = threading.Thread(target=client_run, args=(ip, 80, A.benign_rate(kind), pre + dur + post, A.benign_mix(kind), str(RES / f'cl_{name}.jsonl'), seed), daemon=True); th.start()
    t0 = time.time(); pr = []; on = off = None
    while time.time() - t0 < pre + dur + post:
        time.sleep(1 - (time.time() - t0) % 1); el = time.time() - t0
        if family and on is None and el >= pre: pr = A.launch(family, level, dur, seed); on = time.time()
        if pr and off is None and el >= pre + dur: [A.stop(p) for p in pr]; off = time.time()
        r = st.next(); r['label'] = family if on and not off and family else 'benign'; rows.append(r)
    [A.stop(p) for p in pr]; th.join(30)
    rec = dict(name=name, family=family or 'benign', level=level, kind=kind, rep=rep, t_on=on, t_off=off, rows=rows)
    open(RES / 'telemetry.jsonl', 'a').write(json.dumps(rec) + '\n'); print(name, len(rows), flush=True)
if __name__ == '__main__':
    reps = int(sys.argv[1]); fams = list(A.INT); rnd = random.Random(11); k = 0; jobs = []
    for rep in range(reps):
        for kind in ('steady', 'flash', 'search'): jobs.append((f'benign-{kind}-{rep}', None, None, kind, rep))
        for f in fams:
            for lv in ('low', 'high'): jobs.append((f'{f}-{lv}-{rep}', f, lv, 'steady', rep))
    rnd.shuffle(jobs)
    for j in jobs:
        if any(json.loads(l)['name'] == j[0] for l in open(RES / 'telemetry.jsonl')) if (RES / 'telemetry.jsonl').exists() else False: continue
        session(*j, seed=500 + k); k += 1
        if j[1] in ('miner', 'beacon'): time.sleep(3)
    print('COLLECT DONE', flush=True)
