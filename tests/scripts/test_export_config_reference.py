# tests/scripts/test_export_config_reference.py
"""The configuration reference is generated and check mode never writes it."""

from __future__ import annotations

from typing import TYPE_CHECKING

import export_config_reference as reference

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_check_passes_for_the_committed_reference() -> None:
    assert reference.main(["--check"]) == 0


def test_check_fails_without_rewriting_a_stale_reference(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "CONFIGURATION.md"
    monkeypatch.setattr(reference, "REFERENCE", output)

    assert reference.main([]) == 0
    assert reference.main(["--check"]) == 0
    stale = output.read_bytes() + b"stale\n"
    output.write_bytes(stale)

    assert reference.main(["--check"]) == 1
    assert output.read_bytes() == stale
