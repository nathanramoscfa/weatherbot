# src/weatherbot/services/config.py
"""Where Weatherbot keeps its state, and the settings ``weatherbot.toml`` may change.

``AppPaths`` resolves the configuration and data directories: ``WEATHERBOT_CONFIG_DIR``
and ``WEATHERBOT_DATA_DIR`` when set, else the operating system's user directories
through ``platformdirs``. The database, its backups, and the lock files live in the data
directory; ``weatherbot.toml`` lives in the configuration directory.

``Settings`` holds the logging, HTTP, engine, monitor, notification, web, AI, and
retention keys, with the precedence environment, then file, then default;
``setting_origins`` says where each effective value came from. A setting is never a
secret, a location, or a coordinate: locations live in the database, and the Anthropic
credential is the SDK's to resolve from its own environment variables or profile, never a
setting. An error names the key that is wrong and never repeats its value.
"""

import logging
import os
import re
import sys
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from ipaddress import IPv6Address, ip_address
from pathlib import Path
from typing import Annotated, Final, Literal, Self, cast
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import platformdirs
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_core import ErrorDetails

from weatherbot.models import (
    BAND_FLOORS,
    BandFloor,
    Thresholds,
)
from weatherbot.models.ladder import (
    COASTAL_REACH_MAX_KM,
    CONE_HORIZON_MAX_H,
    CONE_HORIZON_MIN_H,
    SEGMENT_END_TOLERANCE_MAX_KM,
)
from weatherbot.services.ai.pricing import PRICES
from weatherbot.services.policy import PolicySettings, QuietHours, parse_wall_time

LOGGER: Final = logging.getLogger("weatherbot.services.config")

APP_NAME: Final = "weatherbot"
CONFIG_DIR_VARIABLE: Final = "WEATHERBOT_CONFIG_DIR"
DATA_DIR_VARIABLE: Final = "WEATHERBOT_DATA_DIR"
SETTINGS_FILE: Final = "weatherbot.toml"
DATABASE_FILE: Final = "weatherbot.sqlite3"
BACKUP_DIRECTORY: Final = "backups"
CYCLE_LOCK_FILE: Final = "cycle.lock"
MIGRATE_LOCK_FILE: Final = "migrate.lock"
MONITOR_LOCK_FILE: Final = "monitor.lock"
RETENTION_LOCK_FILE: Final = "retention.lock"
LOG_DIRECTORY: Final = "logs"
LOG_FILE: Final = "weatherbot.log"
OWNER_ONLY: Final = 0o700

