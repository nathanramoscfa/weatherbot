<!-- docs/LAN.md -->
# LAN mode

**Status: Supported — rehearsed on 2026-12-13.**

LAN mode lets you open the Weatherbot dashboard from a phone on your trusted
home network. It adds a listener on one LAN address alongside the local
dashboard. It uses unencrypted HTTP. Keep it off on shared networks, and
avoid public access, router port forwarding, and public reverse proxies.

See the [configuration reference](CONFIGURATION.md) for the LAN settings
and the [always-on guide](ALWAYS-ON.md) for restarting the Windows task.

## Set up LAN mode on Windows

1. Generate a token in your own terminal.

   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(24))"
   ```

   Open the Windows **Environment Variables** dialog
   (`rundll32.exe sysdm.cpl,EditEnvironmentVariables`). Add
   `WEATHERBOT_WEB_TOKEN` under **User variables** and paste the generated value
   there. Keep it out of commands, shell history, URLs, and `weatherbot.toml`.

2. Run `ipconfig` and find the address of the adapter connected to your home
   network. Use `weatherbot config path` to find `weatherbot.toml`. Replace the
   documentation address below with your own. If you use a hostname from the
   phone, add it in lowercase to `lan_hosts`. Hostnames must already resolve
   on the phone.

   ```toml
   [web]
   lan = true
   lan_address = "192.0.2.20"
   # lan_hosts = ["weather-station.home"]
   ```

3. Confirm your home network connection uses the **Private** Windows network
   profile (under **Settings → Network & internet** or with
   `Get-NetConnectionProfile` / `Set-NetConnectionProfile -NetworkCategory Private`),
   because Windows Defender Firewall ignores `-Profile Private` rules while an
   adapter is marked **Public**. From an elevated PowerShell, allow inbound TCP
   on the Private profile for your LAN address and the dashboard port only.
   Replace the example address and use your configured port if it differs from
   8765.

   ```powershell
   New-NetFirewallRule -DisplayName "Weatherbot LAN" -Direction Inbound `
     -Action Allow -Protocol TCP -Profile Private -LocalAddress 192.0.2.20 `
     -LocalPort 8765 -RemoteAddress LocalSubnet
   ```

   Windows may show a firewall prompt on the desktop at the first LAN start.
   Choose only the Private network for Weatherbot. **Cancel** can create
   explicit block rules for the program, which override the port rule.
   Check Windows Defender Firewall's inbound rules if the phone times out.

4. Restart `\Weatherbot\serve` in Task Scheduler so it inherits the updated
   environment and configuration. Run `weatherbot doctor --offline`. The
   `web` check names LAN mode and its address when the socket is listening.
   It reports a bad configuration or a listener that failed to bind. The
   dashboard's **LAN mode** chip shows the configured address.

5. With your phone on the same network, open `http://192.0.2.20:8765/`,
   substituting your LAN address and port. Enter the token in the password
   field. The dashboard reloads and reconnects its live event stream.

For a configured IPv6 address, put brackets around the address in the URL.
Use a fixed dashboard port for the firewall rule and phone bookmark.

## Access, rotation, and shutdown

Anyone on the network who obtains the token can read your locations, change
settings, spend the AI allowance, and prune history. HTTP exposes traffic to
anyone able to observe it. The browser uses an HTTP-only, same-site cookie for
up to 30 days. Use [ntfy](NOTIFICATIONS.md) for phone notifications because the
browser's notification API requires a secure context.

To revoke sessions, generate a new token, replace the Windows User variable,
and restart `\Weatherbot\serve`. Enter the new token on each phone.

To turn LAN mode off, set `[web] lan = false` and remove the
`WEATHERBOT_WEB_LAN` override if you set it. Restart the task, remove the
**Weatherbot LAN** firewall rule if you no longer need it, and revert your
adapter's Windows network profile if you switched it to Private only for LAN
mode.
