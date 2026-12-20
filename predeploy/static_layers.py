"""Stage STATIC: content analysis of image layers. In differential mode only the layers that the application added on top of its
declared base image are analysed, and each layer's findings are cached by its content digest; in full mode every layer is analysed.
Rules: R1 set-user-ID/set-group-ID files not owned by a package, R2 high-entropy (packed or encoded) executable files,
R3 indicator patterns in scripts (mining pools, decoded-code execution, shell redirection to /dev/tcp, hard-coded public endpoints)."""
import io, json, math, os, re, subprocess, sys, tarfile, tempfile, time, hashlib, collections, ipaddress, pathlib
CACHE = pathlib.Path(os.environ.get('LAYER_CACHE', '/work8/cache/layers.json'))
IND = [('mining-pool', re.compile(rb'stratum\+(tcp|ssl)://')),
       ('decoded-exec', re.compile(rb'(exec|eval)\s*\(\s*(base64\.b64decode|zlib\.decompress|codecs\.decode|bytes\.fromhex|marshal\.loads)')),
       ('dev-tcp', re.compile(rb'/dev/tcp/\d')),
       ('netcat-exec', re.compile(rb'\b(nc|ncat)\s+[^\n]*-e\s')),
       ('public-endpoint', re.compile(rb'["\'](\d{1,3}(?:\.\d{1,3}){3})["\']\s*,\s*(\d{2,5})'))]
SCRIPT_EXT = ('.py', '.sh', '.pl', '.rb', '.js', '.pth')
def entropy(b):
    if not b: return 0.0
    c = collections.Counter(b); n = len(b); return -sum(v / n * math.log2(v / n) for v in c.values())
def kind(name, head, mode):
    if head.startswith(b'\x7fELF'): return 'elf'
    if head.startswith(b'#!') or name.endswith(SCRIPT_EXT): return 'script'
    return 'data'
def public(ip):
    try: a = ipaddress.ip_address(ip); return a.is_global or a in ipaddress.ip_network('203.0.113.0/24') or a in ipaddress.ip_network('198.51.100.0/24')
    except ValueError: return False
def analyse_layer(tf, member_name, scope_all=False):
    """findings of one layer archive; scope_all also applies R2 to data files (ablation)"""
    out = []; lt = tarfile.open(fileobj=tf.extractfile(member_name)); nfiles = nbytes = 0
    for m in lt:
        if not m.isfile(): continue
        nfiles += 1; name = m.name
        if m.mode & 0o6000: out.append(dict(rule='R1', path=name, detail=oct(m.mode)))
        if m.size > 4_000_000: continue
        b = lt.extractfile(m).read(); nbytes += len(b); k = kind(name, b[:4], m.mode)
        if k in ('elf', 'script') or scope_all:
            if len(b) >= 512:
                e = entropy(b)
                if e > (7.2 if k == 'script' else 7.6): out.append(dict(rule='R2', path=name, detail=round(e, 2), kind=k))
        if k == 'script':
            for nm, rx in IND:
                for mt in rx.finditer(b):
                    if nm == 'public-endpoint' and not public(mt.group(1).decode()): continue
                    out.append(dict(rule='R3', path=name, detail=nm)); break
    return out, nfiles, nbytes
SOCK = '/run/docker/containerd/containerd.sock'
def snapshot_dirs(layers):
    """overlay directories of an image's layers, top layer first, read from the containerd snapshotter without exporting the image"""
    ch = layers[0]
    for d in layers[1:]: ch = 'sha256:' + hashlib.sha256(f'{ch} {d}'.encode()).hexdigest()
    key = 'pdview-' + ch[7:19]; c = ['ctr', '-a', SOCK, '-n', 'moby', 'snapshots']
    subprocess.run(c + ['rm', key], capture_output=True); subprocess.run(c + ['view', key, ch], capture_output=True, check=True)
    m = subprocess.run(c + ['mounts', '/tmp/x', key], capture_output=True, text=True).stdout; subprocess.run(c + ['rm', key], capture_output=True)
    return re.search(r'lowerdir=([^ ,]+)', m).group(1).split(':')
