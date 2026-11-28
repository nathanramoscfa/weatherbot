# tests/web/test_lan_server.py
"""LAN listener setup on the loopback port, and fallback when binding is refused."""

import asyncio
import logging
import socket
from http import HTTPStatus
from ipaddress import IPv6Network
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
import uvicorn
from source_support import NOW
from uvicorn.server import ServerState

from weatherbot.services.config import AppPaths, Settings, WebSettings
from weatherbot.services.lan import LAN_CONNECTION_LIMIT, LanAuth
from weatherbot.services.persistence.database import open_database
from weatherbot.web import server as server_module
from weatherbot.web.app import WebState, create_app
from weatherbot.web.server import WebServer


@pytest.mark.parametrize("refuse", [False, True])
def test_lan_binds_on_ephemeral_loopback_port_or_leaves_loopback_running(
    lan_address: str,
    lan_credential: str,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    *,
    refuse: bool,
) -> None:
    attempted: list[tuple[str, int]] = []
    sockets: list[socket.socket] = []
    loopback = "127.0.0.1"
    paths = AppPaths.resolve()
    static = tmp_path / "static"
    static.mkdir()

    def factory(host: str, port: int) -> socket.socket:
        attempted.append((host, port))
        if host == lan_address and refuse:
            message = "the address left the machine"
            raise OSError(message)
        # Use a second loopback socket for the simulation. The factory still receives the
        # exact LAN address and resolved port, and the test never binds a LAN interface.
        actual_port = 0 if host == lan_address else port
        sock = server_module._create_bound_socket(loopback, actual_port)  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        sockets.append(sock)
        return sock

    with open_database(paths, now=lambda: NOW) as database:
        state = WebState(
            database=database,
            paths=paths,
            settings=Settings(web=WebSettings(lan=True, lan_address=lan_address)),
            static_dir=static,
        )
        app = create_app(state, lan=LanAuth(lan_credential))
        server = WebServer(app, port=0, lan_address=lan_address, socket_factory=factory)

        async def probe() -> None:
            stop = asyncio.Event()
            task = asyncio.create_task(server.serve(stop))
            try:
                await asyncio.wait_for(server.started.wait(), timeout=5)
                port = server.bound_port
                assert port is not None
                assert port > 0
                assert attempted == [(loopback, 0), (lan_address, port)]
                assert server.lan_listening is not refuse
                async with httpx.AsyncClient(trust_env=False, timeout=2) as client:
                    for sock in sockets:
                        socket_port = sock.getsockname()[1]
                        response = await client.get(f"http://{loopback}:{socket_port}/api/health")
                        assert response.status_code == HTTPStatus.OK
                        health = response.json()["lan"]
                        assert health["enabled"]
                        assert health["address"] == lan_address
                        assert health["listening"] is not refuse
                        assert health["problems"] == (
                            ["LAN socket could not bind (OSError)"] if refuse else []
                        )
            finally:
                stop.set()
                await asyncio.wait_for(task, timeout=5)

        with caplog.at_level(logging.WARNING):
            asyncio.run(probe())
    assert len(sockets) == (1 if refuse else 2)
    assert all(sock.fileno() == -1 for sock in sockets)
    assert ("LAN socket could not bind (OSError)" in caplog.text) is refuse
    assert "the address left the machine" not in caplog.text


def test_lan_ipv6_uses_the_ipv6_socket_family() -> None:
    address = str(IPv6Network("2001:db8::/32")[20])
    assert server_module._bind_address(address) == (socket.AF_INET6, address)  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]


def test_idle_lan_connections_cannot_fill_uvicorns_shared_budget(lan_address: str) -> None:
    async def probe() -> None:
        config = uvicorn.Config("weatherbot.web.app:create_app", ws="none", log_config=None)
        config.load()
        state = ServerState()
        protocol_type = server_module._LanLimitedProtocol  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]

        def connection(local: str, peer: str) -> tuple[asyncio.Protocol, Mock]:
            addresses = {"sockname": (local, 8765), "peername": (peer, 50000)}
            transport = Mock(spec=asyncio.Transport)
            transport.get_extra_info.side_effect = addresses.get
            protocol = protocol_type(config, state, {})
            protocol.connection_made(transport)
            return protocol, transport

        active = [connection(lan_address, lan_address) for _ in range(LAN_CONNECTION_LIMIT)]
        overflow, refused = connection(lan_address, lan_address)
        refused.write.assert_called_once()
        assert refused.write.call_args.args[0].startswith(b"HTTP/1.1 503 ")
        refused.close.assert_called_once()
        assert overflow not in state.connections
        local, allowed = connection("127.0.0.1", "127.0.0.1")
        allowed.close.assert_not_called()
        assert local in state.connections
        for protocol, _ in [*active, (overflow, refused), (local, allowed)]:
            protocol.connection_lost(None)
        assert not state.connections

    asyncio.run(probe())
