# tests/services/test_lan.py
"""Token, session, and limit behavior with synthetic credentials and clocks."""

from dataclasses import dataclass
from ipaddress import IPv4Network, IPv6Network

import pytest

from weatherbot.services.config import WebSettings
from weatherbot.services.lan import (
    FAILURE_WINDOW_S,
    GLOBAL_FAILURE_LIMIT,
    MIN_TOKEN_LENGTH,
    PEER_FAILURE_LIMIT,
    PEER_LIMIT,
    RATE_CAPACITY,
    RATE_REFILL_PER_S,
    SESSION_MAX_AGE,
    TOKEN_VARIABLE,
    FailureLimiter,
    LanConfigError,
    RateLimiter,
    SessionSigner,
    lan_problems,
    lan_token,
)
from weatherbot.services.logs import SecretFilter, redact_secrets


@dataclass
class Clock:
    """An explicitly advanced test clock."""

    now: float = 1_000

    def __call__(self) -> float:
        """Return the simulated time."""
        return self.now


@pytest.mark.parametrize(
    ("suffix", "reason"), [(None, "unset"), ("", "at least"), (" ", "whitespace")]
)
def test_token_refusals(suffix: str | None, reason: str, lan_address: str) -> None:
    env = {} if suffix is None else {TOKEN_VARIABLE: "x" * (MIN_TOKEN_LENGTH - 1) + suffix}
    with pytest.raises(LanConfigError, match=reason) as error:
        lan_token(env)
    assert lan_problems(WebSettings(), env) == ()
    assert lan_problems(WebSettings(lan=True, lan_address=lan_address), env) == (str(error.value),)
    if suffix is not None:
        assert env[TOKEN_VARIABLE] not in str(error.value)


def test_session_expiry_tamper_and_rotation(lan_address: str, lan_credential: str) -> None:
    env = {TOKEN_VARIABLE: lan_credential}
    assert lan_token(env) == lan_credential
    assert not lan_problems(WebSettings(lan=True, lan_address=lan_address), env)
    clock = Clock()
    signer = SessionSigner(lan_credential, clock)
    session = signer.issue()
    assert session != signer.issue()
    assert signer.verify(session)
    assert not signer.verify("malformed")
    assert not signer.verify(session[:-1] + ("a" if session[-1] != "a" else "b"))
    assert not SessionSigner(lan_credential + "x", clock).verify(session)
    clock.now += SESSION_MAX_AGE
    assert not signer.verify(session)


def test_auth_failure_windows_and_retry_after(lan_address: str) -> None:
    clock = Clock()
    limiter = FailureLimiter(clock)
    for _ in range(PEER_FAILURE_LIMIT):
        assert limiter.retry_after(lan_address) == 0
        assert limiter.record(lan_address) == 0
    assert limiter.retry_after(lan_address) == FAILURE_WINDOW_S
    clock.now += FAILURE_WINDOW_S - 0.75
    assert limiter.retry_after(lan_address) == 1
    clock.now += 0.75
    assert limiter.retry_after(lan_address) == 0

    peers = IPv4Network("192.0.2.0/24")
    for index in range(GLOBAL_FAILURE_LIMIT):
        assert limiter.record(str(peers[index])) == (
            FAILURE_WINDOW_S if index == GLOBAL_FAILURE_LIMIT - 1 else 0
        )
    assert limiter.retry_after(str(peers[-1])) == FAILURE_WINDOW_S


def test_token_bucket_refills_and_evicts_the_least_recent_peer() -> None:
    clock = Clock()
    limiter = RateLimiter(clock)
    peers = IPv6Network("2001:db8::/32")
    for _ in range(RATE_CAPACITY):
        assert limiter.take(str(peers[0])) == 0
        assert limiter.take(str(peers[1])) == 0
    assert limiter.take(str(peers[0])) == 1
    clock.now += 1 / RATE_REFILL_PER_S
    assert limiter.take(str(peers[1])) == 0
    assert limiter.take(str(peers[0])) == 0
    for index in range(2, PEER_LIMIT + 1):
        assert limiter.take(str(peers[index])) == 0
    assert limiter.take(str(peers[0])) == 1
    assert limiter.take(str(peers[1])) == 0


def test_failure_limiter_evicts_at_capacity() -> None:
    clock = Clock()
    limiter = FailureLimiter(clock)
    peers = IPv6Network("2001:db8::/32")
    for index in range(PEER_LIMIT + 1):
        assert limiter.record(str(peers[index])) == 0
        clock.now += FAILURE_WINDOW_S
    remembered = limiter._peers  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
    assert len(remembered) == PEER_LIMIT
    assert str(peers[0]) not in remembered


def test_token_logging_redacts_assignment_and_value(
    lan_credential: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import logging  # noqa: PLC0415

    monkeypatch.setenv(TOKEN_VARIABLE, lan_credential)
    record = logging.LogRecord("lan", logging.WARNING, "", 0, "value %s", (lan_credential,), None)
    assert SecretFilter().filter(record)
    assert lan_credential not in record.getMessage()
    assert lan_credential not in redact_secrets(f"{TOKEN_VARIABLE}={lan_credential}")
