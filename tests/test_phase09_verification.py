# tests/test_phase09_verification.py
"""Phase 9 verifier integration, tagged-read, and failure-reporting regressions."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import verify_phase09 as verification

ROOT = Path(__file__).resolve().parents[1]
STATIC_COUNT = 56
V_ROWS = 32
USAGE_ERROR = 2


def test_phase_09_roadmap_and_qa_findings_exist() -> None:
    assert (ROOT / "docs/roadmap/phase09-roadmap.md").is_file()
    assert (ROOT / "docs/phase09-qa-findings.md").is_file()


def test_fast_verification_passes_all_static_checks_within_thirty_seconds() -> None:
    result = subprocess.run(  # noqa: S603 - fixed script path and arguments, no shell
        [sys.executable, str(ROOT / "scripts/verify_phase09.py"), "--fast"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(re.findall(r"^\[PASS\] \d{2}: ", result.stdout, re.MULTILINE)) == STATIC_COUNT


def test_static_check_descriptions_are_ascii() -> None:
    assert len(verification.STATIC_CHECKS) == STATIC_COUNT
    for description, _check in verification.STATIC_CHECKS:
        assert description.isascii(), description


def test_phase_verify_workflow_includes_phase_09() -> None:
    assert verification.check_54_phase_verify_workflow_includes_09()


def test_static_checks_continue_after_failure_without_echoing_content(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def broken() -> bool:
        message = "PRIVATE-SAMPLE-MUST-NOT-APPEAR"
        raise ValueError(message)

    monkeypatch.setattr(
        verification,
        "STATIC_CHECKS",
        (
            ("broken check", broken),
            ("later check", lambda: True),
        ),
    )
    outcomes = verification.run_static_checks()
    output = capsys.readouterr().out
    assert [item.status for item in outcomes] == ["FAIL", "PASS"]
    assert [item.detail for item in outcomes] == ["ValueError", ""]
    assert "PRIVATE-SAMPLE-MUST-NOT-APPEAR" not in output
    assert verification.summarize(outcomes) == 1


def test_skipped_evidence_cannot_pass_a_verification_item() -> None:
    suite = verification.Suite(
        commands={"gitleaks": "SKIP", "bandit": "PASS", "audit_deps": "PASS"},
    )
    status, _ = verification.evaluate_evidence("gitleaks", suite)
    assert status == "SKIP"
    assert (
        verification.summarize(
            [
                verification.Outcome("V8.4", "security", status),
                verification.Outcome("01", "static", "PASS"),
            ]
        )
        == 1
    )


def test_mode_flags_are_mutually_exclusive() -> None:
    for left, right in (
        ("--fast", "--post"),
        ("--py", "--node"),
        ("--ui", "--security"),
        ("--all", "--post"),
        ("--live", "--fast"),
    ):
        with pytest.raises(SystemExit) as error:
            verification.parse_args([left, right])
        assert error.value.code == USAGE_ERROR


def test_junit_selection_must_match_at_least_one_test() -> None:
    suite = verification.Suite(tests={"tests.test_docs.test_ok": "PASS"})

    status, detail = verification.evaluate_evidence(
        verification.Select(
            "tests.test_docs",
            "tests.scripts.test_export_config_reference",
        ),
        suite,
    )

    assert (status, detail) == (
        "FAIL",
        "no tests matched tests.scripts.test_export_config_reference",
    )


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        (("PASS", "PASS"), "PASS"),
        (("PASS", "FAIL"), "FAIL"),
        (("PASS", "SKIP"), "SKIP"),
    ],
)
def test_test_evidence_never_turns_a_failure_or_a_skip_into_a_pass(
    statuses: tuple[verification.Status, verification.Status],
    expected: verification.Status,
) -> None:
    suite = verification.Suite(
        tests={f"tests.services.test_lan.test_{n}": s for n, s in enumerate(statuses)}
    )
    status, _ = verification.evaluate_evidence(
        verification.Select("tests.services.test_lan"),
        suite,
    )
    assert status == expected


def test_junit_statuses_are_read_from_pytest_vitest_and_playwright_reports(
    tmp_path: Path,
) -> None:
    report = tmp_path / "junit.xml"
    report.write_text(
        '<testsuites><testsuite name="suite">'
        '<testcase classname="tests.test_dependency_policy" name="test_ok"/>'
        '<testcase classname="src/lan/TokenPrompt.test.tsx" name="submits token"/>'
        '<testcase classname="phase8.spec.ts" name="smoke"><failure message="x"/></testcase>'
        '<testcase classname="tests.services.test_lan" name="test_err">'
        '<error message="x"/></testcase>'
        '<testcase classname="tests.services.test_toast" name="test_skip">'
        '<skipped message="x"/></testcase>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )

    assert verification.parse_junit(report) == {
        "tests.test_dependency_policy.test_ok": "PASS",
        "src/lan/TokenPrompt.test.tsx.submits token": "PASS",
        "phase8.spec.ts.smoke": "FAIL",
        "tests.services.test_lan.test_err": "FAIL",
        "tests.services.test_toast.test_skip": "SKIP",
    }
    assert verification.parse_junit(tmp_path / "missing.xml") == {}


def test_post_matrix_evaluates_all_thirty_two_rows_from_recorded_evidence() -> None:
    commands: dict[str, verification.Status] = {}
    tests: dict[str, verification.Status] = {}
    for row in verification.V_MATRIX:
        for item in row.evidence:
            if isinstance(item, str):
                commands[item] = "PASS"
            else:
                for prefix in item.prefixes:
                    tests[f"{prefix}.test_sample"] = "PASS"
    suite = verification.Suite(commands=commands, tests=tests)
    statics = [verification.Outcome(f"{n:02d}", "static", "PASS") for n in range(1, 57)]

    rows = verification.post_matrix(suite)

    assert [row.item_id for row in rows] == [
        f"V{group}.{n}"
        for group, count in enumerate(verification.EXPECTED_V_DISTRIBUTION, 1)
        for n in range(1, count + 1)
    ]
    assert all(row.status == "PASS" for row in rows)
    assert len(statics) + len(rows) == STATIC_COUNT + V_ROWS
    assert verification.summarize([*statics, *rows]) == 0


def test_failed_probe_records_fail_status_without_raising(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def explode() -> bool:
        message = "SENSITIVE-PROBE-TEXT"
        raise RuntimeError(message)

    suite = verification.Suite()
    verification.run_probe("pypi_release_and_provenance", "sample probe", explode, suite)
    output = capsys.readouterr().out
    assert suite.commands["pypi_release_and_provenance"] == "FAIL"
    assert "RuntimeError" in output
    assert "SENSITIVE-PROBE-TEXT" not in output
    row_status, _ = verification.evaluate_evidence("pypi_release_and_provenance", suite)
    assert row_status == "FAIL"
    assert verification.summarize([verification.Outcome("V7.2", "pypi", row_status)]) == 1


@pytest.mark.parametrize(
    ("relative", "old", "new", "check"),
    [
        # Step 2 -> Check 15
        (
            ".github/workflows/install-canary.yml",
            "simulate_failure:",
            "dry_run_failure:",
            "15",
        ),
        # Step 3 -> Check 20
        (
            "src/weatherbot/services/lan.py",
            "hmac.compare_digest",
            "operator_eq",
            "20",
        ),
        # Step 5 -> Check 37
        (
            "CHANGELOG.md",
            "## [2.0.0rc1] - ",
            "## [2.0.0-candidate-1] - ",
            "37",
        ),
        # Step 6 -> Check 43
        (
            "docs/roadmap/ROADMAP.md",
            "(rehearsed 2026-12-14 on TestPyPI: rc1 yanked, rc2 published)",
            "(TBD once rehearsed)",
            "43",
        ),
        # Step 8 -> Check 52
        (
            "docs/phase09-qa-findings.md",
            "## Pre-ship items",
            "## Deferred items",
            "52",
        ),
    ],
)
def test_a_changed_live_deliverable_turns_exactly_its_check_red(
    monkeypatch: pytest.MonkeyPatch,
    relative: str,
    old: str,
    new: str,
    check: str,
) -> None:
    original = verification.read

    def edited(path: str, root: Path = verification.REPO_ROOT) -> str:
        text = original(path, root)
        if path == relative:
            assert old in text
            return text.replace(old, new)
        return text

    monkeypatch.setattr(verification, "read", edited)
    failed = [o.item_id for o in verification.run_static_checks() if o.status == "FAIL"]

    assert failed == [check]


@pytest.mark.parametrize(
    ("relative", "old", "new", "check"),
    [
        # Step 1 -> Check 03 (tagged classifiers)
        (
            "pyproject.toml",
            '"Programming Language :: Python :: 3.15"',
            '"Programming Language :: Python :: 3.12"',
            "03",
        ),
        # Step 3 -> Check 27 (tagged docs/LAN.md)
        (
            "docs/LAN.md",
            "Status: Supported",
            "Status: Not yet supported",
            "27",
        ),
        # Step 4 -> Check 29 (tagged README.md ## Install)
        (
            "README.md",
            "uv tool install weatherbot",
            "pip install weatherbot-dev",
            "29",
        ),
        # Step 7 -> Check 50 (tagged docs/DATA_SOURCES.md User-Agent)
        (
            "docs/DATA_SOURCES.md",
            "weatherbot/2.0.0 (+https://github.com/nathanramoscfa/weatherbot)",
            "weatherbot/2.0.0.dev0 (+https://github.com/nathanramoscfa/weatherbot)",
            "50",
        ),
    ],
)
def test_a_changed_tagged_release_fact_turns_exactly_its_check_red(
    monkeypatch: pytest.MonkeyPatch,
    relative: str,
    old: str,
    new: str,
    check: str,
) -> None:
    original = verification.tagged

    def edited(
        path: str,
        root: Path = verification.REPO_ROOT,
        *,
        tag: str = verification.RELEASE_TAG,
    ) -> str:
        text = original(path, root, tag=tag)
        if path == relative and tag == verification.RELEASE_TAG:
            assert old in text
            return text.replace(old, new)
        return text

    monkeypatch.setattr(verification, "tagged", edited)
    failed = [o.item_id for o in verification.run_static_checks() if o.status == "FAIL"]

    assert failed == [check]


def test_future_2_0_x_live_edits_do_not_break_v2_0_0_tagged_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = verification.read

    def edited(path: str, root: Path = verification.REPO_ROOT) -> str:
        text = original(path, root)
        if path == "README.md":
            return "# Weatherbot\n\n## Status\n\nWeatherbot 2.0.1 is released.\n"
        if path == "docs/DATA_SOURCES.md":
            return text.replace("weatherbot/2.0.0", "weatherbot/2.0.1")
        if path == "docs/LAN.md":
            return "Status: Updated for 2.0.1\n"
        return text

    monkeypatch.setattr(verification, "read", edited)
    failed = [o.item_id for o in verification.run_static_checks() if o.status == "FAIL"]

    assert failed == []


@pytest.mark.parametrize(
    ("head", "ancestor", "expected"),
    [
        ("0010", "0010", True),
        ("0010", "0001", True),
        ("0009", "0010", False),
        ("unknown-revision", "0010", False),
    ],
)
def test_the_operator_database_head_must_descend_from_0010(
    head: str,
    ancestor: str,
    *,
    expected: bool,
) -> None:
    assert verification.descends_from(head, ancestor) is expected
