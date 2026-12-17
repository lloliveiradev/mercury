# Phase 01: Walking skeleton, implementation plan

This folder is the plan: this file holds what every task shares, and each task has its own file, listed in [Tasks](#tasks). The phase is closed: pull request #3, merged on 2026-12-09.

- **Spec:** [`phase-01-walking-skeleton.md`](../../specs/phase-01-walking-skeleton.md). Read both; when they disagree, the spec wins and this plan is fixed.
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
- **Parquet reader in the report:** `hyparquet`, recorded in [ADR-0012](../../adr/0012-nextjs-static-report-with-fumadocs.md).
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

## Tasks

| Task | File                                                                                                | Commit                                                           | Status |
| ---- | --------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------- | ------ |
| 00   | [Prepare](task-00-prepare.md)                                                                       | none                                                             | done   |
| 01   | [Toolchain and first CI jobs](task-01-toolchain-and-first-ci-jobs.md)                               | `build: pin the toolchain and add lint, type and unit jobs`      | done   |
| 02   | [Data stores](task-02-data-stores.md)                                                               | `build(infra): add the local data stores`                        | done   |
| 03   | [Settings, schema ownership and bootstrap](task-03-settings-schema-ownership-and-bootstrap.md)      | `feat(pipelines): add settings, migrations and bootstrap`        | done   |
| 04   | [Synthetic Parquet asset and blocking check](task-04-synthetic-parquet-asset-and-blocking-check.md) | `feat(pipelines): write the synthetic parquet asset`             | done   |
| 05   | [Idempotent and concurrent loaders](task-05-idempotent-and-concurrent-loaders.md)                   | `feat(pipelines): load partitions into postgres and clickhouse`  | done   |
| 06   | [Control record](task-06-control-record.md)                                                         | `feat(pipelines): record successful loads`                       | done   |
| 07   | [dbt model through Dagster](task-07-dbt-model-through-dagster.md)                                   | `feat(pipelines): build the synthetic dbt model through dagster` | done   |
| 08   | [Dagster services and materialize](task-08-dagster-services-and-materialize.md)                     | `feat(infra): run dagster in the local stack`                    | done   |
| 09   | [Report shell](task-09-report-shell.md)                                                             | `feat(web): export a static report shell`                        | done   |
| 10   | [Terraform shell](task-10-terraform-shell.md)                                                       | `build(infra): add the terraform shell`                          | done   |
| 11   | [Close the phase](task-11-close-the-phase.md)                                                       | three commits, and two after the merge (see the task)            | done   |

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
