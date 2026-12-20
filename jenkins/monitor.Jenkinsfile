// pd-monitor: post-deployment monitor of the active pod (Isolation Forest gate + random-forest family classifier).
pipeline {
  agent any
  parameters { choice(name: 'DISPATCH', choices: ['fast', 'std', 'inline']); choice(name: 'MIG', choices: ['warm', 'cold']); string(name: 'MAX_EVENTS', defaultValue: '50') }
  environment { RESULTS = '/work8/results' }
  stages { stage('Monitor') { steps { withCredentials([usernamePassword(credentialsId: 'jenkins-api', usernameVariable: 'JUSER', passwordVariable: 'JTOKEN')]) {
    sh 'python3 postdeploy/monitor.py --dispatch "$DISPATCH" --mig "$MIG" --max-events "$MAX_EVENTS"' } } } }
}
