"""Post-build record of a pd-ci build: the JSON reports that exist in the workspace."""
import json, os, sys
b, v, c, tag = sys.argv[1:5]; rec = dict(build=int(b), variant=v, config=c, tag=tag)
for k in ('build', 'vuln', 'static', 'sandbox', 'gate', 'deploy'):  # build.json is stored as 'buildinfo'
    if os.path.exists(f'{k}.json'):
        d = json.load(open(f'{k}.json')); d.pop('findings', None) if k == 'vuln' else None; rec['buildinfo' if k == 'build' else k] = d
open(os.path.join(os.environ.get('RESULTS', '/work8/results'), 'ci_builds.jsonl'), 'a').write(json.dumps(rec) + '\n')
