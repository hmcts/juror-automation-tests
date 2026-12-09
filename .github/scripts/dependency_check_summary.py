"""Summarize a single OWASP Dependency-Check task from its fresh report and log."""

import argparse
import json
import os
import re
from html import escape
from pathlib import Path


# Use the scanner's failure message to get the policy threshold and blocking IDs.
BLOCKING_FINDINGS = re.compile(
    r"^\s*Dependency-Analyze Failure:\s*\n"
    r"\s*One or more dependencies were identified with vulnerabilities that have a CVSS score "
    r"greater than '(\d+(?:\.\d+)?)': ([^\n]+)$",
    re.MULTILINE,
)


def meets_threshold(finding, threshold):
    scores = [
        finding.get(version, {}).get(field)
        for version, field in (("cvssv2", "score"), ("cvssv3", "baseScore"), ("cvssv4", "baseScore"))
    ]
    scored = [score for score in scores if isinstance(score, (int, float))]
    if scored:
        return max(scored) >= threshold
    # OWASP estimates these scores when the source supplied severity alone.
    estimate = {
        "critical": 10.0, "high": 10.0, "moderate": 6.9, "medium": 6.9,
        "info": 0.0, "none": 0.0, "informational": 0.0,
    }
    return estimate.get(finding.get("severity", "").lower(), 3.9) >= threshold


def blocking_packages(dependencies, ids, threshold):
    matches = set()
    for dependency in dependencies:
        packages = [package["id"] for package in dependency.get("packages", []) if package.get("id")]
        if not packages:
            packages = [dependency["fileName"]]
        for finding in dependency.get("vulnerabilities", []):
            identifier = finding["name"]
            if identifier in ids and (threshold == 0 or meets_threshold(finding, threshold)):
                matches.update((identifier, package) for package in packages)
    return matches


def summarize(status, log, report):
    try:
        scan = json.loads(report.read_text(encoding="utf-8"))
        dependencies = scan["dependencies"]
        scan_info = scan["scanInfo"]
        if not isinstance(dependencies, list) or not isinstance(scan_info, dict) or scan_info.get("analysisExceptions"):
            raise ValueError("incomplete scan")
    except (OSError, ValueError, TypeError, KeyError) as error:
        return "scan-error", [
            "Dependency-Check did not produce a complete JSON report.",
            f"Check the Gradle log for the scanner, advisory feed, or dependency setup error ({type(error).__name__}).",
        ]

    if status == 0:
        return "passed", ["Dependency-Check completed and passed the configured threshold."]

    try:
        failure = BLOCKING_FINDINGS.search(log.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return "scan-error", ["Gradle failed and the scan log was unavailable."]
    if not failure:
        return "scan-error", ["Gradle failed outside the Dependency-Check vulnerability threshold. See the scan log."]

    threshold, raw_ids = failure.groups()
    ids = {identifier.strip() for identifier in raw_ids.split(",")}
    matches = blocking_packages(dependencies, ids, float(threshold))
    unmatched = ids - {identifier for identifier, _ in matches}
    lines = [f"Dependency-Check failed the configured CVSS threshold of **{threshold}**.", ""]
    lines.extend(f"- <code>{escape(identifier)}</code> in <code>{escape(package)}</code>"
                 for identifier, package in sorted(matches))
    lines.extend(f"- <code>{escape(identifier)}</code> requires manual package matching in the attached report."
                 for identifier in sorted(unmatched))
    return "blocking-findings", lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("status", type=int, help="Gradle process exit status")
    parser.add_argument("log", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()

    result, lines = summarize(args.status, args.log, args.report)
    print("## Dependency Check")
    print()
    print(f"Revision `{os.environ.get('GITHUB_SHA', 'local checkout')}`")
    print()
    print("\n".join(lines))
    if output := os.environ.get("GITHUB_OUTPUT"):
        with Path(output).open("a", encoding="utf-8") as stream:
            print(f"result={result}", file=stream)
    return 0 if result == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
