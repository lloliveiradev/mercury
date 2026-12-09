# Phase 01: Walking skeleton, implementation plan

- **Spec:** [`phase-01-walking-skeleton.md`](../specs/phase-01-walking-skeleton.md). Read both; when they disagree, the spec wins and this plan is fixed.
- **Executor:** the owner, by hand. Review is requested per task or per group of tasks.
- **Branch:** `phase/01-walking-skeleton`, one pull request for the phase.

## Goal and approach

A synthetic, partitioned round trip runs through the real stack, locally and in CI, and an empty report exports static files.

The order is bottom-up, and each task ends with something that runs. CI starts in task 1 and grows with each task, so that differences between the laptop (`arm64`) and the runner (`amd64`) show up early. Loaders are plain Python functions that take a client; Dagster assets only wire them. That keeps idempotency and concurrency testable without Dagster.

## Global constraints

- Everything in the repository is English. Commits follow Conventional Commits.
- Python `==3.13.*`, Node 26, PostgreSQL 19.
- No real data. No secrets in git. No credential has a fallback value in a compose file or in code.
- Published ports bind to `127.0.0.1`. No `latest` tags.
- Product code imports nothing from `tools/spikes`.
- Every Makefile target has a `## comment`.
- Tests first for pure logic.

## Versions

Checked on 2026-11-28; the Dagster rows on 2026-12-08, against `uv.lock`; the web rows on 2026-12-09, against `pnpm-lock.yaml`. On 2026-12-09 (task 11) every row was read again against what the code pins: `uv.lock`, the two `package.json`, `.node-version`, `.python-version`, `.terraform-version`, the image tags and `ci.yml`. All match. Check again with the vendors before the next pin.

| Item                                          | Version                                         |
| --------------------------------------------- | ----------------------------------------------- |
| uv / pnpm / Node                              | 0.13.12 / 12.25.1 / 26.13.1                     |
| Terraform / AWS provider                      | 1.17.2 / 6.74.0                                 |
| lefthook / gitleaks                           | 2.2.4 / 8.30.1                                  |
| Postgres base image                           | `postgres:19.0-trixie`                          |
| ClickHouse image                              | `clickhouse/clickhouse-server:26.8.50.9-alpine` |
| SeaweedFS image                               | `chrislusf/seaweedfs:4.55`                      |
| Python image                                  | `python:3.13.18-slim-trixie`                    |
| Dagster / integrations                        | 1.13.32 / 0.29.32 (bumped in task 7)            |
| `dagster-webserver` / `dagster-graphql`       | 1.13.32 / 1.13.32 (task 8; GraphQL is dev only) |
| `dagster-postgres`                            | 0.29.32 (task 8)                                |
| dbt-core / dbt-clickhouse                     | 1.12.7 / 1.10.4                                 |
| clickhouse-connect                            | 1.13.0                                          |
| psycopg / SQLAlchemy                          | 3.3.9 / 2.1.9                                   |
| Alembic / pyarrow / boto3                     | 1.20.1 / 26.0.1 / 1.44.13                       |
| `uuid-utils`                                  | 1.3.0 (`python-dotenv` dropped in task 3)       |
| Ruff / Pyright / pytest                       | 0.17.6 / 1.1.414 / 9.2.0                        |
| Prettier                                      | 3.10.1                                          |
| Next.js / React                               | 16.4.6 / 19.3.1                                 |
| Fumadocs core, ui / mdx                       | 16.19.7 / 15.6.4                                |
| TypeScript / hyparquet                        | 7.0.2 / 1.33.2                                  |
| Tailwind CSS / `@tailwindcss/postcss`         | 4.3.5 / 4.3.5                                   |
| `@types/node` / `react` / `react-dom` / `mdx` | 26.6.11 / 19.3.3 / 19.3.0 / 2.0.14              |
| KaTeX / remark-math / rehype-katex            | 0.19.1 / 6.0.0 / 7.0.1                          |
| `cn` / `postcss` / `serve`                    | 0.5.2 / 8.5.34 / 14.2.8                         |
| `actions/checkout`, `setup-node`              | v7.0.1, v7.1.0                                  |
| `setup-uv`, `pnpm/action-setup`               | v10.4.0, v6.1.1                                 |
| `setup-terraform`, `gitleaks-action`          | v4.0.1, v3.0.0                                  |

The Python set resolves together with `uv pip compile` for Linux `amd64` and `arm64` and for macOS `arm64`. It has not been run.

## Decisions this plan makes

Change any of them before starting the task that uses it.

- **Host ports** (placeholders in `.env.example`): Postgres 25432, ClickHouse HTTP 38123 (not 28123, so a second stack on the same machine can keep 28123), S3 28333, filer 28888, Dagster 23000. They avoid the spike stack and port 3000, which both Dagster and the Next.js dev server use by default.
- **One** `.env` **at the root**, passed to Compose with `--env-file`. It holds the host view; the compose file overrides host and port for containers.
- `make migrate` applies both the Alembic migrations and the ClickHouse DDL.
- **No** `dagster-aws`**:** the pipeline talks to S3 with `boto3` in a small resource.
- **Ruff rules** `E`, `F`, `I`, `B`, `UP`. **Pyright** mode `standard`.
- **Run monitoring:** maximum runtime 300 s, poll interval 30 s.
- **Parquet reader in the report:** `hyparquet`, recorded in [ADR-0012](../adr/0012-nextjs-static-report-with-fumadocs.md).
- **Integer width, one choice for the whole phase:** signed 64-bit. Postgres `BIGINT`, ClickHouse `Int64`, Arrow `pa.int64()`. Unsigned types are not used: the three stores and the report must hold the same values, and the report fixture value `9007199254740993` fits a signed 64-bit integer.
- **Which client each layer takes.** The DDL tool and the Postgres loader take SQLAlchemy objects; the ClickHouse loader takes the native client, as the spec asks (item 4: "with the Python client").
  - `apply_ddl(engine: sqlalchemy.Engine, directory: Path)`.
  - `load_postgres.*(conn: sqlalchemy.Connection, ...)`: the caller owns the transaction and commits.
  - `load_clickhouse.*(client: clickhouse_connect.driver.Client, ...)`.
  - A resource therefore exposes one accessor each: `PostgresResource.engine()`, `ClickHouseResource.client()`, `ObjectStoreResource.client()` (a `boto3` S3 client).
- **Settings are read lazily.** `mercury.settings` must not read the environment or load a `.env` file at import time: `load_settings(environ)` is called by whoever needs it (a resource, `env.py`, a host script, a fixture). Importing any module of `mercury` with an empty environment must succeed, because the `unit` CI job has no `.env` and task 4 requires `definitions` to import without one. Host entry points get their environment from `uv run --env-file`, not from a loader inside the code. `load_settings` takes `os.environ` as it is and ignores names it does not declare.

## Layout after the phase

```text
pyproject.toml  uv.lock  .python-version  .env.example  .dockerignore
package.json  pnpm-workspace.yaml  pnpm-lock.yaml  .node-version
apps/pipelines/
  pyproject.toml  Dockerfile  alembic.ini
  dbt/                         dbt_project.yml, profiles.yml, models/
  src/mercury/
    settings.py  resources.py  definitions.py  dbt_assets.py
    db/                        models.py, migrations/
    clickhouse/                apply_ddl.py, ddl/*.sql
    sql/                       Postgres load SQL
    skeleton/                  parquet.py, load_postgres.py, load_clickhouse.py, record.py, assets.py, definitions.py
  tests/unit/  tests/integration/
apps/web/                      Next.js with Fumadocs
infra/docker/                  compose.yaml, postgres/Dockerfile, dagster/dagster.yaml, dagster/workspace.yaml
infra/terraform/
tools/stack/                   create_bucket.py, materialize.py, write_report_fixture.py, check_report.py
```

## Pre-mortem

### State transitions and repeats

| Transition                                   | Expected                                                    | Proven in |
| -------------------------------------------- | ----------------------------------------------------------- | --------- |
| `make bootstrap` twice                       | No change; `.env` untouched                                 | 3, 11     |
| `up` on existing volumes                     | Databases exist, creation skips                             | 2, 3      |
| `clean`, then `up` without `bootstrap`       | Stack healthy; schema and bucket missing until `bootstrap`  | 3         |
| Migrations and DDL twice                     | Second run changes nothing                                  | 3         |
| Partition rematerialized, fewer or zero rows | Exactly the new rows; other partitions untouched            | 5         |
| Same run id records again (step retry)       | One row, updated                                            | 6         |
| `.env.example` gains a variable              | `bootstrap` names the missing variable and stops            | 3         |
| Worker killed mid-run                        | Run marked failed within the limit; partition runs again    | 8, 11     |
| Test session crashed, leaving its databases  | The next session reuses or recreates them and still passes  | 3         |
| Test session crashed, leaving objects        | The next session empties the test bucket before deleting it | 3, 4      |
| A variable present but empty in `.env`       | One error names it as invalid, not a raw `ValueError`       | 3         |

### Concurrency

| Race                                  | Protection                                                               |
| ------------------------------------- | ------------------------------------------------------------------------ |
| Two runs of one partition, queued     | Tag limit on `dagster/partition`                                         |
| Two Postgres loads around the queue   | Advisory transaction lock, then delete and copy; primary key as backstop |
| Two ClickHouse loads around the queue | One staging table per run; `REPLACE PARTITION` is atomic                 |
| Two dbt builds                        | Concurrency pool `dbt_build` with limit 1                                |
| A canceled run holding the pool slot  | `run_monitoring.free_slots_after_run_end_seconds`                        |

Not protected: tests and commands that materialize in process pass through neither the queue nor the pool. Do not point them at the development data.

### Side effects before and after commit

The object write is visible at once. The two loads commit independently and may run in parallel. The control row comes last. If one load fails, one store holds the new partition and the other the old one, and **an older success row for that partition may still exist**. A `dataset_runs` row is history, not proof of the current state of the stores. The rerun repairs both. Phase 05 must not read "latest success" as "current".

### Config defaults, read from code or documentation

| Default                                                                                                     | Consequence                                                                                              |
| ----------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| Dagster run monitoring is off, with no maximum runtime                                                      | Set both, or a dead worker holds its partition                                                           |
| `max_resume_run_attempts` is 0                                                                              | Leave it. A value above 0 stops the instance with `DefaultRunLauncher`; the documentation sample shows 3 |
| `dagster asset materialize` runs in process                                                                 | `make materialize` submits through GraphQL                                                               |
| SQLAlchemy 2.1 reads `postgresql://` as psycopg 3                                                           | Write `postgresql+psycopg://` explicitly                                                                 |
| `uv sync` at the root syncs the root project                                                                | Use `--all-packages`                                                                                     |
| By default `hyparquet` reads only uncompressed and snappy                                                   | Keep the `pyarrow` default (snappy) in the fixture                                                       |
| pnpm blocks dependency build scripts until allowed                                                          | Record the choices in `allowBuilds` in `pnpm-workspace.yaml`                                             |
| Node 25 and later do not ship Corepack                                                                      | CI installs pnpm with `pnpm/action-setup`                                                                |
| Official Postgres 18+ images keep data under `/var/lib/postgresql/<major>`                                  | Mount the volume at `/var/lib/postgresql`, as the spike does                                             |
| `postgis` adds the table `spatial_ref_sys`                                                                  | Alembic must ignore it, or `check` reports a table to drop                                               |
| `dbt-core` 1.12.7 installs `dbt-core-experimental-parser` from an sdist that downloads a binary from GitHub | Builds need `github.com`, a glibc image (not Alpine), and cannot forbid source builds                    |