# The environment variable that overrides each setting, by its (table, key) in the file.
ENVIRONMENT_OVERRIDES: Final[Mapping[tuple[str, str], str]] = {
    ("logging", "level"): "WEATHERBOT_LOG_LEVEL",
    ("http", "timeout_seconds"): "WEATHERBOT_HTTP_TIMEOUT_SECONDS",
    ("engine", "coastal_reach_km"): "WEATHERBOT_ENGINE_COASTAL_REACH_KM",
    ("engine", "segment_end_tolerance_km"): "WEATHERBOT_ENGINE_SEGMENT_END_TOLERANCE_KM",
    ("engine", "cone_horizon_h"): "WEATHERBOT_ENGINE_CONE_HORIZON_H",
    ("engine", "hurricane_wind_floor_pct"): "WEATHERBOT_ENGINE_HURRICANE_WIND_FLOOR_PCT",
    ("engine", "tropical_storm_wind_floor_pct"): "WEATHERBOT_ENGINE_TROPICAL_STORM_WIND_FLOOR_PCT",
    ("engine", "development_chance_floor_pct"): "WEATHERBOT_ENGINE_DEVELOPMENT_CHANCE_FLOOR_PCT",
    ("monitor", "cycle_lock_wait_seconds"): "WEATHERBOT_MONITOR_CYCLE_LOCK_WAIT_SECONDS",
    ("monitor", "confirm_after_minutes"): "WEATHERBOT_MONITOR_CONFIRM_AFTER_MINUTES",
    ("monitor", "window_offset_minutes"): "WEATHERBOT_MONITOR_WINDOW_OFFSET_MINUTES",
    ("monitor", "window_jitter_seconds"): "WEATHERBOT_MONITOR_WINDOW_JITTER_SECONDS",
    ("monitor", "window_close_minutes"): "WEATHERBOT_MONITOR_WINDOW_CLOSE_MINUTES",
    ("monitor", "roster_poll_minutes"): "WEATHERBOT_MONITOR_ROSTER_POLL_MINUTES",
    ("monitor", "roster_interval_minutes"): "WEATHERBOT_MONITOR_ROSTER_INTERVAL_MINUTES",
    (
        "monitor",
        "roster_interval_relevant_minutes",
    ): "WEATHERBOT_MONITOR_ROSTER_INTERVAL_RELEVANT_MINUTES",
    ("monitor", "alert_interval_minutes"): "WEATHERBOT_MONITOR_ALERT_INTERVAL_MINUTES",
    ("monitor", "retry_base_minutes"): "WEATHERBOT_MONITOR_RETRY_BASE_MINUTES",
    ("monitor", "retry_count"): "WEATHERBOT_MONITOR_RETRY_COUNT",
    ("monitor", "degraded_after_failures"): "WEATHERBOT_MONITOR_DEGRADED_AFTER_FAILURES",
    ("monitor", "heartbeat_minutes"): "WEATHERBOT_MONITOR_HEARTBEAT_MINUTES",
    ("notifications", "cooldown_hours"): "WEATHERBOT_NOTIFICATIONS_COOLDOWN_HOURS",
    ("notifications", "quiet_hours_start"): "WEATHERBOT_NOTIFICATIONS_QUIET_HOURS_START",
    ("notifications", "quiet_hours_end"): "WEATHERBOT_NOTIFICATIONS_QUIET_HOURS_END",
    ("notifications", "quiet_hours_time_zone"): "WEATHERBOT_NOTIFICATIONS_QUIET_HOURS_TIME_ZONE",
    ("notifications", "toast"): "WEATHERBOT_NOTIFICATIONS_TOAST",
    ("notifications", "browser"): "WEATHERBOT_NOTIFICATIONS_BROWSER",
    ("notifications", "ntfy"): "WEATHERBOT_NOTIFICATIONS_NTFY",
    ("notifications", "ntfy_server"): "WEATHERBOT_NOTIFICATIONS_NTFY_SERVER",
    ("web", "host"): "WEATHERBOT_WEB_HOST",
    ("web", "port"): "WEATHERBOT_WEB_PORT",
    ("web", "corpus"): "WEATHERBOT_WEB_CORPUS",
    ("web", "lan"): "WEATHERBOT_WEB_LAN",
    ("web", "lan_address"): "WEATHERBOT_WEB_LAN_ADDRESS",
    ("web", "lan_hosts"): "WEATHERBOT_WEB_LAN_HOSTS",
    ("ai", "enabled"): "WEATHERBOT_AI_ENABLED",
    ("ai", "model"): "WEATHERBOT_AI_MODEL",
    ("ai", "summary_model"): "WEATHERBOT_AI_SUMMARY_MODEL",
    ("ai", "daily_cap_usd"): "WEATHERBOT_AI_DAILY_CAP_USD",
    ("ai", "change_summaries"): "WEATHERBOT_AI_CHANGE_SUMMARIES",
    ("ai", "outlook_narration"): "WEATHERBOT_AI_OUTLOOK_NARRATION",
    ("retention", "history_days"): "WEATHERBOT_RETENTION_HISTORY_DAYS",
}
_TOML_POSITION: Final = re.compile(r"\(at line \d+, column \d+\)|\(at end of document\)")


class ConfigError(Exception):
    """The configuration is unusable. The message names the key, never its value."""


def ensure_directory(path: Path) -> Path:
    """Create a directory if it is missing, owner-only (0o700) on POSIX.

    Args:
        path: The directory.

    Returns:
        The directory.
    """
    path.mkdir(mode=OWNER_ONLY, parents=True, exist_ok=True)
    if sys.platform != "win32":
        path.chmod(OWNER_ONLY)
    return path


def _override(environ: Mapping[str, str], variable: str) -> Path | None:
    value = environ.get(variable, "").strip()
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        # A relative directory would resolve against the working directory, which can be
        # the checkout: the failure that lost version 1's recorded responses.
        message = f"{variable} must be an absolute path"
        raise ConfigError(message)
    return path


