# tests/services/test_lan_settings.py
"""Validation and safe runtime recovery for LAN settings."""

from ipaddress import IPv6Network

import pytest
from pydantic import ValidationError

from weatherbot.services.config import ConfigError, WebSettings, validate_settings_document
from weatherbot.services.lan import TOKEN_VARIABLE, lan_problems
from weatherbot.services.settings_file import EDITABLE


@pytest.mark.parametrize(
    "value",
    [
        "",
        "localhost",
        "127.0.0.1",
        "::1",
        "0.0.0.0",  # noqa: S104 - a wildcard must be rejected
        "::",
        "224.0.0.1",
        "169.254.1.2",
        "fe80::1",
        "8.8.8.8",
        "::ffff:127.0.0.1",
    ],
)
def test_invalid_address_refuses_lan_but_preserves_other_runtime_settings(value: str) -> None:
    port = 9000
    document: dict[str, object] = {
        "web": {"lan": True, "lan_address": value, "port": port},
        "ai": {"enabled": False},
    }
    with pytest.raises(ConfigError, match="lan_address"):
        validate_settings_document(document, {})
    settings = validate_settings_document(document, {}, tolerate_lan_errors=True)
    assert settings.web.lan
    assert settings.web.lan_address == ""
    assert settings.web.port == port
    assert not settings.ai.enabled
    problems = lan_problems(settings.web, {})
    address_problem, token_problem = problems
    assert "lan_address" in address_problem
    assert TOKEN_VARIABLE in token_problem
    if value:
        assert value not in address_problem


@pytest.mark.parametrize("host", ["*", "home:8765", "-home", "home..test", "Home", "bad host"])
def test_invalid_host_is_rejected(host: str) -> None:
    with pytest.raises(ValidationError, match="lan_hosts"):
        WebSettings(lan_hosts=[host])


def test_lan_overrides_canonicalize_and_split_hosts(lan_address: str) -> None:
    ipv6 = IPv6Network("2001:db8::/32")[20]
    settings = validate_settings_document(
        {"web": {"lan": True}},
        {
            "WEATHERBOT_WEB_LAN": "true",
            "WEATHERBOT_WEB_LAN_ADDRESS": ipv6.exploded,
            "WEATHERBOT_WEB_LAN_HOSTS": f"weather.home, {lan_address}, {ipv6.exploded}",
        },
    )
    assert settings.web.lan is True
    assert settings.web.lan_address == ipv6.compressed
    assert settings.web.lan_hosts == ["weather.home", lan_address, ipv6.compressed]
    assert all(table != "web" for table, _ in EDITABLE)


def test_recovery_does_not_relax_loopback_validation() -> None:
    with pytest.raises(ConfigError, match=r"\[web\] host"):
        validate_settings_document(
            {"web": {"host": "outside.test", "lan": True}}, {}, tolerate_lan_errors=True
        )
