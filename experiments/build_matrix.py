"""Run the pd-ci pipeline for every image variant in both configurations (shuffled) and record per-stage timings from the Jenkins API."""
import json, random, sys, time, pathlib, os, subprocess
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import japi
RES = pathlib.Path(os.environ.get('RESULTS', '/work8/results')); ROOT = pathlib.Path(__file__).resolve().parents[1]
V = json.load(open(ROOT / 'images' / 'variants.json'))
if __name__ == '__main__':
    reps = int(sys.argv[1]); rnd = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 3)
    jobs = [(v, c, r) for r in range(reps) for v in V for c in ('baseline', 'optimized')]; rnd.shuffle(jobs)
    for v, c, r in jobs:
        t0 = time.time(); num = japi.number(japi.start('pd-ci', VARIANT=v, CONFIG=c, ARM_MONITOR='false')); b = japi.wait('pd-ci', num)
        st = {s['name']: dict(status=s['status'], seconds=s['durationMillis'] / 1000, start=s['startTimeMillis'] / 1000) for s in japi.stages('pd-ci', num)['stages']}
        rec = dict(build=num, variant=v, truth=V[v]['truth'], config=c, rep=r, result=b['result'], duration=b['duration'] / 1000, queued=b['timestamp'] / 1000 - t0, stages=st)
        open(RES / 'ci_stages.jsonl', 'a').write(json.dumps(rec) + '\n'); print(num, v, c, b['result'], round(b['duration'] / 1000, 1), flush=True)
    print('MATRIX DONE', flush=True)
