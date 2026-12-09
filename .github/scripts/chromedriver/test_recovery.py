import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import recovery


def release(version):
    return {
        "version": version,
        "downloads": {
            product: [{
                "platform": "linux64",
                "url": f"{recovery.ARCHIVE_ROOT}/{version}/linux64/{product}-linux64.zip",
            }]
            for product in ("chrome", "chromedriver")
        },
    }


class RecoveryTests(unittest.TestCase):
    def test_exact_chrome_for_testing_release_beats_stable(self):
        exact = release("142.0.7400.80")
        downloads = {"versions": [exact, release("142.0.7400.95")]}
        with patch.object(recovery, "manifest", return_value=downloads) as manifest:
            self.assertEqual(recovery.select_release(exact["version"], True), (exact, exact))
        manifest.assert_called_once_with("known-good-versions")

    def test_milestone_fallback_smoke_tests_the_observed_chrome_build(self):
        observed = release("142.0.7410.16")
        milestone = release("142.0.7420.87")
        manifests = {
            "last-known-good-versions": {"channels": {"Stable": release("143.0.7499.52")}},
            "latest-patch-versions-per-build": {"builds": {}},
            "latest-versions-per-milestone": {"milestones": {"142": milestone}},
            "known-good-versions": {"versions": [observed, milestone]},
        }
        with patch.object(recovery, "manifest", side_effect=manifests.__getitem__):
            self.assertEqual(recovery.select_release(observed["version"], False), (milestone, observed))

    def test_already_vendored_driver_looks_for_a_merge_without_installing(self):
        version = "142.0.7400.80"
        args = SimpleNamespace(
            browser_version=version,
            driver_version="141",
            jenkins_build_url="https://jenkins.example/job/juror/job/master/12/",
            jenkins_commit="a" * 40,
            jenkins_branch="nightly-dev",
            browser_is_cft=False,
        )
        with (
            patch.object(recovery, "select_release", return_value=(release(version), release(version))),
            patch.object(recovery, "read_driver_version", return_value=version),
            patch.object(recovery, "unpack_driver") as unpack,
            patch.object(recovery, "output") as output,
        ):
            recovery.prepare(args)
        unpack.assert_not_called()
        self.assertEqual(
            [(call.args[0], call.args[1]) for call in output.call_args_list],
            [("recovery_mode", "reuse-merge"), ("driver_version", version), ("smoke_browser_version", version)],
        )

    def test_older_candidate_cannot_publish_another_update(self):
        version = "142.0.7400.80"
        args = SimpleNamespace(
            browser_version=version,
            driver_version="141",
            jenkins_build_url="https://jenkins.example/job/juror/job/master/12/",
            jenkins_commit="a" * 40,
            jenkins_branch="master",
            browser_is_cft=False,
        )
        with (
            patch.object(recovery, "select_release", return_value=(release(version), release(version))),
            patch.object(recovery, "read_driver_version", return_value="143.0.7420.90"),
            patch.object(recovery, "unpack_driver") as unpack,
            patch.object(recovery, "output") as output,
        ):
            recovery.prepare(args)
        unpack.assert_not_called()
        output.assert_not_called()

    def test_candidate_modified_after_proposal_fails_before_browser_download(self):
        with tempfile.TemporaryDirectory() as scratch:
            candidate = Path(scratch)
            candidate_driver = candidate / recovery.DRIVER_DIR
            candidate_driver.mkdir(parents=True)
            (candidate_driver / "chromedriver").write_bytes(b"modified")
            args = SimpleNamespace(candidate_dir=candidate, driver_version="142.0.7400.80", browser_version="142.0.7400.80")

            def fake_unpack(_version, destination):
                destination.mkdir()
                (destination / "chromedriver").write_bytes(b"official")

            with (
                patch.object(recovery, "unpack_driver", side_effect=fake_unpack),
                patch.object(recovery, "download") as download,
                self.assertRaisesRegex(ValueError, "does not match the official Linux archive"),
            ):
                recovery.verify(args)
            download.assert_not_called()


if __name__ == "__main__":
    unittest.main()
