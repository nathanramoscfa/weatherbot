<!-- docs/release-readiness-2.0.0.md -->
# Weatherbot 2.0.0 — Release Readiness Record

This checklist tracks every readiness requirement for publishing Weatherbot
`2.0.0` to PyPI (Phase 9 Decision 13). Each item is filled with concrete
evidence by its owning step before the `v2.0.0` tag is cut in Step 7, and the
pull request whose merge commit `v2.0.0` tags links this document.

## Readiness checklist

| #  | Readiness item | Evidence | Owner | State |
| -- | -------------- | -------- | ----- | ----- |
| 1  | Tested dependency set (`uv.lock` upgraded, pywinrt 4 with desktop toast, capped stable majors, Python 3.13 & 3.15 CI on Ubuntu and Windows, Dependabot PRs disposed) | PR #129 (`d852d51`, 2026-11-28): `winrt-runtime>=4.2.1,<5` and projections `>=4!10.0.28000.2957,<5!0`; desktop toast passed and seen by operator (2026-11-28 04:40 UTC); 4,147 tests passed on 3.13 and 3.15 (coverage 98.85%); CI 25/25 green on Ubuntu & Windows; `tests/test_dependency_policy.py` passes; Dependabot #8, #31, #47, #107/#128, #114 disposed; issue #79 closed | Step 1 | Complete |
| 2  | Release pipeline, GitHub environments, tag ruleset, OIDC Trusted Publishers, and dry-run proof | Environments `testpypi` (`28869826909`) and `pypi` (`28869828511`) with required reviewer `nathanramoscfa`, self-review allowed, tag pattern `v*`; active tag ruleset `Protect release tags` (`28304687`) on `refs/tags/v*`; PyPI Owner (2FA), TestPyPI (2FA), and both Trusted Publishers confirmed by operator (2026-11-28); on commit `b5c25f7` (2026-11-28), the [release dry run](https://github.com/nathanramoscfa/weatherbot/actions/runs/46185441472) produced `dist` and `corpus` and passed all four built-wheel smokes (Ubuntu and Windows, Python 3.13 and 3.15). Publishing and GitHub Release creation were skipped. The [install canary](https://github.com/nathanramoscfa/weatherbot/actions/runs/46185445674) passed on both runners with PyPI still below its 2.0.0 install threshold. | Step 2 / Step 5 | Complete |
| 3  | Personal-data scan of the repository tree with the operator's local denylist | Pending final pre-tag run of `uv run python scripts/check_personal_data.py --all` with the operator's local denylist | Step 7 | Open |
| 4  | Personal-data scan of the built wheel and sdist (built into a temporary directory and extracted before scanning, bypassing the 64-member zip bound) | Pending final pre-tag build into a temporary directory, extraction, and scan with the operator's local denylist (plus CI rules via `scripts/check_dist.py`) | Step 7 | Open |
| 5  | Gitleaks secret scan over the full Git history | Pending final pre-tag `gitleaks git --redact` scan over full history | Step 7 | Open |
| 6  | Dependency audits (`pip-audit --strict` over `uv.lock`, `npm audit --audit-level=high --omit=dev`, bundled-licence check) | Step 1 baseline clean (PR #129; #79 closed by minimatch 11.0.9); dev-only advisory #121 (`picomatch <= 4.0.7`) is absent from the shipped wheel; pending final pre-tag audit in Step 7 | Step 7 | Open |
| 7  | Every disclaimer surface tied to the test that proves it | CLI first run and JSON in [test_commands.py](../tests/cli/test_commands.py), packaged text in [test_documents.py](../tests/cli/test_documents.py), dashboard footer and full text in [settings-tabs.spec.ts](../frontend/e2e/settings-tabs.spec.ts), exported HTML in [report.spec.ts](../frontend/e2e/report.spec.ts). Final release audit remains in Step 7. | Step 4 / Step 7 | In progress |
| 8  | Documentation complete | [PyPI README](../README.md), [user guide](GUIDE.md), [configuration reference](CONFIGURATION.md), [always-on setup](ALWAYS-ON.md), [troubleshooting](TROUBLESHOOTING.md), [migration](MIGRATING.md), [AI](AI.md), [alert ladder](ALERT-LADDER.md), [data sources](DATA_SOURCES.md), [notifications](NOTIFICATIONS.md), [LAN](LAN.md), [security](../SECURITY.md), [contributing](../CONTRIBUTING.md), and [six screenshots](images/). [test_docs.py](../tests/test_docs.py) checks README pins and text, relative links, Typer command coverage, settings and variables, and the PNG size budget. [test_export_config_reference.py](../tests/scripts/test_export_config_reference.py) proves check mode detects stale output and writes nothing. | Step 4 | Complete |
| 9  | Every external source re-verified live by `live-smoke.yml` within 7 days of the `v2.0.0` tag | Pending `live-smoke.yml` run URL and date within 7 days of tag | Step 7 | Open |
| 10 | Synthetic demonstration scenarios (`AL802026`, `Hurricane Demo`) and test fixtures confirmed absent from both wheel and sdist | Automated gate added in `scripts/check_dist.py` (Step 2); pending final pre-tag verification on `2.0.0` artifacts | Step 7 | Open |
| 11 | Release candidate `2.0.0rc1` published to TestPyPI, post-publish smokes green on both runners, and soaked >= 24 hours on the operator's service (`doctor` passing, no stale heartbeat) | Published on TestPyPI. All four post-publish installs passed. During the first 24 hours on the service, all 24 hourly fallback checks found the monitor healthy. [Soak and doctor results](#release-candidate-200rc1) | Steps 5–7 | Complete |
| 12 | LAN mode readiness gate (first non-loopback bind on operator's home network, phone loading dashboard & live updates via token prompt, refusals verified, startup warning logged, `doctor` web check green, `docs/LAN.md` marked supported) | Passed on `2026-12-13` with the fixed local `2.0.0rc2` wheel (`b1620837...`); `docs/LAN.md` marked supported; repeat verification on the published `2.0.0rc2` wheel runs after TestPyPI upload. [LAN mode readiness gate](#lan-mode-readiness-gate) | Step 6 | In progress |
| 13 | Rollback rehearsal (yank `2.0.0rc1` on TestPyPI, publish `2.0.0rc2` patch, roll operator service back and forward, every stage duration recorded) | Pending Step 6 rehearsal and measured durations | Step 6 | Open |
| 14 | Open issues and pull requests dispositioned | Pending final Step 7 inventory (tracking open issues #33, #95, #121, #125 and stale PR #120) | Step 7 | Open |
| 15 | Post-release install health signal (`install-canary.yml` armed and proved; GitHub 60-day schedule-inactivity disable limit documented in `docs/RELEASING.md`) | Workflow added in Step 2; armed and proved with real + simulated-failure runs after `2.0.0` publishes | Step 7 | Open |

## Release candidate 2.0.0rc1

The annotated tag `v2.0.0rc1` points to PR #136's merge commit `5fb017c`.
The build and all four wheel installs passed on Ubuntu and Windows with
Python 3.13 and 3.15. TestPyPI declined the first upload with
`invalid-publisher`. After the operator configured the pending publisher
and approved the retry, the same run published rc1, passed all four installs
from TestPyPI, and created the GitHub pre-release. [Release run, attempt 2](https://github.com/nathanramoscfa/weatherbot/actions/runs/46322193469/attempts/2)

The local denylist scan found zero matches across 172 wheel members and 173
source archive members. Both were checked again before the operator approved
the retry.
The build, downloaded distributions, TestPyPI provenance statements, and GitHub
release assets agreed on these SHA-256 digests.

| Distribution | SHA-256 |
| --- | --- |
| Wheel | `9b26e18244bc414f0734644992ca9093a65270c2041ef6a8f59730edba7dab97` |
| Source archive | `209de5f7bf3078e2d6364c77c010f9671688d3dfef2cb361a7289df5bd110276` |

TestPyPI declared Python `>=3.13` and a `text/markdown` description. Both
provenance statements identify the release workflow. All 16 GitHub targets
in the README returned HTTP 200. The operator checked the rendered README,
dashboard image, installation example and guide link. The pre-release also
includes the replay corpus and its verified checksum. [GitHub pre-release](https://github.com/nathanramoscfa/weatherbot/releases/tag/v2.0.0rc1)

The operator approved installing the verified wheel on the Windows service. At soak
start (`2026-11-30T01:01:58.097897Z`), health reported rc1, the UI present,
database revision `0010` current, and no stale heartbeat. Offline doctor
passed all eleven checks with the installed uv launcher first on PATH. On the
ordinary user PATH, only the `path` check failed because the retired Python
3.11 launcher resolves first. Task Scheduler uses the uv tool's absolute
interpreter path.

During the first 24 hours, all 24 hourly fallback checks found the monitor
healthy and all nine service cycles completed. The last healthy check before
the December 2 Windows reboot was at 17:25 UTC, more than 64 hours after
installation. By then, 65 hourly checks had found the monitor healthy, all
22 service cycles had completed, and the notification history contained zero
stale-monitor or degraded-source alarms during the soak.

At 18:03 UTC on December 2, the restarted service reported rc1 on loopback,
the UI present, database revision `0010` current and zero stale heartbeats
across 13 entries. Offline doctor again passed all eleven checks with the
installed uv launcher first on PATH. On the ordinary PATH only `path` failed.

## Local rc2 rehearsal build

On 2026-11-29 the operator selected a local `2.0.0rc2` wheel for the phone
rehearsal because published `2.0.0rc1` logs the LAN address in its startup
warning. The first local rehearsal build (`9204020b4de64ebf55a1457d86b92e8f57de16dea1007be0f90e6c77e58e47cb`,
sdist `a778836fa4a44a9d1a05ab955cf5d7e126d49c7d78b6db0ccf5f3cd2199defc5`) fixed
the startup log privacy issue, passed isolated Windows 3.13 and 3.15.0 install
checks, and surfaced a second blocking defect during the real-phone test:
browsers omit `Sec-Fetch-Site` on plain HTTP non-loopback origins, causing
cookie-authenticated writes such as **Check now** to return `403`.

After fixing `LanAuthGuard` (`5c4720b`) to accept an exact `Origin: http://<Host>`
match on plain HTTP while still refusing missing, foreign, `null`,
scheme-mismatched, or contradictory headers, the updated local `2.0.0rc2`
rehearsal distributions passed `scripts/check_dist.py --version 2.0.0rc2 --with-denylist`:

| Distribution | SHA-256 |
| --- | --- |
| Local wheel | `b1620837a5a17dda4c1fbfed92b42c1ae84d35251a3aaae2a798f20996ca0ff7` |
| Local source archive | `14acd0bc2f31ebe85f764a74eca9fd92ec7b3a08fad2dbe1b571a7a717250a3a` |

The TestPyPI release workflow will build and attest separate published `2.0.0rc2`
distributions with their own SHA-256 digests.

## LAN mode readiness gate

Rehearsed on `2026-12-13` on the operator's home network using the verified local
`2.0.0rc2` wheel (`b1620837...`) and `WEATHERBOT_WEB_TOKEN` stored in the Windows
User environment (never typed into chat, commands, files, or logs):

- **Firewall & network profile:** Windows Defender Firewall rule `Weatherbot LAN`
  created from an elevated PowerShell for inbound TCP port `8765`, scoped to the
  LAN address, `LocalSubnet`, and the `Private` profile only, with the home
  adapter set to `Private` for the rehearsal.
- **Health, log privacy, and `doctor`:** `/api/health` reported `2.0.0rc2`, UI
  present, database revision `0010` current, `stale: false`, `lan.enabled: true`,
  `lan.listening: true`, and `lan.problems: []`. The rotating service log
  contained the unencrypted-HTTP startup warning with neither the LAN address nor
  the token written to disk. `weatherbot doctor --offline --json` passed `web`
  (naming LAN mode) and 11/11 checks with the uv launcher first on `PATH` (10/11
  on ordinary `PATH`, where only legacy v1 `path` fails).
- **Ordered boundary probes against the LAN address:**
  1. `GET /` (SPA shell without credentials) returned `200`.
  2. `GET /api/health` with a valid `Bearer` token returned `200`.
  3. `GET /api/health` without credentials returned `401` (`WWW-Authenticate: Bearer`).
  4. `GET /api/health` with a foreign `Host` header returned `400`.
  5. `GET http://127.0.0.1:8765/api/health` without credentials returned `200`.
  6. Wrong `Bearer` tokens 1–5 returned `401`, and the 6th returned `429` with
     `Retry-After: 300`, while loopback continued returning `200`.
- **Phone browser verification:** A physical phone on the home Wi-Fi opened the
  LAN URL, loaded the **Connect to Weatherbot** token prompt, signed in via
  `POST /api/session` (`204`, `HttpOnly; SameSite=Strict` 30-day session cookie),
  rendered the authenticated dashboard with the **LAN mode** chip and **Live**
  SSE indicator, triggered **Check now** (`POST /api/cycles`), and received the
  live snapshot update (`2026-12-13T16:11:00Z` to `16:12:14Z`).
- **Support status & post-rehearsal preference:** [LAN.md](LAN.md) is marked
  `Supported — rehearsed on 2026-12-13`. Chosen final state for the operator's
  machine after Step 6 completes (selected on `2026-12-13` with operator
  delegation): **LAN mode off** (`[web] lan = false`, `lan_address` removed),
  `Weatherbot LAN` firewall rule removed, and the home adapter reverted to
  `Public`. Repeat LAN verification on the published `2.0.0rc2` wheel runs after
  TestPyPI publication before switching LAN mode off.

## Operator sign-off

- **Status:** Pending Step 7 readiness review.
- **Approved by:** _TBD (Step 7)_
- **Date:** _TBD (Step 7)_
- **Tagging PR:** _TBD (Step 7)_
