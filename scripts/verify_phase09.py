# scripts/verify_phase09.py
"""Verify Phase 9 (Release 2.0) against docs/roadmap/phase09-roadmap.md.

Modes (mutually exclusive; no flag runs ``--fast`` and ``--py``):
  --fast      56 static file, AST, tag, metadata, and workflow checks (< 30 s, no network).
  --py        Ruff, Pyright (host + Linux), import-linter, offline pytest with >=90%
              branch coverage on engine, policy, AI context, and AI validate, schema/OpenAPI/
              fixture/config/ladder/version checks, and a fresh uv build checked by check_dist.py.
  --node      Frontend npm ci, audit signatures, api:check, lint, typecheck, Vitest,
              build, and licenses:check.
  --ui        Playwright Chromium browser smoke (default e2e run; excludes @dogfood and @idle).
  --live      PyPI and TestPyPI JSON/integrity checks, GitHub Releases asset digest checks,
              TestPyPI yank check, and release/canary/CI/live-smoke run checks through gh api.
  --security  Secret, SAST, dependency, personal-data, npm audit, ESLint, and secret-shape scans.
  --all       --py + --node + --ui + --live + --security (all except --post).
  --post      Full V1-V8 post-implementation matrix (32 rows, 88 checks total).
"""

import argparse
import ast
import json
import os
import re
import shutil
import subprocess  # nosec B404 - fixed argument lists only, never a shell
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Final, Literal, cast
from urllib.parse import urlsplit

REPO_ROOT: Final = Path(__file__).resolve().parents[1]
REPOSITORY: Final = "nathanramoscfa/weatherbot"
REPOSITORY_URL: Final = f"https://github.com/{REPOSITORY}"
PHASE_6_TAG: Final = "v2.0.0-phase-6"
PHASE_8_TAG: Final = "v2.0.0-phase-8"
RC1_TAG: Final = "v2.0.0rc1"
RC2_TAG: Final = "v2.0.0rc2"
RELEASE_TAG: Final = "v2.0.0"
RELEASE_VERSION: Final = "2.0.0"
CI_WORKFLOW: Final = ".github/workflows/ci.yml"
RELEASE_WORKFLOW: Final = ".github/workflows/release.yml"
CANARY_WORKFLOW: Final = ".github/workflows/install-canary.yml"
PHASE_WORKFLOW: Final = ".github/workflows/phase-verify.yml"
PRE_COMMIT_CONFIG: Final = ".pre-commit-config.yaml"
ROADMAP: Final = "docs/roadmap/ROADMAP.md"
PHASE_ROADMAP: Final = "docs/roadmap/phase09-roadmap.md"
QA_FINDINGS: Final = "docs/phase09-qa-findings.md"
READINESS_DOC: Final = "docs/release-readiness-2.0.0.md"
RELEASING_DOC: Final = "docs/RELEASING.md"
OPENAPI_SPEC: Final = "docs/api/openapi.json"
SERVICES: Final = "src/weatherbot/services"
VERSIONS: Final = f"{SERVICES}/persistence/migrations/versions"
FRONTEND: Final = "frontend"

MODES: Final = (
    "--fast",
    "--py",
    "--node",
    "--ui",
    "--live",
    "--security",
    "--all",
    "--post",
)
FAST_BUDGET_SECONDS: Final = 30.0
EXPECTED_STATIC_CHECKS: Final = 56
EXPECTED_POST_ROWS: Final = 32
EXPECTED_V_DISTRIBUTION: Final = (4, 4, 4, 4, 3, 3, 5, 5)
EXPECTED_PHASE_08_POST_TOTAL: Final = "98"
NESTED_SWEEP_TIMEOUT_SECONDS: Final = 18000
EXPECTED_PHASE_MATRIX_PREFIX: Final = ("01", "02", "03", "04", "05", "06", "07", "08", "09")

PYWINRT_PACKAGES: Final = (
    "winrt-runtime",
    "winrt-windows-data-xml-dom",
    "winrt-windows-foundation",
    "winrt-windows-foundation-collections",
    "winrt-windows-ui-notifications",
)
WINRT_MIN_FLOOR: Final = (4, 2, 0)
WINRT_MAX_MAJOR: Final = 5
MIN_TOKEN_LEN_EXPECTED: Final = 32
CALENDAR_YEAR_FLOOR: Final = 2000
EXPECTED_SCREENSHOTS: Final = (
    "docs/images/dashboard-dark.png",
    "docs/images/dashboard.png",
    "docs/images/map.png",
    "docs/images/replay.png",
    "docs/images/settings.png",
    "docs/images/storms.png",
)
PNG_SIGNATURE: Final = b"\x89PNG\r\n\x1a\n"
SINGLE_SCREENSHOT_LIMIT: Final = 300_000
TOTAL_SCREENSHOT_LIMIT: Final = 2_000_000
HTTP_OK: Final = 200
HTTP_UNAUTHORIZED: Final = 401
EXPECTED_SMOKE_COUNT: Final = 4
EXPECTED_DIST_FILES: Final = 2
MIN_EPOCH_PARTS: Final = 2

TRUSTED_PUBLIC_HOSTS: Final = frozenset({"pypi.org", "test.pypi.org"})
PHASE_9_SECRET_SCAN_PREFIXES: Final = (
    "src/weatherbot",
    "scripts",
    "frontend/src/lan",
    "frontend/src/notifications",
    "frontend/docs-capture",
    ".github/workflows",
    "docs/RELEASING.md",
    "docs/LAN.md",
    "docs/GUIDE.md",
    "docs/CONFIGURATION.md",
    "docs/ALWAYS-ON.md",
    "docs/TROUBLESHOOTING.md",
    "docs/MIGRATING.md",
    "docs/release-readiness-2.0.0.md",
    "docs/phase09-qa-findings.md",
)

# Secret-shape prefixes are assembled so this script itself triggers no secret scanner.
ANTHROPIC_KEY_PREFIX: Final = "sk" + "-" + "ant" + "-"
PEM_PRIVATE_KEY_RE: Final = re.compile(r"-----" + r"BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")
AWS_ACCESS_KEY_RE: Final = re.compile(r"\b" + "AK" + r"IA[0-9A-Z]{16}\b")
GITHUB_PAT_RE: Final = re.compile(r"\b" + "gh" + r"p_[A-Za-z0-9]{20,}\b")
NTFY_TOKEN_SHAPE: Final = re.compile(r"\b" + "tk" + r"_[a-z0-9]{20,}\b")

ACTION_PIN_RE: Final = re.compile(r"pypa/gh-action-pypi-publish@[0-9a-f]{40}\s+#\s+v\d+\.\d+\.\d+")
MARKDOWN_LINK_RE: Final = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
REQ_NAME_RE: Final = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
VERSION_LITERAL_RE: Final = re.compile(r"\b\d+\.\d+\.\d+(?:rc\d+|\.dev\d+)?\b")

type Status = Literal["PASS", "FAIL", "SKIP"]
type Check = tuple[str, Callable[[], bool]]
type Evidence = str | Select


@dataclass(frozen=True)
class Outcome:
    """One check or verification-row result."""

    item_id: str
    description: str
    status: Status
    detail: str = ""


@dataclass(frozen=True)
class Select:
    """Selects JUnit test cases whose ``classname.name`` starts with any prefix."""

    prefixes: tuple[str, ...]

    def __init__(self, *prefixes: str) -> None:
        """Store one or more test-case prefixes."""
        object.__setattr__(self, "prefixes", prefixes)


@dataclass(frozen=True)
class VRow:
    """One row of the Phase 9 V1-V8 post-implementation verification matrix."""

    item_id: str
    section: str
    description: str
    evidence: tuple[Evidence, ...]


@dataclass
class Suite:
    """Collected command and test outcomes for evaluating the V1-V8 matrix."""

    commands: dict[str, Status] = field(default_factory=dict[str, Status])
    tests: dict[str, Status] = field(default_factory=dict[str, Status])


def heading(title: str) -> None:
    """Print a section header."""
    print(f"\n=== {title} ===", flush=True)


def report(outcome: Outcome) -> Outcome:
    """Print one outcome line and return the outcome."""
    suffix = f" ({outcome.detail})" if outcome.detail else ""
    print(f"[{outcome.status}] {outcome.item_id}: {outcome.description}{suffix}", flush=True)
    return outcome


def read(relative: str, root: Path = REPO_ROOT) -> str:
    """Read a repository-relative UTF-8 text file."""
    return (root / relative).read_text(encoding="utf-8")


def object_of(value: object) -> dict[str, object]:
    """Narrow a JSON/TOML value to a dict."""
    if not isinstance(value, dict):
        raise TypeError
    return cast("dict[str, object]", value)


def array_of(value: object) -> list[object]:
    """Narrow a JSON/TOML value to a list."""
    if not isinstance(value, list):
        raise TypeError
    return cast("list[object]", value)


def json_file(relative: str, root: Path = REPO_ROOT) -> dict[str, object]:
    """Load a JSON object from a repository-relative path."""
    return object_of(json.loads(read(relative, root=root)))


