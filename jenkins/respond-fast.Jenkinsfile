// pd-respond: response job tuned for latency. The job definition is read by lightweight checkout, the workspace is not checked out,
// and the code is executed from the controller's copy of the repository; the monitor starts it with a zero quiet period.
pipeline {
  agent any
  options { skipDefaultCheckout(true) }
  parameters { string(name: 'FAMILY'); string(name: 'NODE'); string(name: 'PODIP'); string(name: 'EVENT'); string(name: 'MIG', defaultValue: 'warm') }
  environment { RESULTS = '/work8/results'; REPO = '/home/claude/jenkins-predeploy-postdeploy-defense' }
  stages { stage('Respond') { steps { sh 'cd "$REPO" && python3 respond/actions.py --family "$FAMILY" --node "$NODE" --podip "$PODIP" --event "$EVENT" --mig "$MIG"' } } }
}