@dataclass(frozen=True)
class AppPaths:
    """The configuration and data directories, and the files inside them."""

    config_dir: Path
    data_dir: Path

    @classmethod
    def resolve(cls, environ: Mapping[str, str] | None = None) -> Self:
        """Resolve the directories from the overrides, else from ``platformdirs``.

        ``platformdirs`` is asked only for a directory that has no override.

        Args:
            environ: The environment; ``os.environ`` when omitted.

        Returns:
            The paths. Nothing is created until it is used.

        Raises:
            ConfigError: An override is not an absolute path.
        """
        env = os.environ if environ is None else environ
        config_dir = _override(env, CONFIG_DIR_VARIABLE) or Path(
            platformdirs.user_config_dir(APP_NAME, appauthor=False)
        )
        data_dir = _override(env, DATA_DIR_VARIABLE) or Path(
            platformdirs.user_data_dir(APP_NAME, appauthor=False)
        )
        return cls(config_dir=config_dir, data_dir=data_dir)

    @property
    def settings_path(self) -> Path:
        """``weatherbot.toml`` in the configuration directory."""
        return self.config_dir / SETTINGS_FILE

    @property
    def database_path(self) -> Path:
        """The SQLite database in the data directory."""
        return self.data_dir / DATABASE_FILE

    @property
    def backup_dir(self) -> Path:
        """Where a database is copied before a migration."""
        return self.data_dir / BACKUP_DIRECTORY

    @property
    def cycle_lock_path(self) -> Path:
        """The lock every monitor cycle holds, in whichever process runs it."""
        return self.data_dir / CYCLE_LOCK_FILE

    @property
    def migrate_lock_path(self) -> Path:
        """The lock a process holds while it backs up and upgrades the database."""
        return self.data_dir / MIGRATE_LOCK_FILE

    @property
    def monitor_lock_path(self) -> Path:
        """The lock the one running monitor process (``serve`` or ``check``) holds."""
        return self.data_dir / MONITOR_LOCK_FILE

    @property
    def retention_lock_path(self) -> Path:
        """The lock a prune run holds so only one prune runs at a time."""
        return self.data_dir / RETENTION_LOCK_FILE

    @property
    def log_file_path(self) -> Path:
        """The rotating log file ``serve`` and ``check`` write."""
        return self.data_dir / LOG_DIRECTORY / LOG_FILE


type LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class _Section(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", allow_inf_nan=False, hide_input_in_errors=True
    )


class LoggingSettings(_Section):
    """``[logging]``."""

    level: LogLevel = Field(
        default="INFO", description="Minimum severity printed or written to the log."
    )

    @field_validator("level", mode="before")
    @classmethod
    def _upper(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value


class HttpSettings(_Section):
    """``[http]``."""

    timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        le=300,
        description="Timeout in seconds for an official-source HTTP request.",
    )


_DEFAULT_THRESHOLDS: Final = Thresholds()


def _band_floor(value: int) -> int:
    if value not in BAND_FLOORS:
        message = f"must be a band lower bound: {', '.join(map(str, BAND_FLOORS))}"
        raise ValueError(message)
    return value


class EngineSettings(_Section):
    """``[engine]``: the ladder's six thresholds, with ``Thresholds``' defaults and ranges.

    A floor is one of the wind-speed-probability band lower bounds.
    """

    coastal_reach_km: float = Field(
        default=_DEFAULT_THRESHOLDS.coastal_reach_km,
        ge=0,
        le=COASTAL_REACH_MAX_KM,
        description="Maximum distance in kilometres from a coastal watch or warning segment.",
    )
    segment_end_tolerance_km: float = Field(
        default=_DEFAULT_THRESHOLDS.segment_end_tolerance_km,
        ge=0,
        le=SEGMENT_END_TOLERANCE_MAX_KM,
        description="Maximum distance in kilometres past a coastal segment endpoint.",
    )
    cone_horizon_h: int = Field(
        default=_DEFAULT_THRESHOLDS.cone_horizon_h,
        ge=CONE_HORIZON_MIN_H,
        le=CONE_HORIZON_MAX_H,
        description="Forecast horizon in hours for testing whether the cone covers a place.",
    )
    hurricane_wind_floor_pct: int = Field(
        default=_DEFAULT_THRESHOLDS.hurricane_wind_floor_pct,
        description="Minimum hurricane-force wind probability band for the ladder rule.",
    )
    tropical_storm_wind_floor_pct: int = Field(
        default=_DEFAULT_THRESHOLDS.tropical_storm_wind_floor_pct,
        description="Minimum tropical-storm-force wind probability band for the ladder rule.",
    )
    development_chance_floor_pct: int = Field(
        default=_DEFAULT_THRESHOLDS.development_chance_floor_pct,
        description="Minimum development probability band for the nearby outlook rule.",
    )

    @field_validator(
        "hurricane_wind_floor_pct",
        "tropical_storm_wind_floor_pct",
        "development_chance_floor_pct",
    )
    @classmethod
    def _floor(cls, value: int) -> int:
        return _band_floor(value)

    def thresholds(self) -> Thresholds:
        """Build the engine's thresholds from this table.

        Returns:
            The thresholds.
        """
        return Thresholds(
            coastal_reach_km=float(self.coastal_reach_km),
            segment_end_tolerance_km=float(self.segment_end_tolerance_km),
            cone_horizon_h=self.cone_horizon_h,
            hurricane_wind_floor_pct=cast("BandFloor", self.hurricane_wind_floor_pct),
            tropical_storm_wind_floor_pct=cast("BandFloor", self.tropical_storm_wind_floor_pct),
            development_chance_floor_pct=cast("BandFloor", self.development_chance_floor_pct),
        )


