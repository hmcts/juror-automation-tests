# juror-automation-tools
Automated test framework for Juror

## ChromeDriver recovery

On `master` and `nightly-dev`, Jenkins starts
[ChromeDriver recovery](.github/workflows/chromedriver-recovery.yml) when a
`fullFunctionalTest` failure confirms a Chrome session version mismatch for the
vendored Linux driver. The dispatch includes the observed versions and Jenkins
build reference.

The workflow selects a Linux x86-64 driver from Chrome for Testing and proposes
the binary, license and notices in one PR per version. Review the changes and
the `ChromeDriver / headless Linux` result on the PR head before merging. The
check opens a WebDriver session with a matching Chrome build. [ChromeDriver version selection](https://developer.chrome.com/docs/chromedriver/downloads/version-selection)

If a verified recovery already merged after the failed checkout, Actions can
test that PR revision again and reuse its merge.

One queued Jenkins retry keeps the original browser, environment and effective
suite choices. It waits up to 24 hours for the verified PR to merge and, on
`nightly-dev`, for the branch to include that merge. The retry checks its
checkout before the build proceeds. Use the retry logs to diagnose any remaining
failure.

### ChromeDriver CI setup

- Configure Jenkins Secret text `juror-chromedriver-workflow-token` with Actions
  write, Pull requests read and Contents read for `hmcts/juror-automation-tests`.
  Scope the Jenkins credential to the trusted branch jobs.
- Jenkins needs the HTTP Request and Pipeline Utility Steps plugins and access to
  `api.github.com`. GitHub Actions must be allowed to create PRs with
  `GITHUB_TOKEN`. Normal branch protections and review apply.
- Use a confirmed mismatch on a trusted Jenkins job for a release check. Verify
  the checked PR head, then the new Jenkins run's revision and parameters after
  merge. Check that an unrelated failure and a failed retry end without another
  recovery dispatch.

## Dependency CVE remediation

Use [Dependency Check](.github/workflows/dependency-check.yml) for dependency
findings and CodeQL for source analysis. For a Jenkins dependency-check failure,
start with that run's report and console output. A scan setup, advisory feed or
compilation failure needs build diagnosis before remediation. For each blocking
finding, record the CVE, artifact, resolved version and failing run.

1. Check the advisory's affected and fixed versions. For a transitive dependency,
   identify which dependency path selected it. Use the actual affected
   configuration, such as `testRuntimeClasspath`.

   ```sh
   ./gradlew dependencyInsight --dependency group:artifact --configuration testRuntimeClasspath
   ```

2. Try a compatible direct dependency or parent upgrade first. If needed, try a
   distinct second route, such as the existing BOM, an exact constraint or
   removing an unused dependency. After each attempt, check the resolved version
   and run a fresh scan. Record the outcome for each finding even if other
   findings keep the scan red. Record the evidence when a route is unavailable.

   ```sh
   ./gradlew dependencyCheckAnalyze
   ```

   Use **Run workflow** on the remediation branch for CI evidence and match the
   result to the revision under review. Download the `dependency-check-<attempt>`
   artifact for the summary and reports. An Actions rerun uses the original
   revision. Scans on `master` use the NVD API when the repository secret
   `NVD_API_KEY` is configured and use the public NVD bulk feed otherwise. Branch
   and PR scans use advisory data from a completed `master` scan today or
   yesterday in UTC, or refresh directly from the public feed when the cache is
   missing or older. [GitHub Actions reruns](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)

3. After two unsuccessful attempts, revert the failed edits for that finding and
   keep verified fixes for other findings. Add one exception in
   [suppressions.xml](config/owasp/suppressions.xml) per unresolved CVE and
   artifact. Pair the exact CVE with the versioned package URL, exact GAV or
   artifact SHA-1. Record both attempts, the exception reason and the expiry.
   Check for duplicates and preserve the scan threshold and analyzers. Verify
   the rule against a fresh report. [OWASP suppression syntax](https://dependency-check.github.io/DependencyCheck/general/suppression.html)
4. After review and merge, start a fresh build of the original job with the same
   effective parameters. Confirm the revision contains the change and that the
   dependency scan ran. Report the result, fixes, suppressions and any remaining
   findings. Stop retries and review the matching rule if a suppressed finding
   still fails.
