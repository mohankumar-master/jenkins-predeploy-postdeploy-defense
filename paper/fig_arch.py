import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
plt.rcParams['font.family'] = 'Liberation Serif'
fig, ax = plt.subplots(figsize=(3.4, 4.6), dpi=300); ax.set_xlim(-0.15, 10.15); ax.set_ylim(-0.15, 13.65); ax.axis('off')
def box(x, y, w, h, t, fc='#ffffff', fs=7):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.02,rounding_size=0.15', fc=fc, ec='#222222', lw=0.6))
    ax.text(x + w / 2, y + h / 2, t, ha='center', va='center', fontsize=fs, linespacing=1.1)
def arr(x1, y1, x2, y2, dash=False):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle='-|>', mutation_scale=6, lw=0.6, color='#222222', linestyle='--' if dash else '-'))
C1, C2, C3, C4 = '#dbe8f5', '#fbe5d6', '#e2f0d9', '#eeeeee'
ax.text(0.0, 13.25, 'Jenkins job pd-ci', fontsize=7.5, fontweight='bold')
box(0.0, 12.0, 3.0, 1.0, 'Git repository', C4); box(3.6, 12.0, 6.4, 1.0, 'Build (layer cache)', C1); arr(3.0, 12.5, 3.6, 12.5)
box(0.0, 10.2, 3.1, 1.3, 'Vulnerability\nmatching', C1); box(3.45, 10.2, 3.1, 1.3, 'Differential\nstatic analysis', C1); box(6.9, 10.2, 3.1, 1.3, 'Behavioural\nsandbox', C1)
for x in (1.55, 5.0, 8.45): arr(6.8, 12.0, x, 11.5); arr(x, 10.2, 5.0, 9.5)
box(0.0, 8.5, 10.0, 1.0, 'Gate (fail-fast on the first blocking analysis)', C1)
box(0.0, 6.9, 10.0, 1.1, 'Delta image distribution to three workers;\nprimary on node-a, warm standby on node-b', C1); arr(5.0, 8.5, 5.0, 8.0)
ax.text(0.0, 6.25, 'Kubernetes cluster', fontsize=7.5, fontweight='bold')
box(0.0, 4.1, 3.1, 1.8, 'node-a\nactive primary\n(label active)', C3); box(3.45, 4.1, 3.1, 1.8, 'node-b\nwarm standby\n(log every 0.2 s)', C3); box(6.9, 4.1, 3.1, 1.8, 'node-c\nspare for\nre-protection', C3)
arr(3.45, 5.0, 3.1, 5.0); arr(5.0, 6.9, 5.0, 5.9, dash=True)

box(0.0, 1.9, 10.0, 1.2, 'pd-monitor: 1 Hz telemetry of the active pod,\nIsolation Forest gate + random-forest family', C2)
box(0.0, 0.0, 10.0, 1.4, 'pd-respond: attacker-scoped isolation (network attacks)\nor warm-standby migration (in-pod compromise)', C2)
arr(1.55, 4.1, 1.55, 3.1, dash=True); arr(5.0, 1.9, 5.0, 1.4); arr(8.45, 1.4, 8.45, 4.1, dash=True)
fig.tight_layout(pad=0.05); fig.savefig('/work8/paper/fig/arch.png'); print('ok')
