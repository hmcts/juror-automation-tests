"""Identify a vendored ChromeDriver mismatch from current functional-test results."""

import json
from pathlib import Path
import platform
import re
import subprocess
import sys
from xml.etree import ElementTree


DRIVER = Path("src/test/resources/drivers/chromedriver-linux64/chromedriver")
RESULT_DIRECTORIES = (
    Path("build/test-results/functionalTest"),
    Path("build/test-results/functional"),
)
VERSION = r"[0-9]{1,4}(?:\.[0-9]{1,10}){3}"
SUPPORTED = re.compile(r"This version of ChromeDriver only supports Chrome version ([0-9]{1,4})\b")
BROWSER = re.compile(rf"Current browser version is ({VERSION}) with binary path \S+")


def junit_failures(reports):
    for report in reports:
        try:
            results = ElementTree.parse(report)
        except (ElementTree.ParseError, OSError):
            continue
        for test_case in results.iter("testcase"):
            for failure in test_case:
                if failure.tag not in ("failure", "error"):
                    continue
                yield "\n".join((failure.get("type", ""), failure.get("message", ""), "".join(failure.itertext())))


def cucumber_failures(node):
    if isinstance(node, list):
        for entry in node:
            yield from cucumber_failures(entry)
    elif isinstance(node, dict):
        result = node.get("result")
        if isinstance(result, dict) and result.get("status") == "failed":
            message = result.get("error_message")
            if isinstance(message, str):
                yield message
        for field in ("elements", "before", "steps", "after"):
            yield from cucumber_failures(node.get(field))


def cucumber_report_failures(reports):
    for report in reports:
        try:
            document = json.loads(report.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        yield from cucumber_failures(document)


def reported_mismatches(failures):
    mismatches = set()
    for message in failures:
        if "SessionNotCreatedException" not in message:
            continue
        supported = SUPPORTED.search(message)
        browser = BROWSER.search(message)
        if supported and browser and supported[1] != browser[1].split(".")[0]:
            mismatches.add((browser[1], supported[1]))
    return mismatches


def main():
    if sys.platform != "linux" or platform.machine() != "x86_64":
        return
    junit_reports = (path for directory in RESULT_DIRECTORIES for path in directory.glob("TEST-*.xml"))
    cucumber_reports = Path("target").glob("TestRunner_*/cucumber.json")
    mismatches = reported_mismatches(junit_failures(junit_reports))
    mismatches.update(reported_mismatches(cucumber_report_failures(cucumber_reports)))
    if len(mismatches) != 1:
        return
    browser_version, supported_major = mismatches.pop()

    try:
        version_output = subprocess.run(
            [str(DRIVER), "--version"], check=True, capture_output=True, text=True, timeout=10
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return
    driver_version = re.match(rf"ChromeDriver ({VERSION})\b", version_output)
    if driver_version and driver_version[1].split(".")[0] == supported_major:
        print(browser_version, driver_version[1])


if __name__ == "__main__":
    main()