### What the phase removes

The hygiene-only CI jobs are replaced by the full pipeline, and `npx --yes prettier` in Make, lefthook and CI is replaced by the pinned one. Nothing else.

## Review focus

Failure modes the spec implies and its tests would miss. Each has a test in the owning task.

1. A staging table left by a killed run: the next load of that partition succeeds (task 5).
2. A missing environment variable: one error lists every missing name (task 3).
3. A partition key outside the partition set reaching a loader: rejected before any SQL (task 5).
4. A step retried inside one run: no duplicate control row (task 6).
5. A large integer crossing from Python to JavaScript: shown with every digit (task 9).

---

## Task 0: Prepare

- [x] Merge `docs/phase-01-readiness`.
- [x] Create `phase/01-walking-skeleton` from `main`.
- [x] Set phase 01 to `in progress` in [`specs/README.md`](../specs/README.md).
- [x] Install Terraform; update uv, pnpm and lefthook to the versions above.
- [x] Stop the spike stack (`docker compose down` in `tools/spikes`).

## Task 1: Toolchain and first CI jobs

**Files:** create `pyproject.toml`, `.python-version`, `apps/pipelines/pyproject.toml`, `apps/pipelines/src/mercury/__init__.py`, `apps/pipelines/tests/unit/test_package.py`, `package.json`, `pnpm-workspace.yaml`, `.node-version`; modify `Makefile`, `lefthook.yml`, `.github/workflows/ci.yml`, `.prettierignore`, `.gitignore`, `CONTRIBUTING.md`.

**Produces:** targets `lint`, `typecheck`, `test-unit`, `docs-check`, `docs-fmt`, `validate`; package `mercury`.

- [x] Root `pyproject.toml`: workspace member `apps/pipelines`; dev group with Ruff, `pyright[nodejs]`, pytest, `dagster-graphql`; `[tool.ruff]` with `extend-exclude` for `.agents` and `tools/spikes`; `[tool.pyright]` with the same exclusions; `[tool.pytest.ini_options]` with an `integration` marker.
- [x] Package `pyproject.toml` with the runtime dependencies pinned as above (`dagster-dbt[dbt-core]`, not the `dbt` extra).
- [x] Write `test_package.py::test_imports` and `test_pinned_versions`, run `make test-unit`, then create the package.
- [x] `uv lock && uv sync --all-packages`. Then run `uv sync` inside `tools/spikes`: it must keep working as its own project.
- [x] Prettier in `package.json`; `docs-check`, `docs-fmt` and the lefthook command use `pnpm exec prettier`. Add `pnpm-lock.yaml` to `.prettierignore`.
- [x] lefthook: Ruff check and format on staged Python, which fix and restage the files; Pyright on the project, which fails the commit. Fail when a tool is missing, instead of skipping.
- [x] CI jobs `format`, `gitleaks`, `lint` (check and `format --check`), `typecheck`, `unit`. Each runs its make target; the gitleaks job installs the pinned binary and runs `make scan-secrets`. Pin every action.

**As built, folded into the text above in task 11:**

- The hooks **fix** instead of failing: `ruff check --fix` and `ruff format` rewrite the staged Python and restage it. Only Pyright and gitleaks fail the commit. The hook list also carries `author` and `prettier`.
- `test_package.py` holds `test_imports` (every runtime distribution imports) and `test_pinned_versions` (the installed version equals the pin). Both belong here: they are the only guard that the lock file still matches the version table.
- Target `validate` groups `lint typecheck test-unit docs-check scan-secrets`.

**Verify:** `make validate` passes. A badly formatted Python file is reformatted by the commit hook and the commit carries the formatted file; a Python file that fails Pyright blocks the commit.

**Commit:** `build: pin the toolchain and add lint, type and unit jobs`

## Task 2: Data stores

**Files:** create `infra/docker/compose.yaml`, `infra/docker/postgres/Dockerfile`, `.env.example`; modify `Makefile`, `infra/docker/README.md`.

**Produces:** services `postgres`, `clickhouse`, `seaweedfs`; targets `up`, `down`, `restart`, `clean`; the variables below.

The "inside containers" column is what a **container** must see. This task has no container that reads these variables, so it only has to leave the host column right; the per-service overrides are written in task 8, when the Dagster services arrive. Do not add them to `compose.yaml` now.

