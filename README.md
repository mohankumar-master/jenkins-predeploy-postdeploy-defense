# jenkins-predeploy-postdeploy-defense

Code, Jenkins pipelines and cluster data for the manuscript *"Shortening the Path from Build to Containment: Jenkins-Automated Image Screening, Learned Runtime Detection and Warm-Standby Container Migration in Kubernetes"* (Mohan Kumar T G, Sanjay H A), prepared for the International Journal of Safety and Security Engineering.

Jenkins automates every step on a k3s cluster with three workers. Each step runs in a **baseline** configuration (common practice) and an **optimized** one (one time-reduction technique per step).

| Job | Definition | Role |
|---|---|---|
| `pd-ci` | `Jenkinsfile` | build → vulnerability matching, static layer analysis, behavioural sandbox → gate → image distribution → primary (+ warm standby) → arm monitor |
| `pd-monitor` | `jenkins/monitor.Jenkinsfile` | 1 Hz telemetry of the active pod; Isolation Forest gate + random-forest family classifier |
| `pd-respond` | `jenkins/respond-fast.Jenkinsfile` | response tuned for latency (no workspace checkout, zero quiet period) |
| `pd-respond-std` | `jenkins/respond.Jenkinsfile` | the same response with the Jenkins defaults |

## Pre-deployment screening (`predeploy/`)

- `vulnmatch.py`: Debian/Python package inventory matched against Ubuntu and PyPA OSV advisories, NVD scores and CISA KEV (`data/advisories`). An image is blocked by a fixable vulnerability that is in KEV or has CVSS ≥ 9.0. The optimized version keeps a serialised index and caches results by inventory hash.
- `static_layers.py`: content rules applied to files not owned by a package:
  - R1: set-ID files.
  - R2: high-entropy executables.
  - R3: indicator patterns (mining pool, decoded-code execution, `/dev/tcp`, `nc -e`, hard-coded public endpoint).
  - R4: preload variables.

  The baseline exports the image and scans every layer. The optimized version reads only the layers added above the base image, straight from the containerd snapshots, and caches results per layer digest.
- `sandbox.py`: runs the image on an isolated bridge with egress dropped and sends smoke traffic. Processes, CPU and TCP connection attempts are sampled every 250 ms and checked against the behaviour manifest (labels `defense.procs` and `defense.egress`). The optimized version stops at the first violation.
- `gate.py`: fuses the three verdicts. In the optimized pipeline the three analyses run as parallel, fail-fast Jenkins stages.

## Image variants (`images/variants.json`)

| Variant | Content |
|---|---|
| `c1-clean`, `c2-assets`, `c3-agent` | benign: plain service; compressed assets with high entropy; a declared helper process |
| `m1-trojan-pth` | trojanized wheel with a consistent RECORD and a `.pth` hook that connects to an external address |
| `m2-timebomb-miner` | miner started after 90 s, with a mining-pool configuration |
| `m3-obfuscated` | base64 dropper executed only when a trigger variable is set |
| `m4-beacon` | plain beacon to a hard-coded external address |
| `m5-eager-miner` | immediate miner without indicator strings |
| `m6-suid-backdoor` | set-user-ID copy of the shell |
| `m7-stale-base` | outdated Ubuntu base image |

The external addresses are documentation ranges (TEST-NET), and the host drops traffic to them.

## Deployment and response

- `deploy/cluster.py`: image distribution. The baseline imports the full archive into one node after another; the optimized version sends each node a delta of the containerd export (only the blobs it lacks) in parallel. It also deploys the active primary and the warm standby, with services `shop` (NodePort 30080, `active=true` pods only) and `shop-primary` (used for replication).
- `app/shop.py`: an order service with a hash-chained log. Roles are `primary`, `standby` (pulls the log every 200 ms and verifies each record) and `restore`.
- `respond/actions.py`:
  - attacker-scoped isolation: a NetworkPolicy that excludes the dominant sources from conntrack, or a lockdown when sources are spoofed;
  - warm migration: fence, promote the standby with the final delta, switch the label, verify, re-protect;
  - cold migration: fence, export, start a new pod, import, switch.

## Experiments (`experiments/`) and data (`results/raw/`)

| Driver | Output |
|---|---|
| `build_matrix.py 2` | `ci_stages.jsonl` (stage timings of 40 pd-ci builds) and `ci_builds.jsonl` (reports of every analysis) |
| `collect.py 3` | `telemetry.jsonl` (1 Hz telemetry of 9 benign and 36 attack sessions, no response) |
| `postdeploy/models.py` | `detectors.json` (4 anomaly gates × 4 classifiers, contamination sweep) and `data/detector.pkl` |
| `mig_bench.py <tag> 5` | `mig_bench.jsonl` (warm/cold × tuned/default response job, under client load) |
| `response_runs.py <tag> 3` | `response_runs.jsonl`, `events.jsonl`, `responses.jsonl` (online monitor and response) |
| `e2e.py 3` | `e2e.jsonl` (pd-ci submission → deployment → miner → migration) |

`cl_*.jsonl` files record every benign client request. `analysis/analyse.py results/raw results/summary.json` builds the summary used for the tables and figures. The sources of the manuscript are in `paper/`.

Two runs were repeated:
- In the build matrix, the container runtime refused the delta import of one optimized deployment (build 37). The loader now falls back to the full archive, and the build was repeated as build 42.
- The first attempt at the migration benchmark failed because kubelet image garbage collection had removed the test image. Deployments now re-import a missing image.

## Reproducing

Requirements: k3s v1.31 (server plus agents `node-a/b/c`), Docker with the containerd snapshotter, and Jenkins 2.580.3 LTS with the Pipeline, Git and Credentials plugins. The Jenkins credential `jenkins-api` holds the user name and API token that the monitor uses.

```
python3 jenkins/setup.py                         # creates pd-ci, pd-monitor, pd-respond, pd-respond-std from SCM
RESULTS=/path/to/results python3 experiments/build_matrix.py 2
RESULTS=/path/to/results python3 experiments/collect.py 3
python3 postdeploy/models.py results/raw/telemetry.jsonl results/raw/detectors.json data/detector.pkl
RESULTS=/path/to/results python3 experiments/mig_bench.py pd/shop:c1-clean-t0 5
RESULTS=/path/to/results python3 experiments/response_runs.py pd/shop:c1-clean-t0 3
RESULTS=/path/to/results python3 experiments/e2e.py 3
```

## Limitations

The workers share one kernel and two CPU cores. The 20 s sandbox window caps the optimized pipeline time for images that pass, and behaviour that starts later or only on a trigger escapes the sandbox. The detector was trained in the same testbed, and the Isolation Forest needs attack seconds in its training stream (5% here).
