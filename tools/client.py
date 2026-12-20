"""Benign client: opens a new TCP connection per request at a given rate; logs every request."""
import http.client, json, random, sys, threading, time, queue
def run(host, port, rate, dur, mix, log, seed=0, timeout=3.0, writes=None):
    rnd = random.Random(seed); out = open(log, 'a', buffering=1); lk = threading.Lock(); q = queue.Queue()
    def one(op):
        t = time.time(); st = -1
        try:
            c = http.client.HTTPConnection(host, port, timeout=timeout)
            if op == 'order':
                body = json.dumps(dict(item=f'i{rnd.randint(1, 999)}', qty=rnd.randint(1, 5)))
                c.request('POST', '/order', body, {'Content-Type': 'application/json'})
            else: c.request('GET', '/' + op)
            r = c.getresponse(); b = r.read(); st = r.status
            if op == 'order' and st == 200 and writes is not None:
                with lk: writes.append(json.loads(b)['h'])
            c.close()
        except Exception as e: st = -1 if 'timed out' not in str(e) else -2
        with lk: out.write(json.dumps(dict(t=round(t, 3), op=op, st=st, ms=round(1000 * (time.time() - t), 1))) + '\n')
    def worker():
        while True:
            op = q.get()
            if op is None: return
            one(op)
    th = [threading.Thread(target=worker, daemon=True) for _ in range(64)]; [x.start() for x in th]
    t0 = time.time(); n = 0; ops = list(mix)
    while time.time() - t0 < dur:
        r = rate(time.time() - t0) if callable(rate) else rate
        if r <= 0: time.sleep(0.05); continue
        q.put(rnd.choices(ops, weights=[mix[o] for o in ops])[0]); n += 1
        time.sleep(rnd.expovariate(r))
    for _ in th: q.put(None)
    return n
if __name__ == '__main__':
    h, p, r, d, log = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
    print(run(h, p, r, d, dict(item=0.7, order=0.25, big=0.05), log))
