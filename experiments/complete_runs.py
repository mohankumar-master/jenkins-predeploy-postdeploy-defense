"""Complete the migration benchmark and the online response runs after interruptions: run every (configuration, repetition) that has no
successful record yet, and repeat runs whose response failed for an implementation reason (the analysis keeps the last record of a key)."""
import json, sys, pathlib, os, random, time
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import mig_bench as MB, response_runs as RR, attacks as A
RES = pathlib.Path(os.environ.get('RESULTS', '/work8/results'))
def recs(f): return [json.loads(l) for l in open(RES / f)] if (RES / f).exists() else []
if __name__ == '__main__':
    tag = sys.argv[1]; reps_mb, reps_rr = int(sys.argv[2]), int(sys.argv[3]); k = 0
    done = {(x['mig'], x['dispatch'], x['rep']) for x in recs('mig_bench.jsonl') if x['result'] == 'SUCCESS'}
    for rep in range(reps_mb):
        for m in ('warm', 'cold'):
            for d in ('fast', 'std'):
                if (m, d, rep) not in done: print('mig', m, d, rep, flush=True); MB.one(tag, m, d, rep, 800 + k); k += 1
    good = {(x['family'], x['rep']) for x in recs('response_runs.jsonl') if x.get('event') and (x.get('response') or {}).get('ok')}
    for rep in range(reps_rr):
        for f in A.INT:
            if (f, rep) not in good: print('resp', f, rep, flush=True); RR.one(tag, f, 'high' if rep % 2 == 0 else 'low', rep, 950 + k); k += 1; time.sleep(3)
    RR.actions.restore(); print('COMPLETE DONE', flush=True)