| Variable                                                                            | Host value in `.env.example`   | Inside containers       |
| ----------------------------------------------------------------------------------- | ------------------------------ | ----------------------- |
| `POSTGRES_HOST`, `POSTGRES_PORT`                                                    | `127.0.0.1`, `25432`           | `postgres`, `5432`      |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DAGSTER_POSTGRES_DB`          | placeholders                   | same                    |
| `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT`                                                | `127.0.0.1`, `38123`           | `clickhouse`, `8123`    |
| `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_DB`                           | placeholders                   | same                    |
| `S3_ENDPOINT_URL`                                                                   | `http://127.0.0.1:28333`       | `http://seaweedfs:8333` |
| `S3_PORT`, `S3_FILER_PORT`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET` | `28333`, `28888`, placeholders | same                    |

- [x] Postgres image: official base plus the PGDG PostGIS 3 packages, as in the spike Dockerfile. No `initdb` extension script: a migration owns the extension.
- [x] Healthchecks: Postgres over TCP (the first-boot server listens only on the socket), ClickHouse `/ping`, SeaweedFS `/healthz`. Start from the spike definitions.
- [x] Publish only Postgres, ClickHouse HTTP, S3 and the filer, all on `127.0.0.1`. Credentials use `${VAR:?}` so that Compose fails when unset.
- [x] `make up`: start Postgres and wait, create `DAGSTER_POSTGRES_DB` if missing with `psql` through `docker compose exec`, then `up --build --wait`.

**Verify:** `make up` ends healthy twice in a row; `docker compose ps` shows only `127.0.0.1` bindings; with a variable removed from `.env`, `make up` fails naming it; `make down && make up` keeps the databases; `make clean` removes the volumes.

**Commit:** `build(infra): add the local data stores`

## Task 3: Settings, schema ownership and bootstrap

**Files:** create `settings.py`, `db/models.py`, `db/migrations/`, `alembic.ini`, `clickhouse/apply_ddl.py`, `clickhouse/ddl/0001_synthetic_round_trip.sql`, `tools/stack/create_bucket.py`, `tests/unit/test_settings.py`, `tests/integration/conftest.py`, `tests/integration/test_schema.py`; modify `Makefile`, `ci.yml`, `CONTRIBUTING.md`.

**Produces:**

- `PostgresSettings(host, port, user, password, db)` and `ClickhouseSettings(host, port, user, password, db)`, each with a `sqlalchemy_url` property returning a `sqlalchemy.engine.URL` (not a string, so a fixture can call `.set(database=...)`); `S3Settings(endpoint, access_key, secret_key, bucket)`; `Settings(postgres, clickhouse, s3)`.
- `load_settings(environ: Mapping[str, str]) -> Settings`, raising `MissingSettingsError(missing_keys: list[str])` when a name is absent and `InvalidSettingsError(invalid_values: list[str])` when a name is present but holds no usable value. Both list **every** offending name, sorted, so the message is stable.
- `apply_ddl(engine: sqlalchemy.Engine, directory: Path) -> list[str]`, returning the applied file names in order. It executes each file as one statement and does not split on `;`.
- Table `dataset_runs`: `id` uuidv7 primary key; `dataset`, `partition_key`, `run_id` text; `row_count` bigint; `completed_at` timestamptz with a server default; unique on `(dataset, partition_key, run_id)`. ORM model `DatasetRun`. The table name is plural; the model name is singular.
- Table `synthetic_round_trip` in both stores: `partition_key` text, `row_id` and `value` **signed** 64-bit integers (`BIGINT` and `Int64`). Postgres primary key `(partition_key, row_id)`, declared as a Core `Table` in the same metadata. ClickHouse `MergeTree`, `PARTITION BY partition_key`, `ORDER BY row_id`.
- Integration fixtures, all session-scoped unless said otherwise. These names are the contract for tasks 4 to 7:
  - `pg_test_url` creates `<POSTGRES_DB>_test`, yields its `URL` and drops it at the end, after terminating other backends.
  - `alembic_cfg` is an Alembic `Config` pointed at that URL.
  - `pg_engine` upgrades that database to `head` and yields the `Engine`.
  - `pg_session` (function-scoped) yields a `Session` on a savepoint and rolls it back.
  - `ch_test_url` creates `<CLICKHOUSE_DB>_test`; `ch_engine` applies the DDL directory to it; `ch_conn` (function-scoped) yields a connection and truncates the tables afterwards.
  - `s3_client` yields a `boto3` S3 client with the bucket `mercury-test` created, and removes it at the end.
- Targets `migrate`, `bootstrap`, `test` and `test-integration`.

- [x] Tests first: `test_load_settings_reads_all_values`; `test_load_settings_lists_every_missing_name` (remove two variables, both are in `names`).
- [x] Settings use frozen dataclasses. No default values.
- [x] Migrations: one creates the `postgis` extension, the next creates `dataset_runs` and the synthetic table. `env.py` takes the URL from `load_settings` and excludes `spatial_ref_sys`.
- [x] One statement per ClickHouse file, with `IF NOT EXISTS` and no database name.
- [x] `create_bucket.py` is idempotent and uses path-style addressing.
- [x] `make migrate` and `make bootstrap`: copy `.env` only when missing, check it against `.env.example`, `uv sync --all-packages`, `pnpm install --frozen-lockfile`, install hooks (skipped when `CI` is set), `up`, create the bucket, `migrate`. Host scripts run with `uv run --env-file .env`.
- [x] Integration tests: `test_migrations_apply_twice`; `test_models_match_migrated_schema` (Alembic `check` finds nothing); `test_postgis_is_installed`; `test_clickhouse_ddl_applies_twice`.
- [x] CI job `integration`: copy `.env.example` to `.env`, `make bootstrap`, `make test`.

**Verify:** `make clean && make bootstrap && make bootstrap && make test` passes; `.env` is unchanged by the second run. Also `make test-unit` with no `.env` present and an empty environment, because that is what the `unit` CI job ran at the time. From task 7 on, `make test-unit` runs `dbt parse` first, which needs `.env`, and the `unit` job copies `.env.example`; pytest itself still runs without the environment.

### Task 3 follow-ups, to close before task 4

Found reviewing the commit, all closed. `make lint`, `make typecheck`, `make docs-check`, `make scan-secrets` and `make test` pass, and `make test-unit` passes with no `.env` present and an empty environment.

What the fixes settled, which later tasks rely on:

- **No** `python-dotenv` **anywhere.** Every entry point gets its environment from `uv run --env-file`: `PYTHON` and the pytest targets from `.env`, and `ALEMBIC` from `../../.env`, since it runs with `apps/pipelines` as the working directory. A new host script is added to a Make target with `--env-file`, never with a loader of its own.
- `load_settings(environ)` **takes** `os.environ` **directly.** It validates the names it declares and ignores the rest: policing the whole environment is not its job, and a stray name in `.env` is caught by the `.env` against `.env.example` check in `make bootstrap`.
- **Both errors sort their names** and print the sorted list, so the message a person reads is stable.
- `BIGINT` is the spelling used in the models and in the migrations.

- [x] **Settings load at import.** `settings.py` calls `load_dotenv()` and builds a module-level `settings`, so importing it with no `.env` raises `MissingSettingsError`. `make test-unit` passes locally only because a `.env` sits in the repository root; the `unit` CI job has none and fails at collection. Drop the module-level singleton and the `load_dotenv()` call, and give each caller its own `load_settings(os.environ)`: `env.py`, `apply_ddl.__main__`, `create_bucket`, the conftest fixtures. This is also what makes task 4's "importing `definitions` must not require set variables" possible.
- [x] **Integer width.** The ClickHouse DDL uses `UInt64` while Postgres uses `BIGINT`. Make both signed 64-bit, per the decision above.
- [x] **Declare or drop** `python-dotenv`. It was imported but only installed as somebody else's transitive dependency. Dropped: `--env-file` covers every entry point.
- [x] `MissingSettingsError` **name order** comes from a `set`, so the message order changes between runs. Sort it.
- [x] **An empty value is not caught.** `_validate_settings` only treats `None` as invalid, which `os.environ` never yields. `POSTGRES_PORT=` gives a bare `ValueError` from `int("")`. Treat an empty or unparsable value as `InvalidSettingsError`, and make `test_load_settings_lists_every_invalid_value` use `""` and `"not-a-port"` instead of `None`.
- [x] `test_migrations_apply_twice` **proves nothing.** It compares `ScriptDirectory.get_current_head()` before and after, which reads the migration files and cannot change. Assert on the database instead: `MigrationContext.configure(conn).get_current_revision()` equals the script head after each of the two upgrades.
- [x] `test_models_match_migrated_schema` **depends on test order.** It takes `alembic_cfg` but not `pg_engine`, so the schema exists only because an earlier test upgraded it. Run alone it fails. Make it take `pg_engine`.
- [x] **The ClickHouse DDL is applied twice by two different code paths.** `ch_engine` has its own read-split-execute loop, so `apply_ddl` is not what prepares the fixture. Have `ch_engine` call `apply_ddl`, and the "one statement per file" rule then holds in one place.
- [x] `ch_conn` **truncates after** `yield` **without** `finally`, so a failing test leaves its rows for the next one.
- [x] **Leftovers from a crashed session.** `CREATE DATABASE "<db>_test"` has no `IF NOT EXISTS` in Postgres, and `s3_client` deletes the bucket without emptying it. Drop the Postgres test database before creating it, and delete the objects before the bucket. The second matters from task 4 on, when the tests start writing objects.
- [x] `create_bucket` **catches bare** `Exception` around `head_bucket`, so a wrong endpoint or wrong key also leads to `create_bucket`, and the real error is lost. Catch `botocore.exceptions.ClientError` and check for a 404.

**Commit:** `feat(pipelines): add settings, migrations and bootstrap`

## Task 4: Synthetic Parquet asset and blocking check

**Files:** create `skeleton/parquet.py`, `skeleton/assets.py`, `resources.py`, `definitions.py`, `tests/unit/test_parquet.py`, `tests/integration/test_parquet_asset.py`.

**Produces:**

In `skeleton/parquet.py`:

- `PARTITIONS: tuple[str, ...] = ("2000", "2001")`, `DATASET = "synthetic_round_trip"`, and `PARTITIONS_DEF = dg.StaticPartitionsDefinition(list(PARTITIONS))`. Every other module imports these; no module writes the literals again.
- `SCHEMA = pa.schema([("partition_key", pa.string()), ("row_id", pa.int64()), ("value", pa.int64())])`, used by `build_table` whatever the row count, so a zero-row table still carries it.
- `build_table(partition_key: str, rows: int, *, duplicate_row_ids: bool = False) -> pa.Table`. Deterministic means: for the same arguments the table holds the same values in the same order. Byte equality of the file is not required and is not asserted. The content rule, stated so that two implementations agree: `row_id` runs `0 .. rows - 1`; `value = int(partition_key) * 1_000_000 + row_id`. With `duplicate_row_ids=True` and `rows >= 2`, the last row repeats the `row_id` of the first and keeps its own `value`, so the row count does not change and only uniqueness breaks.
- `object_key(partition_key: str) -> str` returning `synthetic/round_trip/partition=<key>/data.parquet`. One key per partition, overwritten on rerun: `put_object` overwrites, so no delete is needed.
- `write_table(s3, bucket: str, key: str, table: pa.Table) -> None` writes with the `pyarrow` default compression (snappy, which `hyparquet` reads — see the defaults table) through an in-memory buffer; `read_table(s3, bucket: str, key: str) -> pa.Table` reads `get_object` into a buffer. Neither touches the local filesystem.
- Both reject a `partition_key` outside `PARTITIONS` with `UnknownPartitionError`, the same exception the loaders use in task 5. It lives in `skeleton/parquet.py` next to `PARTITIONS`.

In `resources.py` and `definitions.py`:

- `PostgresResource` with `engine() -> sqlalchemy.Engine`, `ClickHouseResource` with `client() -> clickhouse_connect.driver.Client`, `ObjectStoreResource` with `client()` returning a `boto3` S3 client configured path-style and a `bucket` field. All three are `ConfigurableResource`s whose fields are filled with `dg.EnvVar` in `definitions.py`; resource keys `postgres`, `clickhouse`, `object_store`.
- `dg.EnvVar` is resolved when a run starts, not at import, which is what keeps `definitions` importable with an empty environment. No module-level `load_settings` in the Dagster code path.

The asset:

- `synthetic_parquet`, partitioned by `PARTITIONS_DEF`, with `SyntheticConfig(rows: int = 10, duplicate_row_ids: bool = False)`. It returns a `dg.MaterializeResult` carrying `metadata={"dagster/row_count": table.num_rows}` as an `int`, and `check_results` for the check below.
- `AssetCheckSpec("row_ids_unique", asset=synthetic_parquet, blocking=True)` declared on the asset, so the check runs in the same step and therefore has the partition key of the run. It compares `len(set(row_ids))` with `num_rows` on the table just written and returns the duplicate count as metadata.

Tests:

- [x] Unit: `test_build_table_is_deterministic` (two calls give equal tables); `test_zero_rows_keeps_schema` (`rows=0`, `table.schema == SCHEMA`); `test_object_key_is_stable_per_partition`; `test_build_table_rejects_unknown_partition`; `test_duplicate_row_ids_keeps_row_count`.
- [x] Unit: `test_definitions_import_without_env` — with every Mercury variable removed from `os.environ` (`monkeypatch.delenv`), `importlib.import_module("mercury.definitions")` succeeds and `dg.Definitions` validates. This is the test that holds the task 3 follow-up in place.
- [x] Integration, with `s3_client`: `test_writes_one_object_per_partition` — materialize one partition twice through `dg.materialize([synthetic_parquet], partition_key=..., resources=...)`; `list_objects_v2` under the partition prefix returns exactly one key. `test_check_fails_on_duplicate_ids` — materialize with `run_config` setting `duplicate_row_ids=True` and `raise_on_error=False`; the result's check for `row_ids_unique` has `passed is False`.

**Commit:** `feat(pipelines): write the synthetic parquet asset`

## Task 5: Idempotent and concurrent loaders

**Files:** create `skeleton/load_postgres.py`, `skeleton/load_clickhouse.py`, `sql/*.sql`, `tests/integration/test_load_postgres.py`, `tests/integration/test_load_clickhouse.py`; modify `skeleton/assets.py`.

**Produces:**

- `load_postgres.replace_partition(conn: sqlalchemy.Connection, partition_key: str, table: pa.Table) -> int` and `count_partition(conn: sqlalchemy.Connection, partition_key: str) -> int`.
- `load_clickhouse.replace_partition(client: Client, partition_key: str, table: pa.Table, run_id: str) -> int` and `count_partition(client: Client, partition_key: str) -> int`.
- Assets `synthetic_postgres` and `synthetic_clickhouse`, with `deps=[synthetic_parquet]`, reading the object from the store with `parquet.read_table` and recording `dagster/row_count`.

**Approach:**

- **Who owns the transaction.** `replace_partition` never commits. It runs inside the caller's transaction, so the lock, the delete and the copy either all land or none do, and a test can roll the whole thing back. The asset opens `with engine.begin() as conn:` and commits by leaving the block.
- **Postgres, one transaction, in this order:**
  1. `SELECT pg_advisory_xact_lock(hashtextextended('synthetic_round_trip:' || :partition_key, 0))`. One stable key per table and partition, released by the transaction end, so nothing has to unlock on an error path. Do not use `hashtext`: it returns `integer`, and the one-argument lock takes `bigint`.
  2. `DELETE FROM synthetic_round_trip WHERE partition_key = :partition_key`.
  3. Copy the rows in. psycopg 3 does the copy, reached through the SQLAlchemy connection: `with conn.connection.driver_connection.cursor() as cur: with cur.copy("COPY synthetic_round_trip (partition_key, row_id, value) FROM STDIN") as cp: ...`, feeding `table.to_pylist()` row by row with `cp.write_row`. Text format, not binary: it needs no type oids and the values are a string and two integers.
  4. Return the number of rows written, which is `table.num_rows`, not a cursor `rowcount`.
  - The primary key `(partition_key, row_id)` stays as the backstop: with the lock removed, the concurrency test must fail on either a duplicate-key error or a wrong count.
  - SQL lives in `sql/`, one statement per file, named after what it does: `lock_partition.sql`, `delete_partition.sql`, `copy_partition.sql`, `count_partition.sql`. Parameters are named (`:partition_key`) and bound by SQLAlchemy; no file interpolates a value.
- **ClickHouse**, which needs no lock because `REPLACE PARTITION` is atomic:
  1. Staging name `synthetic_round_trip__stg_<run id with hyphens removed>`, so two runs never share one. Create it with `CREATE TABLE IF NOT EXISTS <stg> AS synthetic_round_trip`, which copies the structure and the engine, then `TRUNCATE TABLE <stg>` — that is what makes a table left by a killed run harmless, and it is the mechanism `test_leftover_staging_table_does_not_block` exercises.
  2. Insert with `client.insert_arrow(<stg>, table)`.
  3. `ALTER TABLE synthetic_round_trip REPLACE PARTITION <quoted key> FROM <stg>` when the table has rows, `ALTER TABLE synthetic_round_trip DROP PARTITION <quoted key>` when it has none (the documentation does not say what replacing from an absent partition does). `partition_key` is a `String`, so the partition is named by its value in quotes, `'2000'`, not by a partition id.
  4. `DROP TABLE IF EXISTS <stg>` in `finally`.
  5. Return `table.num_rows`.
- `count_partition` returns a plain `int` for one partition: `SELECT count() FROM ... WHERE partition_key = ...` on both sides.
- Both reject a key outside `PARTITIONS` with `UnknownPartitionError` from `skeleton/parquet.py`, before any SQL is built, and before taking the lock.

- [x] `load_postgres.py`: `replace_partition`/`count_partition` take a `Connection`, never commit, and run the lock, delete and copy in the caller's transaction.
- [x] SQL lives in `sql/`, one statement per file (`lock_partition.sql`, `delete_partition.sql`, `copy_partition.sql`, `count_partition.sql`), parameters bound by SQLAlchemy, no file interpolates a value.
- [x] `load_clickhouse.py`: staging table named from the real Dagster `run_id` (`synthetic_round_trip__stg_<run id without hyphens>`), created, truncated, inserted, `REPLACE`/`DROP PARTITION`d, dropped in `finally`. No statement addresses a store with a hardcoded database name: the resource's client already carries the right one.
- [x] Both loaders reject a key outside `PARTITIONS` with `UnknownPartitionError` before building any SQL and before taking the lock.
- [x] `synthetic_postgres` opens `with context.resources.postgres.engine().begin() as conn:` around both the load and the count, so the commit happens on leaving the block. Never a bare `.connect()`/`.close()` without a `.commit()`, and never the resource's `Engine` passed where the loader's signature asks for a `Connection`.
- [x] `synthetic_clickhouse` passes `context.run.run_id` into `load_clickhouse.replace_partition`, so the staging table name is tied to the actual run, never to a value generated inside the loader itself.

**Tests, for each store:**

- [x] `test_replace_twice_keeps_count`
- [x] `test_fewer_rows_leaves_only_new_rows`
- [x] `test_zero_rows_empties_partition`
- [x] `test_other_partition_untouched`
- [x] `test_concurrent_loads_keep_one_writer`: two threads with separate connections load 1,000 and 500 rows of one partition from a `threading.Barrier`, repeated 20 times; neither raises and the partition count is exactly 1,000 or exactly 500, never a sum and never a mix of both values. Each thread opens its own connection from `pg_engine` and its own transaction: the `pg_session` savepoint fixture cannot be used here, because two threads must commit independently.
- [x] `test_unknown_partition_rejected`: `UnknownPartitionError`, and the partition that does exist is untouched.
- [x] ClickHouse only: `test_leftover_staging_table_does_not_block` — create `synthetic_round_trip__stg_<some run id>` by hand, put a row in it, then load that same run id; the load succeeds and the partition holds only its own rows.
- [x] Asset level: `test_failed_check_runs_no_load` — materialize the three assets together with `duplicate_row_ids=True` and `raise_on_error=False`; neither load asset has a materialization event, and both partitions' counts in the two stores are unchanged.

Gap left open by this list, found in review: every asset-level test here exercises the failure path, where the blocking check stops the run before any loader runs. Nothing exercises `synthetic_postgres`'s success path end to end — write, commit, then read the count back through an independent connection. That gap is why the transaction-ownership bug below survived two review passes. Before relying on this task's green suite as proof the Postgres asset persists data, add such a test.

**Verify the tests are real:** remove the advisory lock once; the concurrency test must fail. Restore it.

**Commit:** `feat(pipelines): load partitions into postgres and clickhouse`

### Task 5 follow-ups, found reviewing the staged diff, all closed

Two review passes were needed: the first found a crash the first implementation had, the fix for it introduced a quieter bug that only a second pass caught. Both rounds are recorded here so a later task does not repeat them.

- [x] **The asset passed the wrong object to the loader.** `synthetic_postgres` called `lpg.replace_partition(engine, ...)` with the `Engine` itself, not a `Connection`. SQLAlchemy 2.1 removed `Engine.execute()`, so materializing the asset for real raised `AttributeError` on the first statement. No test caught it: `test_failed_check_runs_no_load` never reaches the loader, because the blocking check stops the run first, and the loader-level tests call `replace_partition` with a `Connection`/`Engine` they already manage correctly themselves.
- [x] **The first fix traded a loud crash for a silent one.** Changed to `conn = engine.connect()` ... `conn.close()`, with no `.commit()`. A `Connection` closed with an open transaction rolls it back; the asset still returned the right row count, because it reads inside its own uncommitted transaction, but left nothing behind once it closed. Fixed to `with engine.begin() as conn:`, which is what the "Who owns the transaction" rule already said above — the rule was right, nothing enforced it. Verified by materializing `synthetic_postgres` directly against the test database and reading the count back through a second, independent connection.
- [x] **ClickHouse SQL addressed a hardcoded database,** `mercury_test`**.** `_create_and_clean_stg`, `_replace_or_drop_partition` and `count_partition` all referenced `mercury_test.synthetic_round_trip` literally. The client already carries the right database (`ClickHouseResource.client()` sets it); in any environment where `CLICKHOUSE_DB` is not literally `mercury_test` — everywhere outside this one test fixture's name — the asset would fail. Fixed to address `synthetic_round_trip` unqualified, as this task's own SQL sketches above already showed.
- [x] **The staging table name never carried the real run id.** `replace_partition` took an optional `stg_name`, generated from a fresh random UUID when absent, and the asset never passed one. A worker killed mid-load would leave a staging table no retry could ever find again by name, defeating the point of naming it after the run. Fixed to the signature this task already specifies above (`run_id: str`, no default), wired from `context.run.run_id`.
- [x] **A second, parallel ClickHouse test fixture reinvented the schema.** `ch_client` created its own `<db>_test` database and its own `synthetic_round_trip` table with `String` columns, instead of depending on `ch_engine` (task 3), which already owns that database and applies the real DDL (`Int64`). Because pytest resolves session fixtures in file-collection order and `test_load_clickhouse.py` collects before `test_schema.py`, the wrong-typed table was created first and the real DDL's `CREATE TABLE IF NOT EXISTS` silently no-opped against it — the ClickHouse load tests ran green against a schema that cannot exist in any real environment, and `test_clickhouse_ddl_applies_twice` could not catch it, because it only compares the file names `apply_ddl` returns, not column types. Fixed by making `ch_client` depend on `ch_engine` and open a native client on the same already-migrated database, instead of creating its own.
- [x] **Three Postgres tests committed through the** `pg_session` **savepoint fixture.** `conn.commit()` on a connection obtained from `pg_session` deassociates the savepoint (`SAWarning: transaction already deassociated from connection`) and persists data for real instead of letting the fixture roll it back on teardown. Three tests then depended on that leaked state and on running in file-definition order — `test_fewer_rows_leaves_only_new_rows` asserted a starting count of 100 it never loaded itself, only true because an earlier test had quietly committed it. Rewritten so each test sets up its own starting state and never commits, matching the self-contained pattern `test_load_clickhouse.py` already used.

**What the fixes settled, for the next task that touches these loaders:**

- An asset that must persist a write opens its own `with engine.begin() as conn:` around every call that touches the loader — never a bare `.connect()`, and never the resource's `Engine` passed where the loader's signature asks for a `Connection`.
- `load_clickhouse` SQL never names a database; the resource's client already carries the right one.
- A staging or scratch table name that exists to survive a crash is derived from the real `run_id` Dagster gives the step, never from a value generated inside the function under test.
- A ClickHouse integration test depends on `ch_engine` for its database and schema; it does not create its own.
- A test built on `pg_session` never calls `.commit()`; it sets up whatever state it asserts on inside itself.

## Task 6: Control record

**Files:** create `skeleton/record.py`, `tests/unit/test_record.py`, `tests/integration/test_round_trip.py`; modify `skeleton/assets.py`.

**Produces:**

- `ensure_counts_agree(counts: Mapping[str, int]) -> int` for exactly the keys `parquet`, `postgres`, `clickhouse`. It returns the single shared count, raises `CountMismatchError` when they differ — with every store and its count in the message, so the log says which store is behind — and raises it as well when a key is missing. Zero rows in all three is agreement, not a failure.
- `record_load(conn: sqlalchemy.Connection, dataset: str, partition_key: str, run_id: str, row_count: int) -> None`: one `INSERT ... ON CONFLICT (dataset, partition_key, run_id) DO UPDATE SET row_count = excluded.row_count, completed_at = now()`, through the Postgres dialect's `insert(...).on_conflict_do_update(...)`. `completed_at` is refreshed on conflict: the row means "this is what the last attempt of this run loaded". `id` is left to the column default, so a retry keeps the id it already had.
- Asset `synthetic_load_record`, `deps=[synthetic_postgres, synthetic_clickhouse]`. It takes the counts from the stores, never from upstream outputs: it reads the object with `parquet.read_table` for the `parquet` count and calls each `count_partition` for the other two. `run_id` is `context.run.run_id`, `dataset` is the `DATASET` constant, `partition_key` is `context.partition_key`. It records `dagster/row_count` too.
- Job `round_trip_job = dg.define_asset_job("round_trip_job", selection=...)` over the four assets, in `skeleton/assets.py`. Each of the four assets declares `partitions_def=PARTITIONS_DEF`, and the job takes its partitioning from them, so a run always carries one partition.

- [x] Unit: `test_counts_agree_returns_count`; `test_counts_disagree_raises` (the message names the disagreeing stores); `test_missing_store_raises`; `test_zero_everywhere_agrees`.
- [x] Integration: `test_round_trip_counts_per_partition` — materialize both partitions, then assert the count in each of the three stores per partition and one `dataset_runs` row per partition. `test_second_run_adds_one_row_and_keeps_counts` — a second materialization of one partition leaves the store counts equal and `dataset_runs` with two rows for that partition, because the run id differs. `test_same_run_id_upserts` — call `record_load` twice with the same triple and different row counts: one row, the later `row_count`, and a `completed_at` that moved. `test_failed_clickhouse_load_leaves_no_row` — materialize with the `clickhouse` resource configured to a database that does not exist, `raise_on_error=False`; the run fails, `synthetic_load_record` has no materialization and `dataset_runs` has no row for that run id.

**As built, folded into the text above in task 11:**

- `context.run.run_id`**, not** `context.run_id`**.** `run_id` on the execution context is deprecated in the pinned Dagster. `synthetic_clickhouse` (task 5) and `synthetic_load_record` read the run id from `context.run.run_id`. Wherever this plan writes `context.run_id`, read `context.run.run_id`.
- `round_trip_job` **has no** `partitions_def`**.** That parameter of `define_asset_job` is deprecated: the job takes its partitioning from the selected assets. All four assets therefore declare `partitions_def=PARTITIONS_DEF`, which also records each materialization against its partition.
- `completed_at` **has one clock.** The model had both a Python `default` and a `server_default`, so the insert stored the host time and the upsert stored the database transaction time, and on a retry `completed_at` could move backwards. The Python default was dropped and the server default kept. `test_same_run_id_upserts` runs each `record_load` in its own transaction and asserts that `completed_at` grew.
- `round_trip_job` **is not in** `definitions.py`**.** The plan asked for the job without saying where it is registered or how it is tested. It lives in `skeleton/assets.py`, and `definitions.py`, which is the product code location, does not take skeleton jobs. This is a plan defect, not an implementation gap. Task 8 must decide how the Dagster services load the skeleton (a separate code location or module in `workspace.yaml`) before `materialize.py` can submit `round_trip_job`. Task 8 must also decide which test proves the job resolves in that location.

**Commit:** `feat(pipelines): record successful loads`

## Task 7: dbt model through Dagster

**Files:** create `dbt/dbt_project.yml`, `dbt/profiles.yml`, `dbt/models/sources.yml`, `dbt/models/synthetic_partition_counts.sql` and `.yml`, `dbt_assets.py`, `tests/unit/test_dbt.py`, `tests/integration/test_dbt_asset.py`; modify `Makefile`, `ci.yml` (the `unit` job now needs `.env` from `.env.example`). `definitions.py` does not change: task 8 decides where the dbt asset and job are loaded.

**Produces:** dbt model `synthetic_partition_counts` (`partition_key`, `row_count`) with a `unique` test on `partition_key`; asset `dbt_assets_synthetic` in pool `dbt_build`; job `dbt_build_job`; resource `dbt`.

- [x] `profiles.yml` takes every value from `env_var()` without defaults, HTTP port.
- [x] The source declares `meta.dagster.asset_key: ["synthetic_clickhouse"]` and takes its schema from `CLICKHOUSE_DB`, so that tests build against the test database.
- [x] `DbtProject.prepare_if_dev()` locally; every test target (`test-unit`, `test-integration`, `test`) runs `dbt parse` first, with `--env-file`. Confirm that `parse` needs no running ClickHouse.
- [x] Row counts: add `fetch_row_counts()` to the dbt event stream (it skips views, so materialize the model as a table) and confirm it works with ClickHouse.
- [x] Tests: `test_dbt_source_links_to_clickhouse_asset` (the model's parent key is `synthetic_clickhouse`) and `test_dbt_test_is_an_asset_check` in `tests/unit/test_dbt.py`, which need only the manifest; `test_model_counts_match_source` in `tests/integration/test_dbt_asset.py`.

**As built, folded into the text above in task 11:**

- **Every test target runs** `dbt parse` **first, not only** `test-unit`**.** `@dbt_assets` reads `manifest.json` when `mercury.dbt_assets` is imported, and `prepare_if_dev()` parses only under `dagster dev`, never under pytest. Any test that imports the module therefore needs the manifest. With the parse only in `test-unit`, the `integration` CI job, which runs `make test` on a fresh checkout, failed at collection with `DagsterDbtManifestNotFoundError`. `test-unit`, `test-integration` and `test` now parse first.
- **The parse needs** `.env`**; the unit tests do not.** `profiles.yml` and `sources.yml` read `env_var()` without defaults, so the parse step runs with `--env-file`, and the `unit` CI job copies `.env.example`. pytest in `test-unit` still runs without `--env-file`, so a unit test that silently depends on the environment still fails. `make test-unit` with no `.env` present, a check task 3 asked for, now stops at the parse step; that is expected.
- **The tests are split by what they need.** `tests/unit/test_dbt.py` holds `test_dbt_source_links_to_clickhouse_asset` and `test_dbt_test_is_an_asset_check`, which need only the manifest. `tests/integration/test_dbt_asset.py` holds `test_model_counts_match_source`, which also asserts that the dbt `unique` check passed and that the model's materialization carries an `int` `dagster/row_count`. That assertion holds the "confirm it works with ClickHouse" item above in place.
- **The test points dbt at the test database through the environment.** `test_model_counts_match_source` sets `CLICKHOUSE_DB` to the test database with `monkeypatch`. The manifest was parsed against the development database, but `dbt build` parses again and re-reads `env_var()`, so the profile and the source both resolve to the test database at run time.
- `definitions.py` **is unchanged.** `dbt_assets_synthetic`, `dbt_build_job` and the `dbt` resource stay out of it, for the same reason as `round_trip_job` (task 6, "As built"): the model reads only synthetic data. Task 8 decides where they are loaded.
- `dbt_build_job` **selects the asset directly,** `selection=[dbt_assets_synthetic]`. The first version filtered on `tag:synthetic_partition_counts`, a tag no model declares, so the job resolved to zero assets; it was found in review, not by a test, because this task asked for none. Task 8 owns the test that resolves the job.
- `row_count` **is** `toInt64(count(row_id))`**.** ClickHouse `count()` returns `UInt64`, which breaks the signed 64-bit decision above.
- **dbt telemetry is off:** `flags.send_anonymous_usage_stats: false` in `dbt_project.yml`, and `.user.yml` is ignored.
- `parse` **needs no ClickHouse:** it passed with `CLICKHOUSE_HOST` set to an unresolvable name.
- **Dagster went from 1.13.31 to 1.13.32 and the integrations from 0.29.31 to 0.29.32,** a patch bump made to clear a deprecation warning from a dependency of the previous release. It dropped `gitpython`, `gitdb`, `smmap` and `sqlglotrs` from the lock. `dbt-core` and `dbt-clickhouse` did not change. One `DeprecationWarning` remains, `AssetExecutionContext.op is deprecated`, raised inside `dagster_dbt/asset_utils.py`, not by Mercury code. 0.29.32 was the latest release on 2026-12-08, so no pinned version fixes it. It is not filtered; check again at the next bump.

**Commit:** `feat(pipelines): build the synthetic dbt model through dagster`

## Task 8: Dagster services and materialize

**Files:** create `apps/pipelines/Dockerfile`, `.dockerignore`, `infra/docker/dagster/dagster.yaml`, `infra/docker/dagster/workspace.yaml`, `apps/pipelines/src/mercury/skeleton/definitions.py`, `tests/unit/test_skeleton_location.py`, `tools/stack/materialize.py`; modify `compose.yaml`, `.env.example`, `apps/pipelines/pyproject.toml`, `tests/unit/test_package.py`, `tools/stack/create_bucket.py`, `Makefile`, `ci.yml`.

**Produces:** services `dagster-code` (gRPC, port 4000, internal), `dagster-webserver` (published on `DAGSTER_WEBSERVER_PORT`), `dagster-daemon`, all from one image; the code location module `mercury.skeleton.definitions`; target `materialize`.

**Decisions, taken by the owner on 2026-12-08.** The Dagster instance and workspace files live in `infra/docker/dagster/`, next to the compose file that mounts them. Pools use `granularity: run`, so a second dbt build waits in the queue, the same evidence as the per-partition limit. One code location, the module `mercury.skeleton.definitions`. It merges the product definitions (the three store resources from `mercury.definitions`, not copied) with the four skeleton assets, `dbt_assets_synthetic`, `round_trip_job`, `dbt_build_job` and the `dbt` resource. `mercury.definitions` stays as it is, free of synthetic code. One location keeps one gRPC server, one service and no `repository_location_name` in `materialize.py`. The phase 02 spec decides whether this location stays as a smoke test (spec, "What the phase removes").

- [x] Dependencies (`uuid_utils` is written `uuid-utils`, its distribution name, wherever a pin names it): add `dagster-webserver==1.13.32` and `dagster-postgres==0.29.32` to the pipelines runtime dependencies. The webserver needs the first; the Postgres storage in `dagster.yaml` needs the second, and neither is installed today. Add both to `PINNED` and `IMPORTS` in `test_package.py`, and to the version table.
- [x] `.env.example` gains `DAGSTER_WEBSERVER_PORT=23000`. An existing `.env` then fails the `bootstrap` check until the variable is added; that is the expected behaviour (pre-mortem).
- [x] Container view of the variables, deferred from task 2: each Dagster service gets the variables from `.env` and overrides `POSTGRES_HOST=postgres`, `POSTGRES_PORT=5432`, `CLICKHOUSE_HOST=clickhouse`, `CLICKHOUSE_PORT=8123`, `S3_ENDPOINT_URL=http://seaweedfs:8333`. Credentials keep `${VAR:?}`.
- [x] `.dockerignore` excludes `.env*` (keep `.env.example`), `data`, `.git`, `.venv`, `node_modules`, `tools/spikes`, `.agents`, `apps/web`, `apps/pipelines/dbt/target`, `apps/pipelines/dbt/logs`, `**/__pycache__`, `.pytest_cache`, `.ruff_cache`. Check it before the first build: the build context is the repository root, and a local `target/` holds a manifest parsed against the development database.
- [x] Image: `uv sync --frozen` for the pipelines package without dev dependencies; `dbt parse` at build with placeholder variables given inline to that step only. No asset key may depend on them: the model key comes from its name and the source key from `meta.dagster.asset_key`, so none does today.
- [x] `dagster.yaml`: Postgres storage from variables; `concurrency.runs.tag_concurrency_limits` with key `dagster/partition`, `value.applyLimitPerUniqueValue: true`, `limit: 1`; `concurrency.pools.default_limit: 1` and `concurrency.pools.granularity: run`, written explicitly because its default depends on other settings; `run_monitoring` with `enabled`, `max_runtime_seconds: 300`, `poll_interval_seconds: 30`, `free_slots_after_run_end_seconds`. Decide telemetry on or off and write it. The run coordinator needs no entry: the installed Dagster defaults to `QueuedRunCoordinator`.
- [x] The three processes start with `--log-format json` (spec item 7, "Logs are structured"). `dagster api grpc` and `dagster-daemon run` accept it; check `dagster-webserver` once it is installed.
- [x] Healthchecks: `dagster api grpc-health-check -p 4000`, `GET /server_info` with Python (the slim image has no `curl`), `dagster-daemon liveness-check`. Webserver and daemon wait for a healthy code location.
- [x] `test_skeleton_location.py` (unit): with every Mercury variable removed, as in `test_definitions_import_without_env`, import `mercury.skeleton.definitions`, resolve both jobs and assert their selected asset keys: the four skeleton assets for `round_trip_job`, `synthetic_partition_counts` alone for `dbt_build_job`. This is the job test tasks 6 and 7 lacked; the tag that selected nothing in task 7 would have failed it.
- [x] `materialize.py` uses `DagsterGraphQLClient`: submit `round_trip_job` once per partition with the tag `dagster/partition`, wait, then submit `dbt_build_job`; exit non-zero on any failed or canceled run, or on timeout. The timeout per run is `max_runtime_seconds` plus one poll interval, 330 s. Confirm on the first run that the tag alone sets the partition.
- [x] CI `integration` adds `make materialize` twice, and prints the service logs on failure. `max_runtime_seconds` applies to every run, in CI too; a slow runner that hits it fails the job instead of hanging.

**Verify on the running stack, and save the evidence for the pull request:**

- The instance page shows the limits and run monitoring.
- With a temporary sleep in a load (a synthetic run takes seconds, too short to see the queue), launch one partition twice from the UI: the second stays `QUEUED` until the first ends.
- Launch `dbt_build_job` twice together: the second stays `QUEUED` until the first ends, held by the `dbt_build` pool at run granularity. This is the spec's "two builds of the dbt model" race.
- With the sleep still in, `docker compose kill dagster-code` mid-run, start it again: the run ends as failed or canceled within about 330 s, no `dataset_runs` row exists for it, and the partition runs again. `DefaultRunLauncher` has no worker health check, so only the maximum runtime catches the dead worker: expect `CANCELING` and then `FAILURE`. Record the states you see. Remove the sleep.

**Evidence, recorded 2026-12-09 on the running stack.** A temporary `time.sleep(120)` in
`synthetic_parquet` held each partition run long enough to see the queue. It was removed
afterwards. The three Dagster services were rebuilt from that source, and the code server no
longer contains the sleep. Every time below is UTC, on 2026-12-09.

Deployment, Configuration (read-only), Dagster 1.13.32. The page shows `QueuedRunCoordinator`,
`DefaultRunLauncher`, `run_monitoring` with `enabled: true`, `max_runtime_seconds: 300`,
`poll_interval_seconds: 30` and `free_slots_after_run_end_seconds: 300`, the tag limit
`dagster/partition` with `limit: 1` and `applyLimitPerUniqueValue: true`, and pools with
`default_limit: 1` and `granularity: run`. Deployment, Concurrency, Run tag concurrency shows the
same tag limit and max concurrent runs 10. The Pools tab says "No pool limits": no named pool
override is stored. The default still holds a second `dbt_build` run, recorded below.

One partition, launched twice from the UI (tag `dagster/from_ui`), partition `2001`:

| Run                                    | What was seen                                                                               | Start (UTC)   | End (UTC)     |
| -------------------------------------- | ------------------------------------------------------------------------------------------- | ------------- | ------------- |
| `b6154880-e306-4159-89ee-5686327b9c6b` | `STARTED`, then `SUCCESS`                                                                   | 03:17:03.567Z | 03:19:10.125Z |
| `04c5a405-0378-4c82-86c7-a7d541536b54` | `QUEUED` while the first was `STARTED`, then `STARTED` 5.3 s after that end, then `SUCCESS` | 03:19:15.397Z | 03:21:21.897Z |

Both runs have a `dataset_runs` row. The coordinator launched one run at 03:17:02Z and the next at
03:19:14Z. Between those times it only logged that it was checking tag concurrency limits.

`dbt_build_job`, launched twice from the UI:

| Run                                    | What was seen                                                | Start (UTC)   | End (UTC)     |
| -------------------------------------- | ------------------------------------------------------------ | ------------- | ------------- |
| `dbc29dda-08e1-4def-a4a2-433d87b5e61a` | `STARTED`, then `SUCCESS`                                    | 03:20:37.053Z | 03:20:44.413Z |
| `22add48e-ef1b-432a-b639-1587d1036860` | `QUEUED`, then `SUCCESS`; start is 2.6 s after the first end | 03:20:46.997Z | 03:20:53.822Z |

Daemon log at 03:20:40.388395Z: run `22add48e-ef1b-432a-b639-1587d1036860` is blocked by
global concurrency limits for pool `dbt_build`, granularity `run`, `slot_count` 1,
`in_progress_count` 1.

Worker killed mid-run. Partition `2000`, run `9bf6807d-3f80-4d95-9f68-62d35715d852`, submitted with
`launchRun` on the webserver. `RUN_START` at 03:21:37Z. `docker compose kill dagster-code` at
03:21:48Z, and the container was started again by 03:21:50Z. Polls at 03:21:59Z, 03:25:28Z and
03:26:07Z still read `STARTED`. At 03:26:39Z the run page shows `RUN_CANCELING` ("Canceling due to
exceeding maximum runtime of 300 seconds."), `RUN_CANCELING` ("Sending run termination request.")
and `RUN_FAILURE` ("This job is being forcibly marked as failed. The computational resources
created by the run may not have been fully cleaned up."). The runs query did not catch a lasting
`CANCELING` status: the three events are 88 ms apart, and the next poll read `FAILURE`. The end is
03:26:39.149Z, 301 s after the start. `dataset_runs` has no row for this run id. The same
partition, launched again as `a6dcdb2d-e828-4b2a-ad0c-1ba072bcea63`, finished `SUCCESS` (start
03:27:21.573Z, end 03:29:28.358Z) and wrote `dataset_runs` at 03:29:27.812Z.

**As built, folded into the text above in task 11:**

- `tools/stack/create_bucket.py` **changed, though it was not in the file list.** `create_bucket()` returns an exit code: 0 when the bucket exists or was created, 1 when `head_bucket` fails with an error other than `404`, which it now logs with the traceback instead of raising. Logging is configured only under `__main__`, so importing the module no longer configures the root logger.
- **The dependency** `uuid_utils` **is written** `uuid-utils`**,** its normalized distribution name, as `uv.lock` lists it, in `pyproject.toml` and in `PINNED` in `test_package.py`. The import name stays `uuid_utils`.

**Commit:** `feat(infra): run dagster in the local stack`

## Task 9: Report shell

**Files:** create `apps/web/` (from `create-fumadocs-app`, Next.js, static), `apps/web/src/lib/snapshot.ts`, `apps/web/src/components/synthetic-table.tsx`, one MDX page `content/docs/synthetic.mdx` (the scaffold's content folder), `tools/stack/write_report_fixture.py`, `tools/stack/check_report.py`; modify `pnpm-workspace.yaml`, `Makefile`, `ci.yml`, and `.gitignore` and `.prettierignore` only for what the build generates (`.next/`, `out/` and `node_modules/` are already listed; add the rest after the first build, from `git status`).

**Produces:**

- `type SyntheticRow = { rowId: string; label: string; value: string }` and `readSnapshot(src: string): Promise<SyntheticRow[]>`, with every integer returned as a string.
- `SyntheticTable`, an async server component with the prop `src: string` (the path handed to `readSnapshot`). The MDX page renders `<SyntheticTable src="../../data/fixtures/report.parquet" />`. The component is registered for MDX in the scaffold's `src/components/mdx.tsx`, which may import Fumadocs; `snapshot.ts` and `synthetic-table.tsx` may not, and neither carries `'use client'` (they read the file system).
- The fixture `data/fixtures/report.parquet`, its sidecar `data/fixtures/report.expected.json`, and the target `report-build`.

**The contract between Python and the page.** Everything in this block is decided; nothing is left to the implementer.

The Parquet file has exactly these columns, in this order, no nulls, one row group, `pyarrow` default compression (snappy):

| Column   | Arrow type    | In `SyntheticRow` | Table header |
| -------- | ------------- | ----------------- | ------------ |
| `row_id` | `pa.int64()`  | `rowId: string`   | `row_id`     |
| `label`  | `pa.string()` | `label: string`   | `label`      |
| `value`  | `pa.int64()`  | `value: string`   | `value`      |

The rows are a constant `ROWS` in `write_report_fixture.py`. File order is page order. It is hand-written, not generated, and it does not import `mercury`, read `.env` or need the stack. The report snapshot is its own shape: it does not reuse the round-trip table, because the real report will read findings and marts, not the round-trip table.

| `row_id` | `label`      | `value`               | What it proves                                                     |
| -------- | ------------ | --------------------- | ------------------------------------------------------------------ |
| 0        | `zero`       | `0`                   | A falsy value still renders                                        |
| 1        | `small`      | `42`                  | The ordinary case                                                  |
| 2        | `negative`   | `-7`                  | The sign survives, since integers are signed                       |
| 3        | `above_2_53` | `9007199254740993`    | 2^53 + 1. `Number()` turns it into `9007199254740992`              |
| 4        | `int64_max`  | `9223372036854775807` | The upper bound. `String(Number(...))` gives `9223372036854776000` |

The script creates `data/fixtures/` (`mkdir(parents=True, exist_ok=True)`, since a fresh clone has no such folder), overwrites the file, and then writes the sidecar `report.expected.json` from the same `ROWS`: `{"columns": ["row_id", "label", "value"], "rows": [["0", "zero", "0"], ...]}`, every cell a string. The sidecar exists because `check_report.py` is standard library only and so can neither read Parquet nor import the writer.

`readSnapshot`:

- Resolves `path` against `process.cwd()`, which is `apps/web` under `pnpm --filter web build`. If the file is missing it throws an error that names the resolved path and says to run the fixture writer. The build fails; it never renders an empty table.
- Uses `hyparquet`. Read the README of the pinned version for the Node file reader and the row-object reader; do not assume the function names.
- Converts with `String()` on a `bigint`, never through `Number()`. It checks the types it receives and throws if `row_id` or `value` is not a `bigint`, or `label` is not a string. That check keeps a change in the writer or in the reader from degrading the values quietly.

The page and the table, which the check reads:

- The page is `content/docs/synthetic.mdx`, which Fumadocs serves at `/docs/synthetic/`: the default, so no redirect is involved and nothing breaks the scaffold's layout. The root `/` is not part of this task and no check reads it. If you want `/` to lead to the page, do not use `redirects()` in `next.config`: Next lists redirects as unsupported with `output: 'export'`. Use a small page at `/` that links to `/docs/synthetic/`, or `redirect()` from `next/navigation` in that page (check in the Next documentation that it exports as a static page before relying on it). The page holds the block formula `$$\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i$$` and the table. Nothing else is required.
- `<table id="synthetic-table">`, a `<thead>` with one `<th>` per column (text as in the last column of the first table), a `<tbody>` with one `<tr>` per row and one `<td>` per cell. Each cell is one text node holding the string as is: no `toLocaleString`, no thousands separator, no wrapping element inside the cell.
- `next.config`: `output: 'export'` and `trailingSlash: true`. Without the second, Next writes `docs/synthetic.html`, which `python -m http.server`, S3 and CloudFront do not map from `/docs/synthetic`, so the exported files would fail the spec's "plain static file server" point. Set `images.unoptimized: true` only if the scaffold keeps `next/image`.
- Search is off in this phase (spec, out of scope): remove the search route handler (`/api/search` in the template, a route handler the export cannot serve) and turn search off in the provider. No server feature stays.

**Prove first, before the rest:** an MDX page of the pinned Fumadocs renders an async server component that reads a file at build time. If it cannot, stop and decide with the owner before building anything else on it; do not work around it in the page.

- [x] **One pnpm workspace, at the root.** `apps/web` keeps no `pnpm-workspace.yaml` and no `pnpm-lock.yaml` of its own: the root `pnpm-workspace.yaml` lists `apps/web` (it lists `apps/pipelines` today, a Python package with no `package.json`; replace it), the root `pnpm-lock.yaml` is the only lock, and `allowBuilds` lives in the root file.
- [x] **Remove what the scaffold adds and the spec excludes:** ESLint (`eslint`, `eslint-config-next`, `eslint.config.mjs`, the `lint` script), since a JavaScript linter is not part of this phase (spec item 11); the sample pages and assets; a nested `AGENTS.md`, since the root one is the single rule file. `typescript` goes to `devDependencies`.
- [x] Pin what the version table does not list yet (Tailwind, `@types/*`, `katex`, `remark-math`, `rehype-katex`) and add those versions to the table.
- [x] The package is named `web` (`"name": "web"`), so that `pnpm --filter web build` selects it.
- [x] `write_report_fixture.py` writes the file and the sidecar as the contract says. It takes no arguments: the folder `data/fixtures/` is a constant of the script, and the page, the sidecar and the check all point at those fixed names. Nothing calls it with another path (the Makefile and CI run it bare), so an option would be dead code.
- [x] `snapshot.ts`, `synthetic-table.tsx` and the page as the contract says. `snapshot.ts` and the table import nothing from Fumadocs.
- [x] Math through `remark-math`, `rehype-katex` and the KaTeX stylesheet, with `katex` as a direct dependency so the stylesheet import resolves.
- [x] Remove the scaffold's sample pages, the search route and anything else that needs a server.
- [x] The build type-checks (spec item 11): the `next build` output shows the TypeScript step and which TypeScript ran. Confirm it is the pinned 7.0.2 and that Next 16.4.6 accepts that version. If it does not, that is a finding for the owner, not something to patch around. _As built (2026-12-09):_ neither `next build` nor `tsc --noEmit` prints the TypeScript version; `next build` prints only `Running TypeScript ... Finished TypeScript in 597ms`. The version was read from the install instead: `pnpm --filter web exec tsc -v` prints `Version 7.0.2`, resolved from `node_modules/.pnpm/typescript@7.0.2`, the same package `next` resolves from `apps/web`, and the build passes with it.
- [x] `check_report.py` uses the standard library only. It takes no arguments (the export folder is the constant `apps/web/out`) and runs these checks, collecting every failure before it exits non-zero (one message per failure, as task 3 does for variables):
  1. Parse `out/docs/synthetic/index.html` with `html.parser`. `#synthetic-table` has the headers of the sidecar and exactly its rows, same count, same order, each cell equal to the string in the sidecar.
  2. The forms that `Number()` would produce from the two large fixture values, `9007199254740992` (for `9007199254740993`) and `9223372036854776000` (for `9223372036854775807`), appear nowhere in the file. The exact values do appear, in the table.
  3. KaTeX: an element with class `katex`, an `<annotation encoding="application/x-tex">` holding the TeX of the formula, and no literal `$$` in the page text.
  4. Serve the folder in process, not through a `python -m http.server` subprocess: `ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(SimpleHTTPRequestHandler, directory=out))` in a thread. Port 0 asks the OS for a free port, so there is no race and no collision; read the port from `server.server_address`.
  5. Over HTTP: `GET /docs/synthetic/` answers 200 and holds the same table; the first `<script src>` and the first `<link rel="stylesheet">` of that page both answer 200 with a body.
  6. `server.shutdown()` and `server.server_close()` in `finally`. On success, print one line (rows checked, bytes of HTML) and exit 0.
- [x] `report-build`, with a `## comment`: run the fixture writer (`uv run python -m tools.stack.write_report_fixture`), delete `apps/web/out` so that a page removed from the source cannot survive in a stale export, `pnpm --filter web build`, then `uv run python -m tools.stack.check_report`. It needs neither the stack nor `.env`: both scripts run with `uv run`, without `--env-file` (fixed in task 11, see its evidence).
- [x] CI job `report`: checkout, `setup-uv`, `setup-node` (reads `.node-version`), `pnpm/action-setup`, `uv sync --all-packages --frozen` as the other jobs do (it brings the pinned `pyarrow`; accept the cost rather than add a second pin), `pnpm install --frozen-lockfile`, `make report-build`. No Compose, no `.env`.
- [x] `make docs-check` still passes with `apps/web` present. Leave its globs as they are (Markdown, YAML, JSON); add to `.prettierignore` only generated files that it picks up.

**Verify the check is real:**

- Replace `String()` with `Number()` in `snapshot.ts` once: `make report-build` must fail at the check, naming the lossy form. Restore.
- Add a deliberate type error to `snapshot.ts`: the build must fail. Restore.
- Rename the fixture: the build fails with the resolved path in the message. Restore.
- Run `make report-build` twice: the second run passes and `git status --short` lists nothing the build generated.

_As built (2026-12-09), all four run and restored:_ `Number()` in `snapshot.ts` fails at `check_report.py` with `Table does not match expected` and `Lossy integer 9007199254740992 found in the page` (the second message names the lossy form); a type error fails the build with `TS2322`; the fixture renamed after the writer ran (the writer runs first in `make report-build`, so the rename must come after it, then `pnpm build`) fails with `File not found on path "../../data/fixtures/report.parquet"`; two runs in a row pass and leave nothing in `git status`.

**Not in this task**, so that nobody wonders: charts, visual design, search, any real content, the retrieval date and git commit that [ADR-0012](../adr/0012-nextjs-static-report-with-fumadocs.md) wants on every published page and its output size check (both arrive with the first real page, phase 08), and `basePath` (the site is served from a root).

**Stop rule:** if the export fails because of Fumadocs, follow the fallback in [ADR-0012](../adr/0012-nextjs-static-report-with-fumadocs.md) instead of working around it. If `hyparquet` cannot read what `pyarrow` wrote, the ADR's own answer applies: change the writer options or the reader, and record which.

**Commit:** `feat(web): export a static report shell`

## Task 10: Terraform shell

**Files:** create `infra/terraform/terraform.tf`, `providers.tf`, `variables.tf`, `backend.tf`, `main.tf`, `modules/static_site/{main,variables,outputs}.tf`, `.terraform.lock.hcl`, and the root `.terraform-version`; modify `Makefile`, `ci.yml`, and `infra/terraform/README.md` (one line on how to bump the provider, see the last item). `.gitignore` already ignores `.terraform/`, `*.tfstate`* and `*.tfvars`; the lock file must not be ignored.

**What each file holds.** The shell has no resource, so `validate` has nothing to type-check except the wiring below. That wiring is what the task delivers.

- `terraform.tf`: the `terraform` block with `required_version = "1.17.2"` and `required_providers` for `hashicorp/aws` at `version = "6.74.0"`, both exact, like every other pin in this phase. The lock file holds the hashes.
- `providers.tf`: `provider "aws" { region = var.aws_region }` and nothing else: no profile, no keys, no `assume_role`.
- `variables.tf`: `variable "aws_region"` with `type = string`, a `description`, and **no default**. [ADR-0008](../adr/0008-aws-static-publication-and-local-emulator.md) does not choose a region; phase 08 does. `validate` does not need a value.
- `backend.tf`: `backend "local" { path = "terraform.tfstate" }`. Phase 08 replaces it with a remote backend. No state exists before an apply, and `validate` runs with `-backend=false`.
- `modules/static_site/`: `variables.tf` with one input `name` (`string`, with `description`); `outputs.tf` with one output `name` returning `var.name`; `main.tf` holding only a `required_providers` entry for `hashicorp/aws` with `source` and no version (a module does not pin; the root does). The module has no resource. It is not completely empty on purpose: the input and the output are what make the call in `main.tf` something `validate` can check.
- `main.tf`: `module "static_site" { source = "./modules/static_site", name = "mercury-report" }`.
- Every variable and output has a `description`, and every variable a `type`, as HashiCorp's style guide asks.

- [x] The files above. `terraform fmt -recursive` leaves them unchanged.
- [x] **One source for the Terraform version:** `.terraform-version`**.** It is the repository's convention (`.python-version`, `.node-version`), and task 11 names it in `CONTRIBUTING.md`. `required_version` repeats it, and `terraform validate` fails when the two disagree with the installed binary, so a drift cannot go unnoticed. CI reads the file: check the `setup-terraform` README; if the action has no version-file input, add a step before it that writes `cat .terraform-version` to `$GITHUB_OUTPUT` and pass that to `terraform_version`. Set `terraform_wrapper: false` so that command output stays plain.
- [x] **The lock file, for the two platforms that run this code.** `terraform init -backend=false`, then `terraform providers lock -platform=darwin_arm64 -platform=linux_amd64` (the laptop and the runner). Commit `.terraform.lock.hcl`. Add another platform only when a documented setup uses it.
- [x] `tf-validate`, with a `## comment`, from the repository root: `terraform -chdir=infra/terraform fmt -check -recursive`, then `terraform -chdir=infra/terraform init -backend=false -input=false -lockfile=readonly`, then `terraform -chdir=infra/terraform validate`. `-lockfile=readonly` is what makes "CI rejects the lock file" true. Without it, `init` on the runner quietly adds a missing platform hash and passes, and the committed lock file is never checked.
- [x] CI job `terraform`: checkout, `setup-terraform` as above, `make tf-validate`. No cloud credentials, no `id-token` permission, `contents: read` only.
- [x] `infra/terraform/README.md` _gains one line on bumping the provider: edit the version in_ `terraform.tf`_, run_ `terraform init -upgrade -backend=false`_, then_ `terraform providers lock` _for both platforms, and commit the lock file. The rest of that README is task 11._

**Verify:**

- `env -i PATH="$PATH" HOME="$HOME" make tf-validate` passes, with no `AWS_*` variable in the environment. R: PASSED
- After the run, `git status --short` shows no state file and no new untracked file (`.terraform/` is ignored). R: PASSED
- The lock check is real: change the provider version in `terraform.tf` without touching the lock file, and `make tf-validate` must fail at `init`. Restore. R: PASSED
- The first CI run is the only proof that the `linux_amd64` hash works. Do not call the task done before that run is green.

**Commit:** `build(infra): add the terraform shell`

## Task 11: Close the phase

**Where the evidence goes.** Add a section `Evidence, recorded <date>` to this task, in the format task 8 used: one table per check with the command or action, what was seen and the UTC time. The pull request body repeats it; the spec asks for the queue and kill checks "recorded in the pull request".

**Documents.** Content is decided here; the owner writes the words.

- [x] `architecture.md`.
  - Components table: mark the rows this phase made real (pipelines, report, local stack, the Terraform shell) and what each holds today, as against what phases 03–08 add.
  - "Consistency and idempotency": add the mechanisms that now exist: the advisory transaction lock and delete-then-copy in Postgres, `REPLACE PARTITION` through a staging table in ClickHouse, the tag limit on `dagster/partition`, the `dbt_build` pool, and the control row written last. Carry over the pre-mortem caveat that an older `dataset_runs` success row is history, not proof of the current state of the stores, and that phase 05 must not read "latest success" as "current".
  - "Observability": structured logs, `dagster/row_count` on every materialization, run monitoring with its 300 s limit.
  - Leave "Failure modes" pointing at the brief.
- [x] `CONTRIBUTING.md`, today written for a repository with no code ("design phase", "Later in phase 01: Docker with Compose, Terraform"). Prerequisites: Docker with Compose and Terraform, with the version file and its role (`.terraform-version`), and the removal of the "later" paragraph. Setup: the full sequence from a clone to a green `make test` (`.env` creation by `make bootstrap`, the ports in `.env.example` and how to change them when they collide, the order of `bootstrap`, `materialize`, `test`, `report-build`, `tf-validate`). A table of the Make targets from `make help`. A line on tests that need the stack up.
- [x] READMEs of the folders this phase filled, each stating what the folder holds, how to run it and what it must not do: `apps/pipelines/README.md`, `apps/web/README.md`, `infra/docker/README.md`, `infra/terraform/README.md` (replace "a validated shell arrives in phase 01"), `tools/README.md` (the `tools/stack` scripts), `data/README.md` (`data/fixtures/` and that it is regenerated, never committed).
- [x] `README.md` status: replace "design phase … nothing described below is implemented yet" with what runs now, and update the folder map for the `apps/` and `infra/` folders that exist.
- [x] [ADR-0012](../adr/0012-nextjs-static-report-with-fumadocs.md): its status line says the build "is still to be proven in phase 01". Record the proof, or, if the fallback was used, write the new ADR the ADR asks for. Changing a status note is not changing the decision; tell the owner either way.
- [x] Read this plan once against the code, since the code wins: fold the "As built" notes that contradict the plan text (for example `context.run_id` against `context.run.run_id`) into the text, and refresh the "Checked on" dates and the versions of the table that changed.

**Fresh clone.**

- [x] Push the branch, remove the first stack with `make clean`, and clone the branch into a new folder. `compose.yaml` fixes `name: mercury`, so a clone in another folder does **not** get another project name: it shares the containers and the volumes of the first clone. `make down` would leave the old volumes for the new clone to reuse, and the run would not start from empty stores as a new contributor's does. Follow `CONTRIBUTING.md` from the first line and nothing else, to a green `make test`.
- [x] Record every point where you needed something the document does not say. Each is a defect of `CONTRIBUTING.md`, to fix and then repeat from that point. Record the time to green and the final summary line of `make test`.

**Acceptance block.** Run the block of the spec, in order, on the main clone. Record, for each line, the exit status, the summary line and the duration.

- [x] `make clean && make bootstrap` destroys the development volumes. That is expected here; say so in the evidence.
- [x] Both `make materialize` runs and the one after `make down && make up`: record, per partition, the row count in Parquet, Postgres and ClickHouse, and the number of `dataset_runs` rows. The counts do not move between runs; the `dataset_runs` rows grow by one per partition and run. Write down the commands you used to read them (`docker compose exec` with `psql` and `clickhouse-client`, or the output of `materialize.py` if it prints them), so the reviewer can repeat them.
- [x] `make bootstrap` the second time prints no change and leaves `.env` as it was (`diff` against a copy taken before). _Closed after the merge:_ every `make up` recreated the `postgres` and Dagster containers with nothing changed; fixed on `phase/02-spine` (finding 2 of the evidence).
- [x] `make help` lists every target the spec names, each with its comment, and the hooks installed by `make install-hooks` run Ruff and Pyright on a staged Python file. _A race found doing it, for the owner:_ see the evidence.

**Queue and kill checks.**

- [x] Task 8 recorded three checks on the running stack: one partition launched twice, `dbt_build_job` launched twice, and `dagster-code` killed mid-run. Repeat all three **if** `git diff --stat <commit of task 8> HEAD -- apps/pipelines infra/docker tools/stack/materialize.py` is not empty. If it is empty, the evidence of task 8 describes the final code: cite that commit and the section, and skip the repeat.
- [x] If repeated (not repeated: the diff is empty): put the temporary sleep back as task 8 did, record the same states with UTC times, remove the sleep, rebuild the three Dagster services and confirm with `git diff` that the sleep is gone. The kill check takes about six minutes.

**Audit against the spec's Rules**, with the commands:

- [x] `grep -rn ':latest' infra apps tools --include='*.yaml' --include='Dockerfile'` finds nothing; no published port in `compose.yaml` lacks `127.0.0.1`; `grep -rn 'tools.spikes\|tools/spikes' apps` finds no import; no credential has a fallback value (`${VAR:-...}` on a credential in `compose.yaml`); `make scan-secrets` and `make docs-check` pass; the fixture under `data/fixtures/` and the files `git status` shows hold only synthetic rows.

### Evidence, recorded 2026-12-09

On the main clone (macOS arm64, Docker Desktop with Compose v2.35.1 and the containerd image store), branch `phase/01-walking-skeleton` at `97258ee` plus the task 10 changes, which were committed as `ea646c4` while the block ran. Every time is UTC, on 2026-12-09.

**Acceptance block**, run in the order of the spec. `make clean && make bootstrap` (line 09) destroyed the development volumes, which is expected: the stores were empty after it.

| #   | Command                        | Exit | Duration | Start–end (UTC)   | Summary line                                         |
| --- | ------------------------------ | ---- | -------- | ----------------- | ---------------------------------------------------- |
| 01  | `make bootstrap`               | 0    | 129.5 s  | 23:22:29–23:24:38 | `✅ Applied migrations` (images rebuilt)             |
| 02  | `make bootstrap`               | 0    | 52.3 s   | 23:24:38–23:25:31 | `✅ Applied migrations`; `diff` of `.env`: no change |
| 03  | `make lint typecheck`          | 0    | 3.3 s    | 23:25:31–23:25:34 | `0 errors, 0 warnings, 0 informations`               |
| 04  | `make test`                    | 0    | 26.5 s   | 23:25:34–23:26:00 | `48 passed, 3 warnings in 23.50s`                    |
| 05  | `make materialize`             | 0    | 31.7 s   | 23:26:02–23:26:33 | `INFO Materialization complete`                      |
| 06  | `make materialize`             | 0    | 46.7 s   | 23:26:34–23:27:21 | `INFO Materialization complete`                      |
| 07  | `make down && make up`         | 0    | 46.4 s   | 23:27:22–23:28:09 | `Container mercury-dagster-webserver-1 Healthy`      |
| 08  | `make materialize`             | 0    | 36.7 s   | 23:28:10–23:28:47 | `INFO Materialization complete`                      |
| 09  | `make clean && make bootstrap` | 0    | 48.5 s   | 23:28:48–23:29:36 | `✅ Applied migrations`                              |
| 10  | `make report-build`            | 0    | 5.3 s    | 23:29:37–23:29:42 | `INFO - All report checks passed`                    |
| 11  | `make tf-validate`             | 0    | 3.0 s    | 23:29:42–23:29:45 | `Success! The configuration is valid.`               |
| 12  | `make docs-check`              | 0    | 0.9 s    | 23:29:45–23:29:46 | `All matched files use Prettier code style!`         |
| 13  | `make scan-secrets`            | 0    | 0.6 s    | 23:29:46–23:29:47 | `no leaks found`                                     |

**Counts per partition**, read after each line. The volumes held the runs of earlier tasks, so `dataset_runs` starts at 9.

| After                   | Parquet 2000 / 2001 | Postgres 2000 / 2001 | ClickHouse 2000 / 2001 | `dataset_runs` 2000 / 2001 |
| ----------------------- | ------------------- | -------------------- | ---------------------- | -------------------------- |
| 04 `make test`          | 10 / 10             | 10 / 10              | 10 / 10                | 9 / 9                      |
| 05 `make materialize`   | 10 / 10             | 10 / 10              | 10 / 10                | 10 / 10                    |
| 06 `make materialize`   | 10 / 10             | 10 / 10              | 10 / 10                | 11 / 11                    |
| 07 `make down && up`    | 10 / 10             | 10 / 10              | 10 / 10                | 11 / 11                    |
| 08 `make materialize`   | 10 / 10             | 10 / 10              | 10 / 10                | 12 / 12                    |
| 09 `clean && bootstrap` | no object           | no row               | no row                 | no row                     |

The store counts do not move; `dataset_runs` grows by one row per partition and run, and `down` and `up` keep the data. The counts were read from the repository root with:

```bash
export PIPELINES_IMAGE_TAG=$(git describe --always --dirty)
C="docker compose --env-file .env -f infra/docker/compose.yaml"
$C exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -c "SELECT partition_key, count(*) FROM synthetic_round_trip GROUP BY 1 ORDER BY 1"'
$C exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -c "SELECT partition_key, count(*) FROM dataset_runs GROUP BY 1 ORDER BY 1"'
$C exec -T clickhouse sh -c 'clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --database "$CLICKHOUSE_DB" -q "SELECT partition_key, count() FROM synthetic_round_trip GROUP BY partition_key ORDER BY partition_key"'
uv run --env-file .env python -c '
import io, os, boto3, pyarrow.parquet as pq
s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"], aws_access_key_id=os.environ["S3_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["S3_SECRET_ACCESS_KEY"], region_name="us-east-1")
for k in ("2000", "2001"):
    body = s3.get_object(Bucket=os.environ["S3_BUCKET"], Key=f"synthetic/round_trip/partition={k}/data.parquet")["Body"].read()
    print(k, pq.read_table(io.BytesIO(body)).num_rows)'
```

**`make help` and the hooks.** `make help` lists the 13 targets the spec names, each with its comment. A Python file staged with an unused import, bad formatting and a type error, then `lefthook run pre-commit`: `ruff-check` fixed the import, `ruff-format` reported `1 file reformatted`, and `pyright` failed the hook with `reportAssignmentType`. The file was then unstaged and deleted.

**Findings.** The first was fixed in this task at the owner's request; the other three are open, for the owner.

1. **Fixed: the `report` CI job had no `.env`, and `make report-build` needed one.** The target ran the two scripts through `$(PYTHON)`, which is `uv run --env-file .env`, and uv exits with `No environment file found` when the file is missing (checked with uv 0.13.12). The job copies no `.env.example`, so it would have failed before the build, against task 9's "needs neither the stack nor `.env`". The target now runs them with `$(UV) python`. Verified with `.env` moved away and `env -i PATH="$PATH" HOME="$HOME" make report-build`: `All report checks passed`; `.env` restored and unchanged.
2. **Every `make up` recreates containers with nothing changed.** Two `make up` in a row on a healthy stack each printed `Recreate` for `mercury-postgres-1` twice (once per `up` step) and for the three Dagster containers. The volumes are kept and no data changes, but the second `make bootstrap` is not free of changes as the spec wants: it restarts the stores. Likely the containerd image store of Docker Desktop with `up --build`; not confirmed on the Linux runner.
3. **The Ruff hooks race.** `pre-commit` has `parallel: true`, and `ruff-check --fix` and `ruff-format` both rewrite the same staged files. In the hook run above the file ended up **unformatted**: the check's fix was written after the format and overwrote it. A commit can therefore carry unformatted Python, which the `lint` CI job then rejects. Running both in one command (`ruff check --fix` then `ruff format`), or ordering them, removes the race.
4. **Pulls of `mercury_pipelines`.** After a tag change, `make up` prints `pull access denied for mercury_pipelines` for `dagster-daemon` and `dagster-webserver`, which name the image without a `build`; Compose then builds it through `dagster-code` and goes on. Noise only; `pull_policy: build` or `never` on the two services silences it.

**Findings 2 to 4, fixed after the merge on `phase/02-spine`, at the owner's request.**

- **2, the cause:** the layers came from the cache, but buildx attaches a provenance attestation with a timestamp to every build. On the containerd image store the image id is the digest of the manifest list, which includes that attestation, so each build produced a new id (`a282fb779c72`, then `c5a59925e392`, from the same Dockerfile) and Compose recreated the container. The Makefile now exports `BUILDX_NO_DEFAULT_ATTESTATIONS=1` for the stack targets. The `provenance: false` build key would be narrower, but Compose v2.35.1 rejects it (`Additional property provenance is not allowed`). Verified: two builds give the same ids; two `make up` in a row, the second recreates nothing; a new image tag recreates only the three Dagster containers. The second `make bootstrap` now leaves the containers as they are.
- **3:** one `ruff` command runs `check --fix`, then `format`, then stages. The same probe file now leaves the hook fixed and formatted, and Pyright still fails it.
- **4:** `dagster-daemon` and `dagster-webserver` have `pull_policy: never`. With a new tag, `make up` printed no pull error.

**Fresh clone**, after the branch was pushed at `426d85a`. `make clean` on the main clone (23:36:13–23:36:27), then `git clone --branch phase/01-walking-skeleton` into a new folder, and only the commands of `CONTRIBUTING.md`, "Setup":

| Command            | Exit | Duration | Start–end (UTC)   | Summary line                      |
| ------------------ | ---- | -------- | ----------------- | --------------------------------- |
| `git clone`        | 0    | 1.2 s    | 23:36:27–23:36:28 |                                   |
| `make bootstrap`   | 0    | 52.0 s   | 23:36:28–23:37:20 | `✅ Applied migrations`           |
| `make materialize` | 0    | 46.9 s   | 23:37:20–23:38:07 | `INFO Materialization complete`   |
| `make test`        | 0    | 65.5 s   | 23:38:07–23:39:13 | `48 passed, 3 warnings in 32.09s` |

Time to green, from `make clean` to the end of `make test`: 179.2 s. Nothing outside `CONTRIBUTING.md` was needed. The machine already had the prerequisites, the uv and pnpm caches and the Docker base images, so a first machine takes longer; the document does not promise a time.

**Queue and kill checks** were not repeated: `git diff --stat 2a5f053 HEAD -- apps/pipelines infra/docker tools/stack/materialize.py` is empty, so the evidence of task 8 (commit `2a5f053`, section "Evidence, recorded 2026-12-09 on the running stack") describes the final code.

**Audit against the Rules:** `grep -rn ':latest'` finds nothing; the five published ports in `compose.yaml` all bind `127.0.0.1`; `grep -rn 'tools.spikes\|tools/spikes' apps` finds nothing; no `${VAR:-...}` in `compose.yaml`, and every credential uses `${VAR:?}`; `make scan-secrets` and `make docs-check` pass (lines 12 and 13); `data/fixtures/` holds the five synthetic rows of `write_report_fixture.py` and is ignored by git, and `git status` lists only documentation.

**Pull request.**

- [ ] Open it with `.github/PULL_REQUEST_TEMPLATE.md`, section by section: "Data and analysis impact": none, synthetic data only; "Risks and impact": local ports, no cloud resource and no `apply`; "Out of scope": the spec's list; "Links": the spec, this plan, ADR-0012. "How to verify": the acceptance block. Paste the evidence tables. CI green on the branch.

**After the merge.** On `main`, then a branch for the changes, never a commit on `main`:

- [ ] CI is green on `main`.
- [ ] Set the phase to `done` in `docs/specs/README.md` (the table) and in the header of the spec, which now says "ready".
- [ ] Update `roadmap.md`, whose first line still says "No product code yet".
- [ ] Write the phase 02 spec, deciding in it what happens to the `mercury.skeleton` code location (spec, "What the phase removes").

## Spec coverage

| Spec scope item                  | Tasks      |
| -------------------------------- | ---------- |
| 1 Toolchain                      | 1, 11      |
| 2 Local stack                    | 2, 8       |
| 3 Bootstrap and schema ownership | 3          |
| 4 Round trip                     | 4, 5, 6, 7 |
| 5 Idempotency and concurrency    | 4, 5, 8    |
| 6 Control table                  | 3, 6       |
| 7 Checks and observability       | 4, 7, 8    |
| 8 CI                             | 1, 3, 8–10 |
| 9 Terraform shell                | 10         |
| 10 Hooks                         | 1          |
| 11 Report shell                  | 9          |

Structured logs (item 7): assets log through `context.log`, and the three Dagster processes start with `--log-format json` (task 8; the default is `colored`).
