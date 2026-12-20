"""Minimal Jenkins REST client used by the experiment drivers."""
import base64, json, time, urllib.request, urllib.parse, os
URL = os.environ.get('JENKINS_URL', 'http://127.0.0.1:8080'); USER = os.environ.get('JENKINS_USER', 'ci')
TOKEN = os.environ.get('JENKINS_TOKEN') or open('/work7/jenkins/api.token').read().strip()
AUTH = 'Basic ' + base64.b64encode(f'{USER}:{TOKEN}'.encode()).decode()
def req(path, data=None):
    return urllib.request.urlopen(urllib.request.Request(URL + path, data=data, headers={'Authorization': AUTH}, method='POST' if data is not None else 'GET'), timeout=30)
def get(path): return json.load(req(path))
def start(job, **params):
    r = req(f'/job/{job}/buildWithParameters?' + urllib.parse.urlencode(params), b''); return r.headers['Location']
def number(queue_url, limit=600):
    t0 = time.time()
    while time.time() - t0 < limit:
        q = get(urllib.parse.urlparse(queue_url).path + 'api/json')
        if q.get('executable'): return q['executable']['number']
        time.sleep(0.5)
def wait(job, num, limit=1800):
    t0 = time.time()
    while time.time() - t0 < limit:
        b = get(f'/job/{job}/{num}/api/json?tree=building,result,timestamp,duration')
        if not b['building']: return b
        time.sleep(1)
def stages(job, num): return get(f'/job/{job}/{num}/wfapi/describe')
def stop(job, num): req(f'/job/{job}/{num}/stop', b'')
def log(job, num): return req(f'/job/{job}/{num}/consoleText').read().decode(errors='replace')
