# tests/web/test_lan_guard.py
"""Exercise the LAN boundary through FastAPI with explicit ASGI socket endpoints."""

import asyncio
from collections.abc import AsyncGenerator, Iterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from http import HTTPStatus
from ipaddress import IPv4Network
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from source_support import NOW
from starlette.types import Receive, Scope, Send

from weatherbot.services.config import AppPaths, Settings, WebSettings
from weatherbot.services.lan import (
    GLOBAL_FAILURE_LIMIT,
    LAN_CONNECTION_LIMIT,
    PEER_FAILURE_LIMIT,
    RATE_CAPACITY,
    SESSION_COOKIE,
    SESSION_MAX_AGE,
    LanAuth,
    SessionSigner,
)
from weatherbot.services.persistence.database import open_database
from weatherbot.web.app import WebState, create_app

LAN_NAME = "weather.home"
DASHBOARD_BURST = 23


@dataclass
class LanApp:
    """Isolated app and simulated listener."""

    app: FastAPI
    state: WebState
    address: str

    @asynccontextmanager
    async def client(
        self, *, host: str, peer: str | None, listening: str | None
    ) -> AsyncGenerator[httpx.AsyncClient]:
        """Open a client with explicitly controlled ASGI endpoints."""

        async def at_listener(scope: Scope, receive: Receive, send: Send) -> None:
            scope["client"] = (peer, 50000) if peer is not None else None
            scope["server"] = (listening, 8765) if listening is not None else None
            await self.app(scope, receive, send)

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=at_listener), base_url=f"http://{host}:8765"
        ) as client:
            yield client

    def lan_client(self, *, index: int = 30) -> AbstractAsyncContextManager[httpx.AsyncClient]:
        """Open a client with a unique documentation-range address."""
        return self.client(
            host=LAN_NAME, peer=str(IPv4Network("192.0.2.0/24")[index]), listening=self.address
        )


@pytest.fixture
def lan_app(tmp_path: Path, lan_address: str, lan_credential: str) -> Iterator[LanApp]:
    """Build a test bundle and the guarded application."""
    static = tmp_path / "static"
    assets = static / "assets"
    assets.mkdir(parents=True)
    (static / "index.html").write_text("<h1>Dashboard</h1>", encoding="utf-8")
    (assets / "main.js").write_text("export {};", encoding="utf-8")
    paths = AppPaths.resolve()
    with open_database(paths, now=lambda: NOW) as database:
        state = WebState(
            database=database,
            paths=paths,
            settings=Settings(
                web=WebSettings(lan=True, lan_address=lan_address, lan_hosts=[LAN_NAME])
            ),
            static_dir=static,
            clock=lambda: NOW,
        )
        auth = LanAuth(lan_credential, clock=lambda: 1000.0, monotonic_clock=lambda: 1000.0)
        yield LanApp(create_app(state, lan=auth), state, lan_address)


def test_api_and_static_authentication(lan_app: LanApp, lan_credential: str) -> None:
    async def probe() -> None:
        async with lan_app.lan_client() as client:
            for url in ("/api", "/api/health", "/api/events", "/api/openapi.json", "/api/absent"):
                response = await client.get(url, headers={"X-Forwarded-For": "127.0.0.1"})
                assert response.status_code == HTTPStatus.UNAUTHORIZED
                assert response.headers["WWW-Authenticate"] == "Bearer"
                assert response.headers["cache-control"] == "no-store"
            assert (await client.get("/")).status_code == HTTPStatus.OK
            assert (await client.get("/assets/main.js")).status_code == HTTPStatus.OK
            response = await client.get(
                "/api/health", headers={"Authorization": f"Bearer {lan_credential}"}
            )
            assert response.status_code == HTTPStatus.OK
            assert lan_credential not in response.text
            assert lan_credential not in str(response.headers)

    asyncio.run(probe())


def test_missing_and_unparseable_endpoints_never_exempt(lan_app: LanApp) -> None:
    async def probe() -> None:
        for peer, listening in (
            (None, lan_app.address),
            ("unparseable", "127.0.0.1"),
            ("127.0.0.1", lan_app.address),
            ("127.0.0.1", None),
            ("127.0.0.1", "unparseable"),
            (lan_app.address, "127.0.0.1"),
        ):
            host = "localhost" if listening == "127.0.0.1" else LAN_NAME
            async with lan_app.client(host=host, peer=peer, listening=listening) as client:
                assert (await client.get("/api/health")).status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(probe())


