<!-- docs/phase09-qa-findings.md -->
# Phase 9 QA Findings Ledger — Release 2.0

This ledger records every judgement call, surfaced defect, triage class, preventive guard, release 2.0.0 evidence receipt, nested `--post` sweep duration, exact-vs.-growth-proof check rule, and pre-ship item destination across Phase 9 (`v2.0.0`). Every finding has a concrete destination (fixed in-phase, tracked as a GitHub issue, or assigned to the `2.0.x` maintenance line); none is left open without a destination.

## PR #124 — Phase 9 Roadmap

- **Summary:** Authored `docs/roadmap/phase09-roadmap.md` in PR #124 (`e54f8cd`, `2026-11-19`) breaking Phase 9 (Release 2.0) into eight sequential steps (`Step 1` through `Step 8`) with 56 static checks and the 32-row V1–V8 post-implementation verification matrix (`88` total checks in `--post`), pinned `roadmodel 0.2.116`, and recorded the Phase 9 departures, `v2.0.0rc2` tag row, and published-package health signal in `docs/roadmap/ROADMAP.md`.
- **Findings, classes, and guards:**
  - **Settings `#retention` fragment scroll race (`settings-tabs.spec.ts:106`, Implementation bug):** `id="retention"` matched the `#retention` tab hash, letting Chromium's fragment navigation jump `scrollY` during brief layout heights on `390×844`. Fixed in PR #124 by renaming the section id to `retention-settings`; left `id="ai"` tracked in GitHub issue #125 (`2.0.x`). Guard: `frontend/e2e/settings-tabs.spec.ts` asserts `scrollY === 0` across every Settings tab hash.
  - **Version-bump traps in recorded/corpus manifests (Spec rot / upstream audit):** `tests/contract/test_recorded_fixtures.py` and `scripts/fetch_replay_corpus.py` required manifests' `user_agent` to equal the live `USER_AGENT`, which would break on the first version bump. Planned in Decision 15 and fixed in Step 2 so manifests validate User-Agent shape with any PEP 440 version without rewriting cached manifests.
- **Disposition:** Merged in PR #124 (`e54f8cd`, `2026-11-19`); superseded stale PR #120 (closed in Step 7).

## Step 1 — What ships is what CI tests (PR #129)

- **Summary:** Upgraded Windows toast bindings to pywinrt 4 (`winrt-runtime>=4.2.1,<5` and projections `>=4!10.0.28000.2957,<5!0` with `sys_platform == 'win32'`, updated `services/toast.py` for `create_toast_notifier` and integer `HResult`, verified with a real operator desktop toast on `2026-11-28`), upgraded `uv.lock`, capped every non-calendar runtime requirement `>=1.0` below its next major, added Python `3.15` to `ci.yml`'s `test` and `package` matrices (keeping `test (ubuntu-latest)` and `test (windows-latest)` names for 3.13) and classifiers `3.13`–`3.15`, added `tests/test_dependency_policy.py`, updated `uv_build>=0.13.8,<0.14`, converted Phase 6 Check 1 and Phase 8 Check 52 to tagged reads, applied frontend minor/patch updates, and disposed Dependabot PRs #8, #31, #47, #107/#128, #114 and issue #79.
- **Findings, classes, and guards:**
  - **Anthropic SDK HTTP 503 mapping (`anthropic 2.14.0`, Implementation bug):** HTTP 503 now raises `ServiceUnavailableError`, mapped to `overloaded` in `services/ai/errors.py`. Updated tests in PR #129; guard: `tests/ai/test_ai_client.py` pins the status mapping.
  - **`types-psutil` win32 `pcputimes` typing gap (Implementation bug):** Updated `scripts/measure_idle.py` to read CPU times through a small `Protocol`. Guard: `pyright` runs on both Windows and Linux in `ci.yml` and `--py`.
  - **Stale v1 `src/weatherbot.egg-info` on local checkout (Process improvement):** Removed with operator approval so editable/wheel discovery reflects v2 only. Guard: `scripts/check_dist.py` and isolated wheel smokes in Step 2.
