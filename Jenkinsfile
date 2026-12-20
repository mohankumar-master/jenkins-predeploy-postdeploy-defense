// pd-ci: build -> pre-deployment analyses -> gate -> load and deploy -> arm the post-deployment monitor.
// CONFIG=baseline: no build cache, analyses one after another (full static scan, cold advisory index, full sandbox window),
//                  full image archive imported node after node, single replica.
// CONFIG=optimized: build cache, the three analyses in parallel with fail-fast, differential static scan with layer cache,
//                   cached advisory index, sandbox early exit, delta image distribution in parallel, warm standby.
pipeline {
  agent any
  options { disableConcurrentBuilds() }
  parameters {
    choice(name: 'VARIANT', choices: ['c1-clean', 'c2-assets', 'c3-agent', 'm1-trojan-pth', 'm2-timebomb-miner', 'm3-obfuscated', 'm4-beacon', 'm5-eager-miner', 'm6-suid-backdoor', 'm7-stale-base'])
    choice(name: 'CONFIG', choices: ['optimized', 'baseline'])
    booleanParam(name: 'ARM_MONITOR', defaultValue: false)
  }
  environment { RESULTS = '/work8/results'; TAG = "pd/shop:${params.VARIANT}-${params.CONFIG}-b${env.BUILD_NUMBER}"; BASE = 'abg/noble-patched-flask:clean' }
  stages {
    stage('Build') { steps { sh 'rm -f *.json; python3 predeploy/build.py "$VARIANT" "$TAG" $([ "$CONFIG" = baseline ] && echo nocache || echo cache)' } }
    stage('Analyse (sequential)') {
      when { expression { params.CONFIG == 'baseline' } }
      steps {
        sh 'python3 predeploy/vulnmatch.py "$TAG"'
        sh 'python3 predeploy/static_layers.py "$TAG" "$BASE" full'
        sh 'python3 predeploy/sandbox.py "$TAG"'
      }
    }
    stage('Analyse (parallel)') {
      when { expression { params.CONFIG == 'optimized' } }
      failFast true
      parallel {
        stage('Vulnerabilities') { steps { sh 'python3 predeploy/vulnmatch.py "$TAG" fast; python3 -c "import json,sys; sys.exit(3 if json.load(open(\'vuln.json\'))[\'block\'] else 0)"' } }
        stage('Static layers') { steps { sh 'python3 predeploy/static_layers.py "$TAG" "$BASE" differential; python3 -c "import json,sys; sys.exit(3 if json.load(open(\'static.json\'))[\'block\'] else 0)"' } }
        stage('Sandbox') { steps { sh 'python3 predeploy/sandbox.py "$TAG" early; python3 -c "import json,sys; sys.exit(3 if json.load(open(\'sandbox.json\'))[\'block\'] else 0)"' } }
      }
    }
    stage('Gate') { steps { sh 'python3 predeploy/gate.py' } }
    stage('Load and deploy') { steps { sh 'python3 deploy/cluster.py "$TAG" "$CONFIG"' } }
    stage('Arm monitor') {
      when { expression { params.ARM_MONITOR } }
      steps { build job: 'pd-monitor', wait: false, parameters: [string(name: 'DISPATCH', value: params.CONFIG == 'optimized' ? 'fast' : 'std'), string(name: 'MIG', value: params.CONFIG == 'optimized' ? 'warm' : 'cold')] }
    }
  }
  post { always { archiveArtifacts artifacts: '*.json', allowEmptyArchive: true; sh 'python3 jenkins/record.py "$BUILD_NUMBER" "$VARIANT" "$CONFIG" "$TAG" || true' } }
}
