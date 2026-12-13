# src/weatherbot/web/guards.py
"""Loopback host, fetch-metadata, same-origin write, and security-header ASGI guards.

Every custom guard is a pure ASGI middleware over ``(scope, receive, send)``. Outermost is
``SecurityHeadersMiddleware``, so even a ``400`` response from ``TrustedHostMiddleware``
carries the full security header set and ``Cache-Control: no-store`` on ``/api/`` paths.
"""

from ipaddress import IPv4Address, IPv6Address, ip_address
from typing import Final, cast

from fastapi import FastAPI
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from weatherbot.services.config import WebSettings
from weatherbot.services.lan import LAN_CONNECTION_LIMIT, SESSION_COOKIE, LanAuth

ALLOWED_HOSTS: Final[tuple[str, ...]] = ("127.0.0.1", "localhost", "[::1]")
WRITE_METHODS: Final[frozenset[str]] = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SAFE_API_FETCH_SITES: Final[frozenset[str]] = frozenset({"same-origin", "none"})

CSP_DEFAULT_STYLE: Final = "style-src 'self'"
CSP_SUFFIX: Final = (
    "img-src 'self' data: https://tile.openstreetmap.org https://nowcoast.noaa.gov; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)
DEFAULT_CSP: Final = f"default-src 'self'; script-src 'self'; {CSP_DEFAULT_STYLE}; {CSP_SUFFIX}"

FIXED_SECURITY_HEADERS: Final[tuple[tuple[str, str], ...]] = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Permissions-Policy", "geolocation=(), camera=(), microphone=()"),
)
NO_STORE: Final = "no-store"
SESSION_PATH: Final = "/api/session"


def csp_header(nonce: str | None = None) -> str:
    """Build the Content-Security-Policy header value, optionally with a style nonce."""
    if nonce is None:
        return DEFAULT_CSP
    style = f"style-src 'self' 'nonce-{nonce}'"
    return f"default-src 'self'; script-src 'self'; {style}; {CSP_SUFFIX}"


def _is_api_path(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


class SecurityHeadersMiddleware:
    """Outermost pure ASGI middleware applying security headers to every HTTP response."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap ``app``."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Attach security headers and ``Cache-Control: no-store`` on ``/api/`` responses."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        is_api = _is_api_path(path)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if "content-security-policy" not in headers:
                    headers["Content-Security-Policy"] = DEFAULT_CSP
                for name, value in FIXED_SECURITY_HEADERS:
                    headers[name] = value
                if is_api:
                    headers["Cache-Control"] = NO_STORE
                for existing in list(headers.keys()):
                    if existing.lower().startswith("access-control-allow-"):
                        del headers[existing]
            await send(message)

        await self.app(scope, receive, send_with_headers)


class FetchMetadataAndWriteGuard:
    """Pure ASGI guard for ``OPTIONS``, ``Sec-Fetch-Site``, ``Origin``, and JSON writes."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap ``app``."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Enforce same-origin fetch metadata and ``application/json`` on writes."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "GET")).upper()
        if method == "OPTIONS":
            response = JSONResponse({"detail": "Method Not Allowed"}, status_code=405)
            await response(scope, receive, send)
            return

        headers = Headers(scope=scope)
        path = str(scope.get("path", ""))
        fetch_site_raw = headers.get("sec-fetch-site")
        fetch_site = fetch_site_raw.strip().lower() if fetch_site_raw is not None else None

        if _is_api_path(path) and fetch_site is not None and fetch_site not in SAFE_API_FETCH_SITES:
            response = JSONResponse(
                {"detail": "Cross-site API request refused"},
                status_code=403,
            )
            await response(scope, receive, send)
            return

        if method in WRITE_METHODS:
            if fetch_site is not None and fetch_site != "same-origin":
                response = JSONResponse(
                    {"detail": "Cross-site write request refused"},
                    status_code=403,
                )
                await response(scope, receive, send)
                return

            origin = headers.get("origin")
            if origin is not None:
                host = headers.get("host", "").strip().lower()
                expected_origin = f"http://{host}"
                if origin.strip().lower() != expected_origin:
                    response = JSONResponse(
                        {"detail": "Cross-origin write request refused"},
                        status_code=403,
                    )
                    await response(scope, receive, send)
                    return

            content_type = headers.get("content-type", "")
            media_type = content_type.split(";", 1)[0].strip().lower()
            if media_type != "application/json":
                response = JSONResponse(
                    {"detail": "Content-Type must be application/json"},
                    status_code=415,
                )
                await response(scope, receive, send)
                return

        await self.app(scope, receive, send)


def _socket_ip(value: object) -> IPv4Address | IPv6Address | None:
    if not isinstance(value, (list, tuple)) or not value:
        return None
    host = cast("tuple[object, ...] | list[object]", value)[0]
    if not isinstance(host, str):
        return None
    try:
        address = ip_address(host)
    except ValueError:
        return None
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def is_loopback_socket(value: object) -> bool:
    """Check whether an actual socket endpoint is loopback."""
    address = _socket_ip(value)
    return address is not None and address.is_loopback


def lan_peer(scope: Scope) -> str:
    """Identify the peer by its actual socket address, or a shared unknown bucket."""
    return str(_socket_ip(scope.get("client")) or "unknown")


def retry_response(seconds: int) -> JSONResponse:
    """Return a rate-limit response with a whole-second wait."""
    return JSONResponse(
        {"detail": "Too many LAN requests"}, status_code=429, headers={"Retry-After": str(seconds)}
    )


def clear_session(response: Response) -> None:
    """Expire the browser's LAN session."""
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="strict")


