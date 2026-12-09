"""Resolve a ChromeDriver recovery and smoke-test the exact proposed binary."""

import argparse
import filecmp
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zipfile import ZipFile


MANIFEST_ROOT = "https://googlechromelabs.github.io/chrome-for-testing"
ARCHIVE_ROOT = "https://storage.googleapis.com/chrome-for-testing-public"
DRIVER_DIR = Path("src/test/resources/drivers/chromedriver-linux64")
DRIVER_FILES = ("chromedriver", "LICENSE.chromedriver", "THIRD_PARTY_NOTICES.chromedriver")
VERSION = r"[0-9]{1,6}(?:\.[0-9]{1,6}){3}"


def version_tuple(version):
    if not re.fullmatch(VERSION, version):
        raise ValueError(f"Expected a four-component Chrome version, got {version!r}")
    return tuple(map(int, version.split(".")))


def manifest(name):
    with urlopen(f"{MANIFEST_ROOT}/{name}-with-downloads.json", timeout=45) as response:
        return json.load(response)


def download_url(record, product):
    version = record["version"]
    version_tuple(version)
    expected_url = f"{ARCHIVE_ROOT}/{version}/linux64/{product}-linux64.zip"
    for item in record.get("downloads", {}).get(product, []):
        if item["platform"] == "linux64":
            if item["url"] != expected_url:
                raise ValueError(f"Unexpected archive URL for {product} {version}")
            return expected_url
    return None


def select_release(browser, browser_is_cft):
    browser_version = version_tuple(browser)
    if browser_is_cft:
        match = next(
            (record for record in manifest("known-good-versions")["versions"] if record["version"] == browser),
            None,
        )
        if match is None:
            raise ValueError(f"Chrome for Testing {browser} has no known-good release")
        return match, match

    build = ".".join(browser.split(".")[:3])
    milestone = browser.split(".")[0]
    stable = manifest("last-known-good-versions")["channels"]["Stable"]
    if version_tuple(stable["version"])[:3] == browser_version[:3]:
        selected = stable
    else:
        builds = manifest("latest-patch-versions-per-build")["builds"]
        selected = builds.get(build)
        if selected is None:
            selected = manifest("latest-versions-per-milestone")["milestones"].get(milestone)
    if selected is None:
        raise ValueError(f"No official Linux ChromeDriver release found for Chrome {browser}")

    known_good = manifest("known-good-versions")["versions"]
    smoke_browser = next((record for record in known_good if record["version"] == browser), None)
    if smoke_browser is not None and download_url(smoke_browser, "chrome"):
        return selected, smoke_browser
    if version_tuple(selected["version"])[:3] == browser_version[:3] and download_url(selected, "chrome"):
        return selected, selected

    compatible = [
        record for record in known_good
        if record["version"].startswith(f"{build}.") and download_url(record, "chrome")
    ]
    return selected, max(compatible, key=lambda record: version_tuple(record["version"]), default=None)


def read_driver_version(driver):
    output = subprocess.check_output([driver.resolve(), "--version"], text=True, timeout=15)
    match = re.match(rf"^ChromeDriver ({VERSION})(?:\s|$)", output)
    if match is None:
        raise ValueError("Could not identify the version of the vendored ChromeDriver")
    return match.group(1)


def download(url, file):
    with urlopen(url, timeout=60) as response, file.open("wb") as output:
        if response.geturl() != url:
            raise ValueError("Chrome for Testing archive download used an unexpected redirect")
        shutil.copyfileobj(response, output)


def unpack_driver(version, destination):
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        archive_path = Path(scratch) / "driver.zip"
        download(f"{ARCHIVE_ROOT}/{version}/linux64/chromedriver-linux64.zip", archive_path)
        with ZipFile(archive_path) as archive:
            for filename in DRIVER_FILES:
                target = destination / filename
                with archive.open(f"chromedriver-linux64/{filename}") as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
                target.chmod(0o755 if filename == "chromedriver" else 0o644)
    if read_driver_version(destination / "chromedriver") != version:
        raise ValueError(f"Official ChromeDriver archive did not contain version {version}")


def output(name, value):
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as outputs:
        outputs.write(f"{name}={value}\n")


def prepare(args):
    browser_version = version_tuple(args.browser_version)
    if re.fullmatch(r"[0-9]{1,6}", args.driver_version):
        observed_driver_major = int(args.driver_version)
    else:
        observed_driver_major = version_tuple(args.driver_version)[0]
    if observed_driver_major == browser_version[0]:
        raise ValueError("Reported Chrome and ChromeDriver support the same major version")
    if args.jenkins_branch not in {"master", "nightly-dev"}:
        raise ValueError("Recovery is available for master and nightly-dev Jenkins builds")
    if not re.fullmatch(r"[0-9a-f]{40}", args.jenkins_commit):
        raise ValueError("Jenkins commit must be a full Git SHA")
    build_url = urlsplit(args.jenkins_build_url)
    if (
        build_url.scheme != "https"
        or not build_url.hostname
        or build_url.username is not None
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*(?::[0-9]{1,5})?", build_url.netloc)
        or not re.fullmatch(r"/[A-Za-z0-9/%_.-]+/[0-9]+/?", build_url.path)
        or build_url.query
        or build_url.fragment
    ):
        raise ValueError("Jenkins URL must be an HTTPS build URL without credentials or query parameters")

    driver, browser = select_release(args.browser_version, args.browser_is_cft)
    selected_version = driver["version"]
    selected = version_tuple(selected_version)
    if selected[0] != browser_version[0] or not download_url(driver, "chromedriver"):
        raise ValueError("Selected release did not provide a Linux ChromeDriver for the observed Chrome milestone")
    vendored = read_driver_version(DRIVER_DIR / "chromedriver")
    if selected < version_tuple(vendored):
        print(f"Vendored ChromeDriver {vendored} already exceeds the selected release {selected_version}.")
        print("Check which Chrome and ChromeDriver executables Jenkins used before proposing a change.")
        return
    if selected[0] <= observed_driver_major:
        print(f"Jenkins reported a ChromeDriver newer than the observed browser: {args.driver_version}.")
        print("Check which Chrome and ChromeDriver executables Jenkins used before proposing a change.")
        return

    if browser is None or not download_url(browser, "chrome"):
        raise ValueError(f"No Linux Chrome for Testing archive covers the observed Chrome build {args.browser_version}")
    smoke_browser_version = browser["version"]
    if version_tuple(smoke_browser_version)[:3] != browser_version[:3]:
        raise ValueError("Headless verification requires the same Chrome MAJOR.MINOR.BUILD Jenkins observed")

    if selected == version_tuple(vendored):
        print(f"Master already has ChromeDriver {vendored}. Looking for the verified recovery merge.")
        output("recovery_mode", "reuse-merge")
    else:
        unpack_driver(selected_version, DRIVER_DIR)
        print(f"Updating ChromeDriver {vendored} to {selected_version} for Chrome {args.browser_version}.")
        output("recovery_mode", "update")
    output("driver_version", selected_version)
    output("smoke_browser_version", smoke_browser_version)


