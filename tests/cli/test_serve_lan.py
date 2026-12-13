# tests/cli/test_serve_lan.py
"""The serve command keeps monitoring on loopback after a LAN refusal."""

import logging
import socket
from dataclasses import replace
from http import HTTPStatus

import httpx
import pytest
from cli_support import quiet_fetcher, recorded_services, run, runtime
from source_support import NOW

from weatherbot.services.config import AppPaths
from weatherbot.services.lan import TOKEN_VARIABLE
from weatherbot.web import server as server_module


@pytest.mark.parametrize(
    ("address_kind", "token_kind", "reason"),
    [
        ("valid", "missing", "unset"),
        ("valid", "short", "at least"),
        ("valid", "whitespace", "whitespace"),
        ("", "valid", "required"),
        ("localhost", "valid", "specific private"),
        ("127.0.0.1", "valid", "specific private"),
        ("::", "valid", "specific private"),
        ("224.0.0.1", "valid", "specific private"),
        ("fe80::1", "valid", "specific private"),
        ("8.8.8.8", "valid", "specific private"),
        ("valid", "valid", None),
    ],
)
def test_serve_reports_lan_problem_or_warns_at_start(  # noqa: PLR0913 - cases and fixtures
    *,
    address_kind: str,
    token_kind: str,
    reason: str | None,
    lan_address: str,
    lan_credential: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    original = server_module._create_bound_socket  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
    attempted: list[tuple[str, int]] = []
    opened: list[str] = []
    health_checks: list[httpx.Response] = []

    def factory(host: str, port: int) -> socket.socket:
        attempted.append((host, port))
        if host == lan_address:
            message = "LAN bind intentionally refused"
            raise OSError(message)
        return original(host, port)

    async def query_then_stop(_seconds: float) -> None:
        async with httpx.AsyncClient(trust_env=False, timeout=2) as client:
            health_checks.append(await client.get(f"{opened[0]}/api/health"))
        raise KeyboardInterrupt

    monkeypatch.setattr(server_module, "_create_bound_socket", factory)
    address = lan_address if address_kind == "valid" else address_kind
    paths = AppPaths.resolve()
    paths.config_dir.mkdir(exist_ok=True)
    paths.settings_path.write_text(
        f'[web]\nlan = true\nlan_address = "{address}"\n', encoding="utf-8"
    )
    base = runtime(now=NOW)
    environ = {
        "WEATHERBOT_CONFIG_DIR": str(paths.config_dir),
        "WEATHERBOT_DATA_DIR": str(paths.data_dir),
        "WEATHERBOT_WEB_PORT": "0",
        "WEATHERBOT_NOTIFICATIONS_TOAST": "false",
        "WEATHERBOT_AI_ENABLED": "false",
    }
    token = {
        "missing": "",
        "short": lan_credential[:-1],
        "whitespace": lan_credential + " ",
        "valid": lan_credential,
    }[token_kind]
    if token:
        environ[TOKEN_VARIABLE] = token
    rt = replace(
        base,
        environ=environ,
        make_fetcher=quiet_fetcher,
        open_browser=opened.append,
        sleep=query_then_stop,
        terminal=False,
    )
    with recorded_services() as router:
        router.route(host="127.0.0.1").pass_through()
        result = run(["serve", "--open"], rt)
    assert result.exit_code == 0, result.stderr
    assert len(opened) == len(health_checks) == 1
    assert health_checks[0].status_code == HTTPStatus.OK
    health = health_checks[0].json()["lan"]
    assert health["enabled"] is True
    assert health["listening"] is False
    assert attempted[0] == ("127.0.0.1", 0)
    if reason is not None:
        assert len(attempted) == 1
        assert any(
            reason in record.getMessage() and record.levelno == logging.ERROR
            for record in caplog.records
        )
        assert any(reason in problem for problem in health["problems"])
    else:
        assert attempted[1][0] == lan_address
        assert attempted[2:] == []
        assert attempted[1][1] > 0
        log_text = paths.log_file_path.read_text(encoding="utf-8")
        assert lan_address not in log_text
        assert lan_address not in result.stderr
        for phrase in ("unencrypted HTTP", "prune history", "trusted home", "WEATHERBOT_WEB_LAN"):
            assert phrase in result.stderr
            assert phrase in log_text
            assert any(
                phrase in record.getMessage() and record.levelno == logging.WARNING
                for record in caplog.records
            )
    if token:
        assert (
            token.strip() not in result.stdout + result.stderr + caplog.text + health_checks[0].text
        )
