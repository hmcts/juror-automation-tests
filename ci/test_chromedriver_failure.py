import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import chromedriver_failure as failure


MISMATCH = (
    "org.openqa.selenium.SessionNotCreatedException: session not created: "
    "This version of ChromeDriver only supports Chrome version 142\n"
    "Current browser version is 143.0.7499.90 with binary path /usr/bin/google-chrome"
)


class ChromeDriverFailureTests(unittest.TestCase):
    def test_courgette_failed_hook_reports_the_runtime_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "cucumber.json"
            report.write_text(json.dumps([{"elements": [{"before": [
                {"result": {"status": "failed", "error_message": MISMATCH}},
                {"result": {"status": "passed", "error_message": MISMATCH.replace("143", "144")}},
            ]}]}]), encoding="utf-8")

            messages = failure.cucumber_report_failures([report])
            self.assertEqual(failure.reported_mismatches(messages), {("143.0.7499.90", "142")})

    def test_junit_reports_only_failed_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "TEST-functional.xml"
            report.write_text(
                f"<testsuite><testcase><system-out>{MISMATCH.replace('143', '144')}</system-out></testcase>"
                f"<testcase><failure>{MISMATCH}</failure></testcase></testsuite>",
                encoding="utf-8",
            )
            self.assertEqual(
                failure.reported_mismatches(failure.junit_failures([report])),
                {("143.0.7499.90", "142")},
            )

    def test_unrelated_errors_do_not_confirm_a_mismatch(self):
        messages = [
            "org.openqa.selenium.SessionNotCreatedException: chrome failed to start",
            MISMATCH.replace("SessionNotCreatedException", "WebDriverException"),
            MISMATCH.replace("143.0.7499.90", "142.0.7444.180"),
        ]
        self.assertEqual(failure.reported_mismatches(messages), set())

    def test_only_the_vendored_drivers_supported_major_can_be_dispatched(self):
        for driver_version, expected in (
            ("142.0.7444.180", "143.0.7499.90 142.0.7444.180\n"),
            ("141.0.7390.65", ""),
        ):
            with self.subTest(driver_version=driver_version):
                process = subprocess.CompletedProcess([], 0, f"ChromeDriver {driver_version}\n")
                output = io.StringIO()
                with (
                    patch.object(failure.sys, "platform", "linux"),
                    patch.object(failure.platform, "machine", return_value="x86_64"),
                    patch.object(failure, "junit_failures", return_value=[]),
                    patch.object(failure, "cucumber_report_failures", return_value=[MISMATCH]),
                    patch.object(failure.subprocess, "run", return_value=process),
                    contextlib.redirect_stdout(output),
                ):
                    failure.main()

                self.assertEqual(output.getvalue(), expected)

    def test_ambiguous_versions_do_not_dispatch(self):
        with (
            patch.object(failure.sys, "platform", "linux"),
            patch.object(failure.platform, "machine", return_value="x86_64"),
            patch.object(failure, "junit_failures", return_value=[MISMATCH]),
            patch.object(
                failure, "cucumber_report_failures", return_value=[MISMATCH.replace("143", "144")]
            ),
            patch.object(failure.subprocess, "run") as run,
        ):
            failure.main()

        run.assert_not_called()
