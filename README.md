# Weatherbot

Weatherbot monitors hurricane threats for the places you watch using official
National Hurricane Center (NHC) and National Weather Service (NWS) products.
It gives each place a five-level threat assessment, keeps a history, and can
notify you of changes through its command line and local dashboard.

![Weatherbot dashboard during a simulated hurricane](https://github.com/nathanramoscfa/weatherbot/raw/v2.0.0/docs/images/dashboard.png)

*Demonstration data from a simulated hurricane and two public landmarks.*

Official products decide the level. Optional Claude features explain the
assessment and can answer questions about stored data. Follow official feeds
and emergency instructions for life-safety decisions. Weatherbot keeps your
places and history locally. The guides describe the data sent to
[external sources](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/DATA_SOURCES.md), [Anthropic](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/AI.md),
and [ntfy](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/NOTIFICATIONS.md).

## Status

Weatherbot 2.0.0 is released on [PyPI](https://pypi.org/project/weatherbot/2.0.0/).
The [changelog](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/CHANGELOG.md)
describes the release. Version 1 is retired. It remains available with the
exact package pin `weatherbot==1.0.0`, and its source is at
[v1.0.0](https://github.com/nathanramoscfa/weatherbot/tree/v1.0.0).

## Install

Use one of these methods. `uv` can download Python 3.13 or later if you
need a compatible interpreter. To select it explicitly, run
`uv tool install --python 3.13 weatherbot`.

```sh
uv tool install weatherbot
weatherbot --version
```

With pipx and Python 3.13 or later, run `pipx install weatherbot`.
Inside a virtual environment created with Python 3.13 or later, run
`pip install weatherbot`. Weatherbot 2 requires Python 3.13 or later, so pip
on Python 3.11 or 3.12 cannot install it. Run `weatherbot --version` to check
what your shell launches.

## Quick start

1. Run `weatherbot serve` and open <http://127.0.0.1:8765>.
2. Use **Add location** on the dashboard to start watching a place. You can
   also run `weatherbot locations add "Parliament Square" --place "Parliament Square, Nassau"`.
3. Run `weatherbot doctor` to check the installation, data, and feeds.

## Commands

Run `weatherbot COMMAND --help` for options.

| Command | What it does |
| --- | --- |
| `weatherbot fetch` | Fetch and store one cycle of official weather data. |
| `weatherbot storms` | List active storms, advisories, and the outlook. |
| `weatherbot alerts` | Show official alerts for a watched place. |
| `weatherbot status` | Show and record each place’s threat level and evidence. |
| `weatherbot replay` | Run a historical storm through the alert ladder with a replay corpus. |
| `weatherbot doctor` | Check installation, data, feeds, notifications, and service health. |
| `weatherbot check` | Run the scheduled monitor, or run one cycle with `--once`. |
| `weatherbot serve` | Run the monitor and open the local dashboard. |
| `weatherbot install-task` | Register the two Windows Task Scheduler tasks. |
| `weatherbot uninstall-task` | Stop the Windows monitor and remove both tasks. |
| `weatherbot brief` | Ask Claude for a briefing or see AI spending with `--cost`. |
| `weatherbot ask` | Ask Claude a question about stored weather data. |
| `weatherbot prune` | Preview or remove old history according to a cutoff. |
| `weatherbot report` | Export a self-contained HTML threat report. |
| `weatherbot locations` | Manage watched places. |
| `weatherbot locations add` | Add a place by coordinates or search with `--place`. |
| `weatherbot locations list` | List watched places and their coordinates. |
| `weatherbot locations remove` | Remove a place and its assessments. |
| `weatherbot locations evacuation` | Record or clear an official evacuation order for a place. |
| `weatherbot config` | Inspect configuration. |
| `weatherbot config show` | Show effective settings and where each came from. |
| `weatherbot config path` | Show the paths for settings, data, backups, and logs. |
| `weatherbot notify` | Manage and inspect notifications. |
| `weatherbot notify log` | Read stored notifications and delivery results. |
| `weatherbot notify setup` | Register or remove the Windows toast identity. |
| `weatherbot notify test` | Send a test notification through the configured channels. |

### Running unattended

On Windows, `weatherbot install-task` registers a monitor at sign-in and
an hourly fallback check. The [always-on guide](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/ALWAYS-ON.md)
covers Windows and an example for Linux.

### The dashboard

Each watched place has a card with its threat level and the reason for it.
Select a card for the official evidence, storm distances, and wind arrival
estimates where available. **Map** shows forecast tracks, cones, watches
and warnings, and optional overlays. **Replay** lets you step through past
advisories once you add a corpus. **Settings** has tabs for locations,
notifications, AI, retention, and application details.

## Documentation

- [User guide](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/GUIDE.md). Install, watch places, use the dashboard, upgrade, and uninstall.
- [Configuration](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/CONFIGURATION.md). Find each setting, its default, and its environment override.
- [Always-on setup](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/ALWAYS-ON.md). Run Weatherbot at Windows sign-in or with Linux user services.
- [Troubleshooting](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/TROUBLESHOOTING.md). Diagnose startup, stale data, notifications, AI, replay, and LAN access.
- [Migrating from 1.0.0](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/MIGRATING.md). Replace the retired installation and set up your places again.
- [AI](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/AI.md). Set up Claude, see what reaches Anthropic, and control spending.
- [Alert ladder](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/ALERT-LADDER.md). Read the five levels, the rules that decide them, and their evidence.
- [Data sources](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/DATA_SOURCES.md). See coverage by basin, official feeds, and external requests.
- [Notifications](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/NOTIFICATIONS.md). Configure desktop, browser, and phone notifications.
- [LAN mode](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/docs/LAN.md). Read the current support status and local-network setup.
- [Security policy](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/SECURITY.md). Report a vulnerability privately.

## Disclaimer

Weatherbot is for information only. Follow the NHC, NWS, and local emergency
management for official guidance. Read the full [DISCLAIMER.md](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/DISCLAIMER.md).

## Development

See [CONTRIBUTING.md](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/CONTRIBUTING.md) for checkout setup and tests.

## License

[MIT](https://github.com/nathanramoscfa/weatherbot/blob/v2.0.0/LICENSE).