def git(*args: str, root: Path = REPO_ROOT) -> str:
    """Run ``git`` in ``root`` and return stripped stdout."""
    executable = shutil.which("git")
    if executable is None:
        raise RuntimeError
    result = subprocess.run(  # noqa: S603 - fixed git argv, no shell  # nosec B603
        [executable, *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=30,
    )
    return result.stdout.strip()


def _git_succeeds(*args: str, root: Path = REPO_ROOT) -> bool:
    executable = shutil.which("git")
    if executable is None:
        return False
    result = subprocess.run(  # noqa: S603 - fixed git argv, no shell  # nosec B603
        [executable, *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=30,
    )
    return result.returncode == 0


@cache
def tracked(prefix: str = "", *, root: Path = REPO_ROOT) -> frozenset[str]:
    """Return tracked repository-relative paths under ``prefix``."""
    args = ["ls-files", "--", prefix] if prefix else ["ls-files"]
    output = git(*args, root=root)
    return frozenset(output.splitlines()) if output else frozenset()


def files_exist(*relatives: str, root: Path = REPO_ROOT) -> bool:
    """Whether every repository-relative path exists as a regular file and is tracked."""
    tracked_set = tracked(root=root)
    return all((root / rel).is_file() and rel in tracked_set for rel in relatives)


def contains(relative: str, *needles: str, root: Path = REPO_ROOT) -> bool:
    """Whether a file contains every needle."""
    text = read(relative, root=root)
    return all(needle in text for needle in needles)


@cache
def tagged(relative: str, root: Path = REPO_ROOT, *, tag: str = RELEASE_TAG) -> str:
    """Read a repository-relative file as a milestone git tag recorded it."""
    return git("show", f"{tag}:{relative}", root=root)


def syntax(relative: str, root: Path = REPO_ROOT) -> ast.Module:
    """Parse a repository-relative Python file into an AST."""
    return ast.parse(read(relative, root=root), filename=relative)


def assigned(tree: ast.AST, name: str) -> ast.expr:
    """Return the value expression assigned to ``name`` in ``tree``."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return node.value
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
            and node.value is not None
        ) or (isinstance(node, ast.TypeAlias) and node.name.id == name):
            return cast("ast.expr", node.value)
    raise LookupError(name)


def class_fields(relative: str, class_name: str, root: Path = REPO_ROOT) -> set[str]:
    """Return annotated field names defined directly on ``class_name``."""
    tree = syntax(relative, root=root)
    cls = next(
        (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name),
        None,
    )
    if cls is None:
        raise LookupError(class_name)
    return {
        item.target.id
        for item in cls.body
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
    }


def markdown_section(text: str, heading_line: str) -> str:
    """Extract the body under a Markdown heading until the next peer or parent heading."""
    lines = text.splitlines()
    level = len(heading_line) - len(heading_line.lstrip("#"))
    prefix = "#" * level + " "
    collecting = False
    collected: list[str] = []
    for line in lines:
        if line.strip() == heading_line:
            collecting = True
            continue
        if collecting and line.startswith((prefix, "## ")):
            break
        if collecting:
            collected.append(line)
    return "\n".join(collected)


def workflow_job(text: str, name: str) -> str:
    """Extract a single job block from a GitHub Actions workflow."""
    match = re.search(
        rf"^  {re.escape(name)}:\n.*?(?=^  [\w-]+:|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if match is None:
        raise LookupError(name)
    return match.group(0)


def _main_ref(root: Path = REPO_ROOT) -> str:
    for candidate in ("refs/remotes/origin/main", "refs/heads/main"):
        if _git_succeeds("rev-parse", "--verify", candidate, root=root):
            return candidate
    return "HEAD"


def _annotated_tag_on_main(tag: str, expected_version: str, root: Path = REPO_ROOT) -> bool:
    if git("cat-file", "-t", tag, root=root) != "tag":
        return False
    if not _git_succeeds(
        "merge-base", "--is-ancestor", f"{tag}^{{commit}}", _main_ref(root), root=root
    ):
        return False
    pyproject = object_of(tomllib.loads(tagged("pyproject.toml", root=root, tag=tag)))
    project = object_of(pyproject["project"])
    return project.get("version") == expected_version


def _parse_version_tuple(raw: str) -> tuple[int, tuple[int, ...]]:
    cleaned = raw.strip()
    epoch = 0
    if "!" in cleaned:
        parts = cleaned.split("!", 1)
        if len(parts) != MIN_EPOCH_PARTS:
            raise ValueError(raw)
        epoch = int(parts[0])
        cleaned = parts[1]
    nums = tuple(int(part) for part in cleaned.split("."))
    return epoch, nums


def _parse_requirement(raw: str) -> tuple[str, list[tuple[str, str]], str]:
    req_part, _, marker = raw.partition(";")
    match = REQ_NAME_RE.match(req_part)
    if match is None:
        raise ValueError(raw)
    name = re.sub(r"[-_.]+", "-", match.group(1)).lower()
    spec_text = req_part[match.end() :].strip()
    specs: list[tuple[str, str]] = []
    for item in spec_text.split(","):
        cleaned = item.strip()
        if not cleaned:
            continue
        spec_match = re.fullmatch(r"(>=|<=|==|!=|~=|>|<)\s*([^\s,]+)", cleaned)
        if spec_match is None:
            raise ValueError(cleaned)
        specs.append((spec_match.group(1), spec_match.group(2)))
    return name, specs, marker.strip()


def _no_secret_shape_in_phase09_paths() -> bool:
    """Return True when no secret shape appears in Phase 9 tracked files."""
    text_exts = (
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".json",
        ".md",
        ".toml",
        ".yml",
        ".yaml",
        ".txt",
    )
    for prefix in PHASE_9_SECRET_SCAN_PREFIXES:
        for rel in sorted(tracked(prefix)):
            if not rel.endswith(text_exts):
                continue
            path = REPO_ROOT / rel
            if not path.is_file():
                continue
            text = read(rel)
            if (
                ANTHROPIC_KEY_PREFIX in text
                or PEM_PRIVATE_KEY_RE.search(text)
                or AWS_ACCESS_KEY_RE.search(text)
                or GITHUB_PAT_RE.search(text)
                or NTFY_TOKEN_SHAPE.search(text)
            ):
                return False
    return True


def descends_from(head: str, ancestor: str) -> bool:
    """Whether the working tree's revision chain leads from ``head`` back to ``ancestor``."""
    parents: dict[str, str | None] = {}
    for relative in sorted(tracked(VERSIONS)):
        if relative.endswith(".py") and not relative.endswith("__init__.py"):
            tree = syntax(relative)
            parents[cast("str", ast.literal_eval(assigned(tree, "revision")))] = cast(
                "str | None", ast.literal_eval(assigned(tree, "down_revision"))
            )
    revision: str | None = head
    while revision is not None:
        if revision == ancestor:
            return True
        revision = parents.get(revision)
    return False


# ---------------------------------------------------------------------------
# 56 Static Checks (Steps 1 through 8)
# ---------------------------------------------------------------------------


def check_01_pywinrt_4_requirements_at_tag() -> bool:
    """Check 1: at v2.0.0, all 5 pywinrt deps carry win32 marker; winrt-runtime >=4.2.0,<5."""
    pyproject = object_of(tomllib.loads(tagged("pyproject.toml", tag=RELEASE_TAG)))
    deps = [str(item) for item in array_of(object_of(pyproject["project"])["dependencies"])]
    found: dict[str, tuple[list[tuple[str, str]], str]] = {}
    for raw in deps:
        name, specs, marker = _parse_requirement(raw)
        if name in PYWINRT_PACKAGES:
            found[name] = (specs, marker)
    if set(found) != set(PYWINRT_PACKAGES):
        return False
    for specs, marker in found.values():
        if "sys_platform == 'win32'" not in marker and 'sys_platform == "win32"' not in marker:
            return False
        if not specs:
            return False
    runtime_specs, _ = found["winrt-runtime"]
    floors = [_parse_version_tuple(v) for op, v in runtime_specs if op == ">="]
    uppers = [_parse_version_tuple(v) for op, v in runtime_specs if op == "<"]
    return (
        len(floors) == 1
        and floors[0][0] == 0
        and floors[0][1] >= WINRT_MIN_FLOOR
        and len(uppers) == 1
        and uppers[0][0] == 0
        and uppers[0][1][0] <= WINRT_MAX_MAJOR
    )


def check_02_stable_runtime_requirements_capped_at_tag() -> bool:
    """Check 2: at v2.0.0, every runtime requirement of 1.0 or later has an upper bound."""
    pyproject = object_of(tomllib.loads(tagged("pyproject.toml", tag=RELEASE_TAG)))
    deps = [str(item) for item in array_of(object_of(pyproject["project"])["dependencies"])]
    checked_names: set[str] = set()
    for raw in deps:
        name, specs, _ = _parse_requirement(raw)
        floors = [_parse_version_tuple(v) for op, v in specs if op == ">="]
        if not floors:
            return False
        epoch, nums = floors[0]
        if name == "tzdata" and epoch == 0 and nums[0] >= CALENDAR_YEAR_FLOOR:
            continue
        if epoch > 0 or nums[0] >= 1:
            if not any(op == "<" for op, _ in specs):
                return False
            checked_names.add(name)
    return {"anthropic", "pydantic", "sqlalchemy", "winrt-runtime"} <= checked_names


def check_03_classifiers_at_tag_and_live_requires_python() -> bool:
    """Check 3: at v2.0.0, classifiers name 3.13..3.15; live requires-python is >=3.13."""
    tagged_proj = object_of(
        object_of(tomllib.loads(tagged("pyproject.toml", tag=RELEASE_TAG)))["project"]
    )
    classifiers = {str(item) for item in array_of(tagged_proj["classifiers"])}
    live_proj = object_of(object_of(tomllib.loads(read("pyproject.toml")))["project"])
    return {
        "Programming Language :: Python :: 3.13",
        "Programming Language :: Python :: 3.14",
        "Programming Language :: Python :: 3.15",
    } <= classifiers and live_proj.get("requires-python") == ">=3.13"


def check_04_ci_python_315_and_313_names_at_tag() -> bool:
    """Check 4: at v2.0.0, ci.yml test and package run 3.15 with UV_PYTHON and keep 3.13 names."""
    ci_text = tagged(CI_WORKFLOW, tag=RELEASE_TAG)
    test_job = workflow_job(ci_text, "test")
    pkg_job = workflow_job(ci_text, "package")
    return (
        '"3.15"' in test_job
        and "UV_PYTHON:" in test_job
        and "format('test ({0})', matrix.os)" in test_job
        and '"3.15"' in pkg_job
        and "UV_PYTHON:" in pkg_job
    )


def check_05_dependency_policy_test_tracked() -> bool:
    """Check 5: tests/test_dependency_policy.py is tracked."""
    return files_exist("tests/test_dependency_policy.py")


def check_06_verify_phase06_check_01_reads_tagged_pyproject() -> bool:
    """Check 6: verify_phase06.py check 1 reads anthropic via tagged pyproject.toml."""
    tree = syntax("scripts/verify_phase06.py")
    fn = next(
        (
            n
            for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "check_01_ai_dependencies"
        ),
        None,
    )
    if fn is None:
        return False
    has_tagged = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "tagged"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and node.args[0].value == "pyproject.toml"
        and any(
            kw.arg == "tag" and isinstance(kw.value, ast.Name) and kw.value.id == "PHASE_6_TAG"
            for kw in node.keywords
        )
        for node in ast.walk(fn)
    )
    return has_tagged and contains(
        "scripts/verify_phase06.py", 'PHASE_6_TAG: Final = "v2.0.0-phase-6"'
    )


def check_07_verify_phase08_check_52_reads_tagged_readme() -> bool:
    """Check 7: verify_phase08.py check 52 reads tagged('README.md', tag=PHASE_8_TAG)."""
    tree = syntax("scripts/verify_phase08.py")
    fn = next(
        (
            n
            for n in tree.body
            if isinstance(n, ast.FunctionDef)
            and n.name
            == "check_52_readme_status_names_phase_08_complete_and_changelog_documents_it"
        ),
        None,
    )
    if fn is None:
        return False
    has_tagged = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "tagged"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and node.args[0].value == "README.md"
        and any(
            kw.arg == "tag" and isinstance(kw.value, ast.Name) and kw.value.id == "PHASE_8_TAG"
            for kw in node.keywords
        )
        for node in ast.walk(fn)
    )
    return has_tagged and contains(
        "scripts/verify_phase08.py", 'PHASE_8_TAG: Final = "v2.0.0-phase-8"'
    )


def check_08_release_scripts_and_tests_tracked() -> bool:
    """Check 8: set_version.py, check_dist.py, release_smoke.py and their tests are tracked."""
    return files_exist(
        "scripts/set_version.py",
        "scripts/check_dist.py",
        "scripts/release_smoke.py",
        "tests/test_release_metadata.py",
        "tests/scripts/test_check_dist.py",
        "tests/scripts/test_release_smoke.py",
        "tests/test_release_workflow.py",
    )


def check_09_release_metadata_test_and_no_cli_version_literal() -> bool:
    """Check 9: test_release_metadata.py is tracked and test_cli.py has no version literal."""
    return files_exist("tests/test_release_metadata.py") and (
        VERSION_LITERAL_RE.search(read("tests/test_cli.py")) is None
    )


def check_10_recorded_fixtures_checks_user_agent_by_pattern() -> bool:
    """Check 10: tests/contract/test_recorded_fixtures.py checks manifest User-Agent by pattern."""
    return contains(
        "tests/contract/test_recorded_fixtures.py",
        "USER_AGENT_SHAPE",
        "def _is_valid_manifest_user_agent(",
        '_is_valid_manifest_user_agent(manifest["user_agent"])',
    )


def check_11_release_workflow_triggers() -> bool:
    """Check 11: release.yml triggers on the two release-tag patterns and workflow_dispatch only."""
    header = read(RELEASE_WORKFLOW).split("jobs:", 1)[0]
    return (
        '      - "v[0-9]+.[0-9]+.[0-9]+"' in header
        and '      - "v[0-9]+.[0-9]+.[0-9]+rc[0-9]+"' in header
        and "  workflow_dispatch:" in header
        and "branches:" not in header
        and "pull_request:" not in header
        and "pull_request_target:" not in header
    )


def check_12_release_workflow_permissions_least_privilege() -> bool:
    """Check 12: release.yml permissions {}, id-token/contents write scoped to one role."""
    text = read(RELEASE_WORKFLOW)
    header = text.split("jobs:", 1)[0]
    all_jobs = (
        "build",
        "smoke-built",
        "publish-testpypi",
        "publish-pypi",
        "smoke-published",
        "github-release",
    )
    blocks = {name: workflow_job(text, name) for name in all_jobs}
    id_token_jobs = {name for name, body in blocks.items() if "id-token: write" in body}
    contents_write_jobs = {name for name, body in blocks.items() if "contents: write" in body}
    return (
        bool(re.search(r"^permissions:\s*\{\}\s*$", header, re.MULTILINE))
        and id_token_jobs == {"publish-testpypi", "publish-pypi"}
        and contents_write_jobs == {"github-release"}
        and "contents:" not in blocks["publish-testpypi"]
        and "contents:" not in blocks["publish-pypi"]
        and "secrets." not in text
    )


def check_13_release_workflow_publish_environments_and_oidc() -> bool:
    """Check 13: publish jobs name testpypi/pypi, SHA-pinned publish, TestPyPI legacy URL."""
    text = read(RELEASE_WORKFLOW)
    testpypi = workflow_job(text, "publish-testpypi")
    pypi = workflow_job(text, "publish-pypi")
    return (
        "name: testpypi" in testpypi
        and "repository-url: https://test.pypi.org/legacy/" in testpypi
        and bool(ACTION_PIN_RE.search(testpypi))
        and "attestations: true" in testpypi
        and "name: pypi" in pypi
        and "repository-url:" not in pypi
        and bool(ACTION_PIN_RE.search(pypi))
        and "attestations: true" in pypi
    )


def check_14_release_workflow_dist_smoke_and_corpus() -> bool:
    """Check 14: release.yml runs check_dist.py and release_smoke.py on both OSes/3.15 + corpus."""
    text = read(RELEASE_WORKFLOW)
    build = workflow_job(text, "build")
    smoke_built = workflow_job(text, "smoke-built")
    smoke_pub = workflow_job(text, "smoke-published")
    gh_rel = workflow_job(text, "github-release")
    return (
        "scripts/check_dist.py" in build
        and "weatherbot-replay-corpus-" in build
        and all(
            tok in smoke_built
            for tok in ("scripts/release_smoke.py", "ubuntu-latest", "windows-latest", '"3.15"')
        )
        and all(
            tok in smoke_pub
            for tok in ("scripts/release_smoke.py", "ubuntu-latest", "windows-latest", '"3.15"')
        )
        and "gh release create" in gh_rel
        and "corpus/*" in gh_rel
    )


def check_15_install_canary_workflow() -> bool:
    """Check 15: install-canary.yml has schedule, workflow_dispatch, simulate_failure, --latest."""
    return files_exist(CANARY_WORKFLOW) and contains(
        CANARY_WORKFLOW,
        "schedule:",
        "cron:",
        "workflow_dispatch:",
        "simulate_failure:",
        "--latest",
        "run-name:",
        "ubuntu-latest",
        "windows-latest",
    )


def check_16_ci_package_runs_check_dist_between_build_and_smoke() -> bool:
    """Check 16: ci.yml package job runs check_dist.py after uv build and before web smoke."""
    pkg = workflow_job(read(CI_WORKFLOW), "package")
    pos_build = pkg.find("uv build")
    pos_check = pkg.find("scripts/check_dist.py")
    pos_smoke = pkg.find("scripts/smoke_installed_web.py")
    return pos_build >= 0 and pos_build < pos_check < pos_smoke


def check_17_releasing_and_readiness_docs_tracked() -> bool:
    """Check 17: docs/RELEASING.md and docs/release-readiness-2.0.0.md hold key headings."""
    return (
        files_exist(RELEASING_DOC, READINESS_DOC)
        and contains(
            RELEASING_DOC,
            "## Version shapes and tags",
            "## Cutting a release candidate or public release",
            "## Trusted publishers (OIDC)",
            "## Yank and patch",
            "## Weekly install canary",
        )
        and contains(
            READINESS_DOC,
            "## Readiness checklist",
            "## Release candidate 2.0.0rc1",
            "## LAN mode readiness gate",
            "## Release candidate 2.0.0rc2 and the yank-and-patch rehearsal",
            "## Service rollback and roll-forward",
            "## Final readiness audit",
            "## Disclaimer surfaces",
            "## Dispositions",
            "## Operator sign-off",
        )
    )


