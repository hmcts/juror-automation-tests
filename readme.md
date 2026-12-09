# juror-automation-tools
Automated test framework for Juror

## Dependency CVE remediation

Use [Dependency Check](.github/workflows/dependency-check.yml) for dependency
findings and CodeQL for source analysis. For a Jenkins dependency-check failure,
start with that run's report and console output. A scan setup, advisory feed or
compilation failure needs build diagnosis before remediation. For each blocking
finding, record the CVE, artifact, resolved version and failing run.

Jenkins publishes a GitHub check with CVE IDs and package coordinates when the
dependency-check stage fails and a fresh report contains unsuppressed CVEs.
The [remediation workflow](.github/workflows/jenkins-cve-remediation.yml) matches
that check to the failed Jenkins build and runs the bundled Juror skill. It
requires an `OPENAI_API_KEY` Actions secret and starts receiving status events
once the workflow is on `master`. Codex drafts one dependency fix. A separate
runner scans the candidate with the Jenkins scope and threshold, adds expiring
rules for original CVE/artifact pairs that still block at the resolved version,
and scans again. Review
the reports and candidate patch in the `jenkins-cve-remediation` artifact before
applying the changes or rerunning Jenkins.

1. Check the advisory's affected and fixed versions. For a transitive dependency,
   identify which dependency path selected it. Use the actual affected
   configuration, such as `testRuntimeClasspath`.

   ```sh
   ./gradlew dependencyInsight --dependency group:artifact --configuration testRuntimeClasspath
   ```

2. Try one compatible dependency fix, such as a direct or parent upgrade, an
   exact constraint or removing an unused dependency. Check the resolved version
   and run a fresh scan. Record the outcome for each finding even if other
   findings keep the scan red. Record the evidence when a fix is unavailable.

   ```sh
   ./gradlew dependencyCheckAnalyze
   ```

   Use **Run workflow** on the remediation branch for CI evidence and match the
   result to the revision under review. Download the `dependency-check-<attempt>`
   artifact for the summary and reports. An Actions rerun uses the original
   revision. Scans on `master` use the NVD API when the repository secret
   `NVD_API_KEY` is configured and use the public NVD bulk feed otherwise. Branch
   and PR scans use advisory data from a completed `master` scan today or
   yesterday in UTC with the same Dependency-Check version. They refresh
   directly from the public feed when a matching recent cache is unavailable.
   [GitHub Actions reruns](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)

3. After verifying the attempt, keep fixes supported by the report. Add one
   exception in
   [suppressions.xml](config/owasp/suppressions.xml) per unresolved CVE and
   artifact. Pair the exact CVE with the versioned package URL, exact GAV or
   artifact SHA-1. Record the attempt, the exception reason and the expiry.
   Check for duplicates and preserve the scan threshold and analyzers. Verify
   the rule against a fresh report. [OWASP suppression syntax](https://dependency-check.github.io/DependencyCheck/general/suppression.html)
4. After review and merge, start a fresh build of the original job with the same
   effective parameters. Confirm the revision contains the change and that the
   dependency scan ran. Report the result, fixes, suppressions and any remaining
   findings. Stop retries and review the matching rule if a suppressed finding
   still fails.
