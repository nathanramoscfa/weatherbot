# tests/test_docs.py
"""Keep installed-user documentation aligned with the CLI, settings, and release."""

import json
import posixpath
from collections.abc import Iterable, Iterator
from pathlib import Path, PurePosixPath
from struct import unpack
from typing import cast
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from markdown_it.token import Token
from typer.core import TyperGroup
from typer.main import get_command

from check_personal_data import tracked_files
from export_config_reference import ENVIRONMENT_ONLY
from set_version import expected_readme_ref
from verify_phase08 import markdown_section
from weatherbot import __version__
from weatherbot.cli import app
from weatherbot.services.config import ENVIRONMENT_OVERRIDES, Settings
from weatherbot.services.settings_file import EDITABLE

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/nathanramoscfa/weatherbot"
SCREENSHOTS = ("dashboard", "dashboard-dark", "map", "replay", "storms", "settings")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SINGLE_SCREENSHOT_LIMIT = 300_000
TOTAL_SCREENSHOT_LIMIT = 2_000_000
MARKDOWN = MarkdownIt("commonmark").enable("table")


def _markdown(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _destinations(tokens: Iterable[Token]) -> Iterator[str]:
    for token in tokens:
        if token.type == "link_open" and isinstance(href := token.attrGet("href"), str):
            yield href
        if token.type == "image" and isinstance(src := token.attrGet("src"), str):
            yield src
        if token.children:
            yield from _destinations(token.children)


def test_readme_has_no_relative_links_and_pins_repository_links() -> None:
    ref = expected_readme_ref(__version__)
    files = set(tracked_files(ROOT))
    legacy = f"{REPOSITORY}/tree/v1.0.0"
    pinned = (f"{REPOSITORY}/blob/{ref}/", f"{REPOSITORY}/raw/{ref}/")
    repository = urlsplit(REPOSITORY)
    links = list(_destinations(MARKDOWN.parse(_markdown("README.md"))))
    assert legacy in links
    assert f"{pinned[1]}docs/images/dashboard.png" in links
    for link in links:
        parsed = urlsplit(link)
        assert parsed.scheme, link
        if parsed.hostname not in {repository.hostname, "raw.githubusercontent.com"}:
            continue
        if link == legacy or not (
            parsed.path == repository.path or parsed.path.startswith(f"{repository.path}/")
        ):
            continue
        assert link.startswith(pinned), link
        path = unquote(parsed.path.split("/", 5)[-1])
        assert path in files, link


def test_readme_keeps_its_pinned_needles() -> None:
    readme = _markdown("README.md")
    commands = markdown_section(readme, "## Commands")
    for needle in (
        "weatherbot status",
        "weatherbot replay",
        "weatherbot locations evacuation",
        "weatherbot brief",
        "weatherbot ask",
        "weatherbot prune",
        "weatherbot report",
        "--place",
    ):
        assert needle in commands
    for needle in ("### The dashboard", "DISCLAIMER.md", "v1.0.0"):
        assert needle in readme
    assert "global coverage" not in readme.lower()


def test_every_relative_markdown_link_resolves() -> None:
    files = set(tracked_files(ROOT))
    directories = {parent.as_posix() for file in files for parent in PurePosixPath(file).parents}
    missing: list[str] = []
    for file in sorted(files):
        if not file.endswith(".md") or file.startswith("planning/"):
            continue
        for link in _destinations(MARKDOWN.parse(_markdown(file))):
            parsed = urlsplit(link)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            target = posixpath.normpath(
                posixpath.join(posixpath.dirname(file), unquote(parsed.path))
            )
            if target not in files and target not in directories:
                missing.append(f"{file}: {link}")
    assert not missing, "\n".join(missing)


def _command_paths(group: TyperGroup, prefix: str = "weatherbot") -> Iterator[str]:
    for name, command in group.commands.items():
        path = f"{prefix} {name}"
        yield path
        if isinstance(command, TyperGroup):
            yield from _command_paths(command, path)


def test_guide_names_every_command() -> None:
    guide = _markdown("docs/GUIDE.md")
    commands = markdown_section(guide, "## Commands")
    app_command = get_command(app)
    assert isinstance(app_command, TyperGroup)
    for command in _command_paths(app_command):
        assert f"| `{command}` |" in commands, command
    assert "CONFIGURATION.md" in _destinations(MARKDOWN.parse(guide))


def test_configuration_reference_names_every_setting_and_variable() -> None:
    reference = _markdown("docs/CONFIGURATION.md")
    settings = cast("dict[str, dict[str, object]]", Settings().model_dump(mode="json"))
    keys: set[tuple[str, str]] = set()
    for table, values in settings.items():
        section = markdown_section(reference, f"## `[{table}]`")
        for key, default in values.items():
            keys.add((table, key))
            row = next(line for line in section.splitlines() if line.startswith(f"| `{key}` |"))
            variable = ENVIRONMENT_OVERRIDES[table, key]
            timing = EDITABLE.get((table, key))
            editor = f"Yes, {timing.replace('_', ' ')}" if timing else "No"
            assert f"| `{json.dumps(default)}` |" in row
            assert f"| `{variable}` | {editor} |" in row
    assert keys == ENVIRONMENT_OVERRIDES.keys()
    assert EDITABLE.keys() <= keys
    environment = markdown_section(reference, "## Environment-only variables")
    for variable in ENVIRONMENT_ONLY:
        assert f"| `{variable}` |" in environment


def test_screenshots_are_tracked_pngs_within_budget() -> None:
    files = set(tracked_files(ROOT))
    guide = _markdown("docs/GUIDE.md")
    total = 0
    for name in SCREENSHOTS:
        relative = f"docs/images/{name}.png"
        assert relative in files
        _, link, caption = guide.partition(f"](images/{name}.png)\n\n")
        assert link
        assert caption.startswith("*Demonstration")
        raw = (ROOT / relative).read_bytes()
        assert raw.startswith(PNG_SIGNATURE)
        assert raw[12:16] == b"IHDR"
        assert unpack(">II", raw[16:24]) == (1280, 800)
        assert len(raw) <= SINGLE_SCREENSHOT_LIMIT, relative
        total += len(raw)
    assert total <= TOTAL_SCREENSHOT_LIMIT
