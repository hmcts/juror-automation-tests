def awaitMergedRevision(String runId, String branch) {
  if (!(runId ==~ /[1-9][0-9]{0,19}/)) {
    error('Invalid ChromeDriver recovery workflow run ID')
  }
  if (!(branch in ['master', 'nightly-dev'])) {
    error('ChromeDriver recovery requires a trusted Jenkins branch')
  }

  String runPath = "actions/runs/${runId}"
  String mergedRevision = null
  timeout(time: 24, unit: 'HOURS') {
    Map run = github(runPath)
    if (run.event != 'workflow_dispatch' || run.head_branch != 'master' ||
        !(run.path ==~ /\.github\/workflows\/chromedriver-recovery\.yml(?:@(?:refs\/heads\/)?master)?/)) {
      error("Run ${runId} is not a ChromeDriver recovery workflow dispatched on master")
    }

    echo "Waiting for ChromeDriver recovery workflow ${runId}"
    while (run.status != 'completed') {
      sleep(time: 60, unit: 'SECONDS')
      run = github(runPath)
    }

    if (run.conclusion != 'success') {
      error("ChromeDriver recovery workflow ${runId} finished with ${run.conclusion}")
    }

    List receipts = github("${runPath}/artifacts").artifacts.findAll { artifact ->
      !artifact.expired && artifact.name ==~ /chromedriver-pr-[1-9][0-9]*-[0-9a-f]{40}/
    }
    if (receipts.isEmpty()) {
      echo 'No verified ChromeDriver pull request was produced. The functional tests will not be retried.'
      return
    }
    if (receipts.size() != 1) {
      error("ChromeDriver recovery workflow ${runId} produced multiple verification receipts")
    }

    List receipt = receipts[0].name.split('-') as List
    String pullNumber = receipt[2]
    String verifiedHead = receipt[3]
    echo "Waiting for verified ChromeDriver pull request #${pullNumber} to merge"
    while (!mergedRevision) {
      Map pull = github("pulls/${pullNumber}")
      if (pull.base?.repo?.full_name != 'hmcts/juror-automation-tests' || pull.base?.ref != 'master' ||
          pull.head?.repo?.full_name != 'hmcts/juror-automation-tests' ||
          !(pull.head?.ref ==~ /codex\/chromedriver-[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+/) ||
          pull.head?.sha != verifiedHead) {
        error("ChromeDriver pull request #${pullNumber} no longer matches the verified revision")
      }
      if (pull.merged) {
        if (!(pull.merge_commit_sha ==~ /[0-9a-f]{40}/)) {
          error("ChromeDriver pull request #${pullNumber} is missing a valid merge revision")
        }
        mergedRevision = pull.merge_commit_sha
      } else if (pull.state != 'open') {
        echo "ChromeDriver pull request #${pullNumber} closed without merging"
        return
      } else {
        sleep(time: 120, unit: 'SECONDS')
      }
    }

    if (branch == 'nightly-dev') {
      echo "Waiting for nightly-dev to include ChromeDriver merge ${mergedRevision}"
      while (!(github("compare/${mergedRevision}...nightly-dev").status in ['ahead', 'identical'])) {
        sleep(time: 120, unit: 'SECONDS')
      }
    }
  }
  return mergedRevision
}

Map github(String path) {
  Map payload
  retry(3) {
    withCredentials([string(credentialsId: 'juror-chromedriver-workflow-token', variable: 'GITHUB_RECOVERY_TOKEN')]) {
      def response = httpRequest(
        url: "https://api.github.com/repos/hmcts/juror-automation-tests/${path}",
        customHeaders: [
          [name: 'Accept', value: 'application/vnd.github+json'],
          [name: 'X-GitHub-Api-Version', value: '2026-03-10'],
          [name: 'Authorization', value: 'Bearer ' + env.GITHUB_RECOVERY_TOKEN, maskValue: true]
        ],
        validResponseCodes: '200',
        timeout: 20,
        quiet: true,
        consoleLogResponseBody: false
      )
      payload = readJSON(text: response.content, returnPojo: true)
    }
  }
  return payload
}

return this
