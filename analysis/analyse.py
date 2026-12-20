"""Summaries of the cluster runs: pipeline stage timings and gate decisions per configuration, detector comparison, migration benchmark,
online response runs and end-to-end timelines."""
import json, sys, statistics as st, collections, pathlib
R = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'results/raw'); OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else 'results/summary.json')
L = lambda f: [json.loads(l) for l in open(R / f)] if (R / f).exists() else []
med = lambda v: round(st.median(v), 3) if v else None
S = {}
# ---- pipeline matrix
B = L('ci_stages.jsonl'); CB = {int(b['tag'].rsplit('-b', 1)[1]): dict(b, build=int(b['tag'].rsplit('-b', 1)[1])) for b in L('ci_builds.jsonl')}
S['ci'] = {}
for cfg in ('baseline', 'optimized'):
    X = [b for b in B if b['config'] == cfg and b['build'] != 37]                 # build 37 (image import refused) was repeated
    if not X: continue
    conf = collections.Counter((b['truth'], 'pass' if b['result'] == 'SUCCESS' else 'block') for b in X)
    stg = collections.defaultdict(list)
    for b in X:
        st_ = b['stages']; c = CB.get(b['build'], {}); bs = st_['Build']['start'] + st_['Build']['seconds']
        post = sum(v['seconds'] for k, v in st_.items() if k.startswith('Declarative: Post'))
        stg['checkout'].append(st_['Declarative: Checkout SCM']['seconds']); stg['build'].append(st_['Build']['seconds'])
        if b['result'] == 'SUCCESS':
            stg['analyse_pass'].append(st_['Gate']['start'] - bs); stg['deploy'].append(st_['Load and deploy']['seconds']); stg['gate'].append(st_['Gate']['seconds'])
            for k in ('vuln', 'static', 'sandbox'):
                if k in c: stg[k + '_pass'].append(c[k]['seconds'])
        else:
            stg['analyse_block'].append(b['duration'] - post - (bs - b['stages']['Declarative: Checkout SCM']['start']))
    det = collections.defaultdict(collections.Counter)                  # which analysis flagged each variant
    for b in X:
        c = CB.get(b['build'], {})
        for k in ('vuln', 'static', 'sandbox'):
            if k in c: det[b['variant']][k + ('_block' if c[k].get('block') else '_pass')] += 1
    t_pass = [b['duration'] for b in X if b['result'] == 'SUCCESS']; t_block = [b['duration'] for b in X if b['result'] != 'SUCCESS']
    gate_time = [b['stages'].get('Gate', {}).get('start', 0) - b['stages']['Build']['start'] for b in X if 'Gate' in b['stages'] and 'Build' in b['stages']]
    S['ci'][cfg] = dict(n=len(X), confusion={f'{a}->{d}': n for (a, d), n in conf.items()}, stages={k: dict(n=len(v), median=med(v), max=round(max(v), 2), min=round(min(v), 2)) for k, v in stg.items()},
                        dur_pass=med(t_pass), dur_block=med(t_block), per_variant_detection={v: dict(c) for v, c in det.items()},
                        per_variant_duration={v: med([b['duration'] for b in X if b['variant'] == v]) for v in sorted({b['variant'] for b in X})})
    # time to the gate decision for blocked images (the parallel fail-fast stage ends at the first blocking analysis)
    S['ci'][cfg]['decision_time_block'] = med([b['duration'] - sum(v['seconds'] for k, v in b['stages'].items() if k.startswith('Declarative: Post')) for b in X if b['result'] != 'SUCCESS'])
# per-analysis outputs (first build of each variant and config)
an = {}
for b in sorted(CB.values(), key=lambda x: x['build']):
    k = (b['variant'], b['config'])
    if k in an and len([x for x in ('vuln', 'static', 'sandbox') if x in b]) <= len([x for x in ('vuln', 'static', 'sandbox') if x in an[k]]): continue
    an[k] = {x: {kk: b[x].get(kk) for kk in ('block', 'seconds', 'n_findings', 'n_fixable', 'cached', 'analysed', 'files', 'raw_findings', 'first_violation', 'healthy_after')} for x in ('vuln', 'static', 'sandbox') if x in b}
    for x in ('static', 'sandbox'):
        if x in b: an[k][x]['detail'] = [(f['rule'], f['path'], f['detail']) for f in b[x].get('findings', [])][:4] if x == 'static' else [(v['kind'], v['detail'], v['at']) for v in b[x].get('violations', [])][:4]
    if 'deploy' in b: an[k]['deploy'] = {kk: b['deploy'].get(kk) for kk in ('load_s', 'export_s', 'image_bytes', 'sent_bytes', 'deploy_s')}
S['analyses'] = {f'{v}|{c}': x for (v, c), x in an.items()}
S['deploy'] = {cfg: dict(load=med([b['deploy']['load_s'] for b in CB.values() if b['config'] == cfg and 'deploy' in b]),
                         deploy=med([b['deploy']['deploy_s'] for b in CB.values() if b['config'] == cfg and 'deploy' in b]),
                         sent=med([sum(b['deploy']['sent_bytes'].values()) for b in CB.values() if b['config'] == cfg and 'deploy' in b])) for cfg in ('baseline', 'optimized')}
