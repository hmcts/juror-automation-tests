def dispatchRecovery() {
  if (params.ChromeDriverRecoveryRun?.trim() || env.CHROMEDRIVER_RECOVERY_REQUESTED == 'true' ||
      !(env.BRANCH_NAME in ['master', 'nightly-dev']) || env.CHANGE_ID || env.envDriver != 'chrome') {
    return
  }

  List<String> versions = sh(
    label: 'Check current functional-test results for a ChromeDriver mismatch',
    script: 'python3 ci/chromedriver_failure.py',
    returnStdout: true
  ).trim().tokenize()
  String versionPattern = /[0-9]{1,4}(\.[0-9]{1,10}){3}/
  if (versions.size() != 2 || !versions.every { it ==~ versionPattern }) {
    echo 'No single confirmed mismatch with the vendored Linux ChromeDriver.'
    return
  }
  if (!(env.GIT_COMMIT ==~ /[0-9a-f]{40}/) || !env.BUILD_URL) {
    error('The failed Jenkins build is missing checkout or build metadata.')
  }

  // The callback can be invoked again after an infrastructure retry.
  env.CHROMEDRIVER_RECOVERY_REQUESTED = 'true'
  String body = writeJSON(returnText: true, json: [
    ref: 'master',
    inputs: [
      browser_version: versions[0],
      driver_version: versions[1],
      jenkins_build_url: env.BUILD_URL,
      jenkins_commit: env.GIT_COMMIT,
      jenkins_branch: env.BRANCH_NAME
    ]
  ])
  String workflowRun
  withCredentials([string(credentialsId: 'juror-chromedriver-workflow-token', variable: 'JUROR_CHROMEDRIVER_TOKEN')]) {
    def response = httpRequest(
      url: 'https://api.github.com/repos/hmcts/juror-automation-tests/actions/workflows/chromedriver-recovery.yml/dispatches',
      httpMode: 'POST',
      contentType: 'APPLICATION_JSON',
      customHeaders: [
        [name: 'Authorization', value: 'Bearer ' + env.JUROR_CHROMEDRIVER_TOKEN, maskValue: true],
        [name: 'Accept', value: 'application/vnd.github+json'],
        [name: 'X-GitHub-Api-Version', value: '2026-03-10']
      ],
      requestBody: body,
      timeout: 20,
      quiet: true,
      consoleLogResponseBody: false,
      validResponseCodes: '200'
    )
    workflowRun = readJSON(text: response.content, returnPojo: true).workflow_run_id?.toString()
  }
  if (!(workflowRun ==~ /[1-9][0-9]{0,19}/)) {
    error('GitHub did not return a valid ChromeDriver recovery run ID.')
  }

  def retryParameters = [
    string(name: 'Browser', value: env.envDriver),
    string(name: 'EnvironmentChoice', value: env.envName),
    string(name: 'ChromeDriverRecoveryRun', value: workflowRun)
  ]
  [
    'runExpenses', 'runFeatures', 'runJurorTransformation', 'runJurorTransformationMulti',
    'runJurorTransformationWIP', 'runJurorEr', 'runRegression', 'runRegressionSingle',
    'runRegressionWelsh', 'runShakedown'
  ].each { name ->
    retryParameters.add(booleanParam(name: name, value: env[name] == 'true'))
  }
  if (params.containsKey('masterOverride')) {
    retryParameters.add(booleanParam(name: 'masterOverride', value: params.masterOverride))
  }
  build(job: '/' + env.JOB_NAME, parameters: retryParameters, wait: false)
  echo "Queued one Jenkins retry for ChromeDriver recovery workflow run ${workflowRun}."
}

def checkoutRetryRevision(String mergedRevision) {
  if (!(mergedRevision ==~ /[0-9a-f]{40}/)) {
    error('ChromeDriver recovery did not provide a valid merged revision.')
  }
  withEnv(["JUROR_RECOVERY_MERGE=${mergedRevision}"]) {
    sh(label: 'Check out the verified ChromeDriver recovery revision', script: '''
      set -eu
      case "$BRANCH_NAME" in
        master|nightly-dev) ;;
        *) exit 1 ;;
      esac
      branch_tip="refs/remotes/juror-recovery/$BRANCH_NAME"
      git fetch --no-tags https://github.com/hmcts/juror-automation-tests.git "+refs/heads/$BRANCH_NAME:$branch_tip"
      driver_path=src/test/resources/drivers/chromedriver-linux64
      if ! git merge-base --is-ancestor "$JUROR_RECOVERY_MERGE" "$branch_tip"; then
        echo 'The current protected branch does not contain the verified ChromeDriver merge.' >&2
        exit 1
      fi
      if ! git diff --quiet "$JUROR_RECOVERY_MERGE" "$branch_tip" -- \
          "$driver_path/chromedriver" "$driver_path/LICENSE.chromedriver" "$driver_path/THIRD_PARTY_NOTICES.chromedriver"; then
        echo 'The current protected branch has different ChromeDriver files from the verified merge.' >&2
        exit 1
      fi
      if [ "$BRANCH_NAME" = master ]; then
        git checkout --detach "$JUROR_RECOVERY_MERGE"
      else
        git checkout --detach "$branch_tip"
      fi
    ''')
  }
  env.GIT_COMMIT = sh(script: 'git rev-parse HEAD', returnStdout: true).trim()
  env.LAST_COMMIT_TIMESTAMP = sh(
    script: "git log -1 --pretty='%cd' --date=iso | TZ=UTC date '+%Y%m%d%H%M%S' -f -",
    returnStdout: true
  ).trim()
  echo "ChromeDriver retry is testing ${env.GIT_COMMIT} with the driver from ${mergedRevision}."
}

return this
