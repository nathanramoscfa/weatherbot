<!-- docs/MIGRATING.md -->
# Moving from Weatherbot 1.0.0 to 2.0

Version 2 is a rewrite. Follow the [user guide](GUIDE.md) to install it and
add your places again. Version `1.0.0` is retired and yanked on PyPI so
unpinned installs on Python 3.11 or 3.12 do not fall back to it; the old
package remains installable with the exact pin `weatherbot==1.0.0` (pip prints
a yank warning with the retirement note) and its source is at the
[v1.0.0 tag](https://github.com/nathanramoscfa/weatherbot/tree/v1.0.0).
Keep any old installation in its own environment.

## Commands

| Version 1 | Version 2 |
| --- | --- |
| `weatherbot run` | `weatherbot serve` for the monitor and dashboard, or `weatherbot check` for the monitor alone. |
| `weatherbot run --once` | `weatherbot check --once`. |
| `weatherbot ai-analysis` | `weatherbot brief` for a briefing, or `weatherbot ask` for a question. |
| `weatherbot test-alert` | `weatherbot notify test`. |
| `weatherbot check-coverage` | `weatherbot locations add` checks coverage at the point. Run `weatherbot doctor` to check the feeds. |
| `weatherbot show-map` | Run `weatherbot serve` and open **Map**. |
| `weatherbot state` | Run `weatherbot status` for the current assessment and use **Timeline** for history. Use `weatherbot prune --dry-run` before pruning. |
| `weatherbot debug` | Start with `weatherbot doctor`. Use `--offline` for local checks or `weatherbot --verbose COMMAND` for additional diagnostics. |

## Move your settings

1. Add each place with `weatherbot locations add` or **Settings →
   Locations**. Version 1's `.env` entries `HOME_LAT` and `HOME_LON` were a
   single home point. Version 2 stores watched places in its database.
2. Find `weatherbot.toml` with `weatherbot config path`. Use the
   [configuration reference](CONFIGURATION.md) when re-entering preferences.
3. For optional AI, create an Anthropic credential or use an `ant auth login`
   profile. Keep the credential out of shell history and configuration files.
   The old `OPENAI_API_KEY` has no use in version 2. [AI setup](AI.md)

Keep old state, reports, and cache separately if you need them. Version 2
starts with a fresh database and does not import those files.

Version 1 offered AI-generated threat assessments and an AI web-search
fallback outside NOAA coverage. Version 2 uses official NHC and NWS products
for every level and uses Claude for explanation of stored data. The
[data-source register](DATA_SOURCES.md) lists the supported basins and data
limits. If an official input is missing, the assessment identifies the gap.

## Retire the old executable

Stop the old monitor and disable any scheduler entry you created for it.
Uninstall via the package manager and interpreter that own it, for example
`python -m pip uninstall weatherbot` inside the old virtual environment.
Remove stale PATH entries or put the version 2 tool directory first. Start a
new shell and run `weatherbot --version` and `weatherbot doctor --offline`.
The `path` check reports executable shadowing.
