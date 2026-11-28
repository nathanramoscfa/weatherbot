# src/weatherbot/cli/runtime.py
"""What every command shares: its runtime, its output, and the database it opens.

``Runtime`` is what a command may be handed through Typer's context object: the
environment, the fetcher factory, the toast channel's factory, the Anthropic client's
factory, the application identity's store, the clock, and whether output is a terminal.
The tests pass one, with a fake toast, a fake registry, and a replayed Anthropic client; a
real run uses the defaults, and the default client factory imports the SDK only when it
is called, so a command that never uses AI never loads it. ``Context.channels`` is the log
with the toast beside it, and ``Context.ai_service`` the AI service on the AI engine.
``Output`` prints Rich tables to a terminal and plain text otherwise, and keeps standard
output to exactly one JSON document under ``--json``. ``open_session``
opens the database, prints the disclaimer's essentials the first time, and turns the
services' errors into messages and exit codes: 0 complete, 1 a partial or failed snapshot
or a failed check, and 2 a usage error.
"""

import asyncio
import shutil
import sys
import webbrowser
from collections.abc import Awaitable, Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn

import typer
from pydantic import BaseModel
from rich.console import Console
from rich.table import Table
from rich.text import Text

from weatherbot.services.config import AppPaths, ConfigError, Settings, load_settings
from weatherbot.services.disclaimer import ESSENTIALS, NOTICE, record_first_showing
from weatherbot.services.logs import configure_logging
from weatherbot.services.network import FetcherFactory, Network, default_fetcher
from weatherbot.services.notifications import (
    Channel,
    LogChannel,
    deliver_database_refused_toast,
)
from weatherbot.services.ntfy import ntfy_channel
from weatherbot.services.persistence.database import Database, DatabaseError, open_database
from weatherbot.services.persistence.repositories import SettingsRepository
from weatherbot.services.tasks import ON_WINDOWS, SubprocessRunner, run_subprocess
from weatherbot.services.toast import Identity, system_identity, toast_channel

if TYPE_CHECKING:
    from weatherbot.services.ai.client import ClaudeClient, ClaudeFactory
    from weatherbot.services.ai.service import AiPublish, AiService

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
EXIT_USAGE: Final = 2


def _now() -> datetime:
    return datetime.now(UTC)


def _open_browser(url: str) -> None:
    webbrowser.open(url)


def _default_claude() -> "ClaudeClient":
    from weatherbot.services.ai.client import default_client  # noqa: PLC0415 - the SDK loads only for AI

    return default_client()


type ToastFactory = Callable[[Settings], Channel]
type NtfyFactory = Callable[..., Channel | None]


@dataclass(frozen=True)
class Runtime:
    """A command's environment; tests hand one over as Typer's context object."""

    environ: Mapping[str, str] | None = None
    make_fetcher: FetcherFactory = default_fetcher
    make_toast: ToastFactory = toast_channel
    """The toast channel for the settings, as ``make_fetcher`` is the network."""
    make_ntfy: NtfyFactory = ntfy_channel
    """The ``ntfy`` channel for the settings when ``[notifications] ntfy`` is on."""
    make_claude: "ClaudeFactory" = _default_claude
    """The Anthropic client; the SDK resolves the credential, and tests replay answers."""
    identity: Callable[[], Identity] = system_identity
    """The toast's application identity: the registry on Windows, none elsewhere."""
    task_runner: SubprocessRunner = run_subprocess
    """The Task Scheduler subprocess seam."""
    windows: bool = ON_WINDOWS
    """Whether the platform is Windows, for Task Scheduler commands and checks."""
    interpreter: Path | None = None
    """The Python interpreter path; ``None`` uses ``sys.executable``."""
    which: Callable[[str], str | None] = shutil.which
    """Command lookup on ``PATH``, for ``doctor``'s ``path`` check."""
    open_browser: Callable[[str], None] = _open_browser
    """Browser launch seam for ``weatherbot serve``."""
    now: Callable[[], datetime] = _now
    sleep: Callable[[float], Awaitable[None]] | None = None
    terminal: bool | None = None
    """``None``: ask the console; ``True`` or ``False`` forces Rich tables or plain text."""
    width: int | None = None


