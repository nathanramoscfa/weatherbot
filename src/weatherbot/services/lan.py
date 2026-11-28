# src/weatherbot/services/lan.py
"""Environment-only LAN credentials, signed sessions, and bounded peer limits."""

import base64
import hashlib
import hmac
import os
import re
import secrets
from collections import OrderedDict, deque
from collections.abc import Callable, Mapping
from math import ceil
from time import monotonic, time
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from weatherbot.services.config import WebSettings

TOKEN_VARIABLE: Final = "WEATHERBOT_WEB_TOKEN"  # noqa: S105 - environment variable name
MIN_TOKEN_LENGTH: Final = 32
SESSION_COOKIE: Final = "weatherbot_session"
SESSION_MAX_AGE: Final = 30 * 24 * 60 * 60
LAN_CONNECTION_LIMIT: Final = 16
PEER_LIMIT: Final = 1024
FAILURE_WINDOW_S: Final = 300
PEER_FAILURE_LIMIT: Final = 5
GLOBAL_FAILURE_LIMIT: Final = 30
RATE_CAPACITY: Final = 96
RATE_REFILL_PER_S: Final = 4
_SESSION_SHAPE: Final = re.compile(r"([0-9]{1,20})\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}")


class LanConfigError(ValueError):
    """A startup refusal whose message carries no credential or configuration value."""


def lan_token(environ: Mapping[str, str] | None = None) -> str:
    """Read and check the process credential."""
    env = os.environ if environ is None else environ
    value = env.get(TOKEN_VARIABLE, "")
    if not value:
        message = f"{TOKEN_VARIABLE} is unset"
        raise LanConfigError(message)
    if any(character.isspace() for character in value):
        message = f"{TOKEN_VARIABLE} must not contain whitespace"
        raise LanConfigError(message)
    if len(value) < MIN_TOKEN_LENGTH:
        message = f"{TOKEN_VARIABLE} must have at least {MIN_TOKEN_LENGTH} characters"
        raise LanConfigError(message)
    return value


def lan_problems(web: "WebSettings", environ: Mapping[str, str] | None = None) -> tuple[str, ...]:
    """List every configuration refusal for this LAN listener."""
    problems = web.lan_config_problems
    if web.lan:
        try:
            lan_token(environ)
        except LanConfigError as error:
            problems += (str(error),)
    return problems


def _token_bytes(token: str) -> bytes:
    return token.encode("utf-8", errors="surrogatepass")


class SessionSigner:
    """Issue and verify expiring, token-keyed cookies without storing sessions."""

    def __init__(self, token: str, clock: Callable[[], float] = time) -> None:
        """Derive a signing key specific to Weatherbot LAN sessions."""
        self._key = hmac.digest(_token_bytes(token), b"weatherbot LAN session v1", "sha256")
        self._clock = clock

    def _signature(self, payload: str) -> bytes:
        mac = hmac.digest(self._key, payload.encode("ascii"), "sha256")
        return base64.urlsafe_b64encode(mac).rstrip(b"=")

    def issue(self) -> str:
        """Create a 30-day session value with an independent random nonce."""
        payload = f"{int(self._clock()) + SESSION_MAX_AGE}.{secrets.token_urlsafe(16)}"
        return f"{payload}.{self._signature(payload).decode('ascii')}"

    def verify(self, value: str) -> bool:
        """Validate the shape, expiry, and signature of a session."""
        match = _SESSION_SHAPE.fullmatch(value)
        if match is None or int(match[1]) <= self._clock():
            return False
        payload, _, signature = value.rpartition(".")
        return hmac.compare_digest(self._signature(payload), signature.encode("ascii"))


def _remember[T](peers: OrderedDict[str, T], peer: str, value: T) -> None:
    peers[peer] = value
    peers.move_to_end(peer)
    if len(peers) > PEER_LIMIT:
        peers.popitem(last=False)


def _expire(failures: deque[float], now: float) -> None:
    while failures and failures[0] <= now - FAILURE_WINDOW_S:
        failures.popleft()


class FailureLimiter:
    """Limit failed credentials within rolling, monotonic five-minute windows."""

    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        """Initialize empty per-peer and global windows."""
        self._clock = clock
        self._peers: OrderedDict[str, deque[float]] = OrderedDict()
        self._global: deque[float] = deque(maxlen=GLOBAL_FAILURE_LIMIT)

    def retry_after(self, peer: str) -> int:
        """Return the whole seconds until this peer may try another credential."""
        now = self._clock()
        _expire(self._global, now)
        failures = self._peers.get(peer)
        peer_wait = 0.0
        if failures is not None:
            self._peers.move_to_end(peer)
            _expire(failures, now)
            if len(failures) >= PEER_FAILURE_LIMIT:
                peer_wait = failures[0] + FAILURE_WINDOW_S - now
        global_wait = (
            self._global[0] + FAILURE_WINDOW_S - now
            if len(self._global) >= GLOBAL_FAILURE_LIMIT
            else 0.0
        )
        return ceil(max(peer_wait, global_wait))

    def record(self, peer: str) -> int:
        """Record a failed comparison and return the wait if it hits the global limit."""
        now = self._clock()
        failures = self._peers.get(peer, deque(maxlen=PEER_FAILURE_LIMIT))
        _expire(failures, now)
        _expire(self._global, now)
        failures.append(now)
        self._global.append(now)
        _remember(self._peers, peer, failures)
        if len(self._global) >= GLOBAL_FAILURE_LIMIT:
            return ceil(self._global[0] + FAILURE_WINDOW_S - now)
        return 0


class RateLimiter:
    """A bounded token bucket per peer for LAN traffic."""

    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        """Initialize an empty, least-recently-used set of buckets."""
        self._clock = clock
        self._peers: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def take(self, peer: str) -> int:
        """Take one request slot or return the wait in whole seconds."""
        now = self._clock()
        tokens, last = self._peers.get(peer, (RATE_CAPACITY, now))
        tokens = min(RATE_CAPACITY, tokens + (now - last) * RATE_REFILL_PER_S)
        if tokens < 1:
            _remember(self._peers, peer, (tokens, now))
            return ceil((1 - tokens) / RATE_REFILL_PER_S)
        _remember(self._peers, peer, (tokens - 1, now))
        return 0


class LanAuth:
    """Share the runtime credential verifier, cookie signer, and limits across the API."""

    def __init__(
        self,
        token: str,
        *,
        clock: Callable[[], float] = time,
        monotonic_clock: Callable[[], float] = monotonic,
    ) -> None:
        """Derive the credential checks and initialize the limits."""
        self._token_digest = hashlib.sha256(_token_bytes(token)).digest()
        self.sessions = SessionSigner(token, clock)
        self.failures = FailureLimiter(monotonic_clock)
        self.rate = RateLimiter(monotonic_clock)

    def matches(self, token: str) -> bool:
        """Compare fixed-size digests in constant time."""
        return hmac.compare_digest(self._token_digest, hashlib.sha256(_token_bytes(token)).digest())