def check_18_web_settings_and_env_overrides_for_lan() -> bool:
    """Check 18: WebSettings declares LAN fields and ENVIRONMENT_OVERRIDES maps them."""
    rel = f"{SERVICES}/config.py"
    fields = class_fields(rel, "WebSettings")
    overrides = cast(
        "dict[tuple[str, str], str]",
        ast.literal_eval(assigned(syntax(rel), "ENVIRONMENT_OVERRIDES")),
    )
    return (
        {"lan", "lan_address", "lan_hosts"} <= fields
        and overrides.get(("web", "lan")) == "WEATHERBOT_WEB_LAN"
        and overrides.get(("web", "lan_address")) == "WEATHERBOT_WEB_LAN_ADDRESS"
        and overrides.get(("web", "lan_hosts")) == "WEATHERBOT_WEB_LAN_HOSTS"
    )


def check_19_lan_service_constants_and_classes() -> bool:
    """Check 19: services/lan.py defines TOKEN_VARIABLE, MIN_TOKEN_LENGTH, and limiter classes."""
    rel = f"{SERVICES}/lan.py"
    tree = syntax(rel)
    classes = {n.name for n in tree.body if isinstance(n, ast.ClassDef)}
    return (
        ast.literal_eval(assigned(tree, "TOKEN_VARIABLE")) == "WEATHERBOT_WEB_TOKEN"
        and ast.literal_eval(assigned(tree, "MIN_TOKEN_LENGTH")) == MIN_TOKEN_LEN_EXPECTED
        and {"SessionSigner", "FailureLimiter", "RateLimiter"} <= classes
    )


def check_20_lan_service_uses_hmac_compare_digest() -> bool:
    """Check 20: services/lan.py compares credentials with hmac.compare_digest."""
    tree = syntax(f"{SERVICES}/lan.py")
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "hmac"
        and node.func.attr == "compare_digest"
        for node in ast.walk(tree)
    )


def check_21_web_guards_defines_lan_auth_guard() -> bool:
    """Check 21: src/weatherbot/web/guards.py defines LanAuthGuard."""
    tree = syntax("src/weatherbot/web/guards.py")
    return any(isinstance(n, ast.ClassDef) and n.name == "LanAuthGuard" for n in tree.body)


def check_22_session_route_and_openapi() -> bool:
    """Check 22: web/routes/session.py serves /api/session and docs/api/openapi.json holds it."""
    if not files_exist("src/weatherbot/web/routes/session.py"):
        return False
    guards_tree = syntax("src/weatherbot/web/guards.py")
    session_path = ast.literal_eval(assigned(guards_tree, "SESSION_PATH"))
    spec = json_file(OPENAPI_SPEC)
    paths = object_of(spec["paths"])
    entry = object_of(paths.get("/api/session", {}))
    return (
        session_path == "/api/session"
        and contains(
            "src/weatherbot/web/routes/session.py",
            "@router.post(SESSION_PATH",
            "@router.delete(SESSION_PATH",
        )
        and "post" in entry
        and "delete" in entry
    )


def check_23_health_schema_and_fixture_hold_lan() -> bool:
    """Check 23: HealthResponse declares lan and frontend health.json fixture holds it."""
    fields = class_fields("src/weatherbot/web/schemas.py", "HealthResponse")
    fixture = json_file("frontend/src/test/fixtures/health.json")
    lan = object_of(fixture["lan"])
    return "lan" in fields and {"enabled", "address", "listening", "problems"} <= set(lan)


def check_24_logs_secret_vars_include_lan_token() -> bool:
    """Check 24: services/logs.py secret variables include WEATHERBOT_WEB_TOKEN."""
    rel = f"{SERVICES}/logs.py"
    secret_vars = cast(
        "tuple[str, ...]", ast.literal_eval(assigned(syntax(rel), "_SECRET_ENV_VARS"))
    )
    return "WEATHERBOT_WEB_TOKEN" in secret_vars and contains(rel, "WEATHERBOT_WEB_TOKEN")


def check_25_serve_calls_lan_problems_and_warns_unencrypted() -> bool:
    """Check 25: cli/serve.py calls lan_problems and its warning names unencrypted traffic."""
    rel = "src/weatherbot/cli/serve.py"
    tree = syntax(rel)
    calls_lan_problems = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "lan_problems"
        for node in ast.walk(tree)
    )
    return calls_lan_problems and contains(rel, "unencrypted HTTP")


def check_26_token_prompt_and_notify_secure_context() -> bool:
    """Check 26: TokenPrompt.tsx and test are tracked and notify.ts reads isSecureContext."""
    return files_exist(
        "frontend/src/lan/TokenPrompt.tsx",
        "frontend/src/lan/TokenPrompt.test.tsx",
    ) and contains("frontend/src/notifications/notify.ts", "isSecureContext")


def check_27_lan_doc_supported_at_tag() -> bool:
    """Check 27: at v2.0.0, docs/LAN.md reads Supported."""
    text = tagged("docs/LAN.md", tag=RELEASE_TAG)
    return "Status: Supported" in text and "Not yet supported" not in text


def check_28_readme_links_pinned_to_v2_0_0_at_tag() -> bool:
    """Check 28: at v2.0.0, README.md holds no relative link and pins repo links to v2.0.0."""
    readme = tagged("README.md", tag=RELEASE_TAG)
    links = MARKDOWN_LINK_RE.findall(readme)
    if not links:
        return False
    legacy = f"{REPOSITORY_URL}/tree/v1.0.0"
    pinned = (f"{REPOSITORY_URL}/blob/{RELEASE_TAG}/", f"{REPOSITORY_URL}/raw/{RELEASE_TAG}/")
    saw_blob = False
    saw_raw = False
    for raw_link in links:
        link = str(raw_link)
        parsed = urlsplit(link)
        if not parsed.scheme:
            return False
        if parsed.hostname not in {"github.com", "raw.githubusercontent.com"}:
            continue
        if link == legacy:
            continue
        if parsed.path == f"/{REPOSITORY}" or parsed.path.startswith(f"/{REPOSITORY}/"):
            if not link.startswith(pinned):
                return False
            if link.startswith(pinned[0]):
                saw_blob = True
            if link.startswith(pinned[1]):
                saw_raw = True
    return saw_blob and saw_raw


def check_29_readme_install_at_tag() -> bool:
    """Check 29: at v2.0.0, README.md ## Install names uv tool install weatherbot."""
    install = markdown_section(tagged("README.md", tag=RELEASE_TAG), "## Install")
    return "uv tool install weatherbot" in install


def check_30_user_guides_tracked() -> bool:
    """Check 30: docs/GUIDE.md, ALWAYS-ON.md, TROUBLESHOOTING.md, and MIGRATING.md are tracked."""
    return files_exist(
        "docs/GUIDE.md",
        "docs/ALWAYS-ON.md",
        "docs/TROUBLESHOOTING.md",
        "docs/MIGRATING.md",
    )


def check_31_configuration_reference_and_exporter_tracked() -> bool:
    """Check 31: docs/CONFIGURATION.md and scripts/export_config_reference.py (--check) exist."""
    return files_exist(
        "docs/CONFIGURATION.md",
        "scripts/export_config_reference.py",
    ) and contains("scripts/export_config_reference.py", '"--check"')


def check_32_docs_images_six_pngs_within_budget() -> bool:
    """Check 32: docs/images/ holds six PNG files, each <= 300 KB and total <= 2 MB."""
    tracked_images = tuple(sorted(tracked("docs/images")))
    if tracked_images != EXPECTED_SCREENSHOTS:
        return False
    total = 0
    for rel in tracked_images:
        data = (REPO_ROOT / rel).read_bytes()
        if not data.startswith(PNG_SIGNATURE) or len(data) > SINGLE_SCREENSHOT_LIMIT:
            return False
        total += len(data)
    return total <= TOTAL_SCREENSHOT_LIMIT


def check_33_docs_screenshot_config_and_default_playwright_intact() -> bool:
    """Check 33: playwright.docs.config.ts, capture.spec.ts, docs:screenshots, and grepInvert."""
    scripts = object_of(json_file("frontend/package.json")["scripts"])
    return (
        files_exist("frontend/playwright.docs.config.ts", "frontend/docs-capture/capture.spec.ts")
        and "docs:screenshots" in scripts
        and contains("frontend/playwright.config.ts", "/@idle|@dogfood/")
    )


def check_34_verify_phase08_check_54_reads_tagged_readme() -> bool:
    """Check 34: verify_phase08.py check 54 reads tagged('README.md', tag=PHASE_8_TAG)."""
    tree = syntax("scripts/verify_phase08.py")
    fn = next(
        (
            n
            for n in tree.body
            if isinstance(n, ast.FunctionDef)
            and n.name == "check_54_readme_dashboard_section_names_phase_08_surfaces"
        ),
        None,
    )
    if fn is None:
        return False
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "tagged"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and node.args[0].value == "README.md"
        and any(
            kw.arg == "tag" and isinstance(kw.value, ast.Name) and kw.value.id == "PHASE_8_TAG"
            for kw in node.keywords
        )
        for node in ast.walk(fn)
    )


def check_35_docs_test_tracked() -> bool:
    """Check 35: tests/test_docs.py is tracked."""
    return files_exist("tests/test_docs.py")


def check_36_security_policy_supports_2_0_x() -> bool:
    """Check 36: SECURITY.md names 2.0.x as supported."""
    supported = markdown_section(read("SECURITY.md"), "## Supported versions")
    return bool(re.search(r"^\|\s*2\.0\.x\s*\|\s*Yes\s*\|$", supported, re.MULTILINE))


def check_37_changelog_has_rc1_entry() -> bool:
    """Check 37: CHANGELOG.md holds ## [2.0.0rc1] - YYYY-MM-DD."""
    return bool(
        re.search(r"^## \[2\.0\.0rc1\] - \d{4}-\d{2}-\d{2}$", read("CHANGELOG.md"), re.MULTILINE)
    )


def check_38_rc1_tag_annotated_and_on_main() -> bool:
    """Check 38: v2.0.0rc1 is an annotated tag on main whose pyproject.toml reads 2.0.0rc1."""
    return _annotated_tag_on_main(RC1_TAG, "2.0.0rc1")


def check_39_readiness_holds_rc1_run_and_soak() -> bool:
    """Check 39: docs/release-readiness-2.0.0.md holds rc1 run URL, digest, and soak evidence."""
    section = markdown_section(read(READINESS_DOC), "## Release candidate 2.0.0rc1")
    return (
        "actions/runs/46322193469" in section
        and "9b26e18244bc414f0734644992ca9093a65270c2041ef6a8f59730edba7dab97" in section
        and "soak" in section.lower()
        and "64 hours" in section
    )


def check_40_rc2_tag_annotated_and_on_main() -> bool:
    """Check 40: v2.0.0rc2 is an annotated tag on main whose pyproject.toml reads 2.0.0rc2."""
    return _annotated_tag_on_main(RC2_TAG, "2.0.0rc2")


def check_41_changelog_has_rc2_entry() -> bool:
    """Check 41: CHANGELOG.md holds ## [2.0.0rc2] - YYYY-MM-DD."""
    return bool(
        re.search(r"^## \[2\.0\.0rc2\] - \d{4}-\d{2}-\d{2}$", read("CHANGELOG.md"), re.MULTILINE)
    )


def check_42_readiness_holds_lan_gate_and_rehearsal_durations() -> bool:
    """Check 42: readiness record holds dated LAN gate and yank/patch + rollback durations."""
    text = read(READINESS_DOC)
    lan = markdown_section(text, "## LAN mode readiness gate")
    rc2 = markdown_section(text, "## Release candidate 2.0.0rc2 and the yank-and-patch rehearsal")
    rollback = markdown_section(text, "## Service rollback and roll-forward")
    return (
        bool(re.search(r"\d{4}-\d{2}-\d{2}", lan))
        and "Supported" in lan
        and "3 min 05 s" in rc2
        and "49bb3a643cb4dfd1c27853650694fd61873061704b2da91d1a8eabeff3390fb8" in rc2
        and "43.2 s" in rollback
        and "44.5 s" in rollback
    )


def check_43_roadmap_rollback_table_rehearsed() -> bool:
    """Check 43: ROADMAP.md Rollback table no longer says TBD once rehearsed."""
    rollback = markdown_section(read(ROADMAP), "#### Rollback")
    return "TBD once rehearsed" not in rollback and "rehearsed" in rollback.lower()


def check_44_v2_0_0_tag_annotated_stable_on_main() -> bool:
    """Check 44: v2.0.0 is an annotated tag on main at 2.0.0 with Production/Stable classifier."""
    if not _annotated_tag_on_main(RELEASE_TAG, RELEASE_VERSION):
        return False
    pyproject = object_of(tomllib.loads(tagged("pyproject.toml", tag=RELEASE_TAG)))
    classifiers = [str(item) for item in array_of(object_of(pyproject["project"])["classifiers"])]
    return "Development Status :: 5 - Production/Stable" in classifiers


def check_45_changelog_has_2_0_0_and_one_unreleased() -> bool:
    """Check 45: CHANGELOG.md holds ## [2.0.0] - YYYY-MM-DD and exactly one ## [Unreleased]."""
    text = read("CHANGELOG.md")
    return (
        bool(re.search(r"^## \[2\.0\.0\] - \d{4}-\d{2}-\d{2}$", text, re.MULTILINE))
        and len(re.findall(r"^## \[Unreleased\]$", text, re.MULTILINE)) == 1
    )