@dataclass
class Context:
    """The runtime, the paths, and the settings, resolved once per invocation."""

    runtime: Runtime
    paths: AppPaths | None
    settings: Settings
    problem: str | None = None
    """Why the paths or the settings could not be resolved, if they could not."""
    settings_file_exists: bool = False
    verbose: bool = False

    @property
    def network(self) -> Network:
        """The timeout setting and the runtime's fetcher factory."""
        return Network(self.settings.http.timeout_seconds, self.runtime.make_fetcher)

    def ntfy_channel(self) -> Channel | None:
        """Build the ``ntfy`` channel using ``runtime.environ`` when on the default factory."""
        if self.runtime.make_ntfy is ntfy_channel:
            return ntfy_channel(self.settings, environ=self.runtime.environ)
        try:
            return self.runtime.make_ntfy(self.settings, self.runtime.environ)
        except TypeError:
            return self.runtime.make_ntfy(self.settings)

    @property
    def channels(self) -> tuple[Channel, ...]:
        """The delivery channels: the in-app log, the toast, and ``ntfy`` when present."""
        base: list[Channel] = [LogChannel(), self.runtime.make_toast(self.settings)]
        ntfy = self.ntfy_channel()
        if ntfy is not None:
            base.append(ntfy)
        return tuple(base)

    def ai_service(self, database: Database, *, publish: "AiPublish | None" = None) -> "AiService":
        """Build the AI service on the AI engine over the open database's file.

        Args:
            database: The open database, at the head revision.
            publish: Hears of settled requests, control changes, and stored products
                (``serve`` hands it the event hub's ``publish``).

        Returns:
            The service; no client is constructed until AI is used. Close it when done.
        """
        from weatherbot.services.ai.guard import ai_engine  # noqa: PLC0415 - AI loads on demand
        from weatherbot.services.ai.service import AiService  # noqa: PLC0415 - as above

        return AiService(
            ai_engine(database.path),
            self.settings.ai,
            factory=self.runtime.make_claude,
            environ=self.runtime.environ,
            now=self.runtime.now,
            publish=publish,
        )


def start(runtime: Runtime, *, verbose: bool) -> Context:
    """Resolve the paths and the settings, then configure logging once.

    Args:
        runtime: The runtime.
        verbose: Log at DEBUG regardless of the settings.

    Returns:
        The context; a configuration problem is kept for the command to report.
    """
    paths: AppPaths | None = None
    settings = Settings()
    problem: str | None = None
    exists = False
    try:
        paths = AppPaths.resolve(runtime.environ)
        exists = paths.settings_path.is_file()
        settings = load_settings(paths, runtime.environ, tolerate_lan_errors=True)
    except ConfigError as error:
        problem = str(error)
    configure_logging("DEBUG" if verbose else settings.logging.level, environ=runtime.environ)
    return Context(runtime, paths, settings, problem, exists, verbose=verbose)


def context_of(ctx: typer.Context) -> Context:
    """Return the context the main callback stored.

    Args:
        ctx: Typer's context.

    Returns:
        The context.
    """
    found: object = ctx.find_root().meta["weatherbot"]
    if not isinstance(found, Context):  # pragma: no cover - the callback always sets it
        message = "the main callback did not run"
        raise TypeError(message)
    return found


