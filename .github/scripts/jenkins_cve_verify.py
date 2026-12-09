"""Classify a Jenkins-policy dependency scan and scope any fallback suppressions."""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree

from dependency_check_summary import BLOCKING_FINDINGS


NAMESPACE = "https://jeremylong.github.io/DependencyCheck/dependency-suppression.1.3.xsd"
TAGS = {name: f"{{{NAMESPACE}}}{name}" for name in ("suppressions", "suppress", "packageUrl", "cve")}
CVE = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}")
MAVEN_PACKAGE = re.compile(r"pkg:maven/[A-Za-z0-9._%+-]+/[A-Za-z0-9._%+-]+@[A-Za-z0-9._%+-]+")


def scan_findings(status, log, report):
    scan = json.loads(report.read_text(encoding="utf-8"))
    dependencies = scan["dependencies"]
    scan_info = scan["scanInfo"]
    if not isinstance(dependencies, list) or not isinstance(scan_info, dict) or scan_info.get("analysisExceptions"):
        raise ValueError("Dependency-Check did not produce a complete report.")

    findings = set()
    for dependency in dependencies:
        packages = [
            package["id"] for package in dependency.get("packages", [])
            if MAVEN_PACKAGE.fullmatch(package["id"])
        ]
        for finding in dependency.get("vulnerabilities", []):
            identifier = finding["name"]
            findings.update((identifier, package) for package in packages or [None])

    if status == 0:
        if findings:
            raise ValueError("The scan passed with unsuppressed findings under the Jenkins threshold of 0.")
        return set()

    failure = BLOCKING_FINDINGS.search(log.read_text(encoding="utf-8", errors="replace"))
    if status != 1 or failure is None or float(failure[1]) != 0:
        raise ValueError("Gradle did not exit with a Dependency-Check finding at the Jenkins threshold of 0.")
    identifiers = {identifier.strip() for identifier in failure[2].split(",")}
    if identifiers != {identifier for identifier, _ in findings}:
        raise ValueError("The report and Gradle log disagree about the Jenkins blocking findings.")
    return findings


def evidence_coordinates(path):
    evidence = json.loads(path.read_text(encoding="utf-8"))
    findings = evidence["findings"]
    if evidence["threshold"] != 0 or not isinstance(findings, list) or not findings:
        raise ValueError("The original Jenkins evidence must contain findings at threshold 0.")
    return {
        (item["cve"], item["package"].rsplit("@", 1)[0]) for item in findings
        if CVE.fullmatch(item["cve"]) and item["package"] and MAVEN_PACKAGE.fullmatch(item["package"])
    }


def scoped_suppressions(path, pairs):
    if not pairs:
        return set()
    original = path.read_text(encoding="utf-8")
    root = ElementTree.fromstring(original)
    if root.tag != TAGS["suppressions"]:
        raise ValueError("Unexpected Dependency-Check suppressions XML namespace or root.")

    existing = {
        (cve.text, package.text)
        for rule in root.findall(TAGS["suppress"])
        for package in rule.findall(TAGS["packageUrl"])
        if package.get("regex", "false") in {"false", "0"}
        for cve in rule.findall(TAGS["cve"])
    }
    additions = pairs - existing
    if not additions:
        return set()

    closing = re.search(r"(?m)^</suppressions>[ \t]*$", original)
    if closing is None:
        raise ValueError("Could not locate the closing suppressions XML tag.")

    expires = (datetime.now(timezone.utc).date() + timedelta(days=30)).isoformat()
    blocks = []
    for cve, package in sorted(additions):
        rule = ElementTree.Element("suppress", until=f"{expires}Z")
        ElementTree.SubElement(rule, "notes").text = (
            "A fresh Jenkins-policy scan still reported this CVE for this exact package version. "
            "See the remediation report for the dependency fix assessment and scan outcome."
        )
        ElementTree.SubElement(rule, "packageUrl").text = package
        ElementTree.SubElement(rule, "cve").text = cve
        ElementTree.indent(rule, space="    ", level=1)
        blocks.append("    " + ElementTree.tostring(rule, encoding="unicode") + "\n")
    updated = original[:closing.start()] + "".join(blocks) + original[closing.start():]
    updated_root = ElementTree.fromstring(updated)
    if len(updated_root.findall(TAGS["suppress"])) != len(root.findall(TAGS["suppress"])) + len(additions):
        raise ValueError("The new rules were not inserted into the suppressions XML.")
    path.write_text(updated, encoding="utf-8")
    return additions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("classify", "suppress"):
        command = commands.add_parser(name)
        command.add_argument("status", type=int)
        command.add_argument("log", type=Path)
        command.add_argument("report", type=Path)
        if name == "suppress":
            command.add_argument("evidence", type=Path)
            command.add_argument("suppressions", type=Path)
    args = parser.parse_args()

    try:
        findings = scan_findings(args.status, args.log, args.report)
        if args.command == "classify":
            print("blocking-findings" if findings else "passed")
        else:
            coordinates = evidence_coordinates(args.evidence)
            still_blocking = {
                (cve, package) for cve, package in findings
                if package and (cve, package.rsplit("@", 1)[0]) in coordinates
            }
            added = scoped_suppressions(args.suppressions, still_blocking)
            for cve, package in sorted(findings - added, key=lambda item: (item[0], item[1] or "")):
                scope = f"in {package}" if package else "without a versioned Maven package URL"
                print(f"Still blocking without a new suppression: {cve!r} {scope}", file=sys.stderr)
            print(len(added))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ElementTree.ParseError) as error:
        print(f"Jenkins dependency verification error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
