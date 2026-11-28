# src/weatherbot/web/server.py
"""Embedded uvicorn server running on the caller's asyncio loop without signal capture."""

import asyncio
import logging
import socket
import sys
from collections.abc import Awaitable, Callable, Generator, Sequence
from contextlib import contextmanager, suppress
from typing import Final, cast, override

import uvicorn
from fastapi import FastAPI
from uvicorn.protocols.http.h11_impl import H11Protocol

from weatherbot.services.lan import LAN_CONNECTION_LIMIT, LanAuth
from weatherbot.web.guards import is_loopback_socket

LOGGER: Final = logging.getLogger("weatherbot.web.server")
DEFAULT_BIND_RETRIES: Final = 5
DEFAULT_RETRY_DELAY_S: Final = 2.0
CONCURRENCY_LIMIT: Final = 64
GRACEFUL_SHUTDOWN_TIMEOUT_S: Final = 2
_LAN_BUSY: Final = (
    b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"
)


class _LanLimitedProtocol(H11Protocol):
    """Keep idle LAN sockets out of uvicorn's shared connection budget above the LAN cap."""

    _lan_connection = False
    _refused = False

    @override
    def connection_made(self, transport: asyncio.Transport) -> None:
        """Reject overflow before it can use a slot in the shared server."""
        super().connection_made(transport)
        self._lan_connection = not (
            is_loopback_socket(self.server) and is_loopback_socket(self.client)
        )
        if (
            self._lan_connection
            and sum(
                isinstance(connection, _LanLimitedProtocol) and connection._lan_connection  # noqa: SLF001
                for connection in cast("set[object]", self.connections)
            )
            > LAN_CONNECTION_LIMIT
        ):
            self._refused = True
            self.connections.discard(self)
            transport.write(_LAN_BUSY)
            transport.close()

    @override
    def data_received(self, data: bytes) -> None:
        """Parse HTTP only for admitted connections."""
        if not self._refused:
            super().data_received(data)


class EmbeddedUvicornServer(uvicorn.Server):
    """``uvicorn.Server`` subclass that leaves signal handling to ``weatherbot serve``."""

    def __init__(
        self,
        config: uvicorn.Config,
        started_event: asyncio.Event,
        *,
        on_started: Callable[[], None] | None = None,
    ) -> None:
        """Store ``config`` and the ``started_event`` to set once listening."""
        super().__init__(config)
        self._started_event = started_event
        self._on_started = on_started

    @override
    @contextmanager
    def capture_signals(self) -> Generator[None]:
        """Leave ``SIGINT`` and ``SIGTERM`` to the outer CLI runner."""
        yield

    @override
    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        """Start listening on ``sockets`` and signal ``started_event``."""
        await super().startup(sockets=sockets)
        if self.started:
            if self._on_started is not None:
                self._on_started()
            self._started_event.set()


def _bind_address(host: str) -> tuple[socket.AddressFamily, str]:
    if ":" in host:
        return socket.AF_INET6, host
    if host == "localhost":
        return socket.AF_INET, "127.0.0.1"
    return socket.AF_INET, host


def _create_bound_socket(host: str, port: int) -> socket.socket:
    family, bind_host = _bind_address(host)
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((bind_host, port))
        sock.set_inheritable(False)
    except BaseException:
        sock.close()
        raise
    return sock