def webdriver_call(method, path, body=None, timeout=30):
    payload = json.dumps(body).encode("utf-8") if body is not None else None
    request = Request(
        f"http://127.0.0.1:9515{path}",
        data=payload,
        method=method,
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)["value"]
    except HTTPError as error:
        raise ValueError(f"WebDriver returned {error.code}: {error.read(4096).decode(errors='replace')}") from error


def start_session(chrome, driver_version, browser_version):
    for _ in range(30):
        try:
            if webdriver_call("GET", "/status", timeout=1).get("ready"):
                break
        except URLError:
            pass
        time.sleep(0.2)
    else:
        raise ValueError("ChromeDriver did not start on the Linux runner")

    capabilities = {
        "browserName": "chrome",
        "goog:chromeOptions": {
            "binary": str(chrome),
            "args": ["--headless", "--no-sandbox", "--disable-dev-shm-usage", "--disable-background-networking"],
        },
    }
    session = webdriver_call("POST", "/session", {"capabilities": {"alwaysMatch": capabilities}})
    session_path = f"/session/{session['sessionId']}"
    try:
        actual = session["capabilities"]
        if actual["browserVersion"] != browser_version:
            raise ValueError(f"WebDriver started Chrome {actual['browserVersion']} instead of {browser_version}")
        actual_driver = actual["chrome"]["chromedriverVersion"].split()[0]
        if actual_driver != driver_version:
            raise ValueError(f"WebDriver used ChromeDriver {actual_driver} instead of {driver_version}")
        webdriver_call("POST", f"{session_path}/url", {"url": "data:text/html,<title>Juror ChromeDriver check</title>"})
        if webdriver_call("GET", f"{session_path}/title") != "Juror ChromeDriver check":
            raise ValueError("The WebDriver session could not read a headless Chrome page")
    finally:
        webdriver_call("DELETE", session_path)


def verify(args):
    version_tuple(args.driver_version)
    version_tuple(args.browser_version)
    candidate = args.candidate_dir.resolve() / DRIVER_DIR
    if candidate.resolve() != candidate:
        raise ValueError("The vendored ChromeDriver directory must reside in the candidate checkout")
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        official_driver = work / "official-driver"
        unpack_driver(args.driver_version, official_driver)
        for filename in DRIVER_FILES:
            actual = candidate / filename
            if (not actual.is_file() or actual.is_symlink()
                    or not filecmp.cmp(actual, official_driver / filename, shallow=False)):
                raise ValueError(f"Candidate {filename} does not match the official Linux archive")

        driver = (candidate / "chromedriver").resolve()
        if not os.access(driver, os.X_OK):
            raise ValueError("Candidate ChromeDriver is missing its executable mode")
        chrome_archive = work / "chrome.zip"
        download(f"{ARCHIVE_ROOT}/{args.browser_version}/linux64/chrome-linux64.zip", chrome_archive)
        subprocess.run(["unzip", "-q", chrome_archive, "-d", work], check=True, timeout=120)

        with (work / "chromedriver.log").open("w+", encoding="utf-8") as log:
            with subprocess.Popen([driver, "--port=9515"], stdout=log, stderr=subprocess.STDOUT) as service:
                try:
                    start_session(work / "chrome-linux64/chrome", args.driver_version, args.browser_version)
                except Exception:
                    log.seek(0)
                    print(log.read())
                    raise
                finally:
                    service.terminate()
                    try:
                        service.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        service.kill()
    print(f"Verified ChromeDriver {args.driver_version} with headless Chrome {args.browser_version}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    proposal = commands.add_parser("prepare")
    proposal.add_argument("--browser-version", required=True)
    proposal.add_argument("--driver-version", required=True)
    proposal.add_argument("--jenkins-build-url", required=True)
    proposal.add_argument("--jenkins-commit", required=True)
    proposal.add_argument("--jenkins-branch", required=True)
    proposal.add_argument("--browser-is-cft", action="store_true")
    verification = commands.add_parser("verify")
    verification.add_argument("--browser-version", required=True)
    verification.add_argument("--driver-version", required=True)
    verification.add_argument("--candidate-dir", type=Path, required=True)
    args = parser.parse_args()
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        parser.error("ChromeDriver recovery requires a Linux x86-64 runner")
    try:
        if args.command == "prepare":
            prepare(args)
        else:
            verify(args)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"ChromeDriver recovery: {error}\n")


if __name__ == "__main__":
    main()
