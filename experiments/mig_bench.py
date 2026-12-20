"""Migration benchmark (2 x 2 design): migration mode (warm standby vs cold start) x dispatch (latency-tuned pd-respond vs pd-respond-std),
started through Jenkins under benign load with writes; records the response timeline, client errors and lost acknowledged writes."""
import json, random, sys, threading, time, pathlib, os, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import japi, attacks as A
from client import run as client_run
RES = pathlib.Path(os.environ.get('RESULTS', '/work8/results'))
def one(tag, mig, disp, rep, seed):
    A.C.deploy(tag, 'node-a', 'node-b' if mig == 'warm' else None, check=True); A.C.smoke(); time.sleep(3); a = A.active(); ip = A.C.cip(); acked = []
    th = threading.Thread(target=client_run, args=(ip, 80, 20, 45, dict(item=0.6, order=0.4), str(RES / f'cl_mig_{mig}_{disp}_{rep}.jsonl'), seed, 3.0, acked), daemon=True); th.start()
    time.sleep(15); ev = f'bench-{mig}-{disp}-{rep}'; t_trig = time.time()
    job = 'pd-respond' if disp == 'fast' else 'pd-respond-std'; prm = dict(FAMILY='miner', NODE=a['node'], PODIP=a['ip'], EVENT=ev, MIG=mig)
    if disp == 'fast': prm['delay'] = '0sec'
    num = japi.number(japi.start(job, **prm)); b = japi.wait(job, num); th.join(60)
    fin = json.loads(urllib.request.urlopen(f'http://{A.C.cip()}/export', timeout=10).read()); hs = {r[5] for r in fin}
    resp = next((json.loads(l) for l in open(RES / 'responses.jsonl') if json.loads(l).get('event') == ev), None)
    rec = dict(mig=mig, dispatch=disp, rep=rep, t_trigger=t_trig, build=num, build_start=b['timestamp'] / 1000, build_duration=b['duration'] / 1000, result=b['result'],
               response=resp, acked=len(acked), lost=sum(1 for h in acked if h not in hs))
    open(RES / 'mig_bench.jsonl', 'a').write(json.dumps(rec) + '\n'); print(mig, disp, rep, b['result'], resp and round(resp['t_serving'] - resp['t0'], 2), rec['lost'], flush=True)
if __name__ == '__main__':
    tag, reps = sys.argv[1], int(sys.argv[2]); rnd = random.Random(9); k = 0
    for rep in range(reps):
        o = [(m, d) for m in ('warm', 'cold') for d in ('fast', 'std')]; rnd.shuffle(o)
        for m, d in o: one(tag, m, d, rep, 700 + k); k += 1
    print('MIGBENCH DONE', flush=True)
