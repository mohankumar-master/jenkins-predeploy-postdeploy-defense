"""Stage GATE: an image is deployed only if none of the three pre-deployment analyses (vulnerability matching, static layer analysis,
dynamic sandbox) reports a blocking result."""
import json, sys
r = {k: json.load(open(f'{k}.json')) for k in ('vuln', 'static', 'sandbox')}
reasons = []
if r['vuln']['block']: reasons.append(f"vuln: {len(r['vuln']['blocking'])} fixable critical or KEV findings")
reasons += [f"static {x['rule']}: {x['path']} ({x['detail']})" for x in r['static']['findings']]
reasons += [f"sandbox {v['kind']}: {v['detail']} at {v['at']} s" for v in r['sandbox']['violations']]
out = dict(block=bool(reasons), by=[k for k in r if r[k]['block']], reasons=reasons[:20]); json.dump(out, open('gate.json', 'w'), indent=1); print(json.dumps(out))
sys.exit(3 if reasons else 0)
