// pd-respond-std: the same response with the Jenkins defaults (workspace checkout, default quiet period).
pipeline {
  agent any
  parameters { string(name: 'FAMILY'); string(name: 'NODE'); string(name: 'PODIP'); string(name: 'EVENT'); string(name: 'MIG', defaultValue: 'cold') }
  environment { RESULTS = '/work8/results' }
  stages { stage('Respond') { steps { sh 'python3 respond/actions.py --family "$FAMILY" --node "$NODE" --podip "$PODIP" --event "$EVENT" --mig "$MIG"' } } }
}