- **Disposition:** Merged in PR #129 (`d852d51`, `2026-11-28`).

## Step 2 — The release pipeline (PR #131)

- **Summary:** Added `scripts/set_version.py`, `scripts/check_dist.py`, `scripts/release_smoke.py`, `tests/test_release_metadata.py`, `tests/scripts/test_check_dist.py`, `tests/scripts/test_release_smoke.py`, `tests/test_release_workflow.py`, `.github/workflows/release.yml`, `.github/workflows/install-canary.yml`, `docs/RELEASING.md`, and `docs/release-readiness-2.0.0.md`; wired `scripts/check_dist.py` into `ci.yml`'s `package` job; made `tests/test_cli.py`, `tests/contract/test_recorded_fixtures.py`, and `scripts/fetch_replay_corpus.py` version-agnostic; configured GitHub environments `testpypi` (`28869826909`) and `pypi` (`28869828511`) and tag ruleset `Protect release tags` (`28304687`); and proved both the `release.yml` dry run (`46185441472`) and pre-2.0 `install-canary.yml` dispatch (`46185445674`).
- **Findings, classes, and guards:**
  - **Minified Vite asset false positives on generic R2 coordinate scan (Implementation bug):** Third-party Leaflet Mercator pole constants and `lucide-react` SVG coordinates inside built `web/static/assets/*.{js,css}` triggered generic R2 scanning. Guard: `scripts/check_dist.py` skips generic R2 on those built bundles while scanning every extracted member (bundles included) against `--with-denylist` locally, and `check_personal_data.py --all` continues scanning all `frontend/src/` source files.
- **Disposition:** Merged in PR #131 (`b5c25f7`, `2026-11-28`).

## Step 3 — LAN mode (PR #132)

- **Summary:** Added `[web] lan`, `lan_address`, and `lan_hosts` (`WEATHERBOT_WEB_LAN*`) in `services/config.py`, `src/weatherbot/services/lan.py` (`TOKEN_VARIABLE = "WEATHERBOT_WEB_TOKEN"`, `MIN_TOKEN_LENGTH = 32`, `SessionSigner`, `FailureLimiter`, `RateLimiter`, `LanAuth` with `hmac.compare_digest`), `ListenerHostGuard` and `LanAuthGuard` in `web/guards.py`, `POST`/`DELETE /api/session` in `web/routes/session.py`, `LanHealth` on `HealthResponse`, `WEATHERBOT_WEB_TOKEN` in `services/logs.py`, startup refusal recovery and unencrypted-HTTP warning in `cli/serve.py`, `frontend/src/lan/TokenPrompt.tsx`, `isSecureContext` guard in `frontend/src/notifications/notify.ts`, the LAN header chip, and `docs/LAN.md` (initially marked not yet supported).
- **Findings, classes, and guards:**
  - **LAN request budget calibration (Implementation validation):** Measured the landfall dashboard load at 23 total requests (17 to Weatherbot including SSE); sized `RATE_CAPACITY = 96` (`RATE_REFILL_PER_S = 4`). Guard: `tests/web/test_lan_server.py` and `tests/services/test_lan.py` assert bucket and failure-limiter ceilings.
  - **Demo server loopback isolation (Security finding):** Ensured `scripts/serve_demo.py` clears `WEATHERBOT_WEB_LAN*` so local LAN settings cannot leak into Playwright demo servers. Guard: `tests/scripts/test_serve_demo.py` and `frontend/playwright.docs.config.ts`.
- **Disposition:** Merged in PR #132 (`3bb5772`, `2026-11-28`).

## Step 4 — Documentation (PR #134)

