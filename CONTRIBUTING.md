# Contributing to Weatherbot

Weatherbot is a personal hurricane-threat monitor and a public repository.
Version 2 is being built phase by phase from
[the project roadmap](docs/roadmap/ROADMAP.md); read
[AGENTS.md](AGENTS.md) for the rules that apply to every change, whether a
person or an AI coding agent makes it.

## Setup

Use [uv](https://docs.astral.sh/uv/) to install the checkout and its
locked dependencies. For an installed copy, see the [user guide](docs/GUIDE.md).

```sh
git clone https://github.com/nathanramoscfa/weatherbot.git
cd weatherbot
uv sync                      # creates .venv from uv.lock
uv run weatherbot --version  # prints the version
```

`uv sync` installs the `dev` and `planning` dependency groups by default.
The `planning` group holds roadmodel, the tool behind `docs/roadmap/`; it is
not an application dependency.

## The checks

The pre-commit hook runs these before every commit (see "Security gate"
below); CI runs them on Ubuntu and Windows and rolls them into the required
`gate` check.

```sh
uv run ruff check          # lint, every rule family selected
uv run ruff format --check # formatting (use `uv run ruff format` to fix)
uv run pyright             # strict type checking
uv run lint-imports        # layer contracts (see AGENTS.md)
uv run pytest              # tests: serial default (no network, each in a temporary directory)
uv run pytest -n auto      # fast parallel local run across CPU cores (pytest-xdist)
```

A serial run (`uv run pytest`) stays the default so filtered runs (`pytest -k
...`) and the phase verifiers' `--py` runs stay serial; pass `-n auto` for a
fast full-suite local run. CI's `test` job runs in parallel (`uv run pytest -n
auto`) with a coverage floor: at least 90 percent
branch coverage of `weatherbot.engine`, `weatherbot.services.policy`,
`weatherbot.services.ai.context`, and `weatherbot.services.ai.validate`, each on
its own. Run the same locally with the coverage data file in a temporary
directory, never the checkout:

```sh
COVERAGE_FILE="$(mktemp -d)/.coverage" uv run pytest -n auto \
  --cov=weatherbot.engine --cov=weatherbot.services.policy \
  --cov=weatherbot.services.ai.context --cov=weatherbot.services.ai.validate \
  --cov-branch --cov-report=term-missing:skip-covered --cov-fail-under=90
```

In PowerShell, set `$env:COVERAGE_FILE = Join-Path $env:TEMP "weatherbot.coverage"`
first, then run the same `uv run pytest` command.

The engine's property tests use Hypothesis under one profile, `weatherbot`,
that `tests/conftest.py` registers and loads for the whole suite:
`derandomize=True` (every run tries the same examples, so a failure reproduces),
`database=None` (a run writes no example database), and `deadline=None` (a slow
runner never fails a correct test). Generate positions and shapes in a strategy,
or as offsets from the public landmarks, never as coordinate literals.

Phase 1's repeatable verification is `uv run python scripts/verify_phase01.py`:

- `--fast`: 50 numbered, independent checks, offline and standard-library only.
- `--py`: static checks, lint, formatting, types, import contracts, tests and a
  fresh installed-wheel smoke in a temporary environment.
- `--corpus`: static checks, fetch on missing pinned archives, checksum verification
  and full-cache reconversion tests.
- `--security`: static checks and the four-check security gate; install gitleaks
  locally for the history scan. CI requires it. No denylist value is printed.
- `--all`: the Python, corpus and security suites together.
- `--post`: the canonical 75-check pre-tag sweep, including GitHub readbacks,
  the local updater dry run and a live recording in a temporary directory.

No flag means static plus Python checks. The post sweep reports unavailable
evidence explicitly; phase closure requires every V-row to pass. The findings
and downstream owners are in [the QA ledger](docs/phase01-qa-findings.md).

Phase 2's is `uv run python scripts/verify_phase02.py`, with the same flag
shape and `--live` in place of `--corpus`:

- `--fast`: 47 numbered, independent checks, offline and standard-library only.
- `--py`: static checks, lint, formatting, types, import contracts, the offline
  tests, and the installed-wheel smoke, which also opens a new database at the
  Alembic head.
- `--live`: static checks and `pytest -m live` (landmarks only, in a temporary
  data directory).
- `--security`: static checks and the four-check security gate.
- `--all`: the Python, live and security suites together.
- `--post`: the canonical 73-check pre-tag sweep: the V1-V7 matrix, GitHub
  readbacks, Phase 1's own `--post`, `doctor` against your database (only the
  revision is printed), and a `doctor` alarm against a temporary database
  stamped with an unknown revision. Each V-row reads its own tests from one
  JUnit report of the pytest run. Findings are in
  [the Phase 2 QA ledger](docs/phase02-qa-findings.md).

Phase 3's is `uv run python scripts/verify_phase03.py`, with Phase 2's flags;
`--all` also runs the cached corpus:

- `--fast`: 52 numbered, independent checks, offline and standard-library only.
- `--py`: static checks, lint, formatting, types, import contracts, the offline
  tests with the engine's branch-coverage floor (the coverage data file goes to
  a temporary directory), and the installed-wheel smoke, which also imports the
  engine.
- `--live`: static checks and `pytest -m live` (landmarks only).
- `--security`: static checks and the four-check security gate.
- `--all`: the Python, live and security suites, and one `pytest -m corpus` run
  against the local cache (fetched and verified first).
- `--post`: the canonical 80-check pre-tag sweep: the V1-V7 matrix from one
  offline, one live, and one corpus run, GitHub readbacks, Phase 2's own
  `--post`, `doctor` against your database and its alarm proof, and the replay
  time budget, timed on the two landmarks in a temporary data directory (it
  never runs `status` or `replay` against your locations). Findings are in
  [the Phase 3 QA ledger](docs/phase03-qa-findings.md).

Phase 4's is `uv run python scripts/verify_phase04.py`, with Phase 2's flags:

- `--fast`: 51 numbered, independent checks, offline and standard-library only.
- `--py`: static checks, lint, formatting, types (Windows and `--pythonplatform
  Linux`), import contracts, the offline tests with the engine and notification
  policy branch-coverage floor (the coverage data file goes to a temporary
  directory), and the installed-wheel smoke, which imports `assess`, `RULES`,
  `diff`, `decide`, `MonitorService`, `NotificationService`, `Scheduler`, and
  `MonitorSchedule` and opens a new database at the Alembic head.
- `--live`: static checks and `pytest -m live` (landmarks only).
- `--security`: static checks and the four-check security gate.
- `--all`: the Python, live, and security suites together.
- `--post`: the canonical 80-check pre-tag sweep: the 29-row V1-V7 matrix from
  one offline, one live, and one desktop run (`pytest -m desktop`), GitHub
  readbacks, Phase 3's own `--post`, `scripts/simulate_advisory.py` in a
  temporary data directory, `doctor --offline --json` on the installed tool, a
  `doctor` alarm proof against a temporary database with a stale heartbeat, and
  Task Scheduler readbacks for `\Weatherbot\serve` and `\Weatherbot\check`.
  Findings are in [the Phase 4 QA ledger](docs/phase04-qa-findings.md).

Phase 5's is `uv run python scripts/verify_phase05.py`, adding `--node` and
`--ui`:

- `--fast`: 53 numbered, independent checks, offline and standard-library only.
- `--py`: static checks, lint, formatting, types (Windows and `--pythonplatform
  Linux`), import contracts, the offline tests with the engine and notification
  policy branch-coverage floor (the coverage data file goes to a temporary
  directory), `export_openapi.py --check`, `export_api_fixtures.py --check`,
  and the installed-wheel smoke with the built web UI
  (`scripts/smoke_installed_web.py`).
- `--node`: static checks and, in `frontend/`, `npm ci`, `npm audit signatures`,
  `api:check`, `lint`, `typecheck`, Vitest with a JUnit reporter, `build`, and
  `licenses:check`.
- `--ui`: static checks and the Playwright Chromium smoke (`dashboard.spec.ts`,
  `map.spec.ts`, and `screens.spec.ts`) with a JUnit reporter.
- `--live`: static checks and `pytest -m live` (landmarks only).
- `--security`: static checks and the security gate over both stacks (gitleaks,
  bandit, `scripts/audit_deps.py`, `scripts/check_personal_data.py`,
  `npm audit --audit-level=high`, and ESLint at `--max-warnings 0`).
- `--all`: the Python, Node, UI, live, and security suites together.
- `--post`: the canonical 85-check pre-tag sweep: the 32-row V1-V8 matrix from
  one offline pytest run, one frontend/Vitest run, one Playwright run, and one
  live run, GitHub readbacks, Phase 4's own `--post` (80 checks), the 600-second
  idle CPU measurement (`scripts/measure_idle.py`), and `doctor --offline --json`
  plus `GET /api/health` against your running service. Findings are in
  [the Phase 5 QA ledger](docs/phase05-qa-findings.md).

Phase 6's is `uv run python scripts/verify_phase06.py`, adding `--ai`:

- `--fast`: 51 numbered, independent checks, offline and standard-library only.
- `--py`: static checks, lint, formatting, types (Windows and `--pythonplatform
  Linux`), import contracts, the offline tests with the engine, policy, AI
  context, and AI validator branch-coverage floors (the coverage data file goes
  to a temporary directory), `export_schemas.py --check`,
  `export_openapi.py --check`, `export_api_fixtures.py --check`, and the
  installed-wheel smoke (`scripts/smoke_installed_web.py`).
- `--node`: static checks and, in `frontend/`, `npm ci`, `npm audit signatures`,
  `api:check`, `lint`, `typecheck`, Vitest with a JUnit reporter, `build`, and
  `licenses:check`.
- `--ui`: static checks and the Playwright Chromium smoke (`ai.spec.ts`
  included) with a JUnit reporter.
- `--live`: static checks and `pytest -m live` (landmarks only; no AI request).
- `--ai`: static checks and `scripts/eval_ai.py --live` (the only mode that
  spends money, about $0.40 at list price; refuses without a credential and
  never runs in CI).
- `--security`: static checks and the security gate over both stacks (gitleaks,
  bandit, `scripts/audit_deps.py`, `scripts/check_personal_data.py`,
  `npm audit --audit-level=high`, ESLint at `--max-warnings 0`, and a key-shape
  scan over the phase's paths).
- `--all`: the Python, Node, UI, live, and security suites together (everything
  except `--ai` and `--post`).
- `--post`: the canonical 79-check pre-tag sweep: the 28-row V1-V7 matrix from
  one offline pytest run, one frontend/Vitest run, one Playwright run, one live
  run, and `scripts/eval_ai.py --live` (after the operator's yes), GitHub
  readbacks, Phase 5's own `--post` (85 checks), the 600-second idle CPU
  measurement with AI ready, and `GET /api/health`, `GET /api/ai/calls`, and
  online `doctor --json` against your running service. Findings are in
  [the Phase 6 QA ledger](docs/phase06-qa-findings.md).

Phase 7's is `uv run python scripts/verify_phase07.py`, with Phase 5's eight
flags (`--fast`, `--py`, `--node`, `--ui`, `--live`, `--security`, `--all`, and
`--post`; there is no `--ai` mode):

- `--fast`: 65 numbered, independent checks, offline and standard-library only.
- `--py`: static checks, lint, formatting, types (Windows and `--pythonplatform
  Linux`), import contracts, the offline tests with the engine, policy, AI
  context, and AI validator branch-coverage floors (the coverage data file goes
  to a temporary directory), `export_schemas.py --check`,
  `export_openapi.py --check`, `export_api_fixtures.py --check`, and the
  installed-wheel smoke (`scripts/smoke_installed_web.py`).
- `--node`: static checks and, in `frontend/`, `npm ci`, `npm audit signatures`,
  `api:check`, `lint`, `typecheck`, Vitest with a JUnit reporter, `build`, and
  `licenses:check`.
- `--ui`: static checks and the Playwright Chromium smoke (`locations.spec.ts`,
  `layers.spec.ts`, `replay.spec.ts`, `report.spec.ts`, and `phase7.spec.ts`
  included) with a JUnit reporter.
- `--live`: static checks and `pytest -m live` (landmarks only; `test_ntfy_live`
  skips without `WEATHERBOT_NTFY_TOPIC`).
- `--security`: static checks and the security gate over both stacks (gitleaks,
  bandit, `scripts/audit_deps.py`, `scripts/check_personal_data.py`,
  `npm audit --audit-level=high`, ESLint at `--max-warnings 0`, and a secret
  shape scan for `sk-ant-` and `tk_` over the phase's paths).
- `--all`: the Python, Node, UI, live, and security suites together.
- `--post`: the canonical 107-check pre-tag sweep: the 42-row V1-V10 matrix from
  one offline pytest run, one frontend/Vitest run, one Playwright run, and one
  live run, GitHub readbacks, Phase 6's own `--post` (79 checks, including its
  live AI eval after the operator's yes), the 600-second idle CPU measurement
  with retention active (`scripts/measure_idle.py`), and `GET /api/health`,
  `GET /api/notifications/channels`, and `doctor --json` against your running
  service. Findings are in [the Phase 7 QA ledger](docs/phase07-qa-findings.md).

Phase 8's is `uv run python scripts/verify_phase08.py`, with the same eight
flags (`--fast`, `--py`, `--node`, `--ui`, `--live`, `--security`, `--all`, and
`--post`):

- `--fast`: 60 numbered, independent checks, offline and standard-library only.
- `--py`: static checks, lint, formatting, types (Windows and `--pythonplatform
  Linux`), import contracts, the offline tests with the engine, policy, AI
  context, and AI validator branch-coverage floors (the coverage data file goes
  to a temporary directory), `export_schemas.py --check`,
  `export_openapi.py --check`, `export_api_fixtures.py --check`, and the
  installed-wheel smoke (`scripts/smoke_installed_web.py`).
- `--node`: static checks and, in `frontend/`, `npm ci`, `npm audit signatures`,
  `api:check`, `lint`, `typecheck`, Vitest with a JUnit reporter, `build`, and
  `licenses:check`.
- `--ui`: static checks and the default Playwright Chromium smoke
  (`scenarios.spec.ts`, `readability.spec.ts`, `readability.unit.spec.ts`,
  `plain-english.spec.ts`, `command-center.spec.ts`, `settings-tabs.spec.ts`,
  and `phase8.spec.ts` included; `@dogfood` and `@idle` excluded) with a JUnit
  reporter.
- `--live`: static checks and `pytest -m live` (landmarks only).
- `--security`: static checks and the security gate over both stacks (gitleaks,
  bandit, `scripts/audit_deps.py`, `scripts/check_personal_data.py`,
  `npm audit --audit-level=high --omit=dev`, ESLint at `--max-warnings 0`, and a
  secret shape scan for `sk-ant-` and `tk_` over the phase's paths).
- `--all`: the Python, Node, UI, live, and security suites together.
- `--post`: the canonical 98-check pre-tag sweep: the 38-row V1-V10 matrix from
  one offline pytest run, one frontend/Vitest run, one Playwright run, and one
  live run, GitHub readbacks, Phase 7's own `--post` (107 checks, nesting Phases
  6 to 1), the 240-render `e2e:dogfood` readability audit, the 600-second idle
  CPU measurement (`scripts/measure_idle.py`), and `GET /api/health`
  (`ui.index_sha256` matching the built `index.html`) plus `doctor --offline
  --json` against your running service. Findings are in
  [the Phase 8 QA ledger](docs/phase08-qa-findings.md).

Both `gate` and `phase-verify` are required on protected `main`. The latter
aggregates the `phase-verify (01)`, `phase-verify (02)`, `phase-verify (03)`,
`phase-verify (04)`, `phase-verify (05)`, `phase-verify (06)`, `phase-verify (07)`,
and `phase-verify (08)` matrix jobs;
later phases append their entries and retain the aggregate name. Both workflows
run on every pull request.

The test suite blocks all network access except loopback, and every test
runs in a temporary working directory, so a test can never read or write the
repository through a relative path. A test that must reach a real service is
marked `live`, also carries `@pytest.mark.enable_socket`, and runs only on
request with `pytest -m live`. A test that acts on your own desktop (a real
toast, and from Phase 4 Step 6 Task Scheduler) is marked `desktop` and runs
only with `pytest -m desktop`; "The toast channel" below says when.

### The live suite

`uv run pytest -m live` calls the real services: it fetches the storm
roster, resolves every register layer name in both NHC tropical map services
(each `{slot}` layer for all fifteen slots), queries one outlook layer, and
records the roster into a temporary directory. It also fetches every active
storm's arrival-time KMZ pair and the archived Dorian pair, one TCP list,
the three TWO lists, one outlook map twice (the second request
conditional), the three GIS feeds, both overlay capabilities documents,
and the surge-risk catalog. A test that needs an active storm skips, and
says why, when none is active. The NWS and Nominatim tests send the two
public landmarks of `scripts/public_landmarks.toml` and no other
coordinate: the Miami-Dade point, its alerts, and its three zones; the
Nassau point, which is outside NWS coverage and makes no alert request;
and one reverse lookup and forward place search per landmark. The command test adds both landmarks
through `locations add` in a temporary data directory, then runs `fetch`,
`storms --json`, `alerts --json` for each landmark, `status --json` (which
assesses and stores both landmarks in that temporary database, and a
`status --no-fetch` rerun that stores nothing new), and `doctor --json`,
validating each document against its committed schema. Run it before a
change that touches a source client or a command, and whenever a register
layer, field, or product may have changed (Source drift).

### The command tests and the JSON Schemas

`tests/cli/` runs every command through Typer's runner, offline: respx serves
every recorded answer, and the fetcher's pacing waits are recorded rather than
slept. Every `--json` document a test produces is validated against its schema
in `docs/schema/`.

Each command's document is a Pydantic model in `src/weatherbot/cli/documents.py`.
After you change one, regenerate the schemas and commit them with the change:

```sh
uv run python scripts/export_schemas.py           # writes docs/schema/*.schema.json
uv run python scripts/export_schemas.py --check   # exits 1 if a committed schema is stale
uv run python scripts/export_config_reference.py --check  # has the same check mode
```

`tests/cli/test_documents.py` fails while a committed schema differs from a
fresh export. A schema holds no example value, and only `locations` has a
field for a coordinate. The disclaimer the commands print ships in the package as
`src/weatherbot/DISCLAIMER.md`; after editing the root `DISCLAIMER.md`, copy
it there byte for byte, or the same test file fails.

The same suite runs on GitHub's hosted runners when you dispatch
`.github/workflows/live-smoke.yml`, which has no other trigger:

```sh
gh workflow run live-smoke.yml --ref main
gh run list --workflow live-smoke.yml --limit 1
```

It is not part of `gate` or of branch protection, and it uses no secret.
Scheduled drift detection belongs to Phase 4.

### The replay corpus

`tests/fixtures/replay/` holds four historical storms as the archive's
products, converted: every advisory's cone, track, points, and watches and
warnings, and each synoptic time's 5 km wind-speed probabilities clipped to
one degree on each side of each public landmark (read a windowed product only
inside its window). `corpus-manifest.json` pins every original by URL, size,
and SHA-256, and every committed file by its SHA-256.
`weatherbot.services.replay.ReplayCorpus` reads it: `ReplayCorpus.open(directory)`,
then `storms()` and `snapshots(atcf_id)`, one `Snapshot(origin="replay")` per
advisory, every file checked against the manifest before it is parsed. Replay
snapshots are never stored.

The originals live in the ignored cache (`.cache/replay-corpus/`, or
`WEATHERBOT_CORPUS_CACHE`). `pytest -m corpus` needs it:

```sh
uv run python scripts/fetch_replay_corpus.py fetch    # download the pinned originals
uv run python scripts/fetch_replay_corpus.py verify   # check every checksum
uv run pytest -m corpus                               # reconvert byte for byte; replay a full conversion
```

For your own locations, convert everything (every forecast product, every
probability product unclipped, and every arrival-time KMZ) into a directory
outside the checkout; the script refuses one inside it, so its 70 MiB can
never reach a commit:

```sh
uv run python scripts/fetch_replay_corpus.py convert --full --out ../weatherbot-replay
```

`ReplayCorpus.open` reads that directory like the committed subset. A change
to the conversion itself is committed with `convert --refresh-subset`, which
rewrites only the manifest's `subset` and `subset_rule` from the verified
cache: review the manifest diff in the pull request. The originals' checksums
never change except through a deliberate `manifest` re-recording.

### Calibrating and reviewing the ladder

`ReplayService(corpus).timeline(atcf_id, location, thresholds)` returns each
advisory's assessment and change events without storing anything. The development
tools build the same two public landmarks from `scripts/public_landmarks.toml`,
the verified recorded NWS answers, and the breakpoint catalogue.

```sh
uv run python scripts/calibrate_ladder.py          # docs/ladder-calibration.json
uv run python scripts/calibrate_ladder.py --check  # repeat all legal-value sweeps
uv run python scripts/build_goldens.py --review-only # eight transition tables and review digest
uv run python scripts/build_goldens.py --check     # frozen timelines and approvals
uv run python scripts/export_ladder.py --check     # the three canonical document tables
```

The operator must approve all eight timelines, with the calibration evidence,
in the PR that changes them. An agent cannot approve its own goldens. After that
explicit approval, record its date and the exact review digest:

```sh
uv run python scripts/build_goldens.py --approve-date YYYY-MM-DD --review-sha256 SHA
```

A first build writes candidates with null approvals. An existing frozen golden
is never silently regenerated: editing its timeline invalidates its approval
digest, and changing the manifest or ruleset invalidates its metadata check.
Any changed golden needs another operator approval recorded in that PR. Review
digests bind all eight candidates and their source/ruleset metadata; an approval
record binds each exact timeline. The approval date is never inferred from a
test run. `tests/engine/test_golden_mutations.py` guards every rule and threshold,
and records the exact adjacent swaps the reference cannot distinguish.

The full-products and arrival cross-checks share one session conversion of the
verified cache in a temporary directory. They run with `pytest -m corpus`; all
ordinary golden tests use only the committed subset and run offline on every PR.
The ordering/reversal exceptions the operator approved on 2026-10-20 are explicit
in [the written ladder](docs/ALERT-LADDER.md), beside the retained watch-lead target.
That document is the shared text the CLI, UI, and Claude prompts quote. After a
rule or threshold metadata change, run `scripts/export_ladder.py` and commit its
rendered tables with the change.

## Local data

Weatherbot keeps its state outside the repository, in your user directories:

| What | Windows | Linux |
| --- | --- | --- |
| Configuration: `weatherbot.toml` (optional) | `%LOCALAPPDATA%\weatherbot\` | `${XDG_CONFIG_HOME:-~/.config}/weatherbot/` |
| Data: the database `weatherbot.sqlite3` and `backups/` | `%LOCALAPPDATA%\weatherbot\` | `${XDG_DATA_HOME:-~/.local/share}/weatherbot/` |

`WEATHERBOT_CONFIG_DIR` and `WEATHERBOT_DATA_DIR` override the two
directories. Each must be an absolute path. `weatherbot.toml` holds the
settings below, and an environment variable overrides each one (environment,
then file, then default): `WEATHERBOT_LOG_LEVEL`,
`WEATHERBOT_HTTP_TIMEOUT_SECONDS`, and `WEATHERBOT_<TABLE>_<KEY>` for each key
of `[engine]`, `[monitor]`, `[notifications]`, `[web]`, `[ai]`, and
`[retention]`, such as `WEATHERBOT_ENGINE_COASTAL_REACH_KM`,
`WEATHERBOT_NOTIFICATIONS_TOAST`, `WEATHERBOT_WEB_PORT`, or
`WEATHERBOT_RETENTION_HISTORY_DAYS`.
`weatherbot config show` prints every effective value and where it came from;
`weatherbot config path` prints where the files live. The `[engine]`
values are the alert ladder's calibrated defaults; their outcome intervals and
evidence are in [the written ladder](docs/ALERT-LADDER.md).

```toml
[logging]
level = "INFO"          # DEBUG, INFO, WARNING, ERROR, or CRITICAL

[http]
timeout_seconds = 30    # more than 0, at most 300

[engine]
coastal_reach_km = 25               # 0 to 200
segment_end_tolerance_km = 5        # 0 to 50
cone_horizon_h = 120                # 1 to 120
hurricane_wind_floor_pct = 10       # a band lower bound: 0, 5, 10, 20, ..., 90
tropical_storm_wind_floor_pct = 5   # a band lower bound
development_chance_floor_pct = 0    # a band lower bound

[monitor]
cycle_lock_wait_seconds = 120       # 1 to 3600: how long a cycle waits for another
confirm_after_minutes = 5           # 1 to 60: delay before a held-drop confirmation cycle
window_offset_minutes = 15          # 1 to 60: minutes after each UTC product hour when a window opens
window_jitter_seconds = 120         # 1 to 600: maximum positive random delay on a window's opening
window_close_minutes = 60           # 1 to 180: minutes after the product hour when the window runs anyway
roster_poll_minutes = 5             # 1 to 60: poll interval inside an open window until roster and cone agree
roster_interval_minutes = 15        # 1 to 60: roster watch interval when every location is at level 1
roster_interval_relevant_minutes = 5 # 1 to 60: roster watch interval while any location is above level 1
alert_interval_minutes = 5          # 1 to 60: NWS alert watch interval while a US location is above level 1
retry_base_minutes = 5              # 1 to 60: first retry delay after a ladder source fails (doubles each retry)
retry_count = 3                     # 1 to 10: maximum retries per run of ladder-source failures
degraded_after_failures = 3         # 1 to 10: consecutive failures before the degraded-data alarm fires
heartbeat_minutes = 5               # 1 to 60: how often the running monitor writes its runner heartbeat

[notifications]
cooldown_hours = 6                  # 0 to 48: repeat window per event key
# quiet_hours_start = "22:00"       # HH:MM (00:00 to 23:59), set with quiet_hours_end
# quiet_hours_end = "07:00"         # HH:MM (up to 24:00); start != end
quiet_hours_time_zone = "local"     # "local" or an IANA zone name
toast = true                        # false: notifications go to the in-app log only

[web]
host = "127.0.0.1"                  # "127.0.0.1", "::1", or "localhost" (loopback only)
port = 8765                         # 1024 to 65535 (or 0 for an ephemeral port in tests)
corpus = ""                         # replay corpus directory for /api/replay, or "" for none

[retention]
history_days = 0                    # 0 (keep everything) or 30 to 3650
```

An unknown key or a bad value stops the program with a message that names the
key and never repeats the value. No setting holds a secret, a location, or a
coordinate. Your locations live in the database.

The database is SQLite in WAL mode. Its schema is the Alembic head of the
migrations in `src/weatherbot/services/persistence/migrations/`, which ship
in the wheel. Opening a database that is behind the head first copies it,
through SQLite's online backup API, to
`backups/weatherbot-<UTC stamp>-<revision>.sqlite3`, then upgrades it. That
copy is the rollback. A database written by a newer Weatherbot refuses to
open, and nothing ever downgrades it.

Revision `0003` adds the assessments `weatherbot status` stores, three tables
written in one transaction per run:

- `assessments`: one row per location, snapshot, and ruleset (the thresholds'
  fingerprint with the rule order). It holds the level, the deciding rule,
  whether every input was available, the thresholds, and the whole assessment
  as JSON, which loads back equal.
- `assessment_evidence`: one row per evidence record of the deciding rule and
  per official product considered, with its kind, rule, source, code or event,
  and distance, for queries.
- `assessment_changes`: the change events from the location's previous stored
  assessment, in order.

Rerunning `status` over the same snapshot and ruleset stores nothing new; a
replay is never stored. An assessment's distances, bearings, and arrival
instants locate the location as surely as its coordinates do, so they stay in
this database and on your terminal, and no log line above DEBUG holds one.
`weatherbot locations remove NAME` removes the location with its alert
observations and its assessments, their evidence and changes included, in the
same transaction: the database cascades every row from the location's.
`weatherbot locations evacuation NAME on|off` sets the operator's toggle and
records when (`locations.evacuation_order_set_at`); a `status` that fetches a
new snapshot assesses with it.

Revision `0004` stores unchanged geometry once, shared by the snapshots that
use it. A product's content (its kind, CRS, GeoJSON, and other fields: all
but its provenance, which carries the fetch's instant) is stored once,
compressed, in `geometry_contents`, keyed by the SHA-256 of its canonical
JSON. Each response's provenance is stored once per snapshot in
`snapshot_provenances`, and `snapshot_geometries` links each product of a
snapshot to its content and its provenance. A second `status` over unchanged
answers therefore adds links and provenances, not products: well under
128 KiB, where every cycle used to add 2.0 MiB
(`tests/cli/test_storage_growth.py`). Snapshots stored before the revision
keep their products in `product_geometries` and load back as they were.
Removing a snapshot removes its links and provenances; a content row is never
changed in place, and one that no snapshot uses any more stays until
`weatherbot.services.retention.RetentionService` prunes it (`weatherbot prune`,
`POST /api/retention/run`, or `RetentionWorker`'s daily `03:30` local check when
`[retention] history_days` is `30` to `3,650`). Revision `0010` indexes the four
foreign keys (`raw_responses.sha256`, `snapshot_geometries.content_id`,
`monitor_cycles.snapshot_id`, and `notifications.assessment_id`) so batched
retention deletes never scan referencing tables.

`weatherbot.services.settings_file` (`apply_changes`, the only module that
imports `tomlkit`) writes the 12 allowlisted `[notifications]`, `[ai]`, and
`[retention]` keys (`PUT /api/settings`) to `weatherbot.toml` atomically while
preserving every comment and unrelated line byte for byte, refusing any key set
in the environment (`409`) or a stale `file_sha256` (`409`), and
`LiveSettings` reloads `weatherbot.toml` on `(st_mtime_ns, st_size)` changes so
quiet hours, cooldown, AI feature toggles, and `history_days` take effect at the
next cycle without restarting `serve`.

### The monitor cycle, its lock, and the heartbeat

`weatherbot.services.monitor.MonitorService.run_cycle(trigger)` is the one path
that fetches, stores, assesses, and records. It takes the cycle lock, records
the cycle as started (`monitor_cycles`, revision `0005`), fetches and stores a
snapshot (or uses a stored one, for `status --no-fetch`), assesses and stores
every location (`fetch`, `storms`, and `alerts` skip this), records the
heartbeats and the cycle's end in one transaction, calls its listeners, and
gives the lock back. Every command that fetches goes through it. An exception
records the cycle as `error` with its class name, never its message.

The cycle lock is `cycle.lock` in the data directory, and opening a database
behind the head takes `migrate.lock` there, so two processes migrate it once.
Both are `weatherbot.services.locks.ProcessLock`: the operating system's lock on
the file's first byte (`msvcrt.locking` on Windows, `fcntl.flock` elsewhere),
which the operating system frees when the holding process ends. The holder
writes its process id and start instant to `<lock>.info` for whoever reads the
directory; nothing decides anything from that sidecar. A cycle that waits past
`[monitor] cycle_lock_wait_seconds` is recorded as `skipped`, and the command
says "another cycle is running; try again" and exits 1. Every transaction that
writes begins `BEGIN IMMEDIATE` (`writing_session`), so two processes that write
at once wait for each other (up to the 30-second busy timeout) instead of one
failing with `database is locked`; reads stay deferred.

`heartbeats` holds one row per source, watch, and monitor process: the last
attempt, the last success, the run of consecutive failures with the last error
kind, and the cadence its writer expects. A source that answered (or answered
304) succeeds; one that failed adds a failure; one the cycle did not need (no
active storm, no location inside NWS coverage) records the attempt and clears
its cadence, so it is never stale and never failing. Only a scheduled runner
promises a cadence (three hours per source, NHC's product spacing); a manual
command leaves each row's cadence as it is. The staleness rule
(`weatherbot.services.health.staleness`) calls a row stale when it promises a
cadence and has never succeeded or last succeeded more than twice that cadence
ago. `status` shows a yellow banner for each stale row and lists every row in
its document's `staleness`; `doctor`'s `heartbeat` check is skipped while no row
promises a cadence (so a fresh install exits 0), passes when none is stale, and
fails when one is. Log lines name the runner, the trigger, the cycle, the
status, and counts, never a coordinate, a distance, a bearing, or a URL above
DEBUG.

### The notification policy, goldens, and in-app log

`weatherbot.services.policy.decide` is the pure notification policy: it imports
only `weatherbot.models` and standard-library value types, reads no clock or
I/O, and is scanned by `tests/test_architecture.py` and held to at least 90
percent branch coverage on its own in CI. `NotificationService.decide_cycle`
reconstructs each location's `PolicyState` from `notification_decisions`
(revision `0006`, with `notifications` and `notification_deliveries`), decides
each newly created assessment once in a `BEGIN IMMEDIATE` transaction, and
delivers through the configured channels (starting with `LogChannel`, which
records `log`/`delivered` in SQLite). `weatherbot notify log [--limit N]
[--json]` inspects the in-app log and its `notifications` document.

`scripts/build_notification_goldens.py` freezes the Irma (`AL112017`)
notification timelines at both public landmarks under `defaults` and `strict`
(24-hour cooldown and 00:00–24:00 quiet hours in the landmark's zone) in
`tests/golden/notifications/`:

```sh
uv run python scripts/build_notification_goldens.py --review-only
uv run python scripts/build_notification_goldens.py --check
uv run python scripts/build_notification_goldens.py --approve-date YYYY-MM-DD --review-sha256 SHA
```

As with the engine goldens, an agent never approves notification goldens on its
own; `--approve-date` is run only after the operator explicitly approves the
displayed review digest in the session.

### The toast channel

A channel is anything with a `name` and an `async deliver(notification)` that
returns a `Delivery(result, detail)` and never raises
(`weatherbot.services.notifications.Channel`). The result is `delivered`,
`failed`, `disabled`, or `unavailable`, and the detail is an HRESULT, an error
class, a setting's name, or what to run, never the notification's text.
`NotificationService` stores one delivery row per channel. Its default is
`LogChannel` alone; every command that runs a cycle (`fetch`, `storms`,
`alerts`, `status`, and `check --once`) and `notify test` pass the toast
beside the log, so the toast never replaces the log.

`weatherbot.services.toast.ToastChannel` shows a notification as a Windows
toast through pywinrt 4 (`winrt-runtime` and four projection packages at
`4!10.0.28000.2957`, installed on Windows only): the title, the first two body
lines, and the disclaimer's notice as its attribution. It reads Windows'
notification setting first (anything but `Enabled` is `disabled`, with the
setting's name), shows the toast, and waits up to two seconds for Windows to
report a failure, which arrives on another thread with its HRESULT. With
neither, the result is `delivered`, which means that Windows accepted the toast,
not that you saw it: with Do Not Disturb on, Windows 11 puts a toast straight
into the notification center without a banner, and tells the app nothing.

An unpackaged app shows toasts under an application identity registered in
`HKEY_CURRENT_USER\Software\Classes\AppUserModelId\Weatherbot.Monitor` with a
`DisplayName`. `weatherbot notify setup` registers it (no administrator rights
needed), `notify setup --remove` removes it, and both do nothing on a second
run. Sending never writes the registry. Without the identity, a toast is
`unavailable` ("run weatherbot notify setup"). `toast_channel(settings)`
returns `NullChannel`, which is always `unavailable`, off Windows and when
`[notifications] toast` is `false`. Every `winreg` and `winrt` import sits
behind `if sys.platform == "win32":`, and the `winrt` packages load on the
first toast. Ubuntu's tests, pyright, and the wheel smokes therefore import
none of them, and CI's `typecheck` job runs on Windows as well. `doctor`'s
`toast` check reads the stored deliveries: it is skipped off Windows, with the
toast off, and before any toast is stored. It fails when the latest toast
failed, was disabled, or was unavailable, or when the identity is gone although
a toast was delivered before.

No ordinary test shows a toast or touches the registry. `tests/conftest.py`
sets `WEATHERBOT_NOTIFICATIONS_TOAST=false` for every test, the live suite
included. The command tests run on `cli_support.runtime()`, whose `Runtime`
hands every command a `FakeToast` (`make_toast`, the toast's seam, as
`make_fetcher` is the network's) and a `FakeRegistry` behind `identity`.
`ToastChannel`'s own tests pass a fake notifier, which raises Windows'
`Failed` event from a timer thread. The one real toast is
`tests/desktop/test_toast_desktop.py`, marked `desktop` and deselected by
default. Run it on your Windows machine after `weatherbot notify setup`, when
you are there to look:

```sh
uv run weatherbot notify setup
uv run pytest -m desktop tests/desktop/test_toast_desktop.py
```

### The scheduler, watches, alarms, log file, and simulated advisory

`weatherbot.services.scheduler.Scheduler` is the application's small asyncio
scheduler (written in place of APScheduler, whose 3.11.3 release is untyped and
has an unreleased fix for a loop-stopping exception bug, while 4.0 is an alpha).
It sleeps at most 60 seconds at a time and compares due times with the UTC wall
clock, draws one positive random delay per due instant (`random.uniform(0,
jitter)`), runs one job at a time without starting a running job twice, logs and
isolates any job failure on its heartbeat, and runs one coalesced `resume` cycle
when a wake arrives more than 60 seconds after the instant its sleep was due to
end (a long job is not a gap).

`weatherbot.services.schedule.MonitorSchedule` wires the six jobs onto
`Scheduler` for `weatherbot serve` and `weatherbot check` (without `--once`):

- `startup`: runs one `startup` cycle immediately when the monitor starts.
- `window`: opens at each of NHC's eight UTC product hours (`00`, `03`, `06`,
  `09`, `12`, `15`, `18`, and `21` UTC) plus `window_offset_minutes` (15), with
  up to `window_jitter_seconds` (120) of delay. Each run reads the roster
  conditionally and queries the summary service's `Forecast Cone` layer for
  attributes only (`weatherbot.sources.nhc_map.fetch_cone_advisories` over
  `arcgis.attributes` with `ATTRIBUTE_PARAMETERS`: `where=1=1`,
  `outFields=binnumber,advisnum`, `returnGeometry=false`, `f=json`); until every
  active storm's public advisory is issued at or after the product hour and the
  cone layer shows that same advisory, it reschedules itself
  `roster_poll_minutes` (5) later, and runs one `window` cycle once they agree
  or at `window_close_minutes` (60). With no active storm it runs at once.
- `roster`: polls `CurrentStorms.json` conditionally every
  `roster_interval_minutes` (15), or `roster_interval_relevant_minutes` (5)
  while any location's latest assessment is above level 1, with up to 30 seconds
  of delay, sharing a 60-second in-memory roster cache with `window` and a
  process-lifetime `MemoryValidatorStore`. It records the `roster` watch
  heartbeat and runs a `roster` cycle only when the active storms or their
  advisories differ from the latest stored snapshot's.
- `alerts`: runs only while at least one location inside NWS coverage is above
  level 1, every `alert_interval_minutes` (5, minimum 1 — at least twice the NWS
  API documentation's 30-second recommendation), with up to 30 seconds of delay.
  It calls `fetch_alerts` per relevant US location, records the `alerts` watch
  heartbeat (clearing its expected cadence when idle), and runs an `alerts`
  cycle when any location's set of alert ids and `sent` instants differs from
  the latest stored snapshot's.
- `confirm` and `retry`: `confirm` runs a `confirm` cycle at `CycleResult.confirm_at`
  when the policy holds a drop; `retry` runs a `retry` cycle at 5, 10, and 20
  minutes (`retry_base_minutes`, doubled up to `retry_count = 3`) after a cycle
  in which a ladder source (`nhc-current-storms`, `nhc-map-tropical-summary`,
  `nws-alerts-point`, `nws-alerts-zone`) failed or an `error` cycle, and resets
  once those sources answer. Failures of non-ladder sources (such as graphics or
  text products) schedule no retry.
- Process heartbeat and alarms: an independent asyncio task
  (`run_heartbeat_task`) writes the `runner` heartbeat (`serve` or `check`)
  every `heartbeat_minutes` (5) while jobs run, and a clean stop clears its
  `expected_every_s` so a deliberately stopped monitor never looks stale. When a
  ladder source or watch reaches `degraded_after_failures` (3) consecutive
  failures, the monitor sends one `degraded` notification through the log and
  the toast, and sends a `recovered` entry when it answers again (with a toast
  only if the degraded notification delivered a toast; quiet hours hold back the
  toast only while every location is at level 1 or 2). When `open_database`
  refuses a newer schema revision or fails a migration, `serve` and `check` log
  it, send one database-free toast (`deliver_database_refused_toast`), and exit 1.

`serve` and `check` take `data_dir/monitor.lock` (`ProcessLock` with no wait; a
second instance exits 2 naming the holder's process id and start instant) and
write a rotating log file at `data_dir/logs/weatherbot.log` (1 MiB per file,
five files kept, UTC ISO-8601 timestamps, and `RedactingFilter` so coordinates
are redacted above DEBUG while DEBUG shows full request URLs). When `sys.stderr`
is `None` (`pythonw.exe`), `configure_logging` attaches only the rotating file
handler and points `sys.stdout` and `sys.stderr` at `os.devnull`.

To verify the full scheduled chain and a real toast on your Windows machine in a
temporary directory (over recorded fixtures with `respx`, never touching your
data directory or network), run:

```sh
uv run weatherbot notify setup
uv run python scripts/simulate_advisory.py
```

### Task Scheduler, the hourly fallback, and machine health checks

`weatherbot.services.tasks` builds and manages the two Windows Task Scheduler
1.2 definitions under `\Weatherbot\` without administrator elevation
(`InteractiveToken`, `LeastPrivilege`), running `%SystemRoot%\System32\schtasks.exe`
and `%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe` with
`CREATE_NO_WINDOW = 0x08000000` behind a `SubprocessRunner` seam:

- `\Weatherbot\serve` runs `pythonw.exe -m weatherbot serve` on `LogonTrigger`
  for the current `USERDOMAIN\USERNAME`, with `ExecutionTimeLimit` `PT0S`,
  `MultipleInstancesPolicy` `IgnoreNew`, and battery restrictions disabled.
- `\Weatherbot\check` runs `pythonw.exe -m weatherbot check --once --if-stale`
  on an hourly `TimeTrigger` starting at 25 minutes past the hour, with
  `ExecutionTimeLimit` `PT30M` and `StartWhenAvailable` enabled.

`weatherbot install-task [--allow-checkout] [--json]` refuses a source
checkout's `.venv` unless `--allow-checkout` is passed, registers the toast
identity, writes temporary UTF-16 XML files in `data_dir`, registers both tasks,
deletes the temporary XML files, and queries Task Scheduler via PowerShell 5.1
JSON (`query()`). `weatherbot uninstall-task [--json]` ends `\Weatherbot\serve`,
deletes both tasks, and clears the `serve` runner heartbeat's expected cadence.

On the default data directory (skipped when `WEATHERBOT_DATA_DIR` is set),
`doctor` adds `tasks` and `path` checks and fails `heartbeat` when
`\Weatherbot\serve` is installed but its runner heartbeat is stale or absent.
`tests/desktop/test_tasks_desktop.py` (`pytest -m desktop`) proves unelevated
registration, readback, and deletion of a disabled `\Weatherbot\probe` task on
your Windows machine:

```sh
uv run pytest -m desktop tests/desktop/test_tasks_desktop.py
```

The tests never touch any of this. An autouse fixture in `tests/conftest.py`
points both directories into each test's temporary directory, clears every
other `WEATHERBOT_*` variable except the development tools'
`WEATHERBOT_DENYLIST` and `WEATHERBOT_CORPUS_CACHE`, turns the toast off, and
sets `WEATHERBOT_WEB_PORT=0`.

### The web server, security guards, and OpenAPI schema

`weatherbot.web` is the FastAPI layer (`weatherbot.cli` sits above
`weatherbot.web` in the import-linter hierarchy so `weatherbot serve` lazy-loads
the web server while `weatherbot.web` never imports `weatherbot.cli`). `serve`
starts `WebServer` alongside `run_monitor` on the same `asyncio` loop over a
pre-bound loopback socket (`SO_EXCLUSIVEADDRUSE` on Windows, `SO_REUSEADDR` on
POSIX, with up to five 2-second bind retries on `EADDRINUSE` / `WSAEADDRINUSE`);
if the port cannot be bound or Uvicorn exits during startup, `serve` logs one
`WARNING` and keeps the monitor running without the web server. `weatherbot
check` never starts the web server.

`weatherbot.web.guards` wraps every response in a pure ASGI security-header
middleware (`Content-Security-Policy` allowing OpenStreetMap tiles at
`https://tile.openstreetmap.org` and `frame-ancestors 'none'`, `X-Frame-Options:
DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy:
strict-origin-when-cross-origin`, `Cross-Origin-Opener-Policy: same-origin`,
`Cross-Origin-Resource-Policy: same-origin`, `Permissions-Policy`,
`Cache-Control: no-store` on `/api/*`, and no `Access-Control-Allow-*` headers),
Starlette's `TrustedHostMiddleware` (`127.0.0.1`, `localhost`, `[::1]`), and a
Fetch Metadata and write guard (`OPTIONS` returns `405`; `/api/` requests with
`Sec-Fetch-Site` outside `same-origin`/`none` return `403`; state-changing
methods require a matching loopback `Origin` when present and `Content-Type:
application/json`). Validation errors strip `input` from every item so request
values and coordinates are never echoed back.

`weatherbot.web.static_files` loads `src/weatherbot/web/static/` into memory once
at app creation, injects a per-response cryptographic nonce into `index.html` and
its `style-src` CSP directive, serves `/assets/*` as `public, max-age=31536000,
immutable`, and serves a plain HTML fallback naming `CONTRIBUTING.md` when the
frontend bundle has not been built yet. Every route handler that reads a
repository is a synchronous `def` function so FastAPI runs its SQLite reads on
the worker threadpool without blocking the asyncio loop:

- `GET /api/health` (`HealthResponse`): version, database revision against head,
  scheduler state and next UTC product hour, heartbeats with staleness, UI
  bundle state, `corpus` availability, and the disclaimer reminder.
- `GET /api/locations` (`LocationsResponse`): watched locations ordered by name,
  with coordinates, NWS coverage, stored county or forecast zone polygon (with
  CRS), evacuation toggle state, and nearest breakpoint span.
- `GET /api/assessments` (`AssessmentsResponse`): latest stored assessment per
  location from the latest snapshot (never assessing live on the request path),
  with rounded distances and bearings, `toggle_changed` / `toggle_note` when the
  evacuation toggle changed after the assessment was stored, and snapshot
  metadata.
- `GET /api/storms` (`StormsResponse`) and `GET /api/alerts` (`AlertsResponse`):
  active storms, products, graphical outlook, 5 km wind-speed probabilities, and
  per-location NWS alerts (`is_county_context`) or watch-warning segments
  (`segment_ends`) from the latest stored snapshot.
- `GET /api/timeline` (`TimelineResponse`) and `GET /api/notifications`
  (`NotificationsResponse`): unified reverse-chronological history of stored
  assessments (each with its change events and deciding evidence) and stored
  notifications (with per-channel deliveries and policy decisions), bounded by
  `limit` (`1..500`, default `100`) and optional `?location=` query parameter.
- `GET /api/settings` (`SettingsResponse`) and `GET /api/disclaimer`
  (`DisclaimerResponse`): effective settings with per-field origin (`default`,
  `file`, or `env`) and whether `weatherbot.toml` was modified since `serve`
  started, plus the full `DISCLAIMER.md` text and essentials.
- `GET /api/map` (`MapResponse`) and `weatherbot.web.map_layers`: pure GeoJSON
  layer builder serving cones, forecast tracks, forecast points, watch-warning
  segments (with `breakpoint_names` from `segment_ends`), graphical outlook
  areas, and watched location points and polygons, each carrying its explicit
  `crs` (`name` and `datum`, without `wkt`). Central Pacific storms crossing the
  antimeridian have longitudes unwrapped by `±360°` relative to the storm's first
  forecast point (`|lon - ref_lon| > 180°`). A bounded 8-snapshot LRU cache
  (`SNAPSHOT_CACHE`) is shared across `/api/map`, `/api/storms`, and
  `/api/alerts` so polling all three decodes the latest snapshot once.
- `GET /api/replay` (`ReplayStormsResponse`) and
  `GET /api/replay/{atcf_id}/{advisory}` (`MapResponse` with `origin="replay"`
  and `native` / `D_Sphere` CRS): enabled via `weatherbot serve --corpus DIR`
  (which exits 2 before taking `monitor.lock` if `DIR` is not a valid corpus) or
  `[web] corpus` / `WEATHERBOT_WEB_CORPUS` (which logs a `WARNING` and starts
  with replay off if invalid). Without a corpus, both routes return `404`.

Regenerate the committed OpenAPI 3.1 schema after changing a route or schema
model:

```sh
uv run python scripts/export_openapi.py           # writes docs/api/openapi.json
uv run python scripts/export_openapi.py --check   # exits 1 if docs/api/openapi.json is stale
```

#### The event stream

`GET /api/events` (`weatherbot.web.routes.events`, `EventSourceResponse`
annotated `AsyncIterable[StreamEvent]`) streams Server-Sent Events from
`EventHub` (`weatherbot.services.events`) with `Cache-Control: no-store` and
`X-Accel-Buffering: no`. At most `MAX_SUBSCRIBERS = 16` clients may subscribe at
once (a seventeenth receives `503`), and each subscriber has a bounded queue of
`MAX_QUEUE_SIZE = 100` events; if a slow subscriber fills its queue, the hub
closes that subscriber (`None` sentinel) so the browser reconnects without
stalling other subscribers or the monitor. `WebServer` runs `hub.close` in
`before_stop` so open streams exit cleanly before Uvicorn waits on connections.

Every event is a `StreamEvent` carrying an `EventKind` (`hello`, `cycle`,
`snapshot`, `assessment`, `alert`, `notification`, `location`, or `health`) and
an `invalidate` list drawn from the nine `QueryKey` values (`health`,
`locations`, `assessments`, `storms`, `alerts`, `timeline`, `notifications`,
`settings`, `map`); no event field carries coordinates, geometry, distance, or
bearing:

- `hello` is yielded immediately on every new or reconnected stream with
  `started_at`, the latest completed `cycle_id`, and all nine `QueryKey` values
  in `invalidate`, so a reconnecting page refetches every query after a drop or
  a `serve` restart.
- `hub.cycle_listener` publishes `cycle` (`invalidate`: `health`), `snapshot`
  when a snapshot is present (`storms`, `map`, `alerts`), one `assessment` per
  newly created stored assessment (`assessments`, `timeline`), one `alert`
  whenever that assessment's changes include an `official_*` kind (`alerts`),
  and one `notification` without `display` for each stored notification that
  `BrowserChannel` did not already publish (`notifications`, `timeline`).
- `CycleWatcher` polls SQLite every 10 seconds on the worker threadpool so
  cycles, notifications, assessments, and location mutations committed by
  another process (`weatherbot check --once`, `locations add`/`remove`/
  `evacuation`, `notify test`) reach the hub within one interval without
  re-publishing events that `serve`'s own listener, `BrowserChannel`, or write
  routes already emitted.
- `StalenessTimer` sleeps until the earliest
  `last_success_at + 2 * expected_every_s` boundary across heartbeat rows with
  an expected cadence, publishing one `health` event (`invalidate`: `health`) at
  that instant and rescheduling after each cycle or firing.
- `BrowserChannel` (`[notifications] browser = true`, overridden by
  `WEATHERBOT_NOTIFICATIONS_BROWSER`) is added only in `weatherbot serve`
  (`serve_channels`), never in CLI commands (`Context.channels`). Its
  `interrupts` property is `True`, so quiet-hours alarms (`include_toast=False`)
  deliver only to non-interrupting channels (`LogChannel`). When invoked, it
  records `disabled` (`browser notifications off`) when turned off in settings,
  `unavailable` (`no open dashboard`) when `hub.subscriber_count == 0`, and
  `delivered` when at least one subscriber is connected (publishing
  `notification` with `display=True` and `invalidate`: `notifications`,
  `timeline`).
- `weatherbot.web.routes.actions` exposes the four JSON write endpoints:
  - `POST /api/locations`: resolves NWS coverage and geometry and adds the
    location (`201`, `409` on `LocationNameTakenError`, `422` when outside NWS
    coverage, `502` on lookup failure), publishing `location` (`locations`,
    `assessments`, `map`).
  - `PUT /api/locations/evacuation`: updates `evacuation_ordered` or
    `evacuation_zone` (`200`, `404` when unknown), publishing `location`.
  - `POST /api/cycles`: triggers a `manual` cycle through `serve`'s running
    `MonitorSchedule` under runner `serve` so a held drop still schedules its
    confirmation cycle (`202` with `status="accepted"`, `409` while a manual
    cycle is already in flight, and `429` with `Retry-After` during the
    60-second cooldown after a manual cycle completes).
  - `POST /api/notifications/test`: sends a `test` notification through `serve`'s
    channels (`200`, or `429` with `Retry-After` during the 10-second cooldown).

#### The frontend

`frontend/` holds the Vite 8 + React 19 + strict TypeScript 5.9.3 web interface
on Node 24 (`frontend/.nvmrc`, `"engines": { "node": ">=24.15" }`) with
Tailwind CSS 4, TanStack Query 5, React Router 8 (data mode), the unified
`radix-ui` package, and `lucide-react` icons. Every dependency in
`frontend/package.json` is pinned to an exact version (`save-exact=true`) and
locked in `frontend/package-lock.json`.

Install the locked dependencies and run the checks from the repository root:

```sh
npm --prefix frontend ci                  # install from frontend/package-lock.json
npm --prefix frontend run api:generate    # write frontend/src/api/schema.d.ts from docs/api/openapi.json
npm --prefix frontend run api:check       # verify schema.d.ts matches docs/api/openapi.json
npm --prefix frontend run typecheck       # tsc --noEmit (strict, noUncheckedIndexedAccess, exactOptionalPropertyTypes)
npm --prefix frontend run lint            # eslint --max-warnings 0 (typescript-eslint, react-hooks, security)
npm --prefix frontend run test            # vitest run (jsdom + Testing Library)
npm --prefix frontend run build           # build into ../src/weatherbot/web/static/ (with licenses.json)
npm --prefix frontend run licenses:check  # verify every bundled dependency in licenses.json is on the SPDX allowlist
npm --prefix frontend run audit           # npm audit --audit-level=high
```

For interactive frontend development, run the backend and the Vite dev server
side by side on loopback (`127.0.0.1`):

```sh
uv run weatherbot serve --no-open         # serves /api/* and /api/events on http://127.0.0.1:8765
npm --prefix frontend run dev             # serves the UI on http://127.0.0.1:5173 and proxies /api to 127.0.0.1:8765
```

After changing any FastAPI route or Pydantic response model, regenerate both the
committed OpenAPI schema and the TypeScript definitions, and refresh the
committed read-API JSON fixtures used by the frontend Vitest suite:

```sh
uv run python scripts/export_openapi.py
npm --prefix frontend run api:generate
uv run python scripts/export_api_fixtures.py          # writes frontend/src/test/fixtures/*.json
uv run python scripts/export_api_fixtures.py --check  # exits 1 if any fixture is missing or stale
```

`scripts/export_api_fixtures.py` builds a temporary SQLite database over the
recorded answers with both public landmarks (`scripts/public_landmarks.toml`)
and the committed replay corpus, calls every read route (including
`/api/replay` and `/api/replay/AL112017/036`) through `httpx.ASGITransport`,
replaces random `uuid4` snapshot IDs, `settings_file`, and `ui.index_sha256`
with deterministic placeholders, rounds GeoJSON geometry coordinates to two
decimal places so `scripts/check_personal_data.py` rule R2 passes, and writes
twelve JSON files under `frontend/src/test/fixtures/`.
`tests/web/test_api_fixtures.py` fails if any committed fixture is stale or
fails Pydantic `model_validate_json` against its response model.

The five data pages live in `frontend/src/pages/` (`Dashboard.tsx`,
`Storms.tsx`, `Alerts.tsx`, `Timeline.tsx`, and `Settings.tsx`, sharing pure
formatters in `frontend/src/pages/format.ts`), and the map page lives in
`frontend/src/map/` (`MapView.tsx`, `useLeafletMap.ts`, and `layers.ts`):

- `/` (`Dashboard`): one level card per watched location (`GET /api/assessments`
  and `GET /api/locations`), showing its threat level badge (`At least Level N`
  with the missing inputs when `complete` is `false`), deciding rule and
  evidence, recommended actions, covering official products and county-zone
  context alerts (labeled so they are never mistaken for covering alerts),
  storm threats (`0.1 km` distances, integer degree bearings, `0.1 h` lead
  hours, and arrival readings with origin), 5 km wind-speed probabilities,
  changes since the previous assessment, breakpoint span, evacuation-order
  toggle (`PUT /api/locations/evacuation`) with the `toggle_note` banner when
  flipped after the stored assessment, an `aria-live="polite"` announcement
  region, a `Check now` button (`POST /api/cycles`, disabled until a `cycle`
  `StreamEvent` arrives), and an empty state showing the disclaimer essentials
  with a link to `/settings`.
- `/storms` (`Storms`, `GET /api/storms`): active cyclones from the latest
  snapshot (classification, intensity, pressure, movement, and product summary
  including arrival-time origin and unresolved reasons), graphical Tropical
  Weather Outlook areas, 5 km wind-speed probability product summaries, and a
  quiet-tropics empty state.
- `/alerts` (`Alerts`, `GET /api/alerts`): per-location covering NWS alerts,
  county-zone context alerts, and NHC coastal watch-warning segments (`HWR`,
  `HWA`, `TWR`, `TWA`) with geodesic distances and breakpoint names.
- `/timeline` (`Timeline`, `GET /api/timeline` and `GET /api/notifications`):
  chronological history of stored assessments and notifications with a location
  filter, showing change events, notification titles/bodies, per-channel
  delivery results (`log`, `toast`, `browser`), and policy decisions.
- `/settings` (`Settings`, `GET /api/settings`, `/api/disclaimer`,
  `/api/locations`, and `/licenses.json`): add-location form
  (`POST /api/locations`), browser notification switch and `Send test
  notification` button (`POST /api/notifications/test`), effective settings table
  with origins (`default`, `file`, `environment`) and the reload banner when
  `file_modified_since_start` is true, the 11-rule alert ladder in fixed
  evaluation order, the full `DISCLAIMER.md` text (`#disclaimer`), and bundled
  frontend dependency licences from `/licenses.json`.

### The map

`/map` (`frontend/src/map/MapView.tsx`, `useLeafletMap.ts`, and `layers.ts`)
renders the official NHC and NWS geometries from `GET /api/map` directly on
Leaflet (`leaflet` `1.9.4`, pinned to major 1 in `frontend/package.json` and
 `.github/dependabot.yml`; never `react-leaflet`):

- **OpenStreetMap basemap**: `https://tile.openstreetmap.org/{z}/{x}/{y}.png`
  with `maxZoom: 19`, `referrerPolicy: "strict-origin-when-cross-origin"`,
  `crossOrigin` unset, no `keepBuffer` above Leaflet's default, and visible
  attribution `"© OpenStreetMap contributors"` linking to
  `https://www.openstreetmap.org/copyright`.
- **Six toggleable layers and legend** (all on by default): storm cones (`cone`),
  forecast tracks (`track`), forecast points (`points`, vector circle markers
  coloured by classification with UTC + local time-zone tooltips and intensity),
  coastal watch and warning segments (`watches_warnings`, NHC colours: `HWR`
  red, `HWA` pink, `TWR` blue, `TWA` yellow, with breakpoint names), Tropical
  Weather Outlook areas (`outlook`, coloured by formation chance: low yellow,
  medium orange, high red), and watched locations (`locations`, circle markers
  and stored NWS zone polygons).
- **Exact coordinates and CRS provenance**: `layers.ts` converts GeoJSON
  `[lon, lat]` coordinates directly to Leaflet `[lat, lon]` tuples without
  transforming, wrapping, or rounding them (keeping antimeridian-crossing
  Central Pacific geometries continuous), shows each feature's `crs` (`EPSG:4326`
  or `native (D_Sphere)`) in its popup, and builds all popup and tooltip DOM
  nodes with `document.createElement` and `textContent` (never `innerHTML` or
  `L.divIcon`).
- **Fit and historical replay**: fits the view to the storms and locations on
  initial load and when `Fit` is clicked (falling back to whole-number Atlantic
  basin coordinates `[25, -65]` at zoom `4` when empty), never re-fitting on
  background `snapshot` SSE updates after the user has moved the map. When
  `/api/health` reports `corpus: true` (`weatherbot serve --corpus
  tests/fixtures/replay`), `/map` renders a replay panel with storm and advisory
  `<select>` controls (`GET /api/replay` and
  `GET /api/replay/{atcf_id}/{advisory}`), shows the `"Replay: <storm> advisory
  <n>, issued <instant> — not live"` banner, fits to the replayed advisory, and
  provides a `Back to live` button.

`frontend/src/notifications/notify.ts` is the only frontend module that calls
the Web Notifications API (`new Notification(...)` and
`Notification.requestPermission()`), storing the operator's opt-in in
`localStorage['weatherbot.notifications']`. When a `notification` `StreamEvent`
with `display: true` arrives on `/api/events`, `AppShell` always shows an
in-page Radix `Toast` banner (`role="status"`, `aria-live="polite"`) and calls
`deliverBrowserNotification(event)`, which fires a system Web Notification only
when the switch is on, `Notification.permission === "granted"`, and
`document.visibilityState === "hidden"`. Every page renders official strings
through React text nodes (`dangerouslySetInnerHTML` is never used).

`npm --prefix frontend run build` writes the production bundle and Vite's
machine-readable `licenses.json` into `src/weatherbot/web/static/`. That
directory is git-ignored so generated bundles never bloat commits; CI's
`package` job runs `npm --prefix frontend ci`, `npm --prefix frontend run
build`, and `npm --prefix frontend run licenses:check` before `uv build`,
verifies that the built wheel carries `weatherbot/web/static/index.html`,
`licenses.json`, and `assets/*`, and runs `scripts/smoke_installed_web.py`
against the installed wheel. `frontend/scripts/check-licenses.mjs` fails if any
bundled package in `src/weatherbot/web/static/licenses.json` uses a licence
outside `{MIT, ISC, BSD-2-Clause, BSD-3-Clause, Apache-2.0, 0BSD}`.

### The browser smoke

`scripts/serve_demo.py` runs `weatherbot serve`'s monitor and web server
(through `cli/serve.py`'s `_loop`) in a temporary data directory with both
public landmarks stored (`"simulated Miami-Dade"` and `"Parliament Square"`),
answering every outbound request from recorded fixtures through `respx` and
refusing any other:

```sh
uv run python scripts/serve_demo.py --port 8799 --roster-interval-minutes 1 --switch-file frontend/test-results/smoke-switch.flag
npm --prefix frontend run e2e        # Playwright browser smoke (dashboard, map, screens)
uv run python scripts/measure_idle.py # 600 s idle CPU measurement (< 0.5% per process)
```

`frontend/playwright.config.ts` and `frontend/e2e/` (`guard.ts`,
`dashboard.spec.ts`, `map.spec.ts`, `screens.spec.ts`, and `idle.spec.ts`) run
against `serve_demo.py` in headless Chromium:

- `guard.ts` routes `https://tile.openstreetmap.org/**` to the local 256×256
  `frontend/e2e/blank-tile.png`, aborts and fails on any request to an origin
  other than the server's, collects console messages, `pageerror` events, and
  `securitypolicyviolation` events (registered by an init script), and fails on
  any CSP violation, uncaught page error, or console message containing a
  landmark coordinate rendering.
- `dashboard.spec.ts` checks both landmarks' cards and the footer disclaimer
  notice, exercises the Radix `DropdownMenu` theme menu (`Dark` then `System`,
  whose injected `<style>` passes the Content Security Policy only with the
  per-response nonce), sets a `window` property mark, creates the `--switch-file`
  (so `serve_demo.py` serves advisory `023` and the synthetic `Hurricane
  Warning`, reusing `scripts/simulate_advisory.py`) and clicks `Check now`, and
  verifies that `"simulated Miami-Dade"` updates to Level 5 (`Hurricane Warning`)
  with the in-page notification toast shown and the `window` mark intact (no page
  reload).
- `map.spec.ts` opens `/map`, selects Irma (`AL112017`) at mid-storm advisory
  `031` in the replay panel, and verifies that the cone and track SVG paths, the
  forecast points, and both location markers render under the `"not live"`
  banner.
- `screens.spec.ts` captures full-page screenshots of `/` and `/map` at
  `1280×800` and `360×740` in `light` and `dark` themes into
  `frontend/test-results/screenshots/`. CI's `browser` job uploads the
  screenshots on every run and Playwright traces on failure.
- `idle.spec.ts` (tagged `@idle`, excluded from `npm --prefix frontend run e2e`,
  and run via `npm --prefix frontend run e2e:idle` inside
  `scripts/measure_idle.py`) lets `/` settle for 30 s, samples `TaskDuration`
  from a Chrome DevTools Protocol (`Performance.getMetrics`) session before and
  after a 600 s window while `scripts/measure_idle.py` samples the
  `serve_demo.py` process's `user + system` CPU time via `psutil` at production
  intervals over the same 600 s window, and verifies that both CPU shares remain
  strictly under `0.5%` of one core.

### The demonstration scenarios

After building the frontend and installing Playwright Chromium, run
`npm --prefix frontend run docs:screenshots` to regenerate the six
[guide screenshots](docs/GUIDE.md) from the loopback landfall demonstration
server. Chromium loads the visible OpenStreetMap basemap tiles over the
network for these captures. The default browser tests use offline tiles.

The recordings hold one storm, Eastern Pacific Hurricane Simon, so the default
demonstration shows level 1 for both landmarks (and level 5 for the Miami-Dade
landmark once the smoke's switch file exists). `scripts/serve_demo.py
--scenario NAME` serves one of five scenarios instead, each through the real
fetch, engine, storage, API, and event path, behind the same `respx` router
that refuses every unknown request:

```sh
uv run python scripts/serve_demo.py --scenario quiet --port 8802
uv run python scripts/serve_demo.py --scenario landfall --port 8806
```

| Scenario   | `simulated Miami-Dade` | `Parliament Square`        | Port |
| ---------- | ---------------------- | -------------------------- | ---- |
| `quiet`    | 1 `all_clear`          | 1 `all_clear`              | 8802 |
| `outlook`  | 2 `development_region` | 2 `development_region`     | 8803 |
| `cone`     | 3 `hurricane_cone`     | 2 `storm_cone`             | 8804 |
| `watch`    | 4 `hurricane_watch`    | 3 `tropical_storm_watch`   | 8805 |
| `landfall` | 5 `hurricane_warning`  | 4 `tropical_storm_warning` | 8806 |

`quiet` holds no storm, alert, or outlook area; `outlook` one synthetic
seven-day development region over both landmarks; the other three stage
Hurricane Demo (`scripts/demo_storm.py`, `AL802026`), a synthetic Atlantic storm
in the live feeds' own formats, at two decimals and labelled synthetic in its
own fields, with its watches and warnings and an NWS alert for the Miami-Dade
landmark's zone. `landfall` first stores its history (the `outlook`, `cone`, and
`watch` stages as earlier advisories), so the sparklines, the timeline, the
escalation notifications, and both change summaries have content. Every
scenario stores each landmark's briefing before the server binds, replayed from
`tests/fixtures/ai/scenario-*`. `--scenario` and `--switch-file` together exit
2, and the clock still starts at `2026-10-13 01:30 UTC`.
`scripts/demo_scenarios.py`'s `SCENARIOS` is the table above, and
`build_database` builds a scenario's database in a directory for the tests and
the recorder.

The scenario recordings are made once, with the operator's yes: twelve requests
(ten briefings and two change summaries), at most $0.60 at list price ($0.16
when they were made). The recorder refuses without a credential, prints the
count and the ceiling, and asks before anything is sent; re-record after any
change to the synthetic storm or the scenarios that moves a briefing's context:

```sh
uv run python scripts/record_ai_fixtures.py --scenario all --force   # 12 requests, <= $0.60
```

### The AI tests and the recorder

No test reaches Anthropic or the operator's credential. `tests/conftest.py`
deletes every `ANTHROPIC_*` variable and points `ANTHROPIC_CONFIG_DIR` at an
empty directory for every test, the socket guard refuses any host but loopback,
and with no credential the whole offline suite is the "AI off" run. AI tests
opt in through a replayed client (`tests/ai/ai_support.py`): an
`AsyncAnthropic` whose `http_client` is `anthropic.DefaultAsyncHttpxClient`
around an `httpx2.MockTransport` (respx cannot see `httpx2`), with a key built
at run time, so no tracked byte holds a key shape. Hand the client to the code
under test through `Runtime.make_claude`, `AiService(factory=...)`, or
`WebState(ai=...)`. Tests pass keys explicitly; none sets
`os.environ["ANTHROPIC_API_KEY"]`, because the SDK warns once per process when a
key shadows a profile, which would make log assertions depend on test order.

```sh
uv run pytest tests/ai tests/services/test_doctor_ai.py tests/web/test_api_health_ai.py
```

`tests/fixtures/ai/` holds recorded answers: response bodies only (`<case>.json`,
or the raw event stream as `<case>.sse`), never a request or response header,
with `manifest.json` (case, kind, model, date, request body SHA-256, bytes)
under a 1 MiB budget; `tests/ai/test_ai_fixtures.py` scans them for header
names and key shapes. Error answers and unusable stops (401, 429, 529, a
`refusal`, `max_tokens`) are written by hand in `ai_support.py` with synthetic
messages. A recording needs the operator's credential and spends money, so it
is made only after the operator says yes to its stated cost:

```sh
uv run python scripts/record_ai_fixtures.py --list
uv run python scripts/record_ai_fixtures.py round-trip round-trip-stream   # under $0.01
```

The recorder sends the request body `AiCaller` would send, checks that the
answer validates, prints each recording's cost at list price, refuses to
overwrite a recording without `--force`, and writes nothing when the directory
would pass its budget. `docs/AI.md` explains the credential, the settings, and
the ledger.

To start over, delete the data directory. Weatherbot creates a new database
the next time it opens one. `uv run weatherbot doctor --offline` shows both
directories, the database file, and its revision against the head.

## Security gate

Every commit passes the project's fail-closed security gate
([the roadmap](docs/roadmap/ROADMAP.md), "Per-step security gate"). The
pre-commit hook runs it before each commit, and CI's `security` job runs it
again inside the required `gate` check, so a skipped hook cannot land a
finding on `main`. Any finding blocks the commit.

| Check | What it catches | Before each commit (pre-commit) | In CI (`security` job) |
| --- | --- | --- | --- |
| Secret scan | Credentials, keys, tokens | gitleaks on the staged changes | gitleaks over the pull request's or the push's commits, redacted |
| Personal-data check | Your own values from the denylist, any coordinate that is not a public landmark, a tracked `.env` file | `scripts/check_personal_data.py` on the staged files, with your denylist | `check_personal_data.py --all --ci` and `--self-test --ci` (CI has no denylist) |
| SAST | Injection, unsafe deserialization, weak crypto, path traversal, unsafe DOM patterns | bandit over `src` and `scripts`; ESLint (`eslint-plugin-security`, `--max-warnings 0`) when `frontend/` changes | Both on every run |
| Dependency audit | Known-vulnerable or yanked packages | `scripts/audit_deps.py` (pip-audit `--strict` over `uv.lock`) and `npm --prefix frontend audit --audit-level=high` when lockfiles or manifests change | Both on every run |

The hook also runs ruff, ruff format, pyright, the import contracts, and
hygiene checks: trailing whitespace, final newlines, LF line endings, YAML and TOML syntax,
merge-conflict markers, private keys, files over 5 MB, and no commit on
`main`.

### Set up once per clone

```sh
uv run pre-commit install                                          # run the gate before every commit
uv run python scripts/check_personal_data.py --init-from-env .env  # create your denylist; prints a count only
uv run python scripts/check_personal_data.py --self-test           # prove every rule fires
uv run pre-commit run --all-files                                  # run the whole gate by hand
```

The personal-data check reads a denylist of your own values (your
coordinates, and anything else you add) kept outside the repository, so every
worktree shares it and no commit can carry it:
`%APPDATA%\weatherbot\personal-denylist.txt` on Windows,
`${XDG_CONFIG_HOME:-~/.config}/weatherbot/personal-denylist.txt` elsewhere, or
the path in `WEATHERBOT_DENYLIST`. `--init-from-env` reads `HOME_LAT` and
`HOME_LON` from a dotenv file and writes the pair at two to six decimals in
both orders, plus the values as written; `--add` appends one more value read
from standard input without echoing it. Without a denylist the hook fails
closed and prints these instructions. Never paste a denylist value into an
issue, a pull request, or an AI conversation.

Standalone decimal coordinate entries match whole numeric values, including
equivalent trailing zeros. A prefix of a different, more precise number does not
match; other strings and coordinate pairs still use literal substring matching.

Coordinates in tracked files, requests, fixtures, and examples must be the
public landmarks in `scripts/public_landmarks.toml` (Miami-Dade County Hall
and Parliament Square, Nassau). Any other coordinate fails the check. The
NOAA payload trees, `tests/fixtures/recorded/` and `tests/fixtures/replay/`,
are exempt from the general coordinate rule because storm geometry is full
of coordinates, but the denylist still covers them and every recorded
request URL must use a landmark. The checker's output names the file, the
line, and the rule, never the matched text.

Hook repositories are pinned to full commit SHAs. Refresh them with
`uv run pre-commit autoupdate --freeze` (Dependabot proposes the same
updates weekly), and keep gitleaks at the version CI downloads (see the
comment in `.pre-commit-config.yaml`).

### Bypassing the hook

`git commit --no-verify` skips the hook. Use it only in a genuine emergency,
and record every use in the pull request body with its justification. CI
re-runs the gate regardless, so a bypassed finding still blocks the merge.

## One step, one branch, one pull request

Work follows the phase roadmaps in `docs/roadmap/`:

1. Cut a branch from an up-to-date `main`: `feature/phase01-step2-uv-scaffold`
   names the step it implements.
2. Commit with [Conventional Commits](https://www.conventionalcommits.org/)
   (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`, ...).
3. Open a pull request against `main`. `main` is protected: it takes
   squash merges only, through a pull request, once the required checks pass.
4. One step per pull request; never bundle two.

## Releasing

Release candidates (`2.0.0rcN`) and public releases (`2.0.0`) follow the
runbook in [docs/RELEASING.md](docs/RELEASING.md) and are gated by the
evidence checklist in [docs/release-readiness-2.0.0.md](docs/release-readiness-2.0.0.md).
Set the version everywhere through `uv run python scripts/set_version.py <version>`,
verify consistency with `--check`, and never create or store a long-lived PyPI token:
`.github/workflows/release.yml` publishes through OIDC trusted publishing behind the
`testpypi` and `pypi` deployment environments.

## Reporting issues

Include your Python version, operating system, the steps to reproduce, and
the expected and actual behavior. Do not include real locations or API keys.
