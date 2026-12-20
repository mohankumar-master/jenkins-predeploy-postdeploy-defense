"""Stage BUILD: assemble the build context of an image variant and build it (with or without the layer cache)."""
import json, os, shutil, subprocess, sys, tempfile, time, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
def build(variant, tag, cache=True):
    v = json.load(open(ROOT / 'images' / 'variants.json'))[variant]; t0 = time.time()
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(ROOT / 'app' / 'shop.py', d); shutil.copy(ROOT / 'images' / 'common' / 'start.sh', d)
        L = [f"FROM {v['base']}", 'COPY shop.py /srv/shop.py', 'COPY start.sh /srv/start.sh', 'RUN mkdir -p /srv/boot.d']
        for i, (src, dst) in enumerate(v['add']):
            s = ROOT / 'images' / src; n = f'add{i}'
            (shutil.copytree if s.is_dir() else shutil.copy)(s, os.path.join(d, n)); L.append(f'COPY {n} {dst}')
        L += [f'RUN {c}' for c in v['run']]
        L += [f'LABEL {k}="{x}"' for k, x in v['labels'].items()] + ['ENV ROLE=primary', 'EXPOSE 8080 9090', 'CMD ["sh", "/srv/start.sh"]']
        open(os.path.join(d, 'Dockerfile'), 'w').write('\n'.join(L) + '\n')
        r = subprocess.run(['docker', 'build', '-q', '-t', tag] + ([] if cache else ['--no-cache']) + [d], capture_output=True, text=True)
        if r.returncode: sys.exit('build failed: ' + r.stderr[-500:])
    return dict(variant=variant, tag=tag, base=v['base'], truth=v['truth'], cache=cache, seconds=time.time() - t0)
if __name__ == '__main__':
    out = build(sys.argv[1], sys.argv[2], sys.argv[3] != 'nocache' if len(sys.argv) > 3 else True)
    json.dump(out, open('build.json', 'w')); print(json.dumps(out))