def check_46_readme_status_names_2_0_0_released_at_tag() -> bool:
    """Check 46: at v2.0.0, README.md ## Status names 2.0.0 released."""
    status = markdown_section(tagged("README.md", tag=RELEASE_TAG), "## Status")
    return (
        "Weatherbot 2.0.0 is released" in status and "pypi.org/project/weatherbot/2.0.0/" in status
    )


def check_47_readiness_operator_signoff_at_tag() -> bool:
    """Check 47: at v2.0.0, docs/release-readiness-2.0.0.md holds dated operator sign-off."""
    signoff = markdown_section(tagged(READINESS_DOC, tag=RELEASE_TAG), "## Operator sign-off")
    return (
        "Signed" in signoff
        and "nathanramoscfa" in signoff
        and bool(re.search(r"\*\*Date:\*\*\s*\d{4}-\d{2}-\d{2}", signoff))
    )


def check_48_roadmap_release_table_lists_v2_tags() -> bool:
    """Check 48: ROADMAP.md Release & tagging table lists v2.0.0rc1, v2.0.0rc2, and v2.0.0."""
    section = markdown_section(read(ROADMAP), "#### Release & tagging")
    return all(f"| `{tag}`" in section for tag in (RC1_TAG, RC2_TAG, RELEASE_TAG))


def check_49_openapi_and_health_fixture_read_2_0_0_at_tag() -> bool:
    """Check 49: at v2.0.0, docs/api/openapi.json and health.json read 2.0.0."""
    openapi = object_of(json.loads(tagged(OPENAPI_SPEC, tag=RELEASE_TAG)))
    health = object_of(
        json.loads(tagged("frontend/src/test/fixtures/health.json", tag=RELEASE_TAG))
    )
    return (
        object_of(openapi["info"]).get("version") == RELEASE_VERSION
        and health.get("version") == RELEASE_VERSION
    )


def check_50_register_user_agent_reads_2_0_0_at_tag() -> bool:
    """Check 50: at v2.0.0, docs/DATA_SOURCES.md User-Agent block reads weatherbot/2.0.0."""
    ua = markdown_section(tagged("docs/DATA_SOURCES.md", tag=RELEASE_TAG), "## User-Agent")
    return f"weatherbot/{RELEASE_VERSION} (+{REPOSITORY_URL})" in ua


def check_51_verify_phase09_self_check() -> bool:
    """Check 51: verify_phase09.py self-check (56 static, 32 V rows, 8 modes, nested 98)."""
    rel = "scripts/verify_phase09.py"
    if not files_exist(rel):
        return False
    tree = syntax(rel)
    text = read(rel)
    v_dist = tuple(
        sum(1 for row in V_MATRIX if row.item_id.startswith(f"V{g}.")) for g in range(1, 9)
    )
    return (
        bool(tree.body)
        and len(STATIC_CHECKS) == EXPECTED_STATIC_CHECKS
        and len(V_MATRIX) == EXPECTED_POST_ROWS
        and v_dist == EXPECTED_V_DISTRIBUTION
        and EXPECTED_PHASE_08_POST_TOTAL == "98"
        and all(f'"{mode}"' in text for mode in MODES)
    )


def check_52_phase09_qa_findings_ledger() -> bool:
    """Check 52: docs/phase09-qa-findings.md exists with every required rollup section."""
    return files_exist(QA_FINDINGS) and contains(
        QA_FINDINGS,
        "## PR #124",
        "## Step 1",
        "## Step 2",
        "## Step 3",
        "## Step 4",
        "## Step 5",
        "## Step 6",
        "## Step 7",
        "## Step 8",
        "## Release 2.0.0 evidence",
        "## Nested post-verification sweep duration",
        "## Exact vs. growth-proof Phase 9 checks for 2.0.x",
        "## Pre-ship items",
    )


def check_53_phase09_roadmap_and_project_roadmap() -> bool:
    """Check 53: docs/roadmap/phase09-roadmap.md (Steps 1-8) and ROADMAP.md Phase 9 exist."""
    if not files_exist(PHASE_ROADMAP, ROADMAP):
        return False
    p9 = read(PHASE_ROADMAP)
    return all(f"## Step {n} —" in p9 for n in range(1, 9)) and contains(
        ROADMAP, "### Phase 9 — Release 2.0"
    )


def check_54_phase_verify_workflow_includes_09() -> bool:
    """Check 54: phase-verify.yml includes 01..09 and separate Node steps for 05..09."""
    text = read(PHASE_WORKFLOW)
    match = re.search(r"phase:\s*\[([^\n\]]+)\]", text)
    if match is None:
        return False
    phases = tuple(
        item.strip().strip('"').strip("'") for item in match.group(1).split(",") if item.strip()
    )
    return phases[:9] == EXPECTED_PHASE_MATRIX_PREFIX and contains(
        PHASE_WORKFLOW,
        "- name: Set up Node\n        if: \"!cancelled() && matrix.phase == '05'\"",
        "- name: Install frontend dependencies\n"
        "        if: \"!cancelled() && matrix.phase == '05'\"",
        "- name: Set up Node (Phase 6)\n        if: \"!cancelled() && matrix.phase == '06'\"",
        "- name: Install frontend dependencies (Phase 6)\n"
        "        if: \"!cancelled() && matrix.phase == '06'\"",
        "- name: Set up Node (Phase 7)\n        if: \"!cancelled() && matrix.phase == '07'\"",
        "- name: Install frontend dependencies (Phase 7)\n"
        "        if: \"!cancelled() && matrix.phase == '07'\"",
        "- name: Set up Node (Phase 8)\n        if: \"!cancelled() && matrix.phase == '08'\"",
        "- name: Install frontend dependencies (Phase 8)\n"
        "        if: \"!cancelled() && matrix.phase == '08'\"",
        "- name: Set up Node (Phase 9)\n        if: \"!cancelled() && matrix.phase == '09'\"",
        "- name: Install frontend dependencies (Phase 9)\n"
        "        if: \"!cancelled() && matrix.phase == '09'\"",
    )


def check_55_security_gate_and_no_secret_shapes() -> bool:
    """Check 55: Security hooks/workflow are wired and no secret shape is in Phase 9 paths."""
    return (
        contains(
            PRE_COMMIT_CONFIG,
            "id: gitleaks",
            "id: personal-data",
            "id: bandit",
            "id: pip-audit",
            "id: frontend-lint",
            "id: npm-audit",
        )
        and contains(PHASE_WORKFLOW, "scripts/verify_phase${{ matrix.phase }}.py --security")
        and _no_secret_shape_in_phase09_paths()
    )


def check_56_phase09_verification_test_tracked() -> bool:
    """Check 56: tests/test_phase09_verification.py is tracked."""
    return files_exist("tests/test_phase09_verification.py")


STATIC_CHECKS: Final[tuple[Check, ...]] = (
    (
        "At v2.0.0, all five pywinrt deps carry win32 marker and winrt-runtime is >=4.2.0,<5",
        check_01_pywinrt_4_requirements_at_tag,
    ),
    (
        "At v2.0.0, every runtime requirement of 1.0 or later has an upper bound",
        check_02_stable_runtime_requirements_capped_at_tag,
    ),
    (
        "At v2.0.0, classifiers name Python 3.13..3.15; live requires-python is >=3.13",
        check_03_classifiers_at_tag_and_live_requires_python,
    ),
    (
        "At v2.0.0, ci.yml test and package run 3.15 with UV_PYTHON and keep 3.13 test names",
        check_04_ci_python_315_and_313_names_at_tag,
    ),
    (
        "tests/test_dependency_policy.py is tracked",
        check_05_dependency_policy_test_tracked,
    ),
    (
        "verify_phase06.py check 1 reads anthropic via tagged('pyproject.toml', tag=PHASE_6_TAG)",
        check_06_verify_phase06_check_01_reads_tagged_pyproject,
    ),
    (
        "verify_phase08.py check 52 reads tagged('README.md', tag=PHASE_8_TAG)",
        check_07_verify_phase08_check_52_reads_tagged_readme,
    ),
    (
        "scripts/set_version.py, check_dist.py, release_smoke.py and their tests are tracked",
        check_08_release_scripts_and_tests_tracked,
    ),
    (
        "tests/test_release_metadata.py is tracked and tests/test_cli.py holds no version literal",
        check_09_release_metadata_test_and_no_cli_version_literal,
    ),
    (
        "tests/contract/test_recorded_fixtures.py checks manifest User-Agent by pattern",
        check_10_recorded_fixtures_checks_user_agent_by_pattern,
    ),
    (
        "release.yml triggers on the two release-tag patterns and workflow_dispatch only",
        check_11_release_workflow_triggers,
    ),
    (
        "release.yml top-level permissions are {}, id-token/contents write scoped least-privilege",
        check_12_release_workflow_permissions_least_privilege,
    ),
    (
        "Publish jobs name testpypi/pypi, SHA-pinned pypi-publish, and TestPyPI legacy URL",
        check_13_release_workflow_publish_environments_and_oidc,
    ),
    (
        "release.yml runs check_dist.py and release_smoke.py on both OSes/3.15 and attaches corpus",
        check_14_release_workflow_dist_smoke_and_corpus,
    ),
    (
        "install-canary.yml has schedule, workflow_dispatch, simulate_failure, and --latest",
        check_15_install_canary_workflow,
    ),
    (
        "ci.yml package job runs check_dist.py after uv build and before the installed web smoke",
        check_16_ci_package_runs_check_dist_between_build_and_smoke,
    ),
    (
        "docs/RELEASING.md and docs/release-readiness-2.0.0.md are tracked with required headings",
        check_17_releasing_and_readiness_docs_tracked,
    ),
    (
        "WebSettings declares lan, lan_address, and lan_hosts and ENVIRONMENT_OVERRIDES maps them",
        check_18_web_settings_and_env_overrides_for_lan,
    ),
    (
        "services/lan.py defines TOKEN_VARIABLE, MIN_TOKEN_LENGTH=32, and signer/limiter classes",
        check_19_lan_service_constants_and_classes,
    ),
    (
        "services/lan.py compares credentials with hmac.compare_digest",
        check_20_lan_service_uses_hmac_compare_digest,
    ),
    (
        "src/weatherbot/web/guards.py defines LanAuthGuard",
        check_21_web_guards_defines_lan_auth_guard,
    ),
    (
        "web/routes/session.py serves /api/session and docs/api/openapi.json holds it",
        check_22_session_route_and_openapi,
    ),
    (
        "HealthResponse declares lan and frontend/src/test/fixtures/health.json holds it",
        check_23_health_schema_and_fixture_hold_lan,
    ),
    (
        "services/logs.py secret variables include WEATHERBOT_WEB_TOKEN",
        check_24_logs_secret_vars_include_lan_token,
    ),
    (
        "cli/serve.py calls lan_problems and its warning names unencrypted HTTP traffic",
        check_25_serve_calls_lan_problems_and_warns_unencrypted,
    ),
    (
        "frontend/src/lan/TokenPrompt.tsx and test are tracked and notify.ts reads isSecureContext",
        check_26_token_prompt_and_notify_secure_context,
    ),
    (
        "At v2.0.0, docs/LAN.md reads Supported",
        check_27_lan_doc_supported_at_tag,
    ),
    (
        "At v2.0.0, README.md holds no relative link and pins its repository links to v2.0.0",
        check_28_readme_links_pinned_to_v2_0_0_at_tag,
    ),
    (
        "At v2.0.0, README.md ## Install names uv tool install weatherbot",
        check_29_readme_install_at_tag,
    ),
    (
        "docs/GUIDE.md, ALWAYS-ON.md, TROUBLESHOOTING.md, and MIGRATING.md are tracked",
        check_30_user_guides_tracked,
    ),
    (
        "docs/CONFIGURATION.md and scripts/export_config_reference.py (--check) are tracked",
        check_31_configuration_reference_and_exporter_tracked,
    ),
    (
        "docs/images/ holds six PNG files, each <= 300 KB and all <= 2 MB",
        check_32_docs_images_six_pngs_within_budget,
    ),
    (
        "playwright.docs.config.ts, capture.spec.ts, docs:screenshots, and grepInvert exist",
        check_33_docs_screenshot_config_and_default_playwright_intact,
    ),
    (
        "verify_phase08.py check 54 reads tagged('README.md', tag=PHASE_8_TAG)",
        check_34_verify_phase08_check_54_reads_tagged_readme,
    ),
    (
        "tests/test_docs.py is tracked",
        check_35_docs_test_tracked,
    ),
    (
        "SECURITY.md names 2.0.x as supported",
        check_36_security_policy_supports_2_0_x,
    ),
    (
        "CHANGELOG.md holds ## [2.0.0rc1] with an ISO date",
        check_37_changelog_has_rc1_entry,
    ),
    (
        "v2.0.0rc1 is an annotated tag on main whose pyproject.toml reads 2.0.0rc1",
        check_38_rc1_tag_annotated_and_on_main,
    ),
    (
        "docs/release-readiness-2.0.0.md holds rc1 run URL, digest, and soak evidence",
        check_39_readiness_holds_rc1_run_and_soak,
    ),
    (
        "v2.0.0rc2 is an annotated tag on main whose pyproject.toml reads 2.0.0rc2",
        check_40_rc2_tag_annotated_and_on_main,
    ),
    (
        "CHANGELOG.md holds ## [2.0.0rc2] with an ISO date",
        check_41_changelog_has_rc2_entry,
    ),
    (
        "Readiness record holds dated LAN gate and yank/patch + rollback durations",
        check_42_readiness_holds_lan_gate_and_rehearsal_durations,
    ),
    (
        "ROADMAP.md Rollback table no longer says TBD once rehearsed",
        check_43_roadmap_rollback_table_rehearsed,
    ),
    (
        "v2.0.0 is an annotated tag on main at 2.0.0 with Production/Stable classifier",
        check_44_v2_0_0_tag_annotated_stable_on_main,
    ),
    (
        "CHANGELOG.md holds ## [2.0.0] with an ISO date and exactly one ## [Unreleased]",
        check_45_changelog_has_2_0_0_and_one_unreleased,
    ),
    (
        "At v2.0.0, README.md ## Status names 2.0.0 released",
        check_46_readme_status_names_2_0_0_released_at_tag,
    ),
    (
        "At v2.0.0, readiness record holds dated operator sign-off",
        check_47_readiness_operator_signoff_at_tag,
    ),
    (
        "ROADMAP.md Release & tagging table lists v2.0.0rc1, v2.0.0rc2, and v2.0.0",
        check_48_roadmap_release_table_lists_v2_tags,
    ),
    (
        "At v2.0.0, docs/api/openapi.json and health.json read 2.0.0",
        check_49_openapi_and_health_fixture_read_2_0_0_at_tag,
    ),
    (
        "At v2.0.0, docs/DATA_SOURCES.md User-Agent block reads weatherbot/2.0.0",
        check_50_register_user_agent_reads_2_0_0_at_tag,
    ),
    (
        "scripts/verify_phase09.py self-check (56 static checks, 32 V rows, 8 modes, nested '98')",
        check_51_verify_phase09_self_check,
    ),
    (
        "docs/phase09-qa-findings.md exists with every required rollup section",
        check_52_phase09_qa_findings_ledger,
    ),
    (
        "docs/roadmap/phase09-roadmap.md (Steps 1-8) and ROADMAP.md Phase 9 exist",
        check_53_phase09_roadmap_and_project_roadmap,
    ),
    (
        ".github/workflows/phase-verify.yml includes 01..09 and separate Node steps for 05..09",
        check_54_phase_verify_workflow_includes_09,
    ),
    (
        "Security hooks/workflow are wired and no secret shape appears in Phase 9 paths",
        check_55_security_gate_and_no_secret_shapes,
    ),
    (
        "tests/test_phase09_verification.py is tracked",
        check_56_phase09_verification_test_tracked,
    ),
)