- **Summary:** Rewrote `README.md` for PyPI with tag-pinned absolute links, authored `docs/GUIDE.md`, `docs/ALWAYS-ON.md`, `docs/TROUBLESHOOTING.md`, `docs/MIGRATING.md`, `docs/CONFIGURATION.md` (generated by `scripts/export_config_reference.py --check`), updated `docs/AI.md`, `docs/ALERT-LADDER.md`, `docs/DATA_SOURCES.md`, `docs/NOTIFICATIONS.md`, `SECURITY.md`, and `CONTRIBUTING.md`, added `frontend/playwright.docs.config.ts` and `frontend/docs-capture/capture.spec.ts` (`npm --prefix frontend run docs:screenshots`), captured and operator-reviewed all six PNGs in `docs/images/` (each `<= 300 KB`, total `1,007,873 B <= 2 MB`), converted Phase 8 Check 54 to a tagged read, and added `tests/test_docs.py` and `tests/scripts/test_export_config_reference.py`.
- **Findings, classes, and guards:**
  - **Transient blank basemap quadrant in captured `docs/images/dashboard.png` (Implementation bug):** Operator visual review caught a gray left quadrant on the light Dashboard mini-map despite DOM tile assertions. Fixed in `frontend/docs-capture/capture.spec.ts` to validate each quarter of the rendered PNG for real land/water pixels and retry before saving; re-verified by eye with the operator. Guard: `capture.spec.ts` quadrant pixel check + `tests/test_docs.py` PNG signature and size-budget tests.
  - **Synthetic marker in packaged README (Security / allowlist gate):** Reworded README screenshot caption to avoid literal `Hurricane Demo` so `scripts/check_dist.py` stays strict on the sdist/wheel. Guard: `scripts/check_dist.py` synthetic-marker check.
- **Disposition:** Merged in PR #134 (`a355495`, `2026-11-29`).

## Step 5 — The release candidate (PR #136, PR #137)

- **Summary:** Cut `2.0.0rc1` (`v2.0.0rc1` on `5fb017c`), published to TestPyPI via OIDC with PEP 740 provenance (`46322193469` attempt 2), passed all four `smoke-built` and four `smoke-published` jobs, created GitHub pre-release `v2.0.0rc1` with matching wheel/sdist/corpus digests, installed the hash-checked wheel on the operator's Windows service, and soaked it for `> 64 hours` (`65` healthy hourly fallback checks, `22` service cycles, `0` stale/degraded alarms).
- **Findings, classes, and guards:**
  - **TestPyPI `invalid-publisher` on first attempt (Process improvement):** Attempt 1 failed OIDC exchange before upload because the pending publisher was not yet saved on TestPyPI. Operator saved the publisher and approved attempt 2 on the same tag (`gh run rerun --failed`). Guard: `docs/RELEASING.md` documents OIDC mismatch recovery on the same tag without uploading twice.
- **Disposition:** Merged in PR #136 (`5fb017c`, `2026-11-29`) and evidence PR #137 (`10331d4`, `2026-11-29`).

## Step 6 — The readiness rehearsals (PR #146, PR #150)