class MonitorSettings(_Section):
    """``[monitor]``: how the monitor cycle and scheduler run."""

    cycle_lock_wait_seconds: int = Field(
        default=120,
        ge=1,
        le=3600,
        description="Maximum wait in seconds for another monitor cycle to release its lock.",
    )
    confirm_after_minutes: int = Field(
        default=5,
        ge=1,
        le=60,
        description="Delay in minutes before checking a held decrease in threat level.",
    )
    window_offset_minutes: int = Field(
        default=15,
        ge=1,
        le=60,
        description="Delay in minutes after a scheduled NHC product time before its window opens.",
    )
    window_jitter_seconds: int = Field(
        default=120,
        ge=1,
        le=600,
        description="Maximum random delay in seconds when a product window opens.",
    )
    window_close_minutes: int = Field(
        default=60,
        ge=1,
        le=180,
        description="Minutes after the NHC product time when polling for that window ends.",
    )
    roster_poll_minutes: int = Field(
        default=5,
        ge=1,
        le=60,
        description="Interval in minutes between roster checks within a product window.",
    )
    roster_interval_minutes: int = Field(
        default=15,
        ge=1,
        le=60,
        description="Interval in minutes between routine checks of the active storm roster.",
    )
    roster_interval_relevant_minutes: int = Field(
        default=5,
        ge=1,
        le=60,
        description="Roster check interval in minutes when at least one place is above level 1.",
    )
    alert_interval_minutes: int = Field(
        default=5,
        ge=1,
        le=60,
        description="NWS alert check interval in minutes when a covered place is above level 1.",
    )
    retry_base_minutes: int = Field(
        default=5,
        ge=1,
        le=60,
        description="Initial retry delay in minutes after a required source fails.",
    )
    retry_count: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Maximum number of retries after a required source fails.",
    )
    degraded_after_failures: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Consecutive required-source failures before the degraded-data alarm.",
    )
    heartbeat_minutes: int = Field(
        default=5, ge=1, le=60, description="Interval in minutes between runner heartbeats."
    )


LOOPBACK_HOSTS: Final[frozenset[str]] = frozenset({"127.0.0.1", "::1", "localhost"})
PRIVILEGED_PORT_MAX: Final[int] = 1023
DEFAULT_NTFY_SERVER: Final = "https://ntfy.sh"