# ---------------------------------------------------------------------------
# Subprocess, JUnit, and Suite Runners
# ---------------------------------------------------------------------------


def run_static_checks() -> list[Outcome]:
    """Run every static check even when a preceding check fails."""
    heading(f"Static checks ({len(STATIC_CHECKS)})")
    outcomes: list[Outcome] = []
    for number, (description, check) in enumerate(STATIC_CHECKS, 1):
        reason = ""
        try:
            passed = check()
        except Exception as error:  # noqa: BLE001 - independent checks; no content in errors
            passed = False
            reason = type(error).__name__
        outcomes.append(
            report(Outcome(f"{number:02d}", description, "PASS" if passed else "FAIL", reason))
        )
    return outcomes


def _user_registry_env_var(name: str) -> str | None:
    r"""Read an env var from HKCU\Environment on Windows when absent from os.environ."""
    if sys.platform != "win32":
        return None
    import winreg  # noqa: PLC0415

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, name)
    except OSError:
        return None
    return value.strip() if isinstance(value, str) and value.strip() else None


def _operator_secret_env() -> dict[str, str]:
    r"""Resolve operator secret vars from HKCU\Environment when absent from os.environ."""
    extra: dict[str, str] = {}
    for var in ("ANTHROPIC_API_KEY", "WEATHERBOT_NTFY_TOPIC", "WEATHERBOT_NTFY_TOKEN"):
        if not os.environ.get(var):
            val = _user_registry_env_var(var)
            if val:
                extra[var] = val
    return extra


def run_command(
    item_id: str,
    description: str,
    argv: Sequence[str],
    *,
    cwd: Path = REPO_ROOT,
    env: Mapping[str, str] | None = None,
) -> Outcome:
    """Run a known gate tool, streaming its existing redacted output."""
    print(f"\n$ {' '.join(argv)}", flush=True)
    executable = shutil.which(argv[0])
    if executable is None:
        return report(Outcome(item_id, description, "FAIL", "tool unavailable"))
    try:
        result = subprocess.run(  # noqa: S603 - fixed argv, no shell  # nosec B603
            [executable, *argv[1:]],
            cwd=cwd,
            check=False,
            timeout=3600,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", **(env or {})},
        )
    except (OSError, subprocess.SubprocessError) as error:
        return report(Outcome(item_id, description, "FAIL", type(error).__name__))
    status: Status = "PASS" if result.returncode == 0 else "FAIL"
    detail = "" if status == "PASS" else f"exit {result.returncode}"
    return report(Outcome(item_id, description, status, detail))