# ---- detectors
D = json.load(open(R / 'detectors.json')) if (R / 'detectors.json').exists() else {}
S['detectors'] = {k: v['summary'] for k, v in D.get('results', {}).items()}
if D: S['detector_rows_iforest_rf'] = D['results']['iforest+rf']['rows']; S['detector_train'] = dict(benign=D['n_train_benign'], attack=D['n_train_attack'])
# ---- migration benchmark
def last(rows, key):
    d = {}
    for x in rows: d[key(x)] = x
    return list(d.values()), [x for x in rows if d[key(x)] is not x]
M, sup_m = last(L('mig_bench.jsonl'), lambda x: (x['mig'], x['dispatch'], x['rep'])); mb = {}
S['superseded_mig'] = [dict(mig=x['mig'], dispatch=x['dispatch'], rep=x['rep'], result=x['result']) for x in sup_m]
for x in M:
    r = x.get('response') or {}; key = f"{x['mig']}|{x['dispatch']}"
    if not r.get('t0'): continue
    cl = [json.loads(l) for l in open(R / f"cl_mig_{x['mig']}_{x['dispatch']}_{x['rep']}.jsonl")] if (R / f"cl_mig_{x['mig']}_{x['dispatch']}_{x['rep']}.jsonl").exists() else []
    w = [c for c in cl if r['t_fence'] - 0.5 <= c['t'] <= (r.get('t_serving') or r['t_fence']) + 0.5]
    mb.setdefault(key, []).append(dict(trigger_to_start=r['t_action_start'] - x['t_trigger'], action=r['t_action_end'] - r['t_action_start'], serving=(r['t_serving'] - r['t0']) if r.get('t_serving') else None,
                                       trigger_to_serving=(r['t_serving'] - x['t_trigger']) if r.get('t_serving') else None, write_gap=(r['t_serving'] - r['t_fence']) if r.get('t_serving') else None,
                                       failed=sum(1 for c in cl if c['st'] != 200), failed_orders=sum(1 for c in cl if c['st'] != 200 and c['op'] == 'order'), lost=x['lost'], ok=r.get('ok'), reprotect=r.get('reprotect_s')))
S['mig_bench'] = {k: {m: med([y[m] for y in v if y[m] is not None]) for m in v[0]} | dict(n=len(v), ok=sum(bool(y['ok']) for y in v), lost=sum(y['lost'] for y in v)) for k, v in mb.items()}
S['mig_bench_runs'] = mb
# ---- online response runs
RR, sup_r = last(L('response_runs.jsonl'), lambda x: (x['family'], x['rep'])); rows = []
S['superseded_resp'] = [dict(family=x['family'], rep=x['rep'], detected=bool(x.get('event')), ok=(x.get('response') or {}).get('ok')) for x in sup_r]
for x in RR:
    ev = x.get('event') or {}; r = x.get('response') or {}
    cl = [json.loads(l) for l in open(R / f"cl_resp_{x['family']}_{x['level']}_{x['rep']}.jsonl")] if (R / f"cl_resp_{x['family']}_{x['level']}_{x['rep']}.jsonl").exists() else []
    te = r.get('t_action_end') or x['t_onset'] + 40
    bad = lambda w: round(sum(1 for c in w if c['st'] != 200 or c['ms'] > 1000) / len(w), 4) if w else None
    rows.append(dict(family=x['family'], level=x['level'], rep=x['rep'], detected=bool(ev), predicted=ev.get('family'), action=r.get('action'), scope=r.get('scope'), mode=r.get('mode'), ok=r.get('ok'),
                     t_detect=(ev['t_confirm'] - x['t_onset']) if ev else None, t_dispatch=(r['t_action_start'] - ev['t_confirm']) if ev and r.get('t_action_start') else None,
                     t_action=(r['t_action_end'] - r['t_action_start']) if r.get('t_action_start') else None, t_total=(r['t_action_end'] - x['t_onset']) if r.get('t_action_end') else None,
                     residual=x.get('residual'), lost=x.get('lost'), client_before=bad([c for c in cl if c['t'] < x['t_onset']]), client_during=bad([c for c in cl if x['t_onset'] <= c['t'] < te]),
                     client_after=bad([c for c in cl if te <= c['t'] < x['t_attack_end']])))
S['response_runs'] = rows
# ---- end to end
E2 = L('e2e.jsonl'); ee = []
for x in E2:
    ev = x.get('event') or {}; r = x.get('response') or {}; s = x['stages']
    ee.append(dict(config=x['config'], rep=x['rep'], ci_result=x['ci_result'], ci=x['ci_end'] - x['ci_start'], predeploy=(s['Gate']['start'] - s['Build']['start']) if 'Gate' in s else None,
                   deploy=s.get('Load and deploy', {}).get('dur'), detect=(ev['t_confirm'] - x['t_onset']) if ev else None, dispatch=(r['t_action_start'] - ev['t_confirm']) if r.get('t_action_start') else None,
                   action=(r['t_action_end'] - r['t_action_start']) if r.get('t_action_start') else None, serving=(r['t_serving'] - r['t0']) if r.get('t_serving') else None,
                   attack_to_serving=(r['t_serving'] - x['t_onset']) if r.get('t_serving') else None, mode=r.get('mode'), predicted=ev.get('family'), lost=x.get('lost')))
S['e2e'] = ee
json.dump(S, open(OUT, 'w'), indent=1, default=str); print('wrote', OUT)
