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
| 3  | Personal-data scan of the repository tree with the operator's local denylist | `uv run python scripts/check_personal_data.py --all` with the operator's local denylist (32 entries, never printed; `--self-test` R1 to R4 pass) on the version pull request's tree: clean, exit 0. [Final readiness audit](#final-readiness-audit) | Step 7 | Complete |
| 4  | Personal-data scan of the built wheel and sdist (built into a temporary directory and extracted before scanning, bypassing the 64-member zip bound) | `2.0.0` built from the version pull request's tree into a temporary directory and checked by `scripts/check_dist.py --version 2.0.0 --with-denylist`: allowlist clean, zero denylist matches across 188 wheel entries and 173 sdist files, exit 0. The release run's own `dist` is scanned the same way before the operator approves `pypi`. [Final readiness audit](#final-readiness-audit) | Step 7 | Complete |
| 5  | Gitleaks secret scan over the full Git history | `gitleaks git --redact` (8.30.1) over all 134 commits on every ref: no leaks, exit 0. [Final readiness audit](#final-readiness-audit) | Step 7 | Complete |
| 6  | Dependency audits (`pip-audit --strict` over `uv.lock`, `npm audit --audit-level=high --omit=dev`, bundled-licence check) | `scripts/audit_deps.py` (`pip-audit --strict` over every locked group): no known vulnerabilities. `npm audit --audit-level=high --omit=dev`: 0 vulnerabilities. `licenses:check`: 49 bundled packages on the allowlist. Development-only advisories, none in the wheel: #121 (`picomatch` 4.0.7; GitHub withdrew the advisory on 2026-11-18; closed), `cross-spawn` (fixed by #145), `minimatch` (fixed by #140), and `semver` 6.3.1 (#151, 2.0.x). [Final readiness audit](#final-readiness-audit) | Step 7 | Complete |
| 7  | Every disclaimer surface tied to the test that proves it | Each surface and its test is listed under [Disclaimer surfaces](#disclaimer-surfaces). The Python and Vitest tests passed locally (77 and 13), and the two Playwright specs passed in `main`'s `browser` job. | Step 4 / Step 7 | Complete |
| 8  | Documentation complete | [PyPI README](../README.md), [user guide](GUIDE.md), [configuration reference](CONFIGURATION.md), [always-on setup](ALWAYS-ON.md), [troubleshooting](TROUBLESHOOTING.md), [migration](MIGRATING.md), [AI](AI.md), [alert ladder](ALERT-LADDER.md), [data sources](DATA_SOURCES.md), [notifications](NOTIFICATIONS.md), [LAN](LAN.md), [security](../SECURITY.md), [contributing](../CONTRIBUTING.md), and [six screenshots](images/). [test_docs.py](../tests/test_docs.py) checks README pins and text, relative links, Typer command coverage, settings and variables, and the PNG size budget. [test_export_config_reference.py](../tests/scripts/test_export_config_reference.py) proves check mode detects stale output and writes nothing. | Step 4 | Complete |
| 9  | Every external source re-verified live by `live-smoke.yml` within 7 days of the `v2.0.0` tag | [live-smoke run on `main`](https://github.com/nathanramoscfa/weatherbot/actions/runs/49821708919) (`b52676e`, 2026-12-16): 19 passed, 2 skipped (no active storm, so no live arrival-time pair or TCP to read). 18 of the 19 register rows carry `Verified` 2026-12-16 in [DATA_SOURCES.md](DATA_SOURCES.md); `nhc-gis-archive`, the replay corpus's static source, is not a live source. The tag is due by 2026-12-23. | Step 7 | Complete |
| 10 | Synthetic demonstration scenarios (`AL802026`, `Hurricane Demo`) and test fixtures confirmed absent from both wheel and sdist | `scripts/check_dist.py` refuses `tests/` and `scripts/` in the wheel, requires the sdist's exact top level (`PKG-INFO`, `pyproject.toml`, `pyproject.toml.orig`, `README.md`, `LICENSE`, `DISCLAIMER.md`, `src`), and refuses both synthetic markers. Published `2.0.0rc2` (re-downloaded, digests matching) and local `2.0.0`: allowlist clean, no `tests/` or `scripts/` member, zero marker hits. [Final readiness audit](#final-readiness-audit) | Step 7 | Complete |
| 11 | Release candidate `2.0.0rc1` published to TestPyPI, post-publish smokes green on both runners, and soaked >= 24 hours on the operator's service (`doctor` passing, no stale heartbeat) | rc1: published on TestPyPI, all four post-publish installs passed, and soaked for more than 64 hours. [Soak and doctor results](#release-candidate-200rc1). rc2: one service process ran for 53.7 hours (54 healthy hourly fallback checks, zero stale heartbeats, `doctor` 11/11). [Soak end](#soak-end-200rc2) | Steps 5–7 | Complete |
| 12 | LAN mode readiness gate (first non-loopback bind on operator's home network, phone loading dashboard & live updates via token prompt, refusals verified, startup warning logged, `doctor` web check green, `docs/LAN.md` marked supported) | Passed on `2026-12-13` with the fixed local `2.0.0rc2` wheel (`b1620837...`); `docs/LAN.md` marked supported. Repeated on `2026-12-15` with the published `2.0.0rc2` wheel (`49bb3a64...`), then LAN mode turned off as chosen. [LAN mode readiness gate](#lan-mode-readiness-gate) | Step 6 | Complete |
| 13 | Rollback rehearsal (yank `2.0.0rc1` on TestPyPI, publish `2.0.0rc2` patch, roll operator service back and forward, every stage duration recorded) | rc1 yanked and rc2 published through the release pipeline: 3 min 05 s of pipeline time from tag to the last post-publish smoke. Service rollback to rc1 took 43.2 s and roll-forward to rc2 took 44.5 s, with the database at `0010` throughout. [Yank and patch](#release-candidate-200rc2-and-the-yank-and-patch-rehearsal), [service rollback](#service-rollback-and-roll-forward) | Step 6 | Complete |
| 14 | Open issues and pull requests dispositioned | Each of the four open issues and seven open pull requests found on 2026-12-16 has a disposition, chosen by the operator. [Dispositions](#dispositions) | Step 7 | Complete |
| 15 | Post-release install health signal (`install-canary.yml` armed and proved; GitHub 60-day schedule-inactivity disable limit documented in `docs/RELEASING.md`) | Armed and proved on `2026-12-18`: dispatch [run 50371920771](https://github.com/nathanramoscfa/weatherbot/actions/runs/50371920771) (`install-canary`) passed on `ubuntu-latest` and `windows-latest` (`OK pypi latest (uv tool) weatherbot==2.0.0`); `simulate_failure` dispatch [run 50404922505](https://github.com/nathanramoscfa/weatherbot/actions/runs/50404922505) (`install-canary (simulated failure)`) failed at "Prove the failure alarm" only after Actions failure email was re-enabled, and GitHub's failure email reached the operator's inbox at `22:51:01Z`. The 60-day inactivity limit and re-enable commands are in [RELEASING.md](RELEASING.md#weekly-install-canary). [Release 2.0.0](#release-200-post-merge-evidence) | Step 7 / Step 8 | Complete |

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
  `Public`.
- **Repeat on the published `2.0.0rc2` wheel (`49bb3a64...`, 2026-12-15):** when
  DHCP had moved the adapter to a new address, the LAN socket could not bind.
  `serve` reported `LAN socket could not bind (OSError)` while loopback and the
  monitor stayed healthy. After `lan_address` was updated, the service started
  in 10.3 s. `/api/health` reported `2.0.0rc2`, `lan.listening: true`, database
  revision `0010`, and `stale: false`. The startup warning was in
  `weatherbot.log` with neither the address nor the token.
  `doctor --offline --json` passed `web`, naming LAN mode: 11/11 with the uv
  launcher first on `PATH` and 10/11 on the ordinary `PATH`. The plain-HTTP
  cookie write returned `204` from `POST /api/session`, `200` from
  `GET /api/health`, and `204` from `DELETE /api/session` with `Origin`. The six
  ordered probes answered `200`, `200`, `401`, `400`, `200`, and `[401x5, 429]`
  with `Retry-After: 300`, while loopback kept answering `200`. LAN mode was then
  turned off as chosen.

## Release candidate 2.0.0rc2 and the yank-and-patch rehearsal

The annotated tag `v2.0.0rc2` points to PR #146's squash commit `dc5d729`
(`dc5d729953c13a05ab6bf6f53b7f712c7c2ce10b`). Its
[release run](https://github.com/nathanramoscfa/weatherbot/actions/runs/49212651698)
passed `build`, all four `smoke-built`, `publish-testpypi`, all four
`smoke-published`, and `github-release`; `publish-pypi` was skipped, as it is
for a candidate. [GitHub pre-release](https://github.com/nathanramoscfa/weatherbot/releases/tag/v2.0.0rc2)

Before the operator approved the upload, `scripts/check_dist.py --version
2.0.0rc2 --with-denylist` found zero matches across the downloaded wheel (188
zip entries) and source archive (173 files). The build log, the downloaded
`dist`, TestPyPI's JSON, TestPyPI's PEP 740 provenance (`GitHub` /
`nathanramoscfa/weatherbot` / `release.yml` / `testpypi`), and the GitHub
pre-release assets agreed on these digests:

| File | Bytes | SHA-256 |
| --- | --- | --- |
| Wheel | 864,571 | `49bb3a643cb4dfd1c27853650694fd61873061704b2da91d1a8eabeff3390fb8` |
| Source archive | 781,568 | `14acd0bc2f31ebe85f764a74eca9fd92ec7b3a08fad2dbe1b571a7a717250a3a` |
| `weatherbot-replay-corpus-2.0.0rc2.zip` | 6,653,527 | `92e57175473c97f709d91a671eebab3c4d48e2cb3fe3f1a75247851e5129678a` (matches its `.sha256`) |

Yank-and-patch timings (UTC, one clock):

| Mark | Event | Time |
| --- | --- | --- |
| `t0` | `2.0.0rc1` yank verified on TestPyPI, reason "Rehearsal of the yank-and-patch runbook" | 2026-12-14T04:29:22Z |
| `t1` | `v2.0.0rc2` pushed (`build` 20 s, `smoke-built` 4/4 in 72 s) | 2026-12-14T04:29:27Z |
| — | `publish-testpypi` (21 s) after the operator's approval in GitHub | — |
| `t2` | All four `smoke-published` green (67 s; `github-release` 15 s after) | 2026-12-14T15:17:33Z |

Pipeline time from `t1` to `t2`, without the 10 h 44 min 57 s the `testpypi`
gate waited overnight for the operator: **3 min 05 s (185 s)**, or 3 min 23 s
with `github-release`. Wall-clock time from `t0` to `t2`: 10 h 48 min 11 s.

PEP 592 behaved as documented in fresh Python 3.13 virtual environments:
`pip install --no-deps --index-url https://test.pypi.org/simple/
weatherbot==2.0.0rc1` installed the yanked rc1 and printed the yank reason
(exit 0); `pip install --no-deps --pre --index-url https://test.pypi.org/simple/
"weatherbot<2.0.0rc2"` ignored it and found no match (exit 1); and an unpinned
`--pre weatherbot` installed `2.0.0rc2` (exit 0).

## Service rollback and roll-forward

Timed on the operator's service on 2026-12-15 with the uv tool's Python 3.15.0,
the database at `0010` throughout, and no migration. LAN mode was turned off in
`weatherbot.toml` before rc1 started, because the published rc1 writes the LAN
address in its startup warning.

| Change | Window (UTC) | Duration | Read back |
| --- | --- | --- | --- |
| Install published `2.0.0rc2` | 22:46:19–22:47:35 | 75.7 s (60 s of it waited on an address DHCP had moved; a clean restart took 10.3 s) | — |
| Roll back to `2.0.0rc1` (`9b26e182...`, loopback only) | 22:50:35–22:51:19 | **43.2 s** | `/api/health` `2.0.0rc1`, `ui.present: true`, `0010`, `stale: false`, `lan.enabled: false`; `doctor` 11/11 uv-first, 10/11 ordinary |
| Roll forward to `2.0.0rc2` (`49bb3a64...`, loopback only) | 22:51:40–22:52:25 | **44.5 s** | `/api/health` `2.0.0rc2`, `ui.present: true`, `0010`, `stale: false`, `lan.enabled: false`; `doctor` 11/11 uv-first, 10/11 ordinary |

## Soak end (2.0.0rc2)

The roll-forward's process started at 2026-12-15T22:52:06Z and was still
serving at 2026-12-18T04:36:07Z, 53.7 hours later. At that point `/api/health`
reported `2.0.0rc2`, `ui.present: true`, revision `0010` current,
`corpus: true`, `lan.enabled: false`, `stale: false`, all 13 heartbeats
fresh, and the scheduler's last success four minutes earlier.
`doctor --offline --json` passed 11/11 (exit 0) with the uv launcher first on
`PATH`. On the ordinary `PATH`, only `path` fails, because the retired Python
3.11 launcher still resolves first, as at every earlier readback. The service
log, read as counts only, shows 54 consecutive healthy hourly fallback checks
from 23:25Z on December 15 to 04:25Z on December 18, and no stale-monitor or
degraded-source alarm.

## Final readiness audit

Run on 2026-12-16 and 2026-12-18 on the branch `feature/phase09-step7-release`,
whose tree the `v2.0.0` tag will build:

- **Gitleaks:** `gitleaks git --redact` 8.30.1 over all 134 commits on every
  ref found no leaks (exit 0).
- **Repository tree:** `uv run python scripts/check_personal_data.py --all`,
  with the operator's local denylist (32 entries), was clean (exit 0). The
  `--self-test` rules R1 to R4 passed. No value is printed by either.
- **Built files:** `2.0.0` was built into a temporary directory
  (`npm --prefix frontend run build`, then `uv build --out-dir`), and
  `scripts/check_dist.py --version 2.0.0 --with-denylist` passed (exit 0):
  wheel 864,529 bytes with 188 entries, sdist 781,468 bytes with 173 files,
  zero denylist matches, zero synthetic markers, no `tests/` or `scripts/`.
  A rebuild after #145 and #140 merged produced byte-identical files (wheel
  `b45bfe1e184797053e096323bc6b201642d23e9ded1c574aaf5e099e5b991e79`, sdist
  `8053e1c9fa2240c77a8b46f64f03d8a41dd8b3cdd1b1c7e147a8d83bf72a10b6`), so the
  two development-only lock updates change nothing that ships. The release run
  builds its own files, which are scanned the same way, and whose digests are
  matched to the build log before the operator approves `pypi`.
- **Published rc2 files:** `v2.0.0rc2`'s wheel and sdist were downloaded again
  from the GitHub pre-release. Their SHA-256 matched the table above, and
  `check_dist.py --version 2.0.0rc2 --with-denylist` was clean (exit 0), with
  no `tests/`, `scripts/`, fixture, recording, or synthetic-marker member.
- **Python audit:** `uv run python scripts/audit_deps.py` (`pip-audit --strict`
  over every locked group, hashed, without installing) found no known
  vulnerabilities.
- **Frontend audit:** `npm --prefix frontend audit --audit-level=high
  --omit=dev` found 0 vulnerabilities, and `npm --prefix frontend run
  licenses:check` verified the 49 bundled packages. The full audit, development
  tooling included, named four development-only advisories:
  - `picomatch` 4.0.7: GitHub withdrew GHSA-fc5q-39xc-vjpf on 2026-11-18, and
    #121 is closed.
  - `cross-spawn` 7.0.6, critical, on Windows only: fixed by Dependabot #145,
    merged as `4e6e6cb`.
  - `minimatch` 11.0.9, low: fixed by Dependabot #140.
  - `semver` 6.3.1, moderate, published 2026-12-15: #151, for 2.0.x.

  None is in the wheel, which holds no Node package source.
- **Live sources:** [live-smoke](https://github.com/nathanramoscfa/weatherbot/actions/runs/49821708919)
  on `main` (`b52676e`) passed with 19 tests passed and 2 skipped. The skips
  are the active storm's arrival-time pair and its TCP, which need an active
  storm. The archived arrival-time pair was fetched live and parsed. The run
  covered every live register source (18 of 19 rows), so each of those rows
  now reads `Verified` 2026-12-16.

## Disclaimer surfaces

| Surface | Test that proves it |
| --- | --- |
| The CLI's first run | `tests/cli/test_commands.py::test_the_first_command_shows_the_disclaimer_once_and_records_the_time` |
| Every read command: text ends with the notice; every `--json` document carries `disclaimer` | `tests/cli/test_commands.py` (`locations` round trip, `fetch`, `storms`, `alerts`, `doctor`, and `test_under_json_the_disclaimer_goes_to_standard_error`), `tests/cli/test_status.py::test_status_json_holds_each_location_and_validates_against_its_schema` |
| The web footer on every page, every assessment view included, and its link to the full text | `frontend/src/app/AppShell.test.tsx` ("renders the eight routes … and footer notice"), `frontend/src/pages/Settings.test.tsx` (the full disclaimer), `frontend/e2e/settings-tabs.spec.ts` (the footer's link while open), `tests/web/test_web_app.py::test_health_endpoint_reports_process_database_scheduler_and_heartbeats` (`notice`) |
| The report | `tests/services/test_report_render.py::test_render_report_covers_every_alert_level_and_contains_no_forbidden_tags`, `tests/web/test_api_report.py`, `frontend/e2e/report.spec.ts` (`report-notice` offline) |
| `README.md` | `tests/test_docs.py::test_readme_keeps_its_pinned_needles` (`DISCLAIMER.md`) |
| `DISCLAIMER.md` in the wheel and the sdist | `scripts/check_dist.py`'s required members (`weatherbot/DISCLAIMER.md`, sdist `DISCLAIMER.md`), `tests/scripts/test_check_dist.py`, `tests/cli/test_documents.py::test_the_packaged_disclaimer_is_the_repositorys_byte_for_byte` |

## Dispositions

The operator chose these on 2026-12-16 for everything open that day.

| Item | Disposition |
| --- | --- |
| Issue #33, surge and extreme-wind products on the ladder | Open for 2.x: a ladder question, and 2.0.0 changes no rule (Phase 9 Decision 1). |
| Issue #95, conditional tile proxy | Open: its condition has not arisen. `test_osm_referer_live` passed in the live smoke on 2026-12-16. |
| Issue #121, `picomatch` development advisory | Closed: GitHub withdrew the advisory on 2026-11-18, and the package is development-only. |
| Issue #125, Settings `id="ai"` scroll race | Open for 2.0.x: latent, and `main`'s `browser` job is green. |
| PR #120, stale roadmap refresh | Closed: superseded by each later step's kit and ladder refresh. |
| PR #145, `cross-spawn` 7.1.2 (development only) | Merged before the release (`4e6e6cb`). |
| PR #140, `minimatch` 11.0.10 (development only) | Merged before the release. |
| PR #141, workflow actions (`setup-uv` 10.4.2, `setup-node` 7.2.0) | Deferred to 2.0.x: it is red, and it would move `release.yml`'s rehearsed pins. |
| PR #144, `uv_build` floor `>=0.13.15` | Deferred to 2.0.x: the release build already resolves the newest 0.13.x. |
| PR #148, npm minor and patch group | Deferred to 2.0.x: it changes the shipped dashboard's packages after the rc2 soak. |
| PR #149, Python minor and patch group | Deferred to 2.0.x: it is red. Fresh installs already take these versions, and the release's `smoke-built` installs the newest dependencies. |
| Issue #151, `semver` development advisory (opened 2026-12-16) | Open for 2.0.x: development-only, absent from the wheel. |

## Operator sign-off

- **Status:** Signed. The operator reviewed this record's summary in Phase 9
  Step 7 and approved it for the `2.0.0` release before the version pull request
  opened. Rows 1 to 14 were complete at sign-off; row 15's post-upload canary
  and alarm proof is recorded below.
- **Approved by:** `nathanramoscfa`, the operator and sole maintainer
- **Date:** 2026-12-18
- **Tagging PR:** [#152](https://github.com/nathanramoscfa/weatherbot/pull/152), whose
  merge commit `v2.0.0` tags after the operator's yes

## Release 2.0.0 (post-merge evidence)

Recorded in Phase 9 Step 8 from Step 7's post-release readbacks (`2026-12-18`, UTC):

- **Tag and release run:** Annotated tag `v2.0.0` (`"Weatherbot 2.0.0"`) peels to
  PR #152's squash commit `f6e83c6` (`f6e83c6d4d4f89fdb6bba73e44e8466c2a8416df`),
  pushed at `15:41:15Z`.
  [Release run 50329291544](https://github.com/nathanramoscfa/weatherbot/actions/runs/50329291544)
  attempt 1 failed `publish-pypi` with PyPI's `invalid-publisher` (no upload);
  after the operator registered the PyPI trusted publisher
  (`nathanramoscfa/weatherbot`, `release.yml`, environment `pypi`), re-ran the
  failed jobs on the same tag (`gh run rerun --failed`), and approved the `pypi`
  deployment in GitHub's UI, attempt 2 passed `build`, all four `smoke-built`,
  `publish-pypi` (`16:09:14Z`–`16:09:33Z`), all four `smoke-published`
  (`16:09:36Z`–`16:11:12Z`, each logging `OK pypi (uv tool) weatherbot==2.0.0`
  and `OK pypi (pip) weatherbot==2.0.0`), and `github-release`
  (`16:11:20Z`–`16:11:32Z`), with `publish-testpypi` skipped.
- **Pre-approval scan and matching digests:** `scripts/check_dist.py --version 2.0.0
  --with-denylist` reported zero findings across the downloaded wheel (188 zip
  entries) and sdist (173 files). Local builds (byte-identical across two builds),
  the `build` log, the `dist` artifact, PyPI's JSON and PEP 740 provenance
  (`GitHub` / `nathanramoscfa/weatherbot` / `release.yml` / `pypi`), and the
  [GitHub Release](https://github.com/nathanramoscfa/weatherbot/releases/tag/v2.0.0)
  (Latest, not pre-release) agreed on every SHA-256:

  | File | Bytes | SHA-256 |
  | --- | --- | --- |
  | `weatherbot-2.0.0-py3-none-any.whl` | 864,529 | `b45bfe1e184797053e096323bc6b201642d23e9ded1c574aaf5e099e5b991e79` |
  | `weatherbot-2.0.0.tar.gz` | 781,468 | `8053e1c9fa2240c77a8b46f64f03d8a41dd8b3cdd1b1c7e147a8d83bf72a10b6` |
  | `weatherbot-replay-corpus-2.0.0.zip` | 6,653,527 | `92e57175473c97f709d91a671eebab3c4d48e2cb3fe3f1a75247851e5129678a` |
  | `weatherbot-replay-corpus-2.0.0.zip.sha256` | 101 | `2342d88f09c69a4d88a7c5a48fdf2134b70a1f364840cdd66e27f0592c4131be` |

- **PyPI readback:** [PyPI 2.0.0](https://pypi.org/project/weatherbot/2.0.0/) lists
  `2.0.0` as latest with `requires_python >=3.13`,
  `Development Status :: 5 - Production/Stable`, and a `text/markdown` description
  byte-equal to `v2.0.0:README.md`; the operator confirmed the rendered page.
- **Operator service upgrade:** Upgraded from `2.0.0rc2` to PyPI `2.0.0` on uv's
  managed CPython 3.15.0 in **42.7 s** (`19:27:46Z`–`19:28:28Z`, away from `:25`).
  `/api/health` reported `2.0.0`, `ui.present: true`, database `0010` current,
  `corpus: true`, `stale: false`, LAN off, and 13 fresh heartbeats.
  `doctor --offline --json` passed `11/11` with uv's tool bin first on `PATH`
  (`10/11` on ordinary `PATH`, where only legacy v1 `path` fails). All 171
  installed files matched the PyPI wheel's `RECORD` hashes.
- **Install canary and alarm proof (closes row 15):**
  - Real run [50371920771](https://github.com/nathanramoscfa/weatherbot/actions/runs/50371920771)
    (`19:29:55Z`): succeeded on `ubuntu-latest` and `windows-latest`, each logging
    `OK pypi latest (uv tool) weatherbot==2.0.0`.
  - First `simulate_failure` run [50372231262](https://github.com/nathanramoscfa/weatherbot/actions/runs/50372231262)
    (`19:31:33Z`) failed at "Prove the failure alarm" only and logged a web
    notification, revealing that GitHub Actions failure emails had been disabled
    since `2026-11-13`.
  - After the operator re-enabled Actions email (failed workflows only), second
    `simulate_failure` run [50404922505](https://github.com/nathanramoscfa/weatherbot/actions/runs/50404922505)
    (`22:49:26Z`) failed at `22:50:41Z`, and GitHub's failure email
    `"[nathanramoscfa/weatherbot] Run failed: install-canary - main (f6e83c6)"`
    arrived in the operator's inbox at `22:51:01Z`.
- **Version 1.0.0 decision (Decision 17):** On `2026-12-18`, the operator yanked
  `1.0.0` (wheel and sdist) on PyPI with reason
  `"Retired: install weatherbot 2.x (Python 3.13 or later), or pin ==1.0.0"`.
  Verified in fresh environments: `pip install weatherbot==1.0.0` on Python 3.13
  installs with the yank warning and reason, while an unpinned Python 3.12 dry run
  refuses to fall back to `1.0.0` and reports that `2.0.0` requires Python `>=3.13`.
  [MIGRATING.md](MIGRATING.md) notes the yank warning on pinned `1.0.0` installs.