def capture(
    argv: Sequence[str],
    *,
    cwd: Path = REPO_ROOT,
    timeout: int = 120,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a fixed command and capture its output; callers print only safe summaries."""
    executable = shutil.which(argv[0])
    if executable is None:
        raise RuntimeError
    return subprocess.run(  # noqa: S603 - fixed argv, no shell  # nosec B603
        [executable, *argv[1:]],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=timeout,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", **(env or {})},
    )


def parse_junit(path: Path) -> dict[str, Status]:
    """Read per-test outcomes from a pytest, Vitest, or Playwright JUnit XML file."""
    if not path.is_file():
        return {}
    from defusedxml import ElementTree  # noqa: PLC0415

    root = ElementTree.parse(path).getroot()
    if root is None:
        return {}
    outcomes: dict[str, Status] = {}
    for case in root.iter("testcase"):
        key = f"{case.attrib.get('classname', '')}.{case.attrib.get('name', '')}".strip(".")
        if case.find("failure") is not None or case.find("error") is not None:
            outcomes[key] = "FAIL"
        elif case.find("skipped") is not None:
            outcomes[key] = "SKIP"
        else:
            outcomes[key] = "PASS"
    return outcomes


def _fresh_build_and_check_dist(tmp_dir: Path) -> Outcome:
    """Build sdist and wheel into ``tmp_dir`` and validate both with ``scripts/check_dist.py``."""
    project = object_of(object_of(tomllib.loads(read("pyproject.toml")))["project"])
    version = str(project["version"])
    dist_dir = tmp_dir / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)
    build_out = run_command(
        "py.uv_build",
        "uv build --out-dir <tmp>/dist",
        ["uv", "build", "--out-dir", str(dist_dir)],
    )
    if build_out.status != "PASS":
        return report(
            Outcome(
                "py.fresh_build_check_dist",
                "fresh uv build checked by scripts/check_dist.py",
                "FAIL",
                "uv build failed",
            )
        )
    return run_command(
        "py.fresh_build_check_dist",
        "scripts/check_dist.py on fresh uv build",
        ["uv", "run", "python", "scripts/check_dist.py", str(dist_dir), "--version", version],
    )


def py_suites(tmp_dir: Path | None = None) -> tuple[list[Outcome], dict[str, Status]]:
    """Run Ruff, Pyright (host + Linux), import-linter, pytest, exporters, and dist check."""
    heading("Python quality, offline tests, coverage floors, exporters, and dist check (--py)")
    commands = (
        ("ruff_check", "ruff check", ["uv", "run", "ruff", "check"]),
        ("ruff_format", "ruff format --check", ["uv", "run", "ruff", "format", "--check"]),
        ("pyright", "pyright", ["uv", "run", "pyright"]),
        (
            "pyright_linux",
            "pyright --pythonplatform Linux",
            ["uv", "run", "pyright", "--pythonplatform", "Linux"],
        ),
        ("lint_imports", "lint-imports", ["uv", "run", "lint-imports"]),
        (
            "export_schemas_check",
            "scripts/export_schemas.py --check",
            ["uv", "run", "python", "scripts/export_schemas.py", "--check"],
        ),
        (
            "export_openapi_check",
            "scripts/export_openapi.py --check",
            ["uv", "run", "python", "scripts/export_openapi.py", "--check"],
        ),
        (
            "export_api_fixtures_check",
            "scripts/export_api_fixtures.py --check",
            ["uv", "run", "python", "scripts/export_api_fixtures.py", "--check"],
        ),
        (
            "export_config_reference_check",
            "scripts/export_config_reference.py --check",
            ["uv", "run", "python", "scripts/export_config_reference.py", "--check"],
        ),
        (
            "export_ladder_check",
            "scripts/export_ladder.py --check",
            ["uv", "run", "python", "scripts/export_ladder.py", "--check"],
        ),
        (
            "set_version_check",
            "scripts/set_version.py --check",
            ["uv", "run", "python", "scripts/set_version.py", "--check"],
        ),
    )
    outcomes = [run_command(f"py.{key}", label, argv) for key, label, argv in commands]
    junit_dir = tmp_dir or Path(tempfile.mkdtemp(prefix="weatherbot-verify09-py-"))
    junit = junit_dir / "pytest.xml"
    coverage_file = junit_dir / "coverage.sqlite"
    cov_env = {"COVERAGE_FILE": str(coverage_file)}
    outcomes.append(
        run_command(
            "py.pytest",
            "pytest -n auto (offline, engine + policy + context + validate branch coverage >= 90%)",
            [
                "uv",
                "run",
                "pytest",
                "-n",
                "auto",
                f"--junitxml={junit}",
                "--cov=weatherbot.engine",
                "--cov=weatherbot.services.policy",
                "--cov=weatherbot.services.ai.context",
                "--cov=weatherbot.services.ai.validate",
                "--cov-branch",
                "--cov-fail-under=90",
            ],
            env=cov_env,
        )
    )
    for key, label, include in (
        (
            "coverage_policy",
            "coverage report on weatherbot.services.policy (>= 90% branch)",
            "*/services/policy.py",
        ),
        (
            "coverage_ai_context",
            "coverage report on weatherbot.services.ai.context (>= 90% branch)",
            "*/services/ai/context.py",
        ),
        (
            "coverage_ai_validate",
            "coverage report on weatherbot.services.ai.validate (>= 90% branch)",
            "*/services/ai/validate.py",
        ),
    ):
        outcomes.append(
            run_command(
                f"py.{key}",
                label,
                [
                    "uv",
                    "run",
                    "coverage",
                    "report",
                    f"--include={include}",
                    "--fail-under=90",
                ],
                env=cov_env,
            )
        )
    if not (REPO_ROOT / "src/weatherbot/web/static/index.html").is_file():
        outcomes.append(
            run_command(
                "py.build_ui",
                "npm --prefix frontend run build",
                ["npm", "--prefix", FRONTEND, "run", "build"],
            )
        )
    outcomes.append(_fresh_build_and_check_dist(junit_dir))
    return outcomes, parse_junit(junit)


def node_suites(tmp_dir: Path | None = None) -> tuple[list[Outcome], dict[str, Status]]:
    """Run npm ci, audit signatures, api:check, lint, typecheck, Vitest, build, licenses:check."""
    heading("Frontend toolchain and Vitest suites (--node)")
    junit_dir = tmp_dir or Path(tempfile.mkdtemp(prefix="weatherbot-verify09-node-"))
    junit = junit_dir / "vitest.xml"
    commands = (
        ("node_ci", "npm --prefix frontend ci", ["npm", "--prefix", FRONTEND, "ci"]),
        (
            "node_audit_signatures",
            "npm --prefix frontend audit signatures",
            ["npm", "--prefix", FRONTEND, "audit", "signatures"],
        ),
        (
            "node_api_check",
            "npm --prefix frontend run api:check",
            ["npm", "--prefix", FRONTEND, "run", "api:check"],
        ),
        (
            "node_lint",
            "npm --prefix frontend run lint",
            ["npm", "--prefix", FRONTEND, "run", "lint"],
        ),
        (
            "node_typecheck",
            "npm --prefix frontend run typecheck",
            ["npm", "--prefix", FRONTEND, "run", "typecheck"],
        ),
        (
            "node_vitest",
            "npm --prefix frontend run test (with JUnit XML)",
            [
                "npm",
                "--prefix",
                FRONTEND,
                "run",
                "test",
                "--",
                "--reporter=default",
                "--reporter=junit",
                f"--outputFile={junit}",
            ],
        ),
        (
            "node_build",
            "npm --prefix frontend run build",
            ["npm", "--prefix", FRONTEND, "run", "build"],
        ),
        (
            "node_licenses_check",
            "npm --prefix frontend run licenses:check",
            ["npm", "--prefix", FRONTEND, "run", "licenses:check"],
        ),
    )
    outcomes = [run_command(f"node.{key}", label, argv) for key, label, argv in commands]
    return outcomes, parse_junit(junit)


def ui_suite(tmp_dir: Path | None = None) -> tuple[Outcome, dict[str, Status]]:
    """Run Playwright Chromium browser smoke (--ui, default e2e run) with JUnit XML."""
    heading("Playwright Chromium browser smoke (--ui)")
    if not (REPO_ROOT / "src/weatherbot/web/static/index.html").is_file():
        run_command(
            "ui.build",
            "npm --prefix frontend run build",
            ["npm", "--prefix", FRONTEND, "run", "build"],
        )
    junit_dir = tmp_dir or Path(tempfile.mkdtemp(prefix="weatherbot-verify09-ui-"))
    junit = junit_dir / "playwright.xml"
    outcome = run_command(
        "ui.playwright_ui",
        "npm --prefix frontend run e2e (Chromium, list + JUnit)",
        [
            "npm",
            "--prefix",
            FRONTEND,
            "run",
            "e2e",
            "--",
            "--reporter=list,junit",
        ],
        env={"PLAYWRIGHT_JUNIT_OUTPUT_NAME": str(junit)},
    )
    return outcome, parse_junit(junit)


def security_suites() -> list[Outcome]:
    """Run gitleaks, bandit, pip-audit, check_personal_data, npm audit, ESLint, and secret scan."""
    heading("Security and privacy gates (--security)")
    results: list[Outcome] = []
    if shutil.which("gitleaks"):
        results.append(
            run_command(
                "sec.secrets",
                "redacted history scan",
                ["gitleaks", "git", "--no-banner", "--redact", "--verbose"],
            )
        )
    else:
        results.append(
            report(
                Outcome(
                    "sec.secrets",
                    "redacted history scan",
                    "FAIL" if os.environ.get("CI") else "SKIP",
                    "gitleaks not installed",
                )
            )
        )
    commands = (
        ("sast", ["bandit", "-c", "pyproject.toml", "-q", "-r", "src", "scripts"]),
        ("audit", ["python", "scripts/audit_deps.py"]),
    )
    results.extend(
        run_command(f"sec.{name}", name, ["uv", "run", *args]) for name, args in commands
    )
    ci = ["--ci"] if os.environ.get("CI") else []
    results.extend(
        run_command(
            f"sec.{mode[2:]}",
            "personal-data " + mode,
            ["uv", "run", "python", "scripts/check_personal_data.py", mode, *ci],
        )
        for mode in ("--all", "--self-test")
    )
    results.append(
        run_command(
            "sec.npm_audit",
            "npm --prefix frontend audit --audit-level=high --omit=dev",
            ["npm", "--prefix", FRONTEND, "audit", "--audit-level=high", "--omit=dev"],
        )
    )
    results.append(
        run_command(
            "sec.frontend_lint",
            "npm --prefix frontend run lint (--max-warnings 0)",
            ["npm", "--prefix", FRONTEND, "run", "lint"],
        )
    )
    secret_clean = _no_secret_shape_in_phase09_paths()
    results.append(
        report(
            Outcome(
                "sec.secret_shape_scan",
                "no PEM private key, AKIA, ghp_, Anthropic, or ntfy token shape in Phase 9 paths",
                "PASS" if secret_clean else "FAIL",
                "" if secret_clean else "secret shape found",
            )
        )
    )
    return results


# ---------------------------------------------------------------------------
# Public API, GitHub, and Operator Probes (--live and --post)
# ---------------------------------------------------------------------------


def _fetch_public_json(url: str) -> dict[str, object]:
    """Fetch JSON from an allowlisted public PyPI or TestPyPI HTTPS URL."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in TRUSTED_PUBLIC_HOSTS:
        raise ValueError(url)
    req = urllib.request.Request(  # noqa: S310 - scheme and host validated above
        url,
        headers={"Accept": "application/json", "User-Agent": "weatherbot-verifier/2.0.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:  # noqa: S310  # nosec B310
        raw = response.read().decode("utf-8")
    return object_of(json.loads(raw))


def github_api(endpoint: str) -> object:
    """Read GitHub through gh's authentication; never expose its raw error output."""
    result = capture(["gh", "api", f"repos/{REPOSITORY}/{endpoint}"])
    result.check_returncode()
    return json.loads(result.stdout) if result.stdout.strip() else None


def latest_run(workflow: str) -> dict[str, object]:
    """Read the latest main run for a workflow, preserving its commit identity."""
    payload = object_of(github_api(f"actions/workflows/{workflow}/runs?branch=main&per_page=1"))
    runs = array_of(payload["workflow_runs"])
    if not runs:
        raise ValueError
    return object_of(runs[0])


def _github_release_digests(tag: str) -> tuple[bool, dict[str, str]]:
    """Return ``(is_prerelease, {filename: sha256_hex})`` for a GitHub Release tag."""
    rel = object_of(github_api(f"releases/tags/{tag}"))
    digests: dict[str, str] = {}
    for item in array_of(rel.get("assets", [])):
        asset = object_of(item)
        name = str(asset["name"])
        digest = str(asset.get("digest") or "")
        if digest.startswith("sha256:"):
            digests[name] = digest.removeprefix("sha256:")
    return bool(rel.get("prerelease")), digests


def ci_main_pythons_green() -> bool:
    """V1.4: main's latest ci.yml run passed Python 3.13 and 3.15 on Ubuntu and Windows."""
    run = latest_run("ci.yml")
    jobs = object_of(github_api(f"actions/runs/{run['id']}/jobs"))
    conclusions = {
        str(object_of(j)["name"]): object_of(j)["conclusion"] for j in array_of(jobs["jobs"])
    }
    needed = (
        "test (ubuntu-latest)",
        "test (ubuntu-latest, 3.15)",
        "test (windows-latest)",
        "test (windows-latest, 3.15)",
    )
    print(
        f"  ci.yml run {run['id']} ({run['conclusion']}): "
        + ", ".join(f"{name}={conclusions.get(name)}" for name in needed)
    )
    return all(conclusions.get(name) == "success" for name in needed)


def testpypi_candidates_match() -> bool:
    """V5.2: TestPyPI lists rc1 (yanked) and rc2 with digests matching GitHub pre-releases."""
    for version, tag, expect_yanked in (
        ("2.0.0rc1", RC1_TAG, True),
        ("2.0.0rc2", RC2_TAG, False),
    ):
        payload = _fetch_public_json(f"https://test.pypi.org/pypi/weatherbot/{version}/json")
        urls = [object_of(u) for u in array_of(payload.get("urls", []))]
        if len(urls) < EXPECTED_DIST_FILES:
            return False
        prerelease, gh_digests = _github_release_digests(tag)
        if not prerelease:
            return False
        index_digests: dict[str, str] = {}
        for entry in urls:
            filename = str(entry["filename"])
            yanked = bool(entry.get("yanked"))
            if yanked is not expect_yanked:
                print(
                    f"  TestPyPI {version} {filename}: yanked={yanked} (expected {expect_yanked})"
                )
                return False
            index_digests[filename] = str(object_of(entry["digests"])["sha256"])
        for filename, sha in index_digests.items():
            if gh_digests.get(filename) != sha:
                print(f"  TestPyPI {version} {filename}: digest mismatch vs GitHub Release")
                return False
        print(
            f"  TestPyPI {version}: {len(index_digests)} files match GitHub pre-release "
            f"(yanked={expect_yanked})"
        )
    return True


def _release_run_green(tag: str, *, expect_publish_job: str, expect_skipped_job: str) -> bool:
    payload = object_of(github_api("actions/workflows/release.yml/runs?per_page=30"))
    runs = [
        object_of(r)
        for r in array_of(payload.get("workflow_runs", []))
        if object_of(r).get("event") == "push" and object_of(r).get("head_branch") == tag
    ]
    if not runs:
        print(f"  release.yml: no push run found for {tag}")
        return False
    run = runs[0]
    jobs = object_of(github_api(f"actions/runs/{run['id']}/jobs"))
    conclusions = {
        str(object_of(j)["name"]): str(object_of(j)["conclusion"]) for j in array_of(jobs["jobs"])
    }
    smoke_built = [
        n for n, c in conclusions.items() if n.startswith("smoke-built ") and c == "success"
    ]
    smoke_pub = [
        n for n, c in conclusions.items() if n.startswith("smoke-published ") and c == "success"
    ]
    print(
        f"  release.yml {tag} run {run['id']}: conclusion={run['conclusion']}, "
        f"smoke-built={len(smoke_built)}, smoke-published={len(smoke_pub)}, "
        f"{expect_publish_job}={conclusions.get(expect_publish_job)}"
    )
    return (
        run.get("conclusion") == "success"
        and conclusions.get("build") == "success"
        and len(smoke_built) == EXPECTED_SMOKE_COUNT
        and conclusions.get(expect_publish_job) == "success"
        and conclusions.get(expect_skipped_job) == "skipped"
        and len(smoke_pub) == EXPECTED_SMOKE_COUNT
        and conclusions.get("github-release") == "success"
    )


def candidate_release_runs_green() -> bool:
    """V5.3: release runs for v2.0.0rc1 and v2.0.0rc2 passed every job."""
    return _release_run_green(
        RC1_TAG, expect_publish_job="publish-testpypi", expect_skipped_job="publish-pypi"
    ) and _release_run_green(
        RC2_TAG, expect_publish_job="publish-testpypi", expect_skipped_job="publish-pypi"
    )


def testpypi_yank_behavior() -> bool:
    """V6.2: on TestPyPI, ==2.0.0rc1 downloads while --pre <2.0.0rc2 finds no version."""
    with tempfile.TemporaryDirectory(prefix="weatherbot-yank09-") as tmp:
        tmp_path = Path(tmp)
        pinned = capture(
            [
                "uv",
                "run",
                "python",
                "-m",
                "pip",
                "download",
                "--no-deps",
                "--no-cache-dir",
                "--index-url",
                "https://test.pypi.org/simple/",
                "-d",
                str(tmp_path / "pinned"),
                "weatherbot==2.0.0rc1",
            ],
            timeout=120,
        )
        ranged = capture(
            [
                "uv",
                "run",
                "python",
                "-m",
                "pip",
                "download",
                "--no-deps",
                "--no-cache-dir",
                "--pre",
                "--index-url",
                "https://test.pypi.org/simple/",
                "-d",
                str(tmp_path / "ranged"),
                "weatherbot<2.0.0rc2",
            ],
            timeout=120,
        )
        downloaded = list((tmp_path / "pinned").glob("weatherbot-2.0.0rc1*"))
        print(
            f"  TestPyPI yank check: ==2.0.0rc1 exit={pinned.returncode} "
            f"(files={len(downloaded)}), <2.0.0rc2 exit={ranged.returncode}"
        )
        return pinned.returncode == 0 and bool(downloaded) and ranged.returncode != 0


def pypi_release_and_provenance() -> bool:
    """V7.2: PyPI latest is 2.0.0, files match GitHub Release, and each has PEP 740 provenance."""
    payload = _fetch_public_json("https://pypi.org/pypi/weatherbot/json")
    latest = str(object_of(payload["info"]).get("version"))
    if latest != RELEASE_VERSION:
        print(f"  PyPI latest={latest} (expected {RELEASE_VERSION})")
        return False
    files = [
        object_of(item)
        for item in array_of(object_of(payload["releases"]).get(RELEASE_VERSION, []))
    ]
    if len(files) < EXPECTED_DIST_FILES:
        return False
    prerelease, gh_digests = _github_release_digests(RELEASE_TAG)
    if prerelease:
        return False
    for entry in files:
        filename = str(entry["filename"])
        sha = str(object_of(entry["digests"])["sha256"])
        if gh_digests.get(filename) != sha:
            print(f"  PyPI {filename}: digest mismatch vs GitHub Release")
            return False
        prov = _fetch_public_json(
            f"https://pypi.org/integrity/weatherbot/{RELEASE_VERSION}/{filename}/provenance"
        )
        bundles = array_of(prov.get("attestation_bundles", []))
        if not bundles:
            print(f"  PyPI {filename}: empty attestation_bundles")
            return False
    print(
        f"  PyPI latest={latest}: {len(files)} files match GitHub Release with PEP 740 provenance"
    )
    return True


def release_200_run_green() -> bool:
    """V7.3: the v2.0.0 release run passed every job, including four smoke-published entries."""
    return _release_run_green(
        RELEASE_TAG, expect_publish_job="publish-pypi", expect_skipped_job="publish-testpypi"
    )


def live_smoke_workflow_green() -> bool:
    """Latest live-smoke.yml run on main concluded success."""
    run = latest_run("live-smoke.yml")
    print(f"  live-smoke.yml run {run['id']}: conclusion={run['conclusion']}")
    return run.get("conclusion") == "success"


def canary_runs_verified() -> bool:
    """V7.5: canary's latest real run passed and a simulated-failure run failed."""
    payload = object_of(github_api("actions/workflows/install-canary.yml/runs?per_page=30"))
    runs = [object_of(r) for r in array_of(payload.get("workflow_runs", []))]
    real_runs = [r for r in runs if "simulated failure" not in str(r.get("name", "")).lower()]
    sim_runs = [r for r in runs if "simulated failure" in str(r.get("name", "")).lower()]
    if not real_runs or not sim_runs:
        print(f"  install-canary: real_runs={len(real_runs)}, sim_runs={len(sim_runs)}")
        return False
    latest_real = real_runs[0]
    failed_sim = any(r.get("conclusion") == "failure" for r in sim_runs)
    print(
        f"  install-canary: latest real run {latest_real['id']} ({latest_real['conclusion']}), "
        f"simulated_failure_seen={failed_sim}"
    )
    return latest_real.get("conclusion") == "success" and failed_sim


def live_probes() -> list[Outcome]:
    """Run all public registry, release, CI, live-smoke, and canary probes (--live)."""
    heading("Public registry, GitHub Release, and workflow probes (--live)")
    probes: tuple[tuple[str, str, Callable[[], bool]], ...] = (
        (
            "ci_main_pythons_green",
            "main ci.yml passed Python 3.13 and 3.15 on Ubuntu and Windows",
            ci_main_pythons_green,
        ),
        (
            "testpypi_candidates_match",
            "TestPyPI rc1 (yanked) and rc2 match GitHub pre-release digests",
            testpypi_candidates_match,
        ),
        (
            "candidate_release_runs_green",
            "release.yml runs for v2.0.0rc1 and v2.0.0rc2 passed every job",
            candidate_release_runs_green,
        ),
        (
            "testpypi_yank_behavior",
            "TestPyPI yank: ==2.0.0rc1 downloads; --pre <2.0.0rc2 fails",
            testpypi_yank_behavior,
        ),
        (
            "pypi_release_and_provenance",
            "PyPI latest is 2.0.0, digests match GitHub Release, PEP 740 provenance present",
            pypi_release_and_provenance,
        ),
        (
            "release_200_run_green",
            "release.yml run for v2.0.0 passed every job (4 smoke-published)",
            release_200_run_green,
        ),
        (
            "live_smoke_workflow_green",
            "latest live-smoke.yml run on main succeeded",
            live_smoke_workflow_green,
        ),
        (
            "canary_runs_verified",
            "install-canary latest real run passed and a simulated run failed",
            canary_runs_verified,
        ),
    )
    outcomes: list[Outcome] = []
    for key, label, fn in probes:
        print(f"\n--- Live probe: {label} ---", flush=True)
        reason = ""
        try:
            ok = fn()
        except Exception as error:  # noqa: BLE001 - independent probes; never leak raw errors
            ok = False
            reason = type(error).__name__
        outcomes.append(report(Outcome(f"live.{key}", label, "PASS" if ok else "FAIL", reason)))
    return outcomes


def environments_and_ruleset() -> bool:
    """V2.4: testpypi/pypi environments and Protect release tags ruleset match Step 2."""
    envs_payload = object_of(github_api("environments"))
    by_name = {
        str(object_of(e)["name"]): object_of(e)
        for e in array_of(envs_payload.get("environments", []))
    }
    for env_name in ("testpypi", "pypi"):
        if env_name not in by_name:
            print(f"  missing environment {env_name}")
            return False
        env_obj = by_name[env_name]
        rules = [object_of(r) for r in array_of(env_obj.get("protection_rules", []))]
        rev_rule = next((r for r in rules if r.get("type") == "required_reviewers"), None)
        if rev_rule is None or rev_rule.get("prevent_self_review") is not False:
            return False
        reviewers = [
            str(object_of(object_of(item)["reviewer"])["login"])
            for item in array_of(rev_rule.get("reviewers", []))
        ]
        if "nathanramoscfa" not in reviewers:
            return False
        policies_payload = object_of(
            github_api(f"environments/{env_name}/deployment-branch-policies")
        )
        policies = [object_of(p) for p in array_of(policies_payload.get("branch_policies", []))]
        if not any(p.get("type") == "tag" and p.get("name") == "v*" for p in policies):
            return False

    rulesets = [object_of(r) for r in array_of(github_api("rulesets"))]
    tag_rs = next(
        (r for r in rulesets if r.get("target") == "tag" and r.get("enforcement") == "active"),
        None,
    )
    if tag_rs is None:
        return False
    detail = object_of(github_api(f"rulesets/{tag_rs['id']}"))
    includes = [
        str(x)
        for x in array_of(
            object_of(object_of(detail.get("conditions", {})).get("ref_name", {})).get(
                "include", []
            )
        )
    ]
    rule_types = {str(object_of(r).get("type")) for r in array_of(detail.get("rules", []))}
    bypass = array_of(detail.get("bypass_actors", []))
    print(
        f"  environments=testpypi,pypi; ruleset={detail.get('name')!r} "
        f"includes={includes} rules={sorted(rule_types)} bypass={len(bypass)}"
    )
    return (
        "refs/tags/v*" in includes
        and {"deletion", "update", "non_fast_forward"} <= rule_types
        and len(bypass) == 0
    )


def protection_requires_both() -> bool:
    """``main`` requires both ``gate`` and ``phase-verify`` strictly."""
    checks = object_of(object_of(github_api("branches/main/protection"))["required_status_checks"])
    contexts = {str(item) for item in array_of(checks.get("contexts", []))}
    print(f"  branch protection contexts={sorted(contexts)}, strict={checks.get('strict')}")
    return {"gate", "phase-verify"} <= contexts and checks.get("strict") is True


def phase_entries_green(entries: Sequence[str]) -> bool:
    """Check phase-verify entries on main at HEAD or on the current branch's PR."""
    names = {f"phase-verify ({entry})" for entry in entries}
    if git("branch", "--show-current") != "main":
        result = capture(["gh", "pr", "checks", "--json", "name,bucket"])
        if result.returncode == 0 and result.stdout.strip():
            rows = [object_of(row) for row in array_of(json.loads(result.stdout))]
            by_name = {str(row["name"]): str(row["bucket"]) for row in rows}
            if rows:
                return all(by_name.get(name) == "pass" for name in names)
        prior_names = {f"phase-verify ({entry})" for entry in entries[:-1]}
        run = latest_run("phase-verify.yml")
        jobs = object_of(github_api(f"actions/runs/{run['id']}/jobs"))
        conclusions = {
            str(object_of(j)["name"]): object_of(j)["conclusion"] for j in array_of(jobs["jobs"])
        }
        print(
            f"  phase-verify main run {run['id']} (pre-PR branch fallback): "
            + ", ".join(f"{name}={conclusions.get(name)}" for name in sorted(prior_names))
        )
        return run["conclusion"] == "success" and all(
            conclusions.get(name) == "success" for name in prior_names
        )

    run = latest_run("phase-verify.yml")
    jobs = object_of(github_api(f"actions/runs/{run['id']}/jobs"))
    conclusions = {
        str(object_of(j)["name"]): object_of(j)["conclusion"] for j in array_of(jobs["jobs"])
    }
    print(
        f"  phase-verify run {run['id']} at {str(run['head_sha'])[:7]}: "
        + ", ".join(f"{name}={conclusions.get(name)}" for name in sorted(names))
    )
    return (
        run["conclusion"] == "success"
        and run["head_sha"] == git("rev-parse", "HEAD")
        and all(conclusions.get(name) == "success" for name in names)
    )


def verify_phase08_post() -> bool:
    """Phase 8's own ``--post`` exits 0 with all 98 checks passing; only its totals print."""
    started = time.monotonic()
    result = capture(
        ["uv", "run", "python", "scripts/verify_phase08.py", "--post"],
        timeout=NESTED_SWEEP_TIMEOUT_SECONDS,
        env=_operator_secret_env(),
    )
    elapsed = time.monotonic() - started
    totals = dict(
        re.findall(r"^  (passed|failed|skipped|total)\s+(\d+)$", result.stdout, re.MULTILINE)
    )
    for line in result.stdout.splitlines():
        if line.lstrip().startswith(("[FAIL]", "[SKIP]")) or "verify_phase0" in line:
            print(f"    {line}")
    print(
        f"  verify_phase08.py --post: {totals or 'no summary'} in {elapsed:.1f}s; "
        f"exit {result.returncode}"
    )
    return result.returncode == 0 and totals == {
        "passed": EXPECTED_PHASE_08_POST_TOTAL,
        "failed": "0",
        "skipped": "0",
        "total": EXPECTED_PHASE_08_POST_TOTAL,
    }


def _installed_tool_doctor(*, offline: bool = False) -> tuple[int, dict[str, object]]:
    """Run the installed standalone tool's ``weatherbot doctor [--offline] --json``."""
    from weatherbot.services import tasks as tasks_service  # noqa: PLC0415

    queried = tasks_service.query()
    by_name = {t.name: t for t in queried}
    local_bin = Path.home() / ".local" / "bin"
    local_exe = local_bin / ("weatherbot.exe" if sys.platform == "win32" else "weatherbot")
    flags = ["doctor", *(["--offline"] if offline else []), "--json"]
    if local_exe.is_file():
        argv: list[str] = [str(local_exe), *flags]
    elif "serve" in by_name and by_name["serve"].command:
        python_exe = Path(by_name["serve"].command).with_name("python.exe")
        argv = [str(python_exe), "-m", "weatherbot", *flags]
    else:
        raise RuntimeError
    with tempfile.TemporaryDirectory(prefix="weatherbot-installed-doc09-") as tmp:
        result = subprocess.run(  # noqa: S603 - fixed tool path, no shell  # nosec B603
            argv,
            cwd=Path(tmp),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=120,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
    return result.returncode, object_of(json.loads(result.stdout)["data"])


def _fetch_operator_json(path: str) -> dict[str, object]:
    """Read ``http://127.0.0.1:8765{path}`` without environment proxies."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        f"http://127.0.0.1:8765{path}",
        headers={"Accept": "application/json"},
    )
    with opener.open(req, timeout=10) as response:
        raw = response.read().decode("utf-8")
    return object_of(json.loads(raw))


def operator_health_200() -> bool:
    """V7.4: operator /api/health reports 2.0.0, ui.present, corpus, and DB at 0010."""
    health = _fetch_operator_json("/api/health")
    db = object_of(health.get("database", {}))
    ui = object_of(health.get("ui", {}))
    print(
        f"  /api/health: version={health.get('version')}, revision={db.get('revision')}, "
        f"current={db.get('current')}, ui.present={ui.get('present')}, "
        f"corpus={health.get('corpus')}, stale={health.get('stale')}"
    )
    return (
        health.get("version") == RELEASE_VERSION
        and db.get("current") is True
        and descends_from(str(db.get("head", "")), "0010")
        and ui.get("present") is True
        and health.get("corpus") is True
    )


def operator_doctor_web() -> bool:
    """V7.4: operator's installed weatherbot doctor --offline --json passes web and migrations."""
    _, doc_data = _installed_tool_doctor(offline=True)
    checks = {
        str(object_of(c)["name"]): str(object_of(c)["status"])
        for c in array_of(doc_data.get("checks", []))
    }
    print(f"  doctor --offline: web={checks.get('web')}, migrations={checks.get('migrations')}")
    return checks.get("web") == "pass" and checks.get("migrations") == "pass"


def operator_lan_probe() -> bool:
    """V3.4: operator /api/health lan agrees with readiness record; LAN 401 when on."""
    readiness = read(READINESS_DOC)
    expect_lan_on = "**LAN mode on**" in readiness and "**LAN mode off**" not in readiness
    health = _fetch_operator_json("/api/health")
    lan = object_of(health.get("lan", {}))
    enabled = bool(lan.get("enabled"))
    listening = bool(lan.get("listening"))
    print(
        f"  /api/health lan: enabled={enabled} (record expects {expect_lan_on}), "
        f"listening={listening}"
    )
    if enabled != expect_lan_on:
        return False
    if not enabled:
        return not listening
    address = str(lan.get("address") or "").strip()
    if not address or not listening:
        return False
    host = f"[{address}]" if ":" in address else address
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        f"http://{host}:8765/api/health",
        headers={"Accept": "application/json"},
    )
    try:
        with opener.open(req, timeout=10) as response:
            status = int(getattr(response, "status", HTTP_OK))
    except urllib.error.HTTPError as error:
        status = int(error.code)
    print(f"  unauthenticated LAN /api/health status={status} (expected 401)")
    return status == HTTP_UNAUTHORIZED


def fast_budget_probe() -> bool:
    """V8.1: scripts/verify_phase09.py --fast passes all 56 checks in under 30 seconds."""
    started = time.monotonic()
    result = capture(["uv", "run", "python", "scripts/verify_phase09.py", "--fast"], timeout=60)
    elapsed = time.monotonic() - started
    totals = dict(
        re.findall(r"^  (passed|failed|skipped|total)\s+(\d+)$", result.stdout, re.MULTILINE)
    )
    print(f"  verify_phase09.py --fast: {totals or 'no summary'} in {elapsed:.2f}s")
    return (
        result.returncode == 0
        and elapsed < FAST_BUDGET_SECONDS
        and totals
        == {
            "passed": str(EXPECTED_STATIC_CHECKS),
            "failed": "0",
            "skipped": "0",
            "total": str(EXPECTED_STATIC_CHECKS),
        }
    )


# ---------------------------------------------------------------------------
# 32 V1-V8 Post-Implementation Verification Matrix Rows
# ---------------------------------------------------------------------------


V_MATRIX: tuple[VRow, ...] = (
    # V1 — What ships is what CI tests (4 rows)
    VRow(
        "V1.1",
        "V1 — What ships is what CI tests",
        "Static checks 1-7 all PASS",
        ("static_01_07",),
    ),
    VRow(
        "V1.2",
        "V1 — What ships is what CI tests",
        "test_dependency_policy.py: caps, Pythons, 3.15 wheels",
        (
            "ruff_check",
            "ruff_format",
            "pyright",
            "pyright_linux",
            "lint_imports",
            "pytest",
            "coverage_policy",
            "coverage_ai_context",
            "coverage_ai_validate",
            Select("tests.test_dependency_policy"),
        ),
    ),
    VRow(
        "V1.3",
        "V1 — What ships is what CI tests",
        "The toast tests pass on Windows against pywinrt 4",
        (Select("tests.services.test_toast", "tests.services.test_doctor_toast"),),
    ),
    VRow(
        "V1.4",
        "V1 — What ships is what CI tests",
        "main's last ci.yml run passed 3.13 and 3.15, both OSes",
        ("ci_main_pythons_green",),
    ),
    # V2 — The release pipeline (4 rows)
    VRow(
        "V2.1",
        "V2 — The release pipeline",
        "Static checks 8-17 all PASS",
        ("static_08_17",),
    ),
    VRow(
        "V2.2",
        "V2 — The release pipeline",
        "Release-metadata, check-dist, smoke, and workflow tests",
        (
            "set_version_check",
            Select(
                "tests.test_release_metadata",
                "tests.scripts.test_check_dist",
                "tests.scripts.test_release_smoke",
                "tests.test_release_workflow",
            ),
        ),
    ),
    VRow(
        "V2.3",
        "V2 — The release pipeline",
        "A fresh uv build passes check_dist.py",
        ("fresh_build_check_dist",),
    ),
    VRow(
        "V2.4",
        "V2 — The release pipeline",
        "Both environments and the tag ruleset read back as set",
        ("environments_and_ruleset",),
    ),
    # V3 — LAN mode (4 rows)
    VRow(
        "V3.1",
        "V3 — LAN mode",
        "Static checks 18-27 all PASS",
        ("static_18_27",),
    ),
    VRow(
        "V3.2",
        "V3 — LAN mode",
        "The LAN tests: refusals, 401s, cookies, limits, warning",
        (
            Select(
                "tests.services.test_lan",
                "tests.services.test_lan_settings",
                "tests.web.test_lan_guard",
                "tests.web.test_lan_server",
                "tests.cli.test_serve_lan",
            ),
        ),
    ),
    VRow(
        "V3.3",
        "V3 — LAN mode",
        "TokenPrompt.test.tsx, the chip, and notify.ts pass",
        (
            "node_ci",
            "node_audit_signatures",
            "node_api_check",
            "node_lint",
            "node_typecheck",
            "node_vitest",
            "node_build",
            "node_licenses_check",
            "playwright_ui",
            Select(
                "src/lan/TokenPrompt.test.tsx",
                "src/app/AppShell.test.tsx",
                "src/notifications/notify.test.ts",
            ),
        ),
    ),
    VRow(
        "V3.4",
        "V3 — LAN mode",
        "The operator's lan matches the record; LAN 401 when on",
        ("operator_lan_probe",),
    ),
    # V4 — Documentation (4 rows)
    VRow(
        "V4.1",
        "V4 — Documentation",
        "Static checks 28-36 all PASS",
        ("static_28_36",),
    ),
    VRow(
        "V4.2",
        "V4 — Documentation",
        "test_docs.py and the configuration reference's test pass",
        (Select("tests.test_docs", "tests.scripts.test_export_config_reference"),),
    ),
    VRow(
        "V4.3",
        "V4 — Documentation",
        "The reference, ladder, and schema --check runs exit 0",
        (
            "export_config_reference_check",
            "export_ladder_check",
            "export_schemas_check",
            "export_openapi_check",
            "export_api_fixtures_check",
        ),
    ),
    VRow(
        "V4.4",
        "V4 — Documentation",
        "The README at v2.0.0 pins every repository link to it",
        ("static_28",),
    ),
    # V5 — The release candidate (3 rows)
    VRow(
        "V5.1",
        "V5 — The release candidate",
        "Static checks 37-39 all PASS",
        ("static_37_39",),
    ),
    VRow(
        "V5.2",
        "V5 — The release candidate",
        "TestPyPI's rc1 (yanked) and rc2 match their releases' files",
        ("testpypi_candidates_match",),
    ),
    VRow(
        "V5.3",
        "V5 — The release candidate",
        "Both candidates' release runs passed every job",
        ("candidate_release_runs_green",),
    ),
    # V6 — The readiness rehearsals (3 rows)
    VRow(
        "V6.1",
        "V6 — The readiness rehearsals",
        "Static checks 40-43 all PASS",
        ("static_40_43",),
    ),
    VRow(
        "V6.2",
        "V6 — The readiness rehearsals",
        "Yanked rc1: an exact pin resolves; <2.0.0rc2 does not",
        ("testpypi_yank_behavior",),
    ),
    VRow(
        "V6.3",
        "V6 — The readiness rehearsals",
        "The record dates the LAN gate and times the rehearsal",
        ("static_42",),
    ),
    # V7 — 2.0.0 (5 rows)
    VRow(
        "V7.1",
        "V7 — 2.0.0",
        "Static checks 44-50 all PASS",
        ("static_44_50",),
    ),
    VRow(
        "V7.2",
        "V7 — 2.0.0",
        "PyPI's latest is 2.0.0; files match; provenance for each",
        ("pypi_release_and_provenance",),
    ),
    VRow(
        "V7.3",
        "V7 — 2.0.0",
        "The v2.0.0 release run passed, four published smokes",
        ("release_200_run_green", "live_smoke_workflow_green"),
    ),
    VRow(
        "V7.4",
        "V7 — 2.0.0",
        "The operator's health reads 2.0.0; doctor passes",
        ("operator_health_200", "operator_doctor_web"),
    ),
    VRow(
        "V7.5",
        "V7 — 2.0.0",
        "The canary's last real run passed; a simulated one failed",
        ("canary_runs_verified",),
    ),
    # V8 — CI integration + security (5 rows)
    VRow(
        "V8.1",
        "V8 — CI integration + security",
        "verify_phase09.py --fast exits 0 in phase-verify (09)",
        (
            "verify_phase09_fast_budget",
            "phase_verify_ci",
            Select("tests.test_phase09_verification"),
        ),
    ),
    VRow(
        "V8.2",
        "V8 — CI integration + security",
        "phase-verify.yml matrix includes '09'",
        ("static_54", "protection_requires_both"),
    ),
    VRow(
        "V8.3",
        "V8 — CI integration + security",
        "All 56 static checks in verify_phase09.py pass",
        ("static_01_56",),
    ),
    VRow(
        "V8.4",
        "V8 — CI integration + security",
        "--security exits 0 (secret scan, SAST, dependency audit)",
        (
            "gitleaks",
            "bandit",
            "audit_deps",
            "personal_data_all",
            "personal_data_self_test",
            "npm_audit",
            "frontend_lint",
            "secret_shape_scan",
        ),
    ),
    VRow(
        "V8.5",
        "V8 — CI integration + security",
        "Nested verify_phase08.py --post reports 98, none failed",
        ("verify_phase08_post",),
    ),
)


def evaluate_evidence(item: Evidence, suite: Suite) -> tuple[Status, str]:
    """Judge one piece of evidence in ``suite``; skipped or missing evidence never passes."""
    if isinstance(item, str):
        status = suite.commands.get(item)
        if status is None:
            return "FAIL", f"missing command {item}"
        return status, "" if status == "PASS" else f"{item} {status}"
    matched: dict[str, Status] = {}
    for prefix in item.prefixes:
        prefix_matches: dict[str, Status] = {
            name: outcome
            for name, outcome in suite.tests.items()
            if name == prefix or name.startswith(prefix + ".")
        }
        if not prefix_matches:
            return "FAIL", f"no tests matched {prefix}"
        matched.update(prefix_matches)
    failed = [name for name, outcome in matched.items() if outcome == "FAIL"]
    if failed:
        return "FAIL", f"{len(failed)} failed in {','.join(item.prefixes)}"
    skipped = [name for name, outcome in matched.items() if outcome == "SKIP"]
    if skipped:
        return "SKIP", f"{len(skipped)} skipped in {','.join(item.prefixes)}"
    return "PASS", f"{len(matched)} tests"


def post_matrix(suite: Suite) -> list[Outcome]:
    """Evaluate all 32 rows of the V1-V8 post-implementation verification matrix."""
    outcomes: list[Outcome] = []
    current_section = ""
    for row in V_MATRIX:
        if row.section != current_section:
            current_section = row.section
            heading(current_section)
        row_status: Status = "PASS"
        details: list[str] = []
        for item in row.evidence:
            st, det = evaluate_evidence(item, suite)
            if st == "FAIL":
                row_status = "FAIL"
            elif st == "SKIP" and row_status == "PASS":
                row_status = "SKIP"
            if det:
                details.append(det)
        outcomes.append(
            report(Outcome(row.item_id, row.description, row_status, "; ".join(details)))
        )
    return outcomes


def _record_static_slices(statics: Sequence[Outcome], suite: Suite) -> None:
    """Populate static-check range keys in ``suite.commands`` from ``statics``."""
    ranges = (
        ("static_01_07", 1, 7),
        ("static_08_17", 8, 17),
        ("static_18_27", 18, 27),
        ("static_28_36", 28, 36),
        ("static_28", 28, 28),
        ("static_37_39", 37, 39),
        ("static_40_43", 40, 43),
        ("static_42", 42, 42),
        ("static_44_50", 44, 50),
        ("static_54", 54, 54),
        ("static_01_56", 1, 56),
    )
    for key, start, end in ranges:
        slice_outcomes = statics[start - 1 : end]
        suite.commands[key] = (
            "PASS"
            if len(slice_outcomes) == (end - start + 1)
            and all(item.status == "PASS" for item in slice_outcomes)
            else "FAIL"
        )


def run_probe(name: str, label: str, fn: Callable[[], bool], suite: Suite) -> None:
    """Run one post-verification probe and record its status in ``suite.commands``."""
    print(f"\n--- Probe: {label} ---", flush=True)
    try:
        ok = fn()
    except Exception as error:  # noqa: BLE001 - probe failure recorded as FAIL
        print(f"  probe error: {type(error).__name__}", flush=True)
        ok = False
    suite.commands[name] = "PASS" if ok else "FAIL"


def run_post() -> list[Outcome]:
    """Run static checks, all suites, probes, and evaluate the 32-row V1-V8 matrix."""
    print(
        "Notice: --post builds distributions into a temporary directory, runs offline Python, "
        "frontend, and headless Chromium Playwright suites, queries public PyPI, TestPyPI, and "
        "GitHub APIs, runs verify_phase08.py --post (98 checks, nesting Phases 7 to 1 including "
        "desktop toast/Task Scheduler tests, simulate_advisory.py, and Phase 6's ~$0.40 live AI "
        "eval in a temporary directory, with operator secrets passed only to that child process), "
        "and reads the operator's running service only through GET /api/health and "
        "doctor --offline --json.",
        flush=True,
    )
    static_outcomes = run_static_checks()
    suite = Suite()
    _record_static_slices(static_outcomes, suite)

    with tempfile.TemporaryDirectory(prefix="weatherbot-post09-") as tmp:
        tmp_path = Path(tmp)
        node_outcomes, node_tests = node_suites(tmp_path)
        for out in node_outcomes:
            suite.commands[out.item_id.removeprefix("node.")] = out.status
        suite.tests.update(node_tests)

        py_outcomes, py_tests = py_suites(tmp_path)
        for out in py_outcomes:
            suite.commands[out.item_id.removeprefix("py.")] = out.status
        suite.tests.update(py_tests)

        ui_out, ui_tests = ui_suite(tmp_path)
        suite.commands["playwright_ui"] = ui_out.status
        suite.tests.update(ui_tests)

    for out in live_probes():
        suite.commands[out.item_id.removeprefix("live.")] = out.status

    sec_outcomes = security_suites()
    sec_map = {
        "sec.secrets": "gitleaks",
        "sec.sast": "bandit",
        "sec.audit": "audit_deps",
        "sec.all": "personal_data_all",
        "sec.self-test": "personal_data_self_test",
        "sec.npm_audit": "npm_audit",
        "sec.frontend_lint": "frontend_lint",
        "sec.secret_shape_scan": "secret_shape_scan",
    }
    for out in sec_outcomes:
        if out.item_id in sec_map:
            suite.commands[sec_map[out.item_id]] = out.status

    heading("Post-implementation probes")
    run_probe(
        "environments_and_ruleset",
        "testpypi and pypi environments and Protect release tags ruleset",
        environments_and_ruleset,
        suite,
    )
    run_probe(
        "protection_requires_both",
        "main branch protection requires gate and phase-verify",
        protection_requires_both,
        suite,
    )
    run_probe(
        "phase_verify_ci",
        "phase-verify (01) through (09) CI checks",
        lambda: phase_entries_green(EXPECTED_PHASE_MATRIX_PREFIX),
        suite,
    )
    run_probe(
        "operator_health_200",
        "operator /api/health reports 2.0.0, ui.present, corpus, and DB at 0010",
        operator_health_200,
        suite,
    )
    run_probe(
        "operator_doctor_web",
        "operator doctor --offline --json passes web and migrations",
        operator_doctor_web,
        suite,
    )
    run_probe(
        "operator_lan_probe",
        "operator /api/health lan agrees with readiness record (and 401 when on)",
        operator_lan_probe,
        suite,
    )
    run_probe(
        "verify_phase09_fast_budget",
        "scripts/verify_phase09.py --fast (< 30 s)",
        fast_budget_probe,
        suite,
    )
    run_probe(
        "verify_phase08_post",
        "verify_phase08.py --post (98 checks)",
        verify_phase08_post,
        suite,
    )

    return [*static_outcomes, *post_matrix(suite)]


def summarize(outcomes: Sequence[Outcome]) -> int:
    """Print the final pass/fail/skip summary and return the process exit code."""
    passed = sum(1 for item in outcomes if item.status == "PASS")
    failed = sum(1 for item in outcomes if item.status == "FAIL")
    skipped = sum(1 for item in outcomes if item.status == "SKIP")
    heading("Summary")
    print(f"  passed   {passed}")
    print(f"  failed   {failed}")
    print(f"  skipped  {skipped}")
    print(f"  total    {len(outcomes)}", flush=True)
    return 0 if failed == 0 and skipped == 0 else 1


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments, enforcing mutually exclusive mode selection."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fast", action="store_true", help="Run the 56 static checks only.")
    group.add_argument(
        "--py", action="store_true", help="Run static checks and Python quality/test/dist suites."
    )
    group.add_argument(
        "--node", action="store_true", help="Run static checks and frontend/Vitest suites."
    )
    group.add_argument(
        "--ui", action="store_true", help="Run static checks and Playwright browser smoke."
    )
    group.add_argument(
        "--live",
        action="store_true",
        help="Run static checks and public PyPI/TestPyPI/GitHub release readbacks.",
    )
    group.add_argument(
        "--security", action="store_true", help="Run static checks and security/privacy gates."
    )
    group.add_argument(
        "--all",
        action="store_true",
        help="Run --py, --node, --ui, --live, and --security (all except --post).",
    )
    group.add_argument(
        "--post", action="store_true", help="Run the full 88-check Phase 9 verification."
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for Phase 9 verification."""
    args = parse_args(argv)
    if args.post:
        return summarize(run_post())
    default_mode = not any(
        (
            args.fast,
            args.py,
            args.node,
            args.ui,
            args.live,
            args.security,
            args.all,
            args.post,
        )
    )
    outcomes = run_static_checks()
    if args.py or args.all or default_mode:
        py_outcomes, _ = py_suites()
        outcomes.extend(py_outcomes)
    if args.node or args.all:
        node_outcomes, _ = node_suites()
        outcomes.extend(node_outcomes)
    if args.ui or args.all:
        ui_outcome, _ = ui_suite()
        outcomes.append(ui_outcome)
    if args.live or args.all:
        outcomes.extend(live_probes())
    if args.security or args.all:
        outcomes.extend(security_suites())
    return summarize(outcomes)


if __name__ == "__main__":
    raise SystemExit(main())
