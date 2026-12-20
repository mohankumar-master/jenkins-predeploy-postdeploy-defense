"""Order service with a hash-chained log. A pod runs as the active primary or as a warm standby that replicates the primary's log
continuously, so that a migration only needs a final delta, a promotion and a label switch."""
import hashlib, json, os, threading, time, urllib.request
from flask import Flask, request, jsonify, Response
app = Flask(__name__); L = threading.Lock()
LOG = []                                                     # (seq, ts, item, qty, prev, h)
ROLE = os.environ.get('ROLE', 'primary'); PRIMARY = os.environ.get('PRIMARY_URL', 'http://shop-primary:9090')
ST = dict(active=ROLE == 'primary', drain=False, repl_err=0, repl_n=0, lag_ms=None, promoted_at=None)
PAGE = ('x' * 2000).encode()
def link(prev, seq, ts, item, qty): return hashlib.sha256(f'{prev}|{seq}|{ts}|{item}|{qty}'.encode()).hexdigest()
def append_verified(recs):
    """append replicated records after checking that each one extends the local chain"""
    with L:
        prev = LOG[-1][5] if LOG else '0' * 64
        for r in recs:
            seq, ts, item, qty, p, h = r
            if seq != len(LOG) or p != prev or link(p, seq, ts, item, qty) != h: raise ValueError(f'chain break at {seq}')
            LOG.append(tuple(r)); prev = h
def pull(url, timeout=1.0):
    n = len(LOG); recs = json.loads(urllib.request.urlopen(f'{url}/since?n={n}', timeout=timeout).read())
    append_verified(recs); return len(recs)
def replicate():
    while ROLE == 'standby' and not ST['active']:
        t = time.time()
        try: ST['repl_n'] += pull(PRIMARY); ST['lag_ms'] = round(1000 * (time.time() - t), 1)
        except Exception: ST['repl_err'] += 1
        time.sleep(0.2)
if ROLE == 'standby': threading.Thread(target=replicate, daemon=True).start()
def burn(n):
    h = b'x'
    for _ in range(n): h = hashlib.sha256(h).digest()
    return h.hex()[:16]
@app.get('/search')
def search(): return jsonify(q=request.args.get('q', ''), r=burn(6000))
@app.get('/health')
def health(): return 'ok'
@app.get('/ready')
def ready(): return 'ready'
@app.get('/item')
def item(): return Response(PAGE, mimetype='text/plain')
@app.post('/order')
def order():
    if not ST['active'] or ST['drain']: return 'not active', 503
    d = request.get_json(force=True)
    with L:
        seq = len(LOG); prev = LOG[-1][5] if LOG else '0' * 64; ts = time.time()
        rec = (seq, ts, str(d.get('item')), int(d.get('qty', 1)), prev); rec = rec + (link(prev, *rec[:4]),); LOG.append(rec)
    return jsonify(seq=seq, h=rec[5])
@app.get('/since')
def since():
    n = int(request.args.get('n', 0))
    with L: body = json.dumps(LOG[n:])
    return Response(body, mimetype='application/json')
@app.get('/stats')
def stats():
    with L: return jsonify(n=len(LOG), head=LOG[-1][5] if LOG else None, role=ROLE, node=os.environ.get('NODE'), **ST)
@app.post('/drain')
def drain():
    ST['drain'] = True
    with L: return jsonify(n=len(LOG), head=LOG[-1][5] if LOG else None)
@app.post('/promote')
def promote():
    """final delta from the fenced primary (its pod address is given), then accept writes"""
    src = request.args.get('src'); t = time.time(); got = 0
    if src:
        try: got = pull(src, timeout=0.5)
        except Exception as e: return jsonify(ok=False, err=repr(e)[:120]), 409
    ST['active'] = True; ST['promoted_at'] = time.time()
    with L: return jsonify(ok=True, delta=got, n=len(LOG), head=LOG[-1][5] if LOG else None, ms=round(1000 * (time.time() - t), 1))
@app.get('/export')
def export():
    with L: body = json.dumps(LOG)
    return Response(body, mimetype='application/json')
@app.post('/import')
def imp():
    recs = json.loads(request.data)
    with L: LOG.clear()
    append_verified(recs); ST['active'] = True
    return jsonify(ok=True, n=len(LOG))
@app.get('/verify')
def ver():
    with L:
        prev = '0' * 64
        for i, (seq, ts, item, qty, p, h) in enumerate(LOG):
            if seq != i or p != prev or link(p, seq, ts, item, qty) != h: return jsonify(ok=False, n=i)
            prev = h
        return jsonify(ok=True, n=len(LOG))