def test_each_listener_has_its_own_host_allowlist(lan_app: LanApp, lan_credential: str) -> None:
    async def probe() -> None:
        for host, peer, listening, expected in (
            ("localhost", "127.0.0.1", "127.0.0.1", HTTPStatus.OK),
            (LAN_NAME, "127.0.0.1", "127.0.0.1", HTTPStatus.BAD_REQUEST),
            ("localhost", lan_app.address, lan_app.address, HTTPStatus.BAD_REQUEST),
            (lan_app.address, lan_app.address, lan_app.address, HTTPStatus.OK),
        ):
            async with lan_app.client(host=host, peer=peer, listening=listening) as client:
                headers = (
                    {"Authorization": f"Bearer {lan_credential}"} if peer == lan_app.address else {}
                )
                assert (await client.get("/api/health", headers=headers)).status_code == expected

    asyncio.run(probe())


def test_session_cookie_and_write_rules(lan_app: LanApp, lan_credential: str) -> None:
    async def probe() -> None:
        async with lan_app.lan_client() as client:
            response = await client.post("/api/session", json={"token": lan_credential})
            assert response.status_code == HTTPStatus.NO_CONTENT
            cookie = response.headers["set-cookie"]
            for attribute in (SESSION_COOKIE, "HttpOnly", "SameSite=strict", "Path=/", "Max-Age="):
                assert attribute in cookie
            assert f"Max-Age={SESSION_MAX_AGE}" in cookie
            assert lan_credential not in cookie
            assert (await client.get("/api/health")).status_code == HTTPStatus.OK
            json_header = {"Content-Type": "application/json"}
            delete = await client.delete("/api/session", headers=json_header)
            assert delete.status_code == HTTPStatus.FORBIDDEN
            for bad_headers in (
                {**json_header, "Origin": "http://foreign.test"},
                {**json_header, "Origin": "null"},
                {**json_header, "Origin": f"https://{LAN_NAME}:8765"},
                {
                    **json_header,
                    "Origin": f"http://{LAN_NAME}:8765",
                    "Sec-Fetch-Site": "cross-site",
                },
            ):
                delete = await client.delete("/api/session", headers=bad_headers)
                assert delete.status_code == HTTPStatus.FORBIDDEN
            same_origin = {**json_header, "Sec-Fetch-Site": "same-origin"}
            delete = await client.delete(
                "/api/session", headers={**same_origin, "Origin": "http://foreign.test"}
            )
            assert delete.status_code == HTTPStatus.FORBIDDEN
            delete = await client.delete("/api/session", headers=same_origin)
            assert delete.status_code == HTTPStatus.NO_CONTENT
            assert "Max-Age=0" in delete.headers["set-cookie"]
            assert (await client.get("/api/health")).status_code == HTTPStatus.UNAUTHORIZED
            # Plain HTTP browsers omit Sec-Fetch-Site on non-loopback LAN origins and send Origin.
            assert (
                await client.post("/api/session", json={"token": lan_credential})
            ).status_code == HTTPStatus.NO_CONTENT
            delete = await client.delete(
                "/api/session", headers={**json_header, "Origin": f"http://{LAN_NAME}:8765"}
            )
            assert delete.status_code == HTTPStatus.NO_CONTENT
            assert (await client.get("/api/health")).status_code == HTTPStatus.UNAUTHORIZED
            delete = await client.delete(
                "/api/session", headers={**json_header, "Authorization": f"Bearer {lan_credential}"}
            )
            assert delete.status_code == HTTPStatus.NO_CONTENT
        async with lan_app.client(
            host=lan_app.address,
            peer=str(IPv4Network("192.0.2.0/24")[31]),
            listening=lan_app.address,
        ) as ip_client:
            assert (
                await ip_client.post("/api/session", json={"token": lan_credential})
            ).status_code == HTTPStatus.NO_CONTENT
            delete = await ip_client.delete(
                "/api/session",
                headers={
                    "Content-Type": "application/json",
                    "Origin": f"http://{lan_app.address}:8765",
                },
            )
            assert delete.status_code == HTTPStatus.NO_CONTENT

    asyncio.run(probe())


