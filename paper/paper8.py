import sys, json, re, os, statistics as st
sys.path.insert(0, '/work8/paper'); import ijsse as J
from refs8 import REF as REF0
exec(open('/work8/paper/text8.py').read())
S = json.load(open(os.environ.get('SUMMARY', '/home/claude/jenkins-predeploy-postdeploy-defense/results/summary.json')))
order = []
def C(t):
    def f(m):
        k = m.group(1); assert k in REF0, k
        if k not in order: order.append(k)
        return str(order.index(k) + 1)
    return re.sub(r'\[\{(\w+)\}\]', lambda m: '[' + f(m) + ']', t)
md = lambda v: st.median(v) if v else float('nan'); f1 = lambda v: f'{v:.1f}'; f2 = lambda v: f'{v:.2f}'
B = []; A = B.append
CI = S['ci']; Bs, Op = CI['baseline'], CI['optimized']; sg = lambda c, k: CI[c]['stages'].get(k, {}).get('median') or float('nan')
DT = S['detectors']; IF = DT['iforest+rf']; MB = S.get('mig_bench', {}); RR = S.get('response_runs', []); E2 = S.get('e2e', [])
def mb(key, m): return (MB.get(key) or {}).get(m) or float('nan')
red = lambda a, b: 100 * (a - b) / a
# ---------------- front
TITLE = 'Shortening the Path from Build to Containment: Jenkins-Automated Image Screening, Learned Runtime Detection and Warm-Standby Container Migration in Kubernetes'
e2b = [e for e in E2 if e['config'] == 'baseline' and e.get('attack_to_serving')]; e2o = [e for e in E2 if e['config'] == 'optimized' and e.get('attack_to_serving')]
ABS = (f'Container delivery pipelines decide which images reach a cluster, while the defence of running services is usually configured elsewhere, so the time from a commit to a protected deployment and from an attack to its containment is seldom engineered as one quantity. This study automates the whole path with Jenkins on a Kubernetes cluster with three workers and measures it in a baseline and an optimized configuration. Before deployment, vulnerability matching, a differential static analysis of added image layers and a behavioural sandbox run as parallel, fail-fast stages; after deployment, an Isolation Forest gate and a random-forest classifier monitor the active pod, and the response isolates attacking sources or migrates the service to a warm standby that replicates its state continuously. Across ten image variants the three analyses together blocked every malicious image, although none of them alone did. The optimized pipeline cut the median time from build start to a protected deployment from {f1(Bs["dur_pass"])} s to {f1(Op["dur_pass"])} s and the rejection of malicious images from {f1(Bs["dur_block"])} s to {f1(Op["dur_block"])} s. Warm-standby migration restored service in {f2(mb("warm|fast", "serving"))} s against {f2(mb("cold|fast", "serving"))} s for a cold migration, without losing acknowledged writes. Code and data are public.')
KEY = 'container migration, container security, DevSecOps, image scanning, intrusion detection, isolation forest, Jenkins, Kubernetes'
AU = J.runs('Mohan Kumar T G') + J.runs('^{1,2*}') + J.runs(', Sanjay H A') + J.runs('^{3}')
AFF = ['^{1} Department of Information Science and Engineering, Nitte Meenakshi Institute of Technology, Nitte (Deemed to be University), Bengaluru, India',
       '^{2} BMS Institute of Technology and Management, Bengaluru, Visvesvaraya Technological University, Belagavi 590018, India',
       '^{3} Department of Artificial Intelligence and Machine Learning, BMS Institute of Technology and Management, Bengaluru, India']
# ---------------- body
A(J.H1('Introduction'))
for k, t in enumerate(INTRO): A(J.P(C(t), k == 0))
A(J.P(C('The rest of the article is organized as follows. Section 2 reviews related work, Section 3 presents the methodology, Section 4 the experimental setup, Section 5 the results and Section 6 the discussion; Section 7 concludes the article.')))
A(J.H1('Related work'))
for h, ps in RW:
    A(J.H2(h))
    for k, t in enumerate(ps): A(J.P(C(t), k == 0))
A(J.H1('Methodology'))
A(J.H2('3.1 Threat model and safety objectives')); A(J.P(C(THREAT), True))
A(J.H2('3.2 Architecture')); A(J.P(C(PIPE), True))
A(J.FIG(1, '/work8/paper/fig/arch.png', 'Architecture of the Jenkins-automated pipeline and of the post-deployment defence'))
A(J.H2('3.3 Pre-deployment screening'))
A(J.H3('3.3.1 Vulnerability matching')); A(J.P(C(VULN), True))
A(J.H3('3.3.2 Differential static layer analysis')); A(J.P(C(STATIC), True))
A(J.EQ('H = -\\sum_{i=0}^{255} p_{i} \\log_{2} p_{i}', 1)); A(J.P(C(STATIC2), True))
A(J.H3('3.3.3 Behavioural sandbox')); A(J.P(C(SANDBOX), True))
A(J.EQ('V_{t} = (P_{t} - P_{m}) \\cup (E_{t} - E_{m}) \\cup C_{t}', 2)); A(J.P(C(SANDBOX2), True))
A(J.H2('3.4 Post-deployment detection')); A(J.P(C(DETECT), True))
A(J.EQ('s(x) = 2^{-E[h(x)]/c(n)}', 3)); A(J.P(C(DETECT2), True))
A(J.TABLE(1, 'Telemetry features of the active pod (sampled at 1 Hz)', ['Feature', 'Source', 'Meaning'], [
  ['cpu, nproc', 'PID namespace', 'CPU cores used, number of processes'], ['ck, rst', 'TcpExt, Tcp', 'SYN cookies/s, resets sent/s'],
  ['inseg, retrans', 'Tcp', 'segments received/s, retransmissions/s'], ['passive, active', 'Tcp', 'inbound/outbound connections opened/s'],
  ['afail', 'Tcp', 'failed outbound connection attempts/s'], ['est, synrecv', 'sockets', 'established and half-open service sockets'],
  ['synsent, srcs', 'sockets', 'pending outbound connections, distinct client addresses']], [22, 20, 58]))
A(J.H2('3.5 Response')); A(J.P(C(RESP), True)); A(J.P(C(MIG)))
A(J.EQ('T_{c} = (t_{start} - t_{trigger}) + (t_{serving} - t_{start})', 4)); A(J.P(C(MIG2), True))
A(J.H2('3.6 Time-reduction techniques')); A(J.P(C(TIMEOPT), True))
A(J.TABLE(2, 'Baseline and optimized configuration of each step', ['Step', 'Baseline', 'Optimized'], [
  ['Build', 'no layer cache', 'layer cache'], ['Analyses', 'sequential, each runs to completion', 'parallel Jenkins stages, fail-fast'],
  ['Vulnerability matching', 'advisory index parsed per build', 'serialised index, result cache by inventory hash'],
  ['Static analysis', 'image export, every layer', 'added layers read from snapshots, layer cache'], ['Sandbox', 'full 20 s window', 'stop at first violation'],
  ['Image distribution', 'full archive, node after node', 'per-node delta, in parallel'], ['Deployment', 'primary only', 'primary and warm standby'],
  ['Response job', 'workspace checkout, default quiet period', 'no checkout, zero quiet period'], ['Migration', 'cold (new pod, export, import)', 'warm (delta, promotion, label switch)']], [26, 37, 37]))
exec(open('/work8/paper/results8.py').read())
REF = {k: REF0[k] for k in order}