def unauthorized(*, stale_cookie: bool = False) -> JSONResponse:
    """Challenge for LAN credentials without reflecting any input."""
    response = JSONResponse(
        {"detail": "A valid LAN token or session is required"},
        status_code=401,
        headers={"WWW-Authenticate": "Bearer"},
    )
    if stale_cookie:
        clear_session(response)
    return response


class ListenerHostGuard:
    """Apply the host allowlist belonging to the listener that received the request."""

    def __init__(self, app: ASGIApp, *, web: WebSettings) -> None:
        """Keep the loopback rules and construct the configured LAN allowlist."""
        hosts = [
            f"[{host}]" if ":" in host else host
            for host in (web.lan_address, *web.lan_hosts)
            if host and host != "localhost" and not is_loopback_socket((host, 0))
        ]
        self._loopback = TrustedHostMiddleware(app, allowed_hosts=ALLOWED_HOSTS)
        self._lan = TrustedHostMiddleware(app, allowed_hosts=hosts, www_redirect=False)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Select the host guard from the local socket address."""
        guard = self._loopback if is_loopback_socket(scope.get("server")) else self._lan
        await guard(scope, receive, send)


def _is_same_origin_lan_write(headers: Headers) -> bool:
    """Require same-origin proof on cookie-authenticated LAN writes.

    Browsers omit ``Sec-Fetch-Site`` on non-trustworthy origins such as plain
    ``http://<lan-ip>``, while still sending ``Origin`` on state-changing requests.
    Accept ``Sec-Fetch-Site: same-origin`` or an exact ``Origin: http://<Host>``
    match, rejecting contradictory or missing headers.
    """
    fetch_site_raw = headers.get("sec-fetch-site")
    fetch_site = fetch_site_raw.strip().lower() if fetch_site_raw is not None else None
    origin_raw = headers.get("origin")
    origin = origin_raw.strip().lower() if origin_raw is not None else None
    host = headers.get("host", "").strip().lower()
    expected_origin = f"http://{host}" if host else ""
    if fetch_site is not None and fetch_site != "same-origin":
        return False
    if origin is not None and (not expected_origin or origin != expected_origin):
        return False
    return fetch_site == "same-origin" or (bool(expected_origin) and origin == expected_origin)


class LanAuthGuard:
    """Authenticate and limit LAN requests while leaving loopback traffic untouched."""

    def __init__(self, app: ASGIApp, *, lan: LanAuth) -> None:
        """Share the verifier and hold the budget for active requests, including streams."""
        self._app = app
        self._lan = lan
        self._active = 0

    def _authorize(self, scope: Scope, peer: str) -> JSONResponse | None:
        request = Request(scope)
        cookie = request.cookies.get(SESSION_COOKIE)
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() == "bearer":
            if wait := self._lan.failures.retry_after(peer):
                return retry_response(wait)
            if self._lan.matches(token):
                return None
            if wait := self._lan.failures.record(peer):
                return retry_response(wait)
        if cookie is None or not self._lan.sessions.verify(cookie):
            return unauthorized(stale_cookie=cookie is not None)
        if scope["method"] in WRITE_METHODS and not _is_same_origin_lan_write(request.headers):
            return JSONResponse(
                {"detail": "A LAN session write must be same-origin"}, status_code=403
            )
        return None

    async def _serve_lan(self, scope: Scope, receive: Receive, send: Send) -> None:
        peer = lan_peer(scope)
        path = str(scope.get("path", ""))
        creates_session = path == SESSION_PATH and scope["method"] == "POST"
        if _is_api_path(path) and not creates_session:
            refusal = self._authorize(scope, peer)
            if refusal is not None:
                await refusal(scope, receive, send)
                return
        if wait := self._lan.rate.take(peer):
            await retry_response(wait)(scope, receive, send)
            return
        await self._app(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Require credentials unless both ends of the socket are loopback."""
        if scope["type"] != "http" or (
            is_loopback_socket(scope.get("client")) and is_loopback_socket(scope.get("server"))
        ):
            await self._app(scope, receive, send)
            return
        if self._active >= LAN_CONNECTION_LIMIT:
            response = JSONResponse({"detail": "Too many active LAN connections"}, status_code=503)
            await response(scope, receive, send)
            return
        self._active += 1
        try:
            await self._serve_lan(scope, receive, send)
        finally:
            self._active -= 1


def install_guards(
    app: FastAPI, *, lan: LanAuth | None = None, web: WebSettings | None = None
) -> None:
    """Mount the write/fetch-metadata guard, ``TrustedHostMiddleware``, and security headers.

    Starlette's ``add_middleware`` wraps in reverse order of registration, so registering
    ``SecurityHeadersMiddleware`` last makes it the outermost wrapper around
    ``TrustedHostMiddleware``.
    """
    app.add_middleware(FetchMetadataAndWriteGuard)
    if lan is None or web is None:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(ALLOWED_HOSTS))
    else:
        app.add_middleware(LanAuthGuard, lan=lan)
        app.add_middleware(ListenerHostGuard, web=web)
    app.add_middleware(SecurityHeadersMiddleware)