def analyse_dir(root, scope_all=False):
    out = []; nfiles = nbytes = 0
    for dp, dn, fn in os.walk(root):
        for f in fn:
            fp = os.path.join(dp, f); st = os.lstat(fp)
            if not os.path.isfile(fp) or os.path.islink(fp): continue
            nfiles += 1; name = os.path.relpath(fp, root)
            if st.st_mode & 0o6000: out.append(dict(rule='R1', path=name, detail=oct(st.st_mode & 0o7777)))
            if st.st_size > 4_000_000: continue
            b = open(fp, 'rb').read(); nbytes += len(b); k = kind(name, b[:4], st.st_mode)
            if k in ('elf', 'script') or scope_all:
                if len(b) >= 512:
                    e = entropy(b)
                    if e > (7.2 if k == 'script' else 7.6): out.append(dict(rule='R2', path=name, detail=round(e, 2), kind=k))
            if k == 'script':
                for nm, rx in IND:
                    for mt in rx.finditer(b):
                        if nm == 'public-endpoint' and not public(mt.group(1).decode()): continue
                        out.append(dict(rule='R3', path=name, detail=nm)); break
    return out, nfiles, nbytes
def owned_paths(img):
    """files owned by dpkg in the final image (set-ID files owned by packages are expected)"""
    r = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'sh', img, '-c', 'cat /var/lib/dpkg/info/*.list'], capture_output=True, text=True)
    return {l.lstrip('/') for l in r.stdout.split('\n') if l}
def base_layers(img):
    lab = json.loads(subprocess.run(['docker', 'inspect', img], capture_output=True, text=True).stdout)[0]
    return lab
def scan(tag, base, mode='differential', scope_all=False):
    """mode 'full': export the image and analyse every layer; mode 'differential': read only the layers added above the base image
    directly from the snapshotter and reuse cached findings of layers seen before"""
    t0 = time.time(); F = []; S = dict(layers=0, analysed=0, cached=0, skipped_base=0, files=0, bytes=0)
    insp = json.loads(subprocess.run(['docker', 'inspect', tag], capture_output=True, text=True).stdout)[0]; L = insp['RootFS']['Layers']; S['layers'] = len(L)
    if mode == 'full':
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'i.tar'); subprocess.run(['docker', 'save', '-o', p, tag], check=True)
            tf = tarfile.open(p); m = json.load(tf.extractfile('manifest.json'))[0]
            for blob in m['Layers']:
                f, nf, nb = analyse_layer(tf, blob, scope_all); S['analysed'] += 1; S['files'] += nf; S['bytes'] += nb; F += f
    else:
        cache = json.load(open(CACHE)) if CACHE.exists() else {}
        bl = json.loads(subprocess.run(['docker', 'inspect', '-f', '{{json .RootFS.Layers}}', base], capture_output=True, text=True).stdout)
        k = len(bl) if L[:len(bl)] == bl else 0; added = L[k:]; S['skipped_base'] = k; dirs = None
        for i, diff in enumerate(added):
            key = f'{diff}|{int(scope_all)}'
            if key in cache: F += cache[key]; S['cached'] += 1; continue
            if dirs is None: dirs = snapshot_dirs(L)[::-1]            # bottom first, aligned with L
            f, nf, nb = analyse_dir(dirs[k + i], scope_all); cache[key] = f; F += f; S['analysed'] += 1; S['files'] += nf; S['bytes'] += nb
        CACHE.parent.mkdir(parents=True, exist_ok=True); json.dump(cache, open(CACHE, 'w'))
    own = owned_paths(tag) if F else set()
    raw = len(F)                                      # files that a package owns are judged by the vulnerability stage, not by content rules
    F = [x for x in F if x['path'] not in own]
    env = [e for e in insp['Config'].get('Env') or [] if e.split('=')[0] in ('LD_PRELOAD', 'LD_AUDIT', 'PYTHONSTARTUP')]
    if env: F.append(dict(rule='R4', path='config', detail=env))
    return dict(tag=tag, mode=mode, scope_all=scope_all, findings=F, block=bool(F), raw_findings=raw, seconds=time.time() - t0, **S)
if __name__ == '__main__':
    a = sys.argv; r = scan(a[1], a[2], a[3] if len(a) > 3 else 'differential', len(a) > 4 and a[4] == 'all')
    json.dump(r, open('static.json', 'w'), indent=1); print(json.dumps({k: r[k] for k in r if k != 'findings'}), [(x['rule'], x['path'], x['detail']) for x in r['findings']][:8])
