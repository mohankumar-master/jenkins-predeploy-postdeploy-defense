"""Create the four pipeline jobs from SCM: pd-ci, pd-monitor, pd-respond (latency-tuned) and pd-respond-std (Jenkins defaults).
The credential 'jenkins-api' (user name and API token used by the monitor) must exist."""
import base64, json, sys, urllib.request, urllib.parse, http.cookiejar, os
URL = os.environ.get('JENKINS_URL', 'http://127.0.0.1:8080'); USER = os.environ.get('JENKINS_USER', 'ci'); TOKEN = open(os.environ.get('JENKINS_TOKEN_FILE', '/work7/jenkins/api.token')).read().strip()
REPO = os.environ.get('REPO_URL', 'file:///home/claude/jenkins-predeploy-postdeploy-defense')
cj = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj)); AUTH = 'Basic ' + base64.b64encode(f'{USER}:{TOKEN}'.encode()).decode()
def req(path, data=None, ctype='application/xml'):
    return op.open(urllib.request.Request(URL + path, data=data, headers={'Authorization': AUTH, 'Content-Type': ctype}, method='POST' if data is not None else 'GET'), timeout=60)
def job_xml(script, desc, quiet=None):
    q = f'<quietPeriod>{quiet}</quietPeriod>' if quiet is not None else ''
    return f"""<?xml version='1.1' encoding='UTF-8'?>
<flow-definition plugin="workflow-job"><description>{desc}</description><keepDependencies>false</keepDependencies><properties/>{q}
<definition class="org.jenkinsci.plugins.workflow.cps.CpsScmFlowDefinition" plugin="workflow-cps">
<scm class="hudson.plugins.git.GitSCM" plugin="git"><configVersion>2</configVersion><userRemoteConfigs><hudson.plugins.git.UserRemoteConfig><url>{REPO}</url></hudson.plugins.git.UserRemoteConfig></userRemoteConfigs>
<branches><hudson.plugins.git.BranchSpec><name>*/main</name></hudson.plugins.git.BranchSpec></branches><doGenerateSubmoduleConfigurations>false</doGenerateSubmoduleConfigurations><submoduleCfg class="empty-list"/><extensions/></scm>
<scriptPath>{script}</scriptPath><lightweight>true</lightweight></definition><triggers/><disabled>false</disabled></flow-definition>"""
for name, script, desc, q in (('pd-ci', 'Jenkinsfile', 'Build, pre-deployment analyses, gate, deploy', None), ('pd-monitor', 'jenkins/monitor.Jenkinsfile', 'Post-deployment monitor', None),
                              ('pd-respond', 'jenkins/respond-fast.Jenkinsfile', 'Latency-tuned response', 0), ('pd-respond-std', 'jenkins/respond.Jenkinsfile', 'Response with Jenkins defaults', None)):
    x = job_xml(script, desc, q).encode()
    try: req(f'/job/{name}/config.xml', x); print('updated', name)
    except urllib.error.HTTPError: req(f'/createItem?name={name}', x); print('created', name)
