"""Per-second telemetry of the active pod, read from its network and PID namespaces on the hosting worker."""
import os, time, json, subprocess, sys
HZ = os.sysconf('SC_CLK_TCK')
FEAT = ['cpu', 'nproc', 'ck', 'rst', 'inseg', 'passive', 'active', 'afail', 'retrans', 'est', 'synrecv', 'synsent', 'srcs']
def ns(p, k):
    try: return os.readlink(f'/proc/{p}/ns/{k}')
    except Exception: return None
def find(podip):
    """pid and PID namespace of the gunicorn master of the pod with the given address"""
    for p in subprocess.run(['pgrep', '-f', 'gunicorn.*shop:app'], capture_output=True, text=True).stdout.split():
        try:
            if f' {podip}/' in subprocess.run(['nsenter', '-t', p, '-n', 'ip', '-4', '-o', 'addr', 'show', 'eth0'], capture_output=True, text=True).stdout:
                return int(p), ns(p, 'pid')
        except Exception: pass
    return None, None
def kv(path, sect):
    L = [l.split() for l in open(path) if l.startswith(sect)]; o = {}
    for i in range(0, len(L), 2): o.update(dict(zip(L[i][1:], map(int, L[i + 1][1:]))))
    return o
def raw(pid, pns):
    pids = [int(p) for p in os.listdir('/proc') if p.isdigit() and ns(p, 'pid') == pns]; cpu = 0
    for p in pids:
        try: st = open(f'/proc/{p}/stat').read().rsplit(')', 1)[1].split(); cpu += int(st[11]) + int(st[12])
        except Exception: pass
    snmp = kv(f'/proc/{pid}/net/snmp', 'Tcp:'); ext = kv(f'/proc/{pid}/net/netstat', 'TcpExt:'); est = syn = sent = 0; srcs = set()
    for l in open(f'/proc/{pid}/net/tcp').readlines()[1:]:
        f = l.split(); loc = f[1]; st = f[3]
        if loc.endswith(':1F90'):
            if st == '01': est += 1; srcs.add(f[2].split(':')[0])
            elif st == '03': syn += 1
        elif st == '02': sent += 1
    return dict(t=time.time(), cpu=cpu / HZ, nproc=len(pids), ck=ext.get('SyncookiesSent', 0), rst=snmp['OutRsts'], inseg=snmp['InSegs'], passive=snmp['PassiveOpens'],
                active=snmp['ActiveOpens'], afail=snmp['AttemptFails'], retrans=snmp['RetransSegs'], est=est, synrecv=syn, synsent=sent, srcs=len(srcs))
RATE = ('cpu', 'ck', 'rst', 'inseg', 'passive', 'active', 'afail', 'retrans')
def rates(a, b):
    dt = max(1e-3, b['t'] - a['t']); r = {k: (b[k] - a[k]) / dt for k in RATE}
    r.update({k: b[k] for k in ('nproc', 'est', 'synrecv', 'synsent', 'srcs')}); r['t'] = b['t']; return r
class Stream:
    def __init__(s, podip): s.ip = podip; s.pid, s.pns = find(podip); s.prev = raw(s.pid, s.pns) if s.pid else None
    def next(s):
        cur = raw(s.pid, s.pns); r = rates(s.prev, cur); s.prev = cur; return r
if __name__ == '__main__':
    ip, dur, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]; s = Stream(ip); t0 = time.time(); f = open(out, 'a')
    while time.time() - t0 < dur:
        time.sleep(1 - (time.time() - t0) % 1); f.write(json.dumps(s.next()) + '\n'); f.flush()
