<!-- docs/GUIDE.md -->
# Weatherbot user guide

## Install and start

Use one of these methods. `uv` can download Python 3.13 or later if you
need a compatible interpreter. To select it explicitly, run
`uv tool install --python 3.13 weatherbot`.

```sh
uv tool install weatherbot
```

With pipx and Python 3.13 or later, run `pipx install weatherbot`.
Inside a virtual environment created with Python 3.13 or later, run
`pip install weatherbot`. On Python 3.11 or 3.12, pip finds only the
retired Weatherbot 1.0.0. Run `weatherbot --version` to check what your
shell launches.

Run `weatherbot serve` in a terminal. If a browser window does not open,
visit <http://127.0.0.1:8765>. To start without opening a browser, use
`weatherbot serve --no-open`. `weatherbot doctor` checks the installation,
database, and official feeds. Add `--offline` to check local state only.

Weatherbot is informational. Use the NHC, NWS, and local emergency
management for official forecasts and instructions. Read the full
[disclaimer](../DISCLAIMER.md) before use.

## Add a place

Choose **Add location** on the empty dashboard or open **Settings →
Locations**. Enter a name and search for a place, or enter coordinates
directly. At the command line:

```sh
weatherbot locations add "Parliament Square" --place "Parliament Square, Nassau"
weatherbot locations add "Miami-Dade County Hall" --lat 25.7757 --lon -80.1966
```

If a search returns several matches, repeat the command with `--pick N`
using the number shown for the right result. Searching sends the text to
OpenStreetMap's Nominatim service. Weatherbot checks your point with NWS and
keeps the location in the local database. Outside NWS coverage, it uses
available NHC products, including applicable coastal watch and warning
segments. Check the coverage caption and the list of unavailable inputs when
you read an assessment.

## Dashboard

Choose a place's card to see its level, deciding evidence, storm details,
and recommended actions. **At least** means one or more inputs were missing
and the level is a floor. Expand **Why this level** to check the official
products and record an evacuation order when authorities issue one.
**Check now** starts a fresh check. **Export report** downloads a report.

![Dashboard with a Level 5 demonstration assessment](images/dashboard.png)

*Demonstration data: Hurricane Demo and two public landmarks.*

![Dashboard in dark mode](images/dashboard-dark.png)

*Demonstration data: the same Hurricane Demo dashboard in dark mode.*

## Map

Open **Map** for the latest snapshot. Use **Layers** to show or hide the
forecast track, cone, watch and warning segments, wind probabilities, surge,
radar, satellite, and place markers, where available. **Legend** describes the
layers you have enabled. If there are stored advisories, use the slider to
inspect one and **Back to latest** to return to the current snapshot.
OpenStreetMap serves the basemap. Radar and satellite are loaded from NOAA
when enabled. See the [data-source register](DATA_SOURCES.md).

![Map of Hurricane Demo with the layers panel open](images/map.png)

*Demonstration data: Hurricane Demo and two public landmarks.*

## Replay

