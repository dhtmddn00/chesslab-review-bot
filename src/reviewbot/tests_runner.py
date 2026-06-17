"""Run the pytest suite and parse per-test results (FR-5 input).

Verification is scoped to pytest (the chess-analysis-worker suite) for this
slice: JUnit XML gives reliable per-test pass/fail, which the gate needs.
Other toolchains (gradle, npm) are a later extension.
"""

from __future__ import annotations

import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .gate import TestResults


@dataclass
class RunResult:
    results: TestResults  # test_id -> pass|fail|error|skip
    failures: dict[str, str] = field(default_factory=dict)  # failing test_id -> output


def parse_failures(xml_text: str) -> dict[str, str]:
    """Extract failing/erroring tests and their messages (pure; unit-tested)."""
    out: dict[str, str] = {}
    root = ET.fromstring(xml_text)
    for case in root.iter("testcase"):
        classname = case.get("classname", "")
        name = case.get("name", "")
        test_id = f"{classname}::{name}" if classname else name
        for child in case:
            if child.tag.lower() in ("failure", "error"):
                msg = child.get("message", "")
                body = (child.text or "").strip()
                out[test_id] = (msg + "\n" + body).strip()[:2000]
                break
    return out


def parse_junit(xml_text: str) -> TestResults:
    """Parse a JUnit XML report into {test_id: status} (pure; unit-tested)."""
    results: TestResults = {}
    root = ET.fromstring(xml_text)
    # Reports nest <testcase> under <testsuite>(s); iter() finds them at any depth.
    for case in root.iter("testcase"):
        classname = case.get("classname", "")
        name = case.get("name", "")
        test_id = f"{classname}::{name}" if classname else name

        status = "pass"
        for child in case:
            tag = child.tag.lower()
            if tag in ("failure",):
                status = "fail"
                break
            if tag in ("error",):
                status = "error"
                break
            if tag == "skipped":
                status = "skip"
                break
        results[test_id] = status
    return results


def run_pytest(workdir: str) -> RunResult:
    """Run pytest in workdir, returning parsed per-test results + failure text.

    A non-zero exit (failing tests) is expected and not an error — we read the
    XML report regardless. Only a missing report (collection crash, no pytest)
    raises.
    """
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.xml"
        proc = subprocess.run(
            ["python", "-m", "pytest", "-q", f"--junitxml={report}"],
            cwd=workdir,
            capture_output=True,
            text=True,
        )
        print(proc.stdout[-4000:])
        if proc.stderr:
            print(proc.stderr[-2000:])
        if not report.exists():
            raise RuntimeError(
                f"pytest produced no report in {workdir} (exit {proc.returncode}); "
                "check that pytest is installed and tests collect"
            )
        xml_text = report.read_text(encoding="utf-8")
        return RunResult(results=parse_junit(xml_text), failures=parse_failures(xml_text))