def test_tampered_expired_and_rotated_sessions_are_expired_without_a_failure(
    lan_app: LanApp, lan_credential: str
) -> None:
    async def probe() -> None:
        authorized = SessionSigner(lan_credential, lambda: 1000.0).issue()
        tampered = authorized[:-1] + ("A" if authorized[-1] != "A" else "B")
        expired = SessionSigner(lan_credential, lambda: 1000.0 - SESSION_MAX_AGE).issue()
        rotated = SessionSigner(lan_credential + "x", lambda: 1000.0).issue()
        async with lan_app.lan_client() as client:
            for value in (tampered, expired, rotated) * PEER_FAILURE_LIMIT:
                response = await client.get(
                    "/api/health", headers={"Cookie": f"{SESSION_COOKIE}={value}"}
                )
                assert response.status_code == HTTPStatus.UNAUTHORIZED
                assert "Max-Age=0" in response.headers["set-cookie"]
                assert lan_credential not in response.text
            response = await client.post("/api/session", json={"token": lan_credential})
            assert response.status_code == HTTPStatus.NO_CONTENT

    asyncio.run(probe())


def test_failed_session_and_bearer_share_peer_and_global_windows(
    lan_app: LanApp, lan_credential: str
) -> None:
    async def probe() -> None:
        wrong = lan_credential + "x"
        async with lan_app.lan_client(index=100) as client:
            for _ in range(PEER_FAILURE_LIMIT - 1):
                response = await client.get(
                    "/api/health", headers={"Authorization": f"Bearer {wrong}"}
                )
                assert response.status_code == HTTPStatus.UNAUTHORIZED
            response = await client.post("/api/session", json={"token": wrong})
            assert response.status_code == HTTPStatus.UNAUTHORIZED
            response = await client.post("/api/session", json={"token": lan_credential})
            assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
            assert response.headers["Retry-After"] == "300"
        for index in range(1, GLOBAL_FAILURE_LIMIT - PEER_FAILURE_LIMIT + 1):
            async with lan_app.lan_client(index=index) as client:
                response = await client.post("/api/session", json={"token": wrong})
                if index == GLOBAL_FAILURE_LIMIT - PEER_FAILURE_LIMIT:
                    assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
                    assert response.headers["Retry-After"] == "300"
                else:
                    assert response.status_code == HTTPStatus.UNAUTHORIZED

    asyncio.run(probe())


def test_dashboard_burst_fits_in_bucket_and_session_is_missing_with_lan_disabled(
    lan_app: LanApp, lan_credential: str
) -> None:
    async def probe() -> None:
        assert RATE_CAPACITY >= 3 * DASHBOARD_BURST
        async with lan_app.lan_client() as client:
            for _ in range(DASHBOARD_BURST):
                assert (await client.get("/assets/main.js")).status_code == HTTPStatus.OK
        disabled = create_app(lan_app.state)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=disabled), base_url="http://127.0.0.1"
        ) as client:
            response = await client.post("/api/session", json={"token": lan_credential})
            assert response.status_code == HTTPStatus.NOT_FOUND
            assert lan_credential not in response.text

    asyncio.run(probe())


def test_active_lan_requests_leave_room_for_loopback(lan_app: LanApp, lan_credential: str) -> None:
    async def probe() -> None:
        entered = asyncio.Event()
        finish = asyncio.Event()
        active = 0

        async def hold_request() -> dict[str, str]:
            nonlocal active
            active += 1
            if active == LAN_CONNECTION_LIMIT:
                entered.set()
            await finish.wait()
            return {"status": "done"}

        lan_app.app.add_api_route("/probe", hold_request)
        lan_app.app.router.routes.insert(0, lan_app.app.router.routes.pop())
        async with lan_app.lan_client() as client, asyncio.TaskGroup() as group:
            tasks = [group.create_task(client.get("/probe")) for _ in range(LAN_CONNECTION_LIMIT)]
            try:
                await asyncio.wait_for(entered.wait(), timeout=5)
                response = await client.get(
                    "/api/health", headers={"Authorization": f"Bearer {lan_credential}"}
                )
                assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
                async with lan_app.client(
                    host="localhost", peer="127.0.0.1", listening="127.0.0.1"
                ) as local:
                    assert (await local.get("/api/health")).status_code == HTTPStatus.OK
            finally:
                finish.set()
            responses = await asyncio.gather(*tasks)
            assert all(response.status_code == HTTPStatus.OK for response in responses)

    asyncio.run(probe())