1. Download `weatherbot-replay-corpus-<version>.zip` and its matching
   `.sha256` file from the
   [GitHub release](https://github.com/nathanramoscfa/weatherbot/releases).
2. Compare the expected SHA-256 in the checksum file with the archive's hash.
   On Linux, run `sha256sum -c weatherbot-replay-corpus-<version>.zip.sha256`
   in the download directory. On Windows, use
   `Get-FileHash -Algorithm SHA256 -LiteralPath "<downloaded archive>"`.
   Continue only when the hashes match.
3. Unzip to a folder you control. Use the directory with
   `corpus-manifest.json`. Set `corpus = "<absolute corpus directory>"`
   under `[web]` in `weatherbot.toml`, or launch
   `weatherbot serve --corpus "<absolute corpus directory>"`.
4. Open **Replay**, choose a storm and a watched place, and use the slider
   to step through the advisories. The included release corpus is a subset
   with wind-probability data around the two demonstration landmarks.
   Use `weatherbot replay --help` for the terminal equivalent.

![Historical replay at Parliament Square](images/replay.png)

*Demonstration using recorded advisories from Hurricane Dorian at the public
Parliament Square landmark. The Replay banner marks it as historical.*

## Storms, Alerts, and Timeline

**Storms** shows active storms, advisories, and the basin outlook. Expand a
storm for product details. The outlook can indicate a chance of development
before there is a named storm.

![Storms listing with Hurricane Demo](images/storms.png)

*Demonstration data: Hurricane Demo.*

**Alerts** shows official alerts for each place, including a separate list
of alerts outside its zones when applicable. **Timeline** collects stored
assessments, level history, and notifications. Check issuance and update times
before using an older entry.

## AI briefing and Ask

The **AI briefing** panel on the dashboard explains a stored assessment.
**Ask** answers questions about stored weather data. Both require an
Anthropic credential. Use `ANTHROPIC_API_KEY` or an `ant auth login`
profile, and keep any secret out of shell history and configuration files.
The default daily cap is $1.00 in your local time zone. Check spending
with `weatherbot brief --cost` or **Settings → AI**. Use the pause control
for a temporary stop. Set `[ai] enabled = false` and restart the service to
turn AI off. Official assessments and notifications continue without AI.
See [AI setup, data sharing, and costs](AI.md).

## Notifications

Timeline shows the local notification log. On Windows, run
`weatherbot notify setup` once to register desktop notifications.
Allow browser notifications on the local dashboard if you want them there.
Phone push is optional and uses ntfy. Set channel preferences per place or
configure quiet hours under **Settings → Notifications**. See
[notification setup and delivery details](NOTIFICATIONS.md).

## Export a report

Use **Export report** on the dashboard, or run
`weatherbot report --out report.html` from your chosen destination
directory. The HTML opens offline. To save a PDF, open the report in a
browser and choose Print, then Save as PDF. Including a stored AI briefing
is opt-in. Review any place names and other details before sharing a report.

## Settings and history

Open **Settings** to manage places, notifications, AI, and history retention.
**About** shows the effective settings, where they came from, and the full
disclaimer. Edit file-only settings in `weatherbot.toml`. An environment
override takes precedence and disables editing that key in Settings. See the
[configuration reference](CONFIGURATION.md) for when each edit applies.

![About tab in the demonstration dashboard](images/settings.png)

*Demonstration environment using the same public landmarks and Hurricane Demo.*

Retention defaults to **keep all history**. Set a retention period to enable
automatic pruning. Preview removals before applying them in Settings or with
`weatherbot prune --dry-run --days 90`. Pruning makes a database backup before
deleting history. Stop the monitor before compacting the database with
`weatherbot prune --vacuum`. If retention is configured, that command also
prunes history using the configured period. Preview those removals first.

## Run unattended

On Windows, use `weatherbot install-task` to register the monitor and hourly
fallback. The [always-on guide](ALWAYS-ON.md) explains both tasks and gives an
example for Linux.

## Access from another device

The default dashboard listens on loopback. LAN mode is **not yet supported**
until the phone rehearsal passes. See the [LAN mode guide](LAN.md) for the
current support status and setup conditions.

## Commands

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

Use `weatherbot --help` or add `--help` to a command path for its arguments
and options. Output schemas for commands that support `--json` are available
in the [schema directory](schema/).

## Where your data lives

| What | Windows | Linux |
| --- | --- | --- |
| `weatherbot.toml` | `%LOCALAPPDATA%\weatherbot\` | `${XDG_CONFIG_HOME:-~/.config}/weatherbot/` |
| Database, backups, logs, and locks | `%LOCALAPPDATA%\weatherbot\` | `${XDG_DATA_HOME:-~/.local/share}/weatherbot/` |

`WEATHERBOT_CONFIG_DIR` and `WEATHERBOT_DATA_DIR` override those defaults.
Use absolute paths. `weatherbot config path` prints the effective paths.
Keep backups and reports private if they contain identifying information.

## Upgrade or uninstall

For a uv tool install, run `uv tool upgrade weatherbot`. With pipx, use
`pipx upgrade weatherbot`. With pip, activate the virtual environment and use
`pip install --upgrade weatherbot`. Restart the monitor after upgrading,
including the Windows task if you use it. Run `weatherbot --version` and
`weatherbot doctor --offline` to verify it.

To uninstall on Windows, first run `weatherbot uninstall-task`. On Linux,
stop and disable any [user services](ALWAYS-ON.md) you created. Then run
`uv tool uninstall weatherbot`, `pipx uninstall weatherbot`, or
`pip uninstall weatherbot`, depending on how you installed it. The data and
configuration directories remain after uninstalling. Back up anything you
want to keep before deleting either directory.

## Get help

Start with [Troubleshooting](TROUBLESHOOTING.md). For security issues use the
[private reporting instructions](../SECURITY.md). Remove place coordinates,
tokens, and keys from any files, screenshots, or output you share.
