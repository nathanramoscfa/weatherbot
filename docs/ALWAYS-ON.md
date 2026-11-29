<!-- docs/ALWAYS-ON.md -->
# Running Weatherbot unattended

Keep the computer powered on, connected, and awake for continuous checks.
Weatherbot is informational. Keep receiving official alerts independently.
[Disclaimer](../DISCLAIMER.md)

## Windows

Install Weatherbot as a tool and register the two tasks from a terminal
signed in as the user who will run them. Registration uses your account
and ordinary privileges.

```powershell
uv tool install weatherbot
weatherbot install-task
weatherbot doctor --offline
weatherbot status --no-fetch
```

- `\Weatherbot\serve` starts the monitor and loopback dashboard at sign-in
  without opening a browser. In Task Scheduler, run it manually to start
  monitoring in the current session.
- `\Weatherbot\check` runs at 25 minutes past each hour. It skips fetching
  while the monitor heartbeat is fresh. If the monitor stays stale, it
  records an alarm, requests a restart, and runs a fallback check.

Both tasks may run on battery while the computer is awake. They leave a
sleeping or hibernating computer asleep. After wake, the running monitor
catches up with a fresh cycle, and the fallback allows a short grace period.
The tasks use an interactive session. Signing out ends that session.

After `uv tool upgrade weatherbot`, end and run `\Weatherbot\serve` in Task
Scheduler. Run `weatherbot doctor --offline` to inspect the tasks and
heartbeats. Use `weatherbot status --no-fetch` to read the latest stored
assessment and its age. Run `weatherbot uninstall-task` to stop the monitor
and remove both tasks.

## Linux systemd user services

This example is for Linux distributions with systemd. Weatherbot's installer
and test suite cover Windows task registration. On Linux, create and verify
these user units yourself. Replace `%h/.local/bin/weatherbot` in both services
if `command -v weatherbot` reports a different absolute path.

Save `weatherbot.service` under `~/.config/systemd/user/`.

```ini
[Unit]
Description=Weatherbot dashboard and monitor

[Service]
ExecStart=%h/.local/bin/weatherbot serve --no-open
Restart=on-failure
RestartSec=15s

[Install]
WantedBy=default.target
```

Save `weatherbot-check.service` alongside it.

```ini
[Unit]
Description=Weatherbot fallback check

[Service]
Type=oneshot
ExecStart=%h/.local/bin/weatherbot check --once --if-stale
```

Save `weatherbot-check.timer` in the same directory.

```ini
[Unit]
Description=Check Weatherbot every hour

[Timer]
OnCalendar=*-*-* *:25:00
Persistent=true

[Install]
WantedBy=timers.target
```

```sh
loginctl enable-linger "$(id -un)"
systemctl --user daemon-reload
systemctl --user enable --now weatherbot.service weatherbot-check.timer
weatherbot doctor --offline
```

Lingering lets the user manager run after logout and start at boot. Your
distribution may require administrator authorization to enable it. On Linux
the service's restart policy handles recovery, and the timer supplies a
fallback cycle. Use `journalctl --user -u weatherbot.service` to see systemd
logs. After an upgrade, run `systemctl --user restart weatherbot.service`.
To stop monitoring, run
`systemctl --user disable --now weatherbot-check.timer weatherbot.service`.
