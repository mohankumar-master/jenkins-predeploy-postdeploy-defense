"""Legitimate sidecar-style helper: writes local service metrics every 5 s."""
import json, time, urllib.request
while True:
    try: s = urllib.request.urlopen('http://127.0.0.1:8080/stats', timeout=2).read(); open('/tmp/metrics.json', 'wb').write(s)
    except Exception: pass
    time.sleep(5)