@dataclass
class Output:
    """A command's output: Rich in a terminal, plain text otherwise, or one JSON document."""

    runtime: Runtime
    json_mode: bool = False
    out: Console = field(init=False)
    err: Console = field(init=False)

    def __post_init__(self) -> None:
        """Create the consoles; each finds ``sys.stdout`` or ``sys.stderr`` when it prints."""
        options = {"force_terminal": self.runtime.terminal, "width": self.runtime.width}
        self.out = Console(highlight=False, emoji=False, **options)  # pyright: ignore[reportArgumentType] - two keyword arguments
        self.err = Console(stderr=True, highlight=False, emoji=False, **options)  # pyright: ignore[reportArgumentType] - two keyword arguments

    @property
    def rich(self) -> bool:
        """Whether standard output is a terminal that gets Rich tables."""
        return self.out.is_terminal if self.runtime.terminal is None else self.runtime.terminal

    def line(self, text: str = "", *, style: str | None = None) -> None:
        """Print a line to standard output as given: no markup is interpreted.

        Args:
            text: The text.
            style: A Rich style, used in a terminal only.
        """
        self.out.print(
            Text(text, style=style or "") if self.rich else text, markup=False, soft_wrap=True
        )

    def note(self, text: str) -> None:
        """Print a line to standard error, as given.

        Args:
            text: The text.
        """
        self.err.print(text, markup=False, highlight=False, soft_wrap=True)

    def table(self, title: str, columns: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
        """Print a table: Rich in a terminal, aligned plain text otherwise.

        Args:
            title: The table's title.
            columns: The column headings.
            rows: The cells, already text.
        """
        if self.rich:
            table = Table(title=title, title_justify="left", show_lines=False)
            for column in columns:
                table.add_column(column, overflow="fold")
            for row in rows:
                table.add_row(*(Text(cell) for cell in row))
            self.out.print(table)
            return
        self.line(title)
        widths = [
            max(len(cells[index]) for cells in (columns, *rows)) for index in range(len(columns))
        ]
        for cells in (columns, *rows):
            self.line(
                "  ".join(
                    cell.ljust(width) for cell, width in zip(cells, widths, strict=True)
                ).rstrip()
            )

    def document(self, document: BaseModel) -> None:
        """Print one JSON document to standard output, and nothing else.

        Args:
            document: The document.
        """
        sys.stdout.write(f"{document.model_dump_json(indent=2)}\n")

    def notice(self) -> None:
        """End a read command with the one-line disclaimer notice (not under ``--json``)."""
        if not self.json_mode:
            self.line()
            self.line(NOTICE, style="dim")

    def essentials(self) -> None:
        """Print the disclaimer's essentials: to standard error under ``--json``."""
        write = self.note if self.json_mode else self.line
        write("DISCLAIMER")
        for paragraph in ESSENTIALS:
            write(paragraph)
        write("")


def fail(output: Output, message: str, code: int = EXIT_FAILED) -> NoReturn:
    """Print an error to standard error and exit.

    Args:
        output: The command's output.
        message: The error, free of coordinates.
        code: The exit status.

    Raises:
        Exit: Always.
    """
    output.note(f"Error: {message}")
    raise typer.Exit(code)


def _first_run(context: Context, output: Output, database: Database) -> None:
    settings = SettingsRepository(database.engine, now=context.runtime.now)
    if record_first_showing(settings, context.runtime.now):
        output.essentials()


@contextmanager
def open_session(context: Context, output: Output) -> Generator[Database]:
    """Open the database, and print the disclaimer's essentials the first time.

    Args:
        context: The invocation's context.
        output: The command's output.

    Yields:
        The open database, closed when the block ends.

    Raises:
        Exit: With status 1 when the configuration or the database is unusable.
    """
    if context.paths is None or context.problem:
        fail(output, context.problem or "the configuration is unusable")
    try:
        database = open_database(context.paths)
    except DatabaseError as error:
        fail(output, str(error))
    with database:
        _first_run(context, output, database)
        yield database


@contextmanager
def open_monitor_session(context: Context, output: Output) -> Generator[Database]:
    """Open the database for a monitor command, sending one toast if it cannot be opened.

    Args:
        context: The invocation's context.
        output: The command's output.

    Yields:
        The open database, closed when the block ends.

    Raises:
        Exit: With status 1 when the configuration or the database is unusable.
    """
    if context.paths is None or context.problem:
        fail(output, context.problem or "the configuration is unusable")
    try:
        database = open_database(context.paths)
    except DatabaseError as error:
        toast = context.runtime.make_toast(context.settings)
        asyncio.run(deliver_database_refused_toast(toast, error, now=context.runtime.now()))
        fail(output, str(error))
    with database:
        _first_run(context, output, database)
        yield database


@contextmanager
def open_tolerant_session(
    context: Context, output: Output
) -> Generator[tuple[Database | None, str | None, bool]]:
    """Open the database if it can be opened, for a command that reports a failure.

    The disclaimer's essentials print the first time, and every time when the database
    cannot record that they did.

    Args:
        context: The invocation's context.
        output: The command's output.

    Yields:
        The database or ``None``, why it did not open, and whether opening created it.
    """
    if context.paths is None:
        output.essentials()
        yield None, context.problem, False
        return
    created = not context.paths.database_path.exists()
    try:
        database = open_database(context.paths)
    except DatabaseError as error:
        output.essentials()
        yield None, str(error), False
        return
    with database:
        _first_run(context, output, database)
        yield database, None, created
