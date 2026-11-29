<!-- docs/TROUBLESHOOTING.md -->
# Troubleshooting Weatherbot

Use `weatherbot doctor --offline` for local checks without contacting feeds
or validating an Anthropic credential. Use `weatherbot config show` to see
where an effective setting came from. Treat a stale or incomplete assessment
as informational and check official guidance directly. [Disclaimer](../DISCLAIMER.md)

## The dashboard does not open

Run `weatherbot doctor --offline` and check the `web` result. Run
`weatherbot serve` and open the address it prints, normally
<http://127.0.0.1:8765>. Check `[web] host` and `port` in
`weatherbot config show`. If another process owns the port, choose a
different unprivileged port and restart. Keep the host on loopback for
local use. Check firewall rules or security software if the listener
starts but the browser times out. A Windows scheduled task keeps the
dashboard available without opening a browser.

## The dashboard shows stale data

Run `weatherbot doctor` and read the heartbeat and source failures. Check
that the monitor is running and the network is connected. Use
`weatherbot status --no-fetch` to read stored data and its age, or use
**Check now** once connectivity returns. After sleep, allow time for the
resume cycle. On Windows, verify both tasks in the
[always-on guide](ALWAYS-ON.md).

## No Windows toast

Run `weatherbot doctor --offline` and check the toast identity. Run
`weatherbot notify setup` and then `weatherbot notify test` in your
signed-in Windows session. Check that Windows permits notifications from
Weatherbot, that Do Not Disturb is off, and that the channel is enabled
globally and for the place. See the
[notification guide](NOTIFICATIONS.md) for quiet hours and delivery results.

## No phone notification

Run `weatherbot doctor --offline` and read the `ntfy` check. Use
`weatherbot notify test` and `weatherbot notify log` to distinguish a
delivery failure from a muted channel. Confirm the phone subscription,
notification permissions, per-place minimum level, and quiet hours. If
you changed the topic or token, start a fresh terminal and restart the
monitor so they inherit it. [Notification setup](NOTIFICATIONS.md)

## AI is paused, capped, or refuses a request

Run `weatherbot doctor` and read the `ai` result. Check
`weatherbot brief --cost` and **Settings → AI** for the cap, allowance, and
pause controls. If the credential has expired or was rejected, update it
as described in the [AI guide](AI.md) and restart the monitor. If only one
answer was declined or withheld, read the official evidence in
**Why this level**.

## Database migration failed at startup

Run `weatherbot doctor --offline` and record the database revision and
expected head reported by the installation. Use `weatherbot config path`
to find the database and migration backups. Check available disk space,
write permissions, and whether a second installation is trying to use the
same database. Stop the monitor before copying the database or recovering
from a backup. Use a Weatherbot version compatible with the revision you
restore. Keep the original and the backup until you verify the restored
copy with `doctor`. [Upgrade and data paths](GUIDE.md#upgrade-or-uninstall)

## The shell still runs version 1

Run `weatherbot doctor --offline` from the known version 2 installation
if the command on your PATH has no `doctor` subcommand. The `path` check
reports when another executable shadows it. Use `Get-Command weatherbot -All`
in PowerShell or `command -v weatherbot` on Linux to locate the selected
binary. Remove the old installation using its package manager or put the
version 2 tool directory first on PATH. Open a fresh terminal and run
`weatherbot --version`. [Migration guide](MIGRATING.md)

## Pip installed 1.0.0

Run `weatherbot doctor --offline` once version 2 is available. If your
current executable has no `doctor`, run `weatherbot --version` and check
the installer interpreter with `python -m pip --version`. Python 3.11 and
3.12 match the retired package. Use a virtual environment with Python
3.13 or later or run `uv tool install --python 3.13 weatherbot`.

## Replay asks for a corpus

Run `weatherbot doctor --offline` to check the installation and paths.
Follow the [replay setup](GUIDE.md#replay) to download and verify the
archive. Point the server at the extracted directory containing
`corpus-manifest.json`, restart it, and open **Replay** again.

## LAN mode refuses to start or the phone cannot connect

Run `weatherbot doctor --offline` on the host and read the `web` check.
See the [LAN guide](LAN.md) for the current support status and instructions
for checking the address and port, the Private firewall profile, and the
phone's network. Enter the token only into the password
prompt. Keep local access on loopback while diagnosing refusals.

## Report a problem

Run `weatherbot doctor --offline` and identify the failing check. In a public
[GitHub issue](https://github.com/nathanramoscfa/weatherbot/issues/new), include
the version, OS, steps, and a short redacted excerpt. Replace locations with
the [public landmarks](../scripts/public_landmarks.toml) and remove coordinates,
place names, private network addresses, tokens, topics, keys, prompts, and
local user paths from both text and screenshots. Avoid attaching databases,
configuration files, or full logs. Report vulnerabilities through the
[private security channel](../SECURITY.md).