- **Summary:** Rehearsed LAN mode on the operator's home network (`2026-12-13`) with a physical phone and Windows Defender Firewall rule, marked `docs/LAN.md` `Supported — rehearsed on 2026-12-13`, yanked `2.0.0rc1` on TestPyPI (`2026-12-14`), published `2.0.0rc2` (`v2.0.0rc2` on `dc5d729`, run `49212651698`, `3 min 05 s` active pipeline time), verified PEP 592 yank behavior, repeated all six LAN boundary probes on published `2.0.0rc2` (`2026-12-15`), turned LAN mode off as chosen, and timed rollback to `2.0.0rc1` (`43.2 s`) and roll-forward to `2.0.0rc2` (`44.5 s`), followed by a `53.7-hour` rc2 soak.
- **Findings, classes, and guards:**
  - **Private LAN address written into rotating service log (Security finding):** `2.0.0rc1`'s startup warning wrote the private LAN IP into `weatherbot.log`. Fixed in `src/weatherbot/cli/serve.py` (`6ba4c8b` in PR #146) so the address prints only to an interactive terminal while redirected stderr and `weatherbot.log` emit the unencrypted-HTTP warning without the IP or token. Guard: regression test in `tests/cli/test_serve_lan.py`.
  - **Plain-HTTP phone browser omits `Sec-Fetch-Site` on cookie writes (Implementation bug):** Real phone testing over `http://<lan-ip>:8765` returned `403` on **Check now** (`POST /api/cycles`) because browsers omit `Sec-Fetch-Site` on non-trustworthy plain-HTTP origins. Fixed in `src/weatherbot/web/guards.py` (`5c4720b` in PR #146) to accept an exact `Origin: http://<Host>` match beside `Sec-Fetch-Site: same-origin` while still rejecting missing, foreign, `null`, scheme-mismatched, or contradictory headers. Guard: regression tests in `tests/web/test_lan_guard.py`.
  - **Windows `Public` network profile blocked `-Profile Private` firewall rule (Process improvement):** Documented the `Private` network profile prerequisite in `docs/LAN.md`.
- **Disposition:** Merged in PR #146 (`dc5d729`, `2026-12-13`) and evidence PR #150 (`b52676e`, `2026-12-15`).

## Step 7 — 2.0.0 (PR #152, PR #153)

- **Summary:** Re-verified 18 live register rows (`live-smoke` run `49821708919`, `2026-12-16`), merged Dependabot #145 and #140, closed #121 and #120, opened #151, deferred #141/#144/#148/#149, completed and signed `docs/release-readiness-2.0.0.md`, bumped version to `2.0.0` (`Development Status :: 5 - Production/Stable`) in PR #152 (`f6e83c6`), tagged `v2.0.0`, published to PyPI with PEP 740 provenance (`50329291544` attempt 2), upgraded the operator's Windows service from PyPI in `42.7 s` (171/171 files matching `RECORD`), proved `install-canary.yml` (`50371920771`) and its `simulate_failure` alarm email (`50404922505`), and yanked retired `1.0.0` on PyPI.
- **Findings, classes, and guards:**
  - **PyPI `invalid-publisher` on first attempt (Process improvement):** Although readiness row 2 listed both publishers confirmed, PyPI had no `pypi` environment publisher registered yet. Operator added it and approved attempt 2 (`gh run rerun --failed`). Guard: recorded in `.roadmodel/memory/weatherbot-phase09-release-conventions.md` to verify publisher entries directly on the index before first upload.
  - **GitHub Actions failure emails disabled since `2026-11-13` (Operations finding):** First `simulate_failure` dispatch (`50372231262`) logged only a web notification and sent no email. Operator re-enabled Actions email for failed workflows only, and repeat dispatch `50404922505` delivered the failure email at `22:51:01Z`. Guard: `install-canary.yml`'s `simulate_failure` proof caught the silent channel before closure.
  - **PyPI JSON CDN caching after yank (Process improvement):** Immediately after yanking `1.0.0`, uncached simple-index and cache-busted JSON reflected the yank while plain JSON briefly lagged. Guard: `verify_phase09.py` probes live endpoints cleanly and `docs/MIGRATING.md` documents the yank warning.
- **Disposition:** Merged in PR #152 (`f6e83c6`, `2026-12-18`) and evidence PR #153 (`67cdfb9`, `2026-12-18`).

## Step 8 — QA & Verification Script

- **Summary:** Authored `scripts/verify_phase09.py` (56 static checks across Steps 1–8 reading release facts at `v2.0.0`, 32 V1–V8 post-implementation verification matrix rows, 88 checks in `--post`, eight mutually exclusive modes nesting `verify_phase08.py --post` at `98`), `tests/test_phase09_verification.py`, appended `"09"` and its dedicated Node setup steps to `.github/workflows/phase-verify.yml` (keeping `'05'`–`'08'` untouched), recorded Step 7's post-release evidence and closed row 15 in `docs/release-readiness-2.0.0.md`, updated `docs/MIGRATING.md` for the `1.0.0` yank warning, updated `CHANGELOG.md`, `docs/roadmap/phase09-roadmap.md`, and `docs/roadmap/ROADMAP.md` to close Phase 9 and the roadmap, and recorded this ledger.
- **Findings, classes, and guards:**
  - **Intermittent `Dashboard.test.tsx` Vitest teardown race on `ci.yml` run `50414532668` attempt 1 (Implementation bug — test race, non-blocking):** `handleEvacuationToggle` in `frontend/src/pages/Dashboard.tsx:212` called `setEvacPendingName(null)` in `finally` after jsdom tore down `window`, failing the `frontend` job on `bc4bc54` despite `160/160` tests passing; `gh run rerun 50414532668 --failed` passed on attempt 2. Because Step 8 ships no code changes after `v2.0.0`, tracked as GitHub issue #155 (`https://github.com/nathanramoscfa/weatherbot/issues/155`) for the `2.0.x` line.
  - **Phase 7 `V2.5` operator location floor (`scripts/verify_phase07.py`, Spec rot / upstream gap):** `phase07-roadmap.md` V2.5 specifies *"The operator's service holds a location, at head"* (`>= 1`), while `scripts/verify_phase07.py` checked `MIN_OPERATOR_LOCATIONS = 2`, failing when the operator's running `2.0.0` service watched 1 location at DB head `0010`. Fixed in `scripts/verify_phase07.py` (`MIN_OPERATOR_LOCATIONS = 1`, zero shipped code or check-count changes).
  - **Stochastic `chat-ladder` `(Withheld, level)` in `eval_ai.py --live` (`src/weatherbot/services/ai/validate.py`, Implementation bug — `2.0.x`):** General ladder-explanation sentences from live Claude Sonnet 5.5 (e.g., *"the next step is Level 2"*) intermittently trigger `_ASSERTED_PATTERNS[0]` in `current_level_asserted` while both landmarks are at Level 1. Tracked as GitHub issue #157 (`https://github.com/nathanramoscfa/weatherbot/issues/157`) for `2.0.x` (no shipped `src/` changes in Step 8); added one live retry on non-injection `(Withheld, level)` chat turns in unshipped `scripts/eval_ai.py` (never retrying `chat-injection`, counting all token usage).
- **Disposition:** Closed in PR #156 (`feature/phase09-step8-verify`, `2026-12-19`).

## Release 2.0.0 evidence

- **Tag:** Annotated `v2.0.0` peeling to `f6e83c6d4d4f89fdb6bba73e44e8466c2a8416df` (PR #152, `2026-12-18`).
- **Release run:** [50329291544](https://github.com/nathanramoscfa/weatherbot/actions/runs/50329291544) (attempt 2, `success`: `build`, 4/4 `smoke-built`, `publish-pypi`, 4/4 `smoke-published`, `github-release`; `publish-testpypi` skipped).
- **Published files & digests (identical across local build, CI build, PyPI JSON/PEP 740 provenance, and GitHub Release [v2.0.0](https://github.com/nathanramoscfa/weatherbot/releases/tag/v2.0.0)):**
  - `weatherbot-2.0.0-py3-none-any.whl` (`864,529 B`): `b45bfe1e184797053e096323bc6b201642d23e9ded1c574aaf5e099e5b991e79`
  - `weatherbot-2.0.0.tar.gz` (`781,468 B`): `8053e1c9fa2240c77a8b46f64f03d8a41dd8b3cdd1b1c7e147a8d83bf72a10b6`
  - `weatherbot-replay-corpus-2.0.0.zip` (`6,653,527 B`, GitHub Release): `92e57175473c97f709d91a671eebab3c4d48e2cb3fe3f1a75247851e5129678a`
  - `weatherbot-replay-corpus-2.0.0.zip.sha256` (`101 B`, GitHub Release): `2342d88f09c69a4d88a7c5a48fdf2134b70a1f364840cdd66e27f0592c4131be`
- **Candidates on TestPyPI:**
  - `2.0.0rc1` (yanked `2026-12-14`, run [46322193469](https://github.com/nathanramoscfa/weatherbot/actions/runs/46322193469)): wheel `9b26e18244bc414f0734644992ca9093a65270c2041ef6a8f59730edba7dab97`, sdist `209de5f7bf3078e2d6364c77c010f9671688d3dfef2cb361a7289df5bd110276`.
  - `2.0.0rc2` (run [49212651698](https://github.com/nathanramoscfa/weatherbot/actions/runs/49212651698)): wheel `49bb3a643cb4dfd1c27853650694fd61873061704b2da91d1a8eabeff3390fb8`, sdist `14acd0bc2f31ebe85f764a74eca9fd92ec7b3a08fad2dbe1b571a7a717250a3a`.
- **Health signal & alarm:** `install-canary.yml` real dispatch [50371920771](https://github.com/nathanramoscfa/weatherbot/actions/runs/50371920771) (`success` on Ubuntu and Windows); `simulate_failure` dispatch [50404922505](https://github.com/nathanramoscfa/weatherbot/actions/runs/50404922505) (`failure` at "Prove the failure alarm", failure email delivered `2026-12-18T22:51:01Z`).
- **Operator service:** Running PyPI `2.0.0` (upgraded in `42.7 s`, `171/171` files matching `RECORD`, `/api/health` `2.0.0`, `ui.present: true`, `database.revision: "0010"`, `corpus: true`, `lan.enabled: false`, `doctor --offline --json` passing `web` and `migrations`).
- **Retired `1.0.0`:** Yanked on PyPI (`2026-12-18`, `"Retired: install weatherbot 2.x (Python 3.13 or later), or pin ==1.0.0"`).

## Nested post-verification sweep duration

- `scripts/verify_phase09.py --post` nests `uv run python scripts/verify_phase08.py --post` (`98` checks), which in turn nests Phases 7 (`107`), 6 (`79`, including `eval_ai.py --live`), 5 (`85`), 4 (`80`, including desktop toasts, Task Scheduler probe, and `simulate_advisory.py`), 3 (`80`), 2 (`73`), and 1 (`75`).
- **Clean `--post` sweep receipt (`2026-12-19`, commit `a13fa36`, PR #156):**
  - `verify_phase09.py --post`: **88/88 PASS** (`0` failed, `0` skipped) in `9,561.3 s` (`2 h 39 m 21 s` wall clock).
  - Nested `verify_phase08.py --post`: **98/98 PASS** (`0` failed, `0` skipped) in **`8,812.7 s`** (`2 h 26 m 53 s`).
  - Inner nested totals (all `0` failed, `0` skipped): Phase 7 `107/107` (`7,167.5 s`), Phase 6 `79/79` (`5,737.2 s`), Phase 5 `85/85` (`4,147.2 s`), Phase 4 `80/80` (`2,751.7 s`), Phase 3 `80/80`, Phase 2 `73/73`, Phase 1 `75/75`.
  - Earlier diagnostic `--post` run on `dfa8ac3` (`2026-12-18`, 87/88 before the Phase 7 `V2.5` and `eval_ai.py` fixes): nested `verify_phase08.py --post` ran `10,391.3 s`.
- **Nested timeout setting:** `NESTED_SWEEP_TIMEOUT_SECONDS = 18000` (`5 hours`), which is `2.04×` the clean measured `8,812.7 s` duration (`1.73×` the earlier `10,391.3 s` run) and comfortably above the `>= 1.5×` floor (`13,219.1 s`).

## Exact vs. growth-proof Phase 9 checks for 2.0.x

Every release fact in `scripts/verify_phase09.py` that `2.0.x` maintenance may change (version number, `pyproject.toml` dependency pins and classifiers, `ci.yml` Python 3.15 matrix, `README.md` status/install/tag-pinned links, `docs/LAN.md` status, `docs/release-readiness-2.0.0.md` sign-off, `docs/api/openapi.json` and `health.json` versions, `docs/DATA_SOURCES.md` User-Agent) is read at the immutable `v2.0.0` tag via `tagged(..., tag=RELEASE_TAG)` (Decision 14). A `2.0.1` version bump therefore breaks zero Phase 9 static checks.

| Check(s) in `scripts/verify_phase09.py` | Kind | Rule for `2.0.x` |
| --- | --- | --- |
| **Checks 1–4, 27–29, 44, 46–47, 49–50** (`pyproject.toml` pywinrt/caps/classifiers, `ci.yml` 3.15, `docs/LAN.md` Supported, `README.md` pinned links/Install/Status, `v2.0.0` tag, readiness sign-off, OpenAPI/health version, register User-Agent) | Tagged (`v2.0.0`) | Read via `tagged(..., tag=RELEASE_TAG)`; immune to `2.0.1+` edits. Check 3's `requires-python >= 3.13` stays live. |
| **Checks 5–26, 30–36** (tests, scripts, workflow trust boundaries, LAN settings/service/guards/session/logs/serve/UI, user guides, config exporter, 6 PNG screenshots, Phase 6/8 tagged-read guards, `SECURITY.md` `2.0.x`) | Growth-proof | Stay live on `HEAD`; check inclusion, structural contracts, and security boundaries. |
| **Checks 37–43, 45, 48** (`CHANGELOG.md` `2.0.0rc1`/`2.0.0rc2`/`2.0.0` + one `[Unreleased]`, annotated `v2.0.0rc1`/`v2.0.0rc2` tags on `main`, readiness record rehearsal rows, `ROADMAP.md` rollback & release tables) | Growth-proof | Stay live on `HEAD`; historical changelog/roadmap entries and immutable tags persist across `2.0.x`. |
| **Checks 51–56** (`verify_phase09.py` self-check, `docs/phase09-qa-findings.md`, `phase09-roadmap.md`/`ROADMAP.md`, `phase-verify.yml` `"01".."09"` + Node steps, the security gate and shape scan, and the Phase 9 verifier test suite) | Growth-proof | Stay live on `HEAD`. |

## Pre-ship items

Every documented limitation and follow-up item carried out of Phase 9 has an explicit owner and destination in the `2.0.x` line:

1. **Surge and extreme-wind ladder rule evaluation (`storm_surge_warning` / `extreme_wind_warning`):** Tracked in GitHub issue #33 (`https://github.com/nathanramoscfa/weatherbot/issues/33`) for `2.x` (no ladder rule changes in `2.0.0`, Decision 1).
2. **Conditional OpenStreetMap caching tile-proxy design (and active-storm `PeakStormSurge` capture):** Tracked in GitHub issue #95 (`https://github.com/nathanramoscfa/weatherbot/issues/95`); live OSM `Referer` probe passed on `2026-12-16`.
3. **Settings `id="ai"` vs. `#ai` hash latent scroll race at phone width:** Tracked in GitHub issue #125 (`https://github.com/nathanramoscfa/weatherbot/issues/125`) for `2.0.x`.
4. **Frontend dev-only `semver` 6.3.1 advisory (`GHSA-rfgr-cjwv-66j6`, absent from the wheel):** Tracked in GitHub issue #151 (`https://github.com/nathanramoscfa/weatherbot/issues/151`) for `2.0.x`.
5. **Intermittent `Dashboard.test.tsx` Vitest teardown race in `handleEvacuationToggle` (`ReferenceError: window is not defined` after `160/160` tests pass):** Tracked in GitHub issue #155 (`https://github.com/nathanramoscfa/weatherbot/issues/155`) for `2.0.x`.
6. **AI chat `current_level_asserted` false positive on ladder explanations (`chat-ladder`):** Tracked in GitHub issue #157 (`https://github.com/nathanramoscfa/weatherbot/issues/157`) for `2.0.x`.
7. **Deferred post-rc2 Dependabot pull requests (#141 workflow action pins, #144 `uv_build`, #148 frontend deps, #149 Python deps):** Deferred to `2.0.x` by operator disposition in `docs/release-readiness-2.0.0.md`.
8. **LAN TLS certificates and pairing QR/links:** Explicitly out of scope for `2.0.0` (`docs/roadmap/phase09-roadmap.md` §"Not in scope"); LAN mode uses unencrypted HTTP on trusted home networks behind `WEATHERBOT_WEB_TOKEN` and `HttpOnly; SameSite=Strict` cookies.
9. **GitHub 60-day public-repo schedule inactivity disable limit for `install-canary.yml`:** Documented with view/re-enable commands in `docs/RELEASING.md#weekly-install-canary`.
10. **Legacy v1 `weatherbot` launcher on the operator's ordinary `PATH`:** Operator local housekeeping documented in `docs/MIGRATING.md#retire-the-old-executable` (`doctor`'s `path` check reports it; Task Scheduler invokes the absolute uv tool interpreter).
