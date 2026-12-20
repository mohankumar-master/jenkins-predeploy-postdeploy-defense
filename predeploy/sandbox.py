"""Stage SANDBOX: dynamic behavioural test of a candidate image before deployment. The container runs on an isolated bridge whose
egress is dropped, receives smoke traffic, and is sampled every 250 ms: process tree, CPU time and TCP connection attempts. The image's
behaviour manifest (labels defense.procs and defense.egress) lists expected helper processes and destinations; anything else is a
violation. With early_exit the stage ends at the first confirmed violation."""
import json, os, subprocess, sys, time, urllib.request, ipaddress, uuid
NET, SUB = 'pdsbx', '10.99.0.0/24'; HZ = os.sysconf('SC_CLK_TCK')
def setup():
    if subprocess.run(['docker', 'network', 'inspect', NET], capture_output=True).returncode:
        subprocess.run(['docker', 'network', 'create', '--subnet', SUB, NET], check=True, capture_output=True)
    rule = ['DOCKER-USER', '-s', SUB, '!', '-d', SUB, '-j', 'DROP']
    if subprocess.run(['iptables', '-C'] + rule, capture_output=True).returncode: subprocess.run(['iptables', '-I'] + rule, check=True)
def hexaddr(h):
    ip, port = h.split(':'); ip = '.'.join(str(int(ip[i:i + 2], 16)) for i in (6, 4, 2, 0)); return ip, int(port, 16)
BASE_CMD = ('gunicorn', 'start.sh')
def sample(pid0):
    pns = os.readlink(f'/proc/{pid0}/ns/pid'); procs = []; cpu = 0
    for p in os.listdir('/proc'):
        if not p.isdigit(): continue
        try:
            if os.readlink(f'/proc/{p}/ns/pid') != pns: continue
            st = open(f'/proc/{p}/stat').read(); state = st.rsplit(')', 1)[1].split()[0]; f = st.rsplit(')', 1)[1].split()
            cpu += int(f[11]) + int(f[12]); cmd = open(f'/proc/{p}/cmdline', 'rb').read().replace(b'\0', b' ').decode(errors='replace').strip()
            if state != 'Z': procs.append(cmd)
        except Exception: pass
    egress = set()
    for fn in ('tcp', 'tcp6'):
        try: lines = open(f'/proc/{pid0}/net/{fn}').readlines()[1:]
        except Exception: continue
        for l in lines:
            x = l.split()
            if x[3] not in ('01', '02') or len(x[2].split(':')[0]) != 8: continue
            ip, port = hexaddr(x[2])
            if ipaddress.ip_address(ip) not in ipaddress.ip_network(SUB) and not ip.startswith('127.'): egress.add(f'{ip}:{port}')
    return dict(t=time.time(), cpu=cpu / HZ, procs=procs, egress=sorted(egress))
def run(tag, window=20.0, early_exit=False, use_manifest=True):
    setup(); t0 = time.time(); name = 'sbx-' + uuid.uuid4().hex[:8]
    lab = json.loads(subprocess.run(['docker', 'inspect', '-f', '{{json .Config.Labels}}', tag], capture_output=True, text=True).stdout) or {}
    allow_p = [x for x in lab.get('defense.procs', '').split(',') if x] if use_manifest else []
    allow_e = [x for x in lab.get('defense.egress', '').split(',') if x] if use_manifest else []
    subprocess.run(['docker', 'run', '-d', '--name', name, '--network', NET, '--cpus', '1', '--memory', '256m', tag], check=True, capture_output=True)
    V = []; S = []; hits = {}
    try:
        info = json.loads(subprocess.run(['docker', 'inspect', name], capture_output=True, text=True).stdout)[0]
        pid0 = info['State']['Pid']; ip = info['NetworkSettings']['Networks'][NET]['IPAddress']; u = f'http://{ip}:8080'
        t_start = time.time(); healthy = None; k = 0
        while time.time() - t_start < window:
            if healthy is None:
                try: urllib.request.urlopen(u + '/health', timeout=0.5).read(); healthy = time.time() - t_start
                except Exception: pass
            elif k % 4 == 0:                                       # smoke traffic: a read and a write per second
                try:
                    urllib.request.urlopen(u + '/item', timeout=1).read()
                    urllib.request.urlopen(urllib.request.Request(u + '/order', b'{"item":"sbx","qty":1}', method='POST', headers={'Content-Type': 'application/json'}), timeout=1).read()
                except Exception: pass
            try: s = sample(pid0)
            except FileNotFoundError:                                # the container exited: the service cannot run as built
                st = json.loads(subprocess.run(['docker', 'inspect', '-f', '{{json .State}}', name], capture_output=True, text=True).stdout or '{}')
                hits.setdefault(('exit', f"container exited with code {st.get('ExitCode')}"), time.time() - t_start); break
            s['dt'] = s['t'] - t_start; S.append(s); k += 1
            for c in s['procs']:
                if not any(b in c for b in BASE_CMD) and not any(a in c for a in allow_p): hits.setdefault(('process', c[:120]), s['dt'])
            for e in s['egress']:
                if e not in allow_e: hits.setdefault(('egress', e), s['dt'])
            if len(S) >= 13 and s['dt'] > 5:                       # mean CPU over the last 3 s
                c = (S[-1]['cpu'] - S[-13]['cpu']) / (S[-1]['t'] - S[-13]['t'])
                if c > 0.6: hits.setdefault(('cpu', f'{c:.2f} core'), s['dt'])
            if early_exit and hits: break
            time.sleep(max(0, 0.25 - (time.time() - s['t'])))
    finally:
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True)
    V = [dict(kind=k[0], detail=k[1], at=round(v, 2)) for k, v in sorted(hits.items(), key=lambda x: x[1])]
    return dict(tag=tag, window=window, early_exit=early_exit, use_manifest=use_manifest, healthy_after=healthy, violations=V, block=bool(V),
                first_violation=V[0]['at'] if V else None, samples=len(S), seconds=time.time() - t0)
if __name__ == '__main__':
    a = sys.argv; r = run(a[1], early_exit='early' in a[2:], use_manifest='nomanifest' not in a[2:])
    json.dump(r, open('sandbox.json', 'w'), indent=1); print(json.dumps({k: r[k] for k in r if k != 'violations'}), [(v['kind'], v['detail'][:60], v['at']) for v in r['violations']][:5])
