"""Post-deployment detectors trained and compared on the recorded telemetry.
Stage 1 (anomaly gate): Isolation Forest, one-class SVM, local outlier factor, robust covariance.
Stage 2 (family classifier, trained on labelled attack seconds): random forest, k-nearest neighbours, decision tree, Gaussian naive Bayes.
An attack is confirmed when K consecutive seconds are anomalous; the family is the majority vote of the classifier over those seconds.
The thresholds of the anomaly scores are set at the (1 - target FPR) quantile of the benign training scores."""
import json, sys, pathlib, time, pickle, collections
import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.svm import OneClassSVM
from sklearn.neighbors import LocalOutlierFactor, KNeighborsClassifier
from sklearn.covariance import EllipticEnvelope
from sklearn.tree import DecisionTreeClassifier
from sklearn.naive_bayes import GaussianNB
from sklearn.preprocessing import StandardScaler
sys.path.insert(0, str(pathlib.Path(__file__).parent)); from telemetry import FEAT
def vec(r): return np.log1p(np.maximum(0, np.array([r[k] for k in FEAT], dtype=float)))
GATES = {'iforest': lambda: IsolationForest(n_estimators=200, random_state=0), 'ocsvm': lambda: OneClassSVM(nu=0.01, gamma='scale'),
         'lof': lambda: LocalOutlierFactor(n_neighbors=20, novelty=True), 'robustcov': lambda: EllipticEnvelope(support_fraction=0.9, random_state=0)}
CLFS = {'rf': lambda: RandomForestClassifier(n_estimators=200, random_state=0), 'knn': lambda: KNeighborsClassifier(5), 'dt': lambda: DecisionTreeClassifier(random_state=0), 'gnb': lambda: GaussianNB()}
class Detector:
    def __init__(s, gate='iforest', clf='rf', fpr=0.005, K=2, contam=0.05):
        s.gname, s.cname, s.fpr, s.K, s.contam = gate, clf, fpr, K, contam
    def fit(s, Xb, Xa, ya):
        s.sc = StandardScaler().fit(Xb)
        # the Isolation Forest is unsupervised: it is fitted on an unlabeled stream in which attacks are rare (benign seconds plus a random
        # sample of attack seconds, contamination s.contam), because its trees cannot split on features that are constant in benign traffic;
        # the distance-based gates model the benign seconds only (novelty detection)
        if s.gname == 'iforest':
            k = int(round(s.contam * len(Xb) / (1 - s.contam))); idx = np.random.default_rng(0).choice(len(Xa), min(k, len(Xa)), replace=False)
            s.g = GATES['iforest']().fit(s.sc.transform(np.vstack([Xb, Xa[idx]])))
        else: s.g = GATES[s.gname]().fit(s.sc.transform(Xb))
        s.thr = np.quantile(s.g.score_samples(s.sc.transform(Xb)), s.fpr)
        s.c = CLFS[s.cname]().fit(s.sc.transform(Xa), ya); return s
    def anomalous(s, X): return s.g.score_samples(s.sc.transform(X)) < s.thr
    def family(s, X): return collections.Counter(s.c.predict(s.sc.transform(X))).most_common(1)[0][0]
    def run(s, X):
        """first confirmation index and family for a sequence of seconds, or (None, None)"""
        a = s.anomalous(X)
        for i in range(s.K - 1, len(X)):
            if a[i - s.K + 1:i + 1].all(): return i, s.family(X[i - s.K + 1:i + 1])
        return None, None
def split(sessions, test_rep):
    tr = [x for x in sessions if x['rep'] != test_rep]; te = [x for x in sessions if x['rep'] == test_rep]; return tr, te
def train_sets(tr, skip=2):
    def pre(x):                                                   # benign sessions, and the seconds before the onset in attack sessions
        L = [r['label'] for r in x['rows']]; on = next((i for i, l in enumerate(L) if l != 'benign'), len(L)); return x['rows'][3:on]
    Xb = np.array([vec(r) for x in tr for r in pre(x)])
    A = [(vec(r), x['family']) for x in tr if x['family'] != 'benign' for i, r in enumerate(x['rows']) if r['label'] != 'benign' and i >= 20 + skip]
    return Xb, np.array([a for a, _ in A]), np.array([b for _, b in A])
def evaluate(det, te):
    out = []
    for x in te:
        X = np.array([vec(r) for r in x['rows']]); lab = [r['label'] for r in x['rows']]; a = det.anomalous(X)
        att = [i for i, l in enumerate(lab) if l != 'benign']
        ben = [i for i, l in enumerate(lab) if l == 'benign' and i >= 3 and (not att or i < att[0])]   # seconds after the attack are a transition
        # confirmations: scan the session; after a confirmation, re-arm after 8 seconds (as the online monitor does)
        conf = []; i = det.K - 1
        while i < len(X):
            if a[i - det.K + 1:i + 1].all(): conf.append((i, det.family(X[i - det.K + 1:i + 1]))); i += 8
            else: i += 1
        on = att[0] if att else None
        hit = [c for c in conf if on is not None and on <= c[0] < att[-1] + 3]
        fa = [c for c in conf if not (on is not None and on <= c[0] < att[-1] + 3)]
        out.append(dict(name=x['name'], family=x['family'], level=x['level'], kind=x['kind'], fp_seconds=int(a[ben].sum()), benign_seconds=len(ben),
                        attack_seconds=len(att), anomalous_attack_seconds=int(a[att].sum()) if att else 0, detected=bool(hit),
                        delay_s=(hit[0][0] - on + 1) if hit else None, predicted=hit[0][1] if hit else None, false_alarms=len(fa)))
    return out
def summary(rows):
    att = [r for r in rows if r['family'] != 'benign']; ben = sum(r['benign_seconds'] for r in rows)
    d = [r for r in att if r['detected']]
    return dict(sessions=len(att), detected=len(d), correct=sum(r['predicted'] == r['family'] for r in d), recall_s=round(sum(r['anomalous_attack_seconds'] for r in att) / max(1, sum(r['attack_seconds'] for r in att)), 4),
                fpr_s=round(sum(r['fp_seconds'] for r in rows) / max(1, ben), 4), false_alarms=sum(r['false_alarms'] for r in rows),
                false_alarm_sessions=sum(1 for r in rows if r['false_alarms']), median_delay=float(np.median([r['delay_s'] for r in d])) if d else None)
if __name__ == '__main__':
    S = [json.loads(l) for l in open(sys.argv[1])]; out = {}; test_rep = 2
    tr, te = split(S, test_rep); Xb, Xa, ya = train_sets(tr)
    for g in GATES:
        for c in CLFS:
            t0 = time.time(); det = Detector(g, c).fit(Xb, Xa, ya); ft = time.time() - t0; t1 = time.time(); rows = evaluate(det, te); et = time.time() - t1
            out[f'{g}+{c}'] = dict(summary=summary(rows), rows=rows, fit_s=ft, eval_s=et); print(g, c, out[f'{g}+{c}']['summary'], flush=True)
    sweep = {}
    for c in (0.0, 0.01, 0.02, 0.05, 0.1):
        rows = evaluate(Detector('iforest', 'rf', contam=c).fit(Xb, Xa, ya), te); sweep[c] = summary(rows); print('contam', c, sweep[c], flush=True)
    det = Detector('iforest', 'rf').fit(*train_sets(S)); pickle.dump(det, open(sys.argv[3] if len(sys.argv) > 3 else 'data/detector.pkl', 'wb'))
    json.dump(dict(n_train_benign=len(Xb), n_train_attack=len(Xa), results=out, contamination_sweep=sweep), open(sys.argv[2], 'w'), indent=1)