class NotificationSettings(_Section):
    """``[notifications]``: cooldown, quiet hours, and whether toast, browser, and ntfy are on."""

    cooldown_hours: int = Field(
        default=6,
        ge=0,
        le=48,
        description="Hours to hold repeat notifications at the same threat level.",
    )
    quiet_hours_start: str = Field(
        default="",
        description="Start in 24-hour local time. An empty string disables quiet hours.",
    )
    quiet_hours_end: str = Field(
        default="",
        validate_default=True,
        description="End of quiet hours in 24-hour local time. Use 24:00 for midnight.",
    )
    quiet_hours_time_zone: str = Field(
        default="local", description="Time zone used for quiet hours."
    )
    toast: bool = Field(default=True, description="Enable Windows desktop toasts.")
    browser: bool = Field(
        default=True, description="Enable browser notifications when the tab has permission."
    )
    ntfy: bool = Field(default=False, description="Enable the optional ntfy phone channel.")
    ntfy_server: str = Field(
        default=DEFAULT_NTFY_SERVER, description="Base URL of the ntfy service."
    )

    @field_validator("ntfy_server")
    @classmethod
    def _ntfy_server(cls, value: str) -> str:
        cleaned = value.strip()
        parts = urlsplit(cleaned)
        scheme = parts.scheme.lower()
        hostname = parts.hostname
        if not hostname:
            message = "must be an https:// URL (or http:// on loopback) with a host"
            raise ValueError(message)
        if scheme == "http":
            if hostname not in LOOPBACK_HOSTS:
                message = "http:// is allowed only for loopback hosts (127.0.0.1, ::1, localhost)"
                raise ValueError(message)
        elif scheme != "https":
            message = "must use https:// (or http:// on loopback)"
            raise ValueError(message)
        if parts.username is not None or parts.password is not None:
            message = "must not include credentials"
            raise ValueError(message)
        try:
            port = parts.port
        except ValueError:
            message = "must have a valid port"
            raise ValueError(message) from None
        if port is not None and port < 1:
            message = "must have a valid port"
            raise ValueError(message)
        if parts.path not in {"", "/"}:
            message = (
                "must not include a path (set the topic in WEATHERBOT_NTFY_TOPIC, not ntfy_server)"
            )
            raise ValueError(message)
        if parts.query or parts.fragment:
            message = "must not include a query string or fragment"
            raise ValueError(message)
        return cleaned.rstrip("/")

    @field_validator("quiet_hours_start")
    @classmethod
    def _start(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ""
        parse_wall_time(cleaned, allow_24=False)
        return cleaned

    @field_validator("quiet_hours_end")
    @classmethod
    def _end(cls, value: str, info: ValidationInfo) -> str:
        cleaned = value.strip()
        start = str(info.data.get("quiet_hours_start", ""))
        if not cleaned:
            if start:
                message = "must be set when quiet_hours_start is set"
                raise ValueError(message)
            return ""
        parse_wall_time(cleaned, allow_24=True)
        if not start:
            message = "requires quiet_hours_start to be set"
            raise ValueError(message)
        if cleaned == start:
            message = "must not equal quiet_hours_start"
            raise ValueError(message)
        return cleaned

    @field_validator("quiet_hours_time_zone")
    @classmethod
    def _time_zone(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            message = "must be 'local' or an IANA time zone"
            raise ValueError(message)
        if cleaned != "local":
            try:
                ZoneInfo(cleaned)
            except (ZoneInfoNotFoundError, ValueError):
                message = "must be 'local' or a known IANA time zone"
                raise ValueError(message) from None
        return cleaned

    def quiet_hours(self, *, local_zone: tzinfo | None = None) -> QuietHours | None:
        """Resolve the quiet-hours window at this cycle's time zone, when configured."""
        if not (self.quiet_hours_start and self.quiet_hours_end):
            return None
        zone = (
            (local_zone or datetime.now().astimezone().tzinfo or UTC)
            if self.quiet_hours_time_zone == "local"
            else ZoneInfo(self.quiet_hours_time_zone)
        )
        return QuietHours.parse(self.quiet_hours_start, self.quiet_hours_end, zone)


LAN_FIELDS: Final = frozenset({"lan", "lan_address", "lan_hosts"})
_LAN_ADDRESS_REQUIRED: Final = "[web] lan_address is required when LAN mode is enabled"
_RECOVER_LAN: Final = object()
_HOST_LABEL: Final = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_HOST_LENGTH_LIMIT: Final = 253


def _lan_host(value: str) -> str:
    try:
        if "%" not in value:
            return ip_address(value).compressed
    except ValueError:
        pass
    if len(value) <= _HOST_LENGTH_LIMIT and all(
        _HOST_LABEL.fullmatch(label) for label in value.split(".")
    ):
        return value
    message = "[web] lan_hosts entries must be lowercase host names or IP addresses without ports"
    raise ValueError(message)


class WebSettings(_Section):
    """``[web]``: the local web server, optional LAN listener, and replay corpus."""

    host: str = Field(default="127.0.0.1", description="Loopback host for the local dashboard.")
    port: int = Field(
        default=8765,
        ge=0,
        le=65535,
        description="TCP port for the dashboard. Zero selects a free port.",
    )
    corpus: str = Field(
        default="",
        description="Directory containing a replay corpus. An empty string leaves replay off.",
    )
    lan: bool = Field(
        default=False,
        description="Enable a second, authenticated listener on a local network address.",
    )
    lan_address: str = Field(
        default="", description="Address of the network adapter for the LAN listener."
    )
    lan_hosts: list[str] = Field(
        default_factory=list,
        description="Additional hostnames or addresses accepted by the LAN listener.",
    )
    _lan_config_problems: tuple[str, ...] = PrivateAttr(default=())

    @property
    def lan_config_problems(self) -> tuple[str, ...]:
        """Report configuration errors recovered during a loopback-only startup."""
        return self._lan_config_problems

    @field_validator("host")
    @classmethod
    def _loopback_host(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned not in LOOPBACK_HOSTS:
            message = (
                "[web] host must be 127.0.0.1, ::1, or localhost (see [web] lan for LAN access)"
            )
            raise ValueError(message)
        return cleaned

    @field_validator("port")
    @classmethod
    def _unprivileged_port(cls, value: int) -> int:
        if 0 < value <= PRIVILEGED_PORT_MAX:
            message = "[web] port must be 0 or 1024..65535 (ports 1..1023 are privileged)"
            raise ValueError(message)
        return value

    @field_validator("corpus")
    @classmethod
    def _strip_corpus(cls, value: str) -> str:
        return value.strip()

    @field_validator("lan_address")
    @classmethod
    def _specific_lan_address(cls, value: str) -> str:
        if not value:
            return value
        message = "[web] lan_address must be a specific private or shared-space IP address"
        try:
            address = ip_address(value)
        except ValueError:
            raise ValueError(message) from None
        if (
            address.is_loopback
            or address.is_unspecified
            or address.is_multicast
            or address.is_link_local
            or address.is_global
            or address.is_reserved
            or (isinstance(address, IPv6Address) and (address.scope_id or address.ipv4_mapped))
        ):
            raise ValueError(message)
        return address.compressed

    @field_validator("lan_hosts", mode="before")
    @classmethod
    def _split_lan_hosts(cls, value: object) -> object:
        if isinstance(value, str):
            return [host.strip() for host in value.split(",")] if value.strip() else []
        return value

    @field_validator("lan_hosts")
    @classmethod
    def _validate_lan_hosts(cls, value: list[str]) -> list[str]:
        return [_lan_host(host) for host in value]

    @model_validator(mode="after")
    def _require_lan_address(self, info: ValidationInfo) -> Self:
        if self.lan and not self.lan_address:
            if info.context is not _RECOVER_LAN:
                raise ValueError(_LAN_ADDRESS_REQUIRED)
            self._lan_config_problems = (_LAN_ADDRESS_REQUIRED,)
        return self

    def with_lan_problems(self, problems: tuple[str, ...]) -> Self:
        """Copy the effective settings with sanitized startup diagnostics."""
        updated = self.model_copy()
        updated._lan_config_problems = problems  # noqa: SLF001 - private state on the same model
        return updated

    def address(self, port: int | None = None) -> str:
        """Return the ``http://...`` dashboard URL for ``self.host`` and ``port``."""
        effective_port = self.port if port is None else port
        host_text = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host_text}:{effective_port}"


DEFAULT_MODEL: Final = "claude-sonnet-5-5"


def _priced_model(value: str, key: str) -> str:
    cleaned = value.strip()
    if cleaned not in PRICES:
        message = f"[ai] {key} must be a model the price table holds: {', '.join(sorted(PRICES))}"
        raise ValueError(message)
    return cleaned


class AiSettings(_Section):
    """``[ai]``: whether AI runs, its models, its daily cap in dollars, and its features.

    Each model must be one the price table holds, because the cap cannot price another.
    The credential is never here.
    """

    enabled: bool = Field(default=True, description="Enable the optional Claude features.")
    model: str = Field(
        default=DEFAULT_MODEL, description="Claude model for briefings, Ask, and outlook narration."
    )
    summary_model: str = Field(
        default=DEFAULT_MODEL, description="Claude model for automatic change summaries."
    )
    daily_cap_usd: float = Field(
        default=1.0,
        ge=0,
        le=100,
        description="Daily Anthropic spending limit in US dollars before any one-day allowance.",
    )
    change_summaries: bool = Field(
        default=True, description="Generate a Claude summary for each changed assessment."
    )
    outlook_narration: Annotated[
        bool, Field(description="Allow Claude to narrate the official NHC outlook graphic.")
    ] = False

    @field_validator("model")
    @classmethod
    def _model(cls, value: str) -> str:
        return _priced_model(value, "model")

    @field_validator("summary_model")
    @classmethod
    def _summary_model(cls, value: str) -> str:
        return _priced_model(value, "summary_model")


RETENTION_MIN_DAYS: Final = 30
RETENTION_MAX_DAYS: Final = 3650


class RetentionSettings(_Section):
    """``[retention]``: how many days of history to keep (``0`` keeps everything)."""

    history_days: int = Field(
        default=0, description="Days of history to keep. Zero disables automatic pruning."
    )

    @field_validator("history_days")
    @classmethod
    def _days(cls, value: int) -> int:
        if value != 0 and not (RETENTION_MIN_DAYS <= value <= RETENTION_MAX_DAYS):
            message = (
                f"[retention] history_days must be 0 or {RETENTION_MIN_DAYS}..{RETENTION_MAX_DAYS}"
            )
            raise ValueError(message)
        return value


class Settings(_Section):
    """The settings: ``[logging]``, ``[http]``, ``[engine]``, ``[monitor]``, ``[notifications]``, ``[web]``, ``[ai]``, and ``[retention]``."""  # noqa: E501 - list of all eight config tables

    logging: LoggingSettings = LoggingSettings()
    http: HttpSettings = HttpSettings()
    engine: EngineSettings = EngineSettings()
    monitor: MonitorSettings = MonitorSettings()
    notifications: NotificationSettings = NotificationSettings()
    web: WebSettings = WebSettings()
    ai: AiSettings = AiSettings()
    retention: RetentionSettings = RetentionSettings()

    def policy_settings(self, *, local_zone: tzinfo | None = None) -> PolicySettings:
        """Build the notification policy's settings for a cycle."""
        return PolicySettings(
            cooldown=timedelta(hours=self.notifications.cooldown_hours),
            quiet_hours=self.notifications.quiet_hours(local_zone=local_zone),
            confirm_after=timedelta(minutes=self.monitor.confirm_after_minutes),
        )


def _key(location: tuple[str | int, ...]) -> str:
    """Spell an error location as the file does: ``[http] timeout_seconds``."""
    parts = [str(part) for part in location]
    if len(parts) == 1:
        return f"[{parts[0]}]"
    return f"[{parts[0]}] {'.'.join(parts[1:])}"


def _describe(error: ValidationError, origin: Mapping[tuple[str, str], str], source: str) -> str:
    """Name each wrong key and what is wrong with it; the input never appears."""
    problems: list[str] = []
    for item in error.errors(include_input=False, include_url=False, include_context=False):
        location = tuple(item["loc"])
        where = origin.get((str(location[0]), str(location[1]))) if len(location) == 2 else None  # noqa: PLR2004 - (table, key)
        name = where or f"{_key(location)} in {source}"
        reason = "is not a known setting" if item["type"] == "extra_forbidden" else item["msg"]
        problems.append(f"{name}: {reason}")
    return "; ".join(problems)


def parse_settings_toml(text: str, *, source: str = SETTINGS_FILE) -> dict[str, object]:
    """Parse ``weatherbot.toml`` text with ``tomllib``, reporting only position on error."""
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        # The position only: a decoder message could quote the text around it.
        position = _TOML_POSITION.search(str(error))
        where = f" {position.group(0)}" if position else ""
        message = f"{source} is not valid TOML{where}"
        raise ConfigError(message) from None


def validate_settings_document(
    document: Mapping[str, object],
    environ: Mapping[str, str] | None = None,
    *,
    source: str = SETTINGS_FILE,
    tolerate_lan_errors: bool = False,
) -> Settings:
    """Validate a parsed TOML document and merge ``WEATHERBOT_*`` environment overrides."""
    env = os.environ if environ is None else environ
    file_settings = dict(document)
    web = document.get("web")
    if isinstance(web, dict):
        file_settings["web"] = {
            key: value
            for key, value in cast("dict[str, object]", web).items()
            if key not in LAN_FIELDS
        }
    try:
        Settings.model_validate(file_settings)
    except ValidationError as error:
        raise ConfigError(_describe(error, {}, source)) from None
    # Validated above: every top-level value is one of the known tables.
    merged = {name: dict(cast("Mapping[str, object]", table)) for name, table in document.items()}
    origin: dict[tuple[str, str], str] = {}
    for (table, key), variable in ENVIRONMENT_OVERRIDES.items():
        value = env.get(variable, "").strip()
        if value:
            merged.setdefault(table, {})[key] = value
            origin[table, key] = variable
    validation_context = _RECOVER_LAN if tolerate_lan_errors else None
    try:
        return Settings.model_validate(merged, context=validation_context)
    except ValidationError as error:
        errors = error.errors(include_input=False, include_url=False, include_context=False)
        lan_keys = {("web", key) for key in LAN_FIELDS}
        if not tolerate_lan_errors or any(item["loc"][:2] not in lan_keys for item in errors):
            raise ConfigError(_describe(error, origin, source)) from None
        return _recover_lan_settings(merged, errors)


def _recover_lan_settings(
    merged: dict[str, dict[str, object]], errors: list[ErrorDetails]
) -> Settings:
    invalid_keys = {item["loc"][1] for item in errors}
    merged["web"] = {key: value for key, value in merged["web"].items() if key not in invalid_keys}
    settings = Settings.model_validate(merged, context=_RECOVER_LAN)
    problems = tuple(f"[web] {item['loc'][1]}: {item['msg']}" for item in errors)
    if "lan_address" not in invalid_keys:
        problems += settings.web.lan_config_problems
    return settings.model_copy(update={"web": settings.web.with_lan_problems(problems)})


def _read_file(path: Path) -> dict[str, object]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    return parse_settings_toml(text, source=path.name)


def load_settings(
    paths: AppPaths, environ: Mapping[str, str] | None = None, *, tolerate_lan_errors: bool = False
) -> Settings:
    """Read ``weatherbot.toml`` and the ``WEATHERBOT_*`` overrides.

    The precedence is environment, then file, then default. The configuration never
    reads the personal-data denylist or a ``.env`` file.

    Args:
        paths: Where ``weatherbot.toml`` lives; a missing file means the defaults.
        environ: The environment; ``os.environ`` when omitted.
        tolerate_lan_errors: Keep loopback usable and attach LAN startup refusals to the settings.

    Returns:
        The settings.

    Raises:
        ConfigError: The file is not TOML, names an unknown key, or holds a bad value, or
            an override holds a bad value. The message names the key, never the value.
    """
    source = paths.settings_path.name
    document = _read_file(paths.settings_path)
    return validate_settings_document(
        document, environ, source=source, tolerate_lan_errors=tolerate_lan_errors
    )


class LiveSettings:
    """Reload ``[notifications]`` and ``[retention]`` from disk while keeping startup keys.

    On ``ConfigError``, ``OSError``, or ``UnicodeDecodeError``, logs one ``WARNING``
    (without echoing file text) and returns the last good ``Settings`` until the file
    parses again.
    """

    def __init__(
        self,
        paths: AppPaths,
        environ: Mapping[str, str] | None = None,
        first: Settings | None = None,
    ) -> None:
        """Bind the settings path, environment, and initial startup ``Settings``."""
        initial = first if first is not None else Settings()
        self._paths = paths
        self._environ = environ
        self._first = initial
        self._last_good = initial
        self._warned = False

    def __call__(self) -> Settings:
        """Return ``first`` with its ``notifications`` and ``retention`` tables updated."""
        try:
            loaded = load_settings(self._paths, self._environ, tolerate_lan_errors=True)
        except (ConfigError, OSError, UnicodeDecodeError) as error:
            if not self._warned:
                self._warned = True
                LOGGER.warning(
                    "keeping last good settings; %s could not be reloaded (%s)",
                    self._paths.settings_path.name,
                    type(error).__name__,
                )
            return self._last_good
        self._warned = False
        self._last_good = self._first.model_copy(
            update={
                "notifications": loaded.notifications,
                "retention": loaded.retention,
            }
        )
        return self._last_good


type SettingOriginKind = Literal["default", "file", "environment"]
type SettingValue = str | int | float | bool


@dataclass(frozen=True)
class SettingOrigin:
    """One setting's effective value, and where it came from."""

    table: str
    key: str
    value: SettingValue | list[str]
    origin: SettingOriginKind
    variable: str
    """The environment variable that overrides it."""


def setting_origins(
    paths: AppPaths, environ: Mapping[str, str] | None = None, *, settings: Settings | None = None
) -> tuple[SettingOrigin, ...]:
    """Say every setting's effective value and its origin: environment, file, or default.

    Args:
        paths: Where ``weatherbot.toml`` lives.
        environ: The environment; ``os.environ`` when omitted.
        settings: Already resolved settings, including any LAN startup diagnostics.

    Returns:
        One entry per setting, table by table in ``Settings``' order.

    Raises:
        ConfigError: The settings do not load (``load_settings``).
    """
    env = os.environ if environ is None else environ
    settings = load_settings(paths, env) if settings is None else settings
    document = _read_file(paths.settings_path)
    entries: list[SettingOrigin] = []
    for table in Settings.model_fields:
        section = cast("_Section", getattr(settings, table))
        written = document.get(table, {})
        in_file: Mapping[str, object] = (
            cast("Mapping[str, object]", written) if isinstance(written, dict) else {}
        )
        for key in type(section).model_fields:
            variable = ENVIRONMENT_OVERRIDES[table, key]
            origin: SettingOriginKind = "default"
            if env.get(variable, "").strip():
                origin = "environment"
            elif key in in_file:
                origin = "file"
            value = cast("SettingValue | list[str]", getattr(section, key))
            entries.append(SettingOrigin(table, key, value, origin, variable))
    return tuple(entries)