class WebServer:
    """Embedded HTTP server with loopback and optional LAN listeners."""

    def __init__(  # noqa: PLR0913 - configurable retry and shutdown hooks
        self,
        app: FastAPI,
        host: str = "127.0.0.1",
        port: int = 8765,
        *,
        lan_address: str | None = None,
        before_stop: Sequence[Callable[[], object]] = (),
        retries: int | None = None,
        retry_delay_s: float | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        socket_factory: Callable[[str, int], socket.socket] | None = None,
    ) -> None:
        """Create the embedded server for ``app`` on ``host`` and ``port``."""
        self.app = app
        self.host = host
        self.port = port
        self.lan_address = lan_address
        self.before_stop: tuple[Callable[[], object], ...] = tuple(before_stop)
        self.retries = retries
        self.retry_delay_s = retry_delay_s
        self._sleep = sleep
        self._socket_factory = socket_factory
        self.bound_port: int | None = None
        self.started = asyncio.Event()
        self._uvicorn_server: EmbeddedUvicornServer | None = None

    @property
    def lan_listening(self) -> bool:
        """Whether uvicorn is serving the LAN socket."""
        return self.started.is_set() and cast("bool", self.app.state.lan_listening)

    @property
    def address(self) -> str:
        """Return the ``http://<host>:<port>`` dashboard URL."""
        effective_port = self.bound_port if self.bound_port is not None else self.port
        host_text = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host_text}:{effective_port}"

    async def _bind_with_retry(self) -> socket.socket | None:
        max_retries = DEFAULT_BIND_RETRIES if self.retries is None else self.retries
        delay_s = DEFAULT_RETRY_DELAY_S if self.retry_delay_s is None else self.retry_delay_s
        factory = _create_bound_socket if self._socket_factory is None else self._socket_factory
        last_error: OSError | None = None
        for attempt in range(max_retries + 1):
            if attempt > 0:
                await self._sleep(delay_s)
            try:
                return factory(self.host, self.port)
            except OSError as error:
                last_error = error
        error_name = type(last_error).__name__ if last_error is not None else "OSError"
        LOGGER.warning("the web server could not start: %s", error_name)
        return None

    def _bind_lan(self) -> socket.socket | None:
        if self.lan_address is None:
            return None
        if not isinstance(getattr(self.app.state, "lan", None), LanAuth):
            problem = "LAN socket requires authentication"
            self.app.state.lan_bind_problem = problem
            LOGGER.error("%s", problem)
            return None
        factory = _create_bound_socket if self._socket_factory is None else self._socket_factory
        try:
            return factory(
                self.lan_address, self.bound_port if self.bound_port is not None else self.port
            )
        except OSError as error:
            problem = f"LAN socket could not bind ({type(error).__name__})"
            self.app.state.lan_bind_problem = problem
            LOGGER.warning("%s", problem)
            return None

    async def serve(self, stop: asyncio.Event) -> None:
        """Bind the loopback socket and serve ``app`` until ``stop`` is set or cancelled."""
        sock = await self._bind_with_retry()
        if sock is None:
            return

        sockets = [sock]
        self.app.state.lan_bind_problem = None
        self.app.state.lan_listening = False
        try:
            address = cast("tuple[str, int] | tuple[str, int, int, int]", sock.getsockname())
            self.bound_port = address[1]
            lan_socket = self._bind_lan()
            if lan_socket is not None:
                sockets.append(lan_socket)
            _, bind_host = _bind_address(self.host)
            config = uvicorn.Config(
                self.app,
                host=bind_host,
                port=self.bound_port or self.port,
                log_config=None,
                access_log=False,
                server_header=False,
                proxy_headers=False,
                lifespan="off",
                limit_concurrency=CONCURRENCY_LIMIT,
                http="auto" if lan_socket is None else _LanLimitedProtocol,
                ws="auto" if lan_socket is None else "none",
                timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_TIMEOUT_S,
            )

            def mark_listening() -> None:
                self.app.state.lan_listening = lan_socket is not None

            server = EmbeddedUvicornServer(config, self.started, on_started=mark_listening)
            self._uvicorn_server = server

            async def _run_uvicorn() -> None:
                try:
                    await server.serve(sockets=sockets)
                except (OSError, SystemExit) as error:
                    LOGGER.warning("the web server could not start: %s", type(error).__name__)

            server_task = asyncio.create_task(_run_uvicorn())
            stop_task = asyncio.create_task(stop.wait())
            try:
                await asyncio.wait(
                    {server_task, stop_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
            finally:
                if not stop_task.done():
                    stop_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await stop_task
                for hook in self.before_stop:
                    hook()
                server.should_exit = True
                with suppress(asyncio.CancelledError):
                    await server_task
        finally:
            self.app.state.lan_listening = False
            for bound_socket in sockets:
                bound_socket.close()
