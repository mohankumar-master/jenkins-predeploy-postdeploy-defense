import json, os, sys, statistics as st
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt; import numpy as np
plt.rcParams.update({'font.family': 'Liberation Serif', 'font.size': 8, 'axes.linewidth': 0.6, 'xtick.major.width': 0.6, 'ytick.major.width': 0.6})
S = json.load(open(os.environ.get('SUMMARY', '/home/claude/jenkins-predeploy-postdeploy-defense/results/summary.json'))); O = '/work8/paper/fig'
md = lambda v: st.median(v) if v else 0
COL = ['#4472c4', '#ed7d31', '#a5a5a5', '#70ad47', '#ffc000']
# Figure 2: time from build start to protected deployment / to rejection
CI = S['ci']; g = lambda c, k: CI[c]['stages'].get(k, {}).get('median') or 0
fig, ax = plt.subplots(figsize=(3.35, 1.9), dpi=300)
rows = [('Baseline, passed', 'baseline', 'analyse_pass', True), ('Optimized, passed', 'optimized', 'analyse_pass', True), ('Baseline, blocked', 'baseline', 'analyse_block', False), ('Optimized, blocked', 'optimized', 'analyse_block', False)]
for i, (lab, c, an, dep) in enumerate(rows):
    parts = [g(c, 'checkout') + g(c, 'build'), g(c, an), (g(c, 'gate') + g(c, 'deploy')) if dep else 0]; left = 0
    for j, p in enumerate(parts):
        ax.barh(i, p, left=left, color=COL[j], height=0.6, label=['Checkout and build', 'Pre-deployment analyses', 'Gate and deployment'][j] if i == 0 else None); left += p
    ax.text(left + 0.8, i, f'{left:.1f} s', va='center', fontsize=7)
ax.set_yticks(range(4)); ax.set_yticklabels([r[0] for r in rows]); ax.invert_yaxis(); ax.set_xlabel('Median time (s)'); ax.set_xlim(0, max(80, ax.get_xlim()[1]))
ax.legend(fontsize=6.5, frameon=False, loc='lower right'); ax.spines[['top', 'right']].set_visible(False); fig.tight_layout(pad=0.2); fig.savefig(f'{O}/pipeline.png')
# Figure 3: detector comparison (with random forest as classifier)
D = S['detectors']; names = [('iforest', 'Isolation\nForest'), ('ocsvm', 'One-class\nSVM'), ('lof', 'LOF'), ('robustcov', 'Robust\ncovariance')]
fig, ax = plt.subplots(figsize=(3.35, 1.9), dpi=300); x = np.arange(4); w = 0.38
rec = [100 * D[f'{k}+rf']['recall_s'] for k, _ in names]; fpr = [100 * D[f'{k}+rf']['fpr_s'] for k, _ in names]
ax.bar(x - w / 2, rec, w, color=COL[0], label='Attack seconds flagged (%)'); ax2 = ax.twinx(); ax2.bar(x + w / 2, fpr, w, color=COL[1], label='Benign seconds flagged (%)')
for i in range(4): ax.text(x[i] - w / 2, rec[i] + 1, f'{rec[i]:.0f}', ha='center', fontsize=6.5); ax2.text(x[i] + w / 2, fpr[i] + 0.1, f'{fpr[i]:.1f}', ha='center', fontsize=6.5)
ax.set_xticks(x); ax.set_xticklabels([n for _, n in names], fontsize=7); ax.set_ylim(0, 115); ax2.set_ylim(0, max(fpr) * 1.6); ax.set_ylabel('Recall per second (%)'); ax2.set_ylabel('False positives per second (%)')
h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels(); ax.legend(h1 + h2, l1 + l2, fontsize=6.2, frameon=False, loc='upper center', ncol=2, bbox_to_anchor=(0.5, 1.17))
fig.tight_layout(pad=0.2); fig.savefig(f'{O}/detectors.png')
# Figure 4: migration benchmark (2 x 2)
M = S.get('mig_bench', {})
if M:
    keys = [('cold|std', 'Cold,\ndefault job'), ('cold|fast', 'Cold,\ntuned job'), ('warm|std', 'Warm,\ndefault job'), ('warm|fast', 'Warm,\ntuned job')]
    fig, ax = plt.subplots(figsize=(3.35, 1.9), dpi=300); x = np.arange(4)
    disp = [M.get(k, {}).get('trigger_to_start') or 0 for k, _ in keys]; act = [M.get(k, {}).get('serving') or 0 for k, _ in keys]
    ax.bar(x, disp, 0.55, color=COL[2], label='Trigger to action start'); ax.bar(x, act, 0.55, bottom=disp, color=COL[3], label='Action start to service restored')
    for i in range(4): ax.text(x[i], disp[i] + act[i] + 0.15, f'{disp[i] + act[i]:.1f} s', ha='center', fontsize=6.5)
    ax.set_xticks(x); ax.set_xticklabels([n for _, n in keys], fontsize=7); ax.set_ylabel('Median time (s)'); ax.legend(fontsize=6.3, frameon=False, loc='upper right')
    ax.spines[['top', 'right']].set_visible(False); ax.set_ylim(0, max(d + a for d, a in zip(disp, act)) * 1.55); fig.tight_layout(pad=0.2); fig.savefig(f'{O}/migration.png')
print('figs ok')
# Figure 5: end-to-end timeline
E2 = S.get('e2e', [])
if E2:
    em = lambda c, k: md([x[k] for x in E2 if x['config'] == c and x.get(k) is not None])
    fig, ax = plt.subplots(figsize=(3.35, 1.55), dpi=300)
    for i, c in enumerate(('baseline', 'optimized')):
        parts = [em(c, 'predeploy'), em(c, 'deploy'), em(c, 'detect'), em(c, 'dispatch'), em(c, 'serving')]; left = 0
        labs = ['Pre-deployment analyses', 'Distribution and deployment', 'Detection', 'Dispatch', 'Migration to restored service']
        for j, p in enumerate(parts):
            ax.barh(i, p, left=left, color=COL[j], height=0.55, label=labs[j] if i == 0 else None); left += p
        ax.text(left + 0.8, i, f'{left:.1f} s', va='center', fontsize=7)
    ax.set_yticks([0, 1]); ax.set_yticklabels(['Baseline', 'Optimized']); ax.invert_yaxis(); ax.set_xlabel('Median time (s); the interval between deployment and attack is omitted')
    ax.set_xlim(0, 105); ax.legend(fontsize=5.8, frameon=False, loc='lower right', ncol=1); ax.spines[['top', 'right']].set_visible(False); fig.tight_layout(pad=0.2); fig.savefig(f'{O}/e2e.png')
print('fig5 ok')
