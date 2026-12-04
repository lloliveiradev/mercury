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

Checked on 2026-11-28. Check again before pinning.

| Item                                 | Version                                         |
| ------------------------------------ | ----------------------------------------------- |
| uv / pnpm / Node                     | 0.13.12 / 12.25.1 / 26.13.1                     |
| Terraform / AWS provider             | 1.17.2 / 6.74.0                                 |
| lefthook / gitleaks                  | 2.2.4 / 8.30.1                                  |
| Postgres base image                  | `postgres:19.0-trixie`                          |
| ClickHouse image                     | `clickhouse/clickhouse-server:26.8.50.9-alpine` |
| SeaweedFS image                      | `chrislusf/seaweedfs:4.55`                      |
| Python image                         | `python:3.13.18-slim-trixie`                    |
| Dagster / integrations               | 1.13.31 / 0.29.31                               |
| dbt-core / dbt-clickhouse            | 1.12.7 / 1.10.4                                 |
| clickhouse-connect                   | 1.13.0                                          |
| psycopg / SQLAlchemy                 | 3.3.9 / 2.1.9                                   |
| Alembic / pyarrow / boto3            | 1.20.1 / 26.0.1 / 1.44.13                       |
| Ruff / Pyright / pytest              | 0.17.6 / 1.1.414 / 9.2.0                        |
| Prettier                             | 3.10.1                                          |
| Next.js / React                      | 16.4.6 / 19.3.1                                 |
| Fumadocs core, ui / mdx              | 16.19.7 / 15.6.4                                |
| TypeScript / hyparquet               | 7.0.2 / 1.33.2                                  |
| `actions/checkout`, `setup-node`     | v7.0.1, v7.1.0                                  |
| `setup-uv`, `pnpm/action-setup`      | v10.4.0, v6.1.1                                 |
| `setup-terraform`, `gitleaks-action` | v4.0.1, v3.0.0                                  |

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
    skeleton/                  parquet.py, load_postgres.py, load_clickhouse.py, record.py, assets.py
  tests/unit/  tests/integration/
apps/web/                      Next.js with Fumadocs
infra/docker/                  compose.yaml, postgres/Dockerfile, dagster/dagster.yaml, dagster/workspace.yaml
infra/terraform/
tools/stack/                   create_bucket.py, materialize.py, write_report_fixture.py, check_report.py
```

## Pre-mortem

### State transitions and repeats

| Transition                                   | Expected                                                   | Proven in |
| -------------------------------------------- | ---------------------------------------------------------- | --------- |
| `make bootstrap` twice                       | No change; `.env` untouched                                | 3, 11     |
| `up` on existing volumes                     | Databases exist, creation skips                            | 2, 3      |
| `clean`, then `up` without `bootstrap`       | Stack healthy; schema and bucket missing until `bootstrap` | 3         |
| Migrations and DDL twice                     | Second run changes nothing                                 | 3         |
| Partition rematerialized, fewer or zero rows | Exactly the new rows; other partitions untouched           | 5         |
| Same run id records again (step retry)       | One row, updated                                           | 6         |
| `.env.example` gains a variable              | `bootstrap` names the missing variable and stops           | 3         |
| Worker killed mid-run                        | Run marked failed within the limit; partition runs again   | 8, 11     |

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

**Produces:** targets `lint`, `typecheck`, `test-unit`, `docs-check`, `docs-fmt`; package `mercury`.

- [x] Root `pyproject.toml`: workspace member `apps/pipelines`; dev group with Ruff, `pyright[nodejs]`, pytest, `dagster-graphql`; `[tool.ruff]` with `extend-exclude` for `.agents` and `tools/spikes`; `[tool.pyright]` with the same exclusions; `[tool.pytest.ini_options]` with an `integration` marker.
- [x] Package `pyproject.toml` with the runtime dependencies pinned as above (`dagster-dbt[dbt-core]`, not the `dbt` extra).
- [x] Write `test_package.py::test_package_imports`, run `make test-unit`, then create the package.
- [x] `uv lock && uv sync --all-packages`. Then run `uv sync` inside `tools/spikes`: it must keep working as its own project.
- [x] Prettier in `package.json`; `docs-check`, `docs-fmt` and the lefthook command use `pnpm exec prettier`. Add `pnpm-lock.yaml` to `.prettierignore`.
- [x] lefthook: Ruff check and format on staged Python, Pyright on the project. Fail when a tool is missing, instead of skipping.
- [x] CI jobs `format`, `gitleaks`, `lint` (check and `format --check`), `typecheck`, `unit`. Each runs its make target; the gitleaks job installs the pinned binary and runs `make scan-secrets`. Pin every action.

**Verify:** `make lint typecheck test-unit docs-check scan-secrets` passes. A badly formatted Python file makes the commit hook fail.

**Commit:** `build: pin the toolchain and add lint, type and unit jobs`

## Task 2: Data stores

**Files:** create `infra/docker/compose.yaml`, `infra/docker/postgres/Dockerfile`, `.env.example`; modify `Makefile`, `infra/docker/README.md`.

**Produces:** services `postgres`, `clickhouse`, `seaweedfs`; targets `up`, `down`, `clean`; the variables below.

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

- `PostgresSettings(host, port, user, password, database)` with `sqlalchemy_url() -> str`; `ClickHouseSettings(host, port, user, password, database)`; `S3Settings(endpoint_url, access_key_id, secret_access_key, bucket)`; `Settings(postgres, clickhouse, s3)`.
- `load_settings(environ: Mapping[str, str]) -> Settings`, raising `MissingSettingsError(names: list[str])`.
- `apply_ddl(client, directory: Path) -> list[str]`, returning the applied file names in order.
- Table `dataset_runs`: `id` uuidv7 primary key; `dataset`, `partition_key`, `run_id` text; `row_count` bigint; `completed_at` timestamptz with a server default; unique on `(dataset, partition_key, run_id)`. ORM model `DatasetRun`. The table name is plural; the model name is singular.
- Table `synthetic_round_trip` in both stores: `partition_key` text, `row_id` and `value` 64-bit integers. Postgres primary key `(partition_key, row_id)`, declared as a Core `Table` in the same metadata. ClickHouse `MergeTree`, `PARTITION BY partition_key`, `ORDER BY row_id`.
- Fixtures `settings` (test databases `mercury_test` and bucket `mercury-test`, schema applied, dropped at the end).
- Targets `migrate`, `bootstrap`, `test` and `test-integration`.

- [x] Tests first: `test_load_settings_reads_all_values`; `test_load_settings_lists_every_missing_name` (remove two variables, both are in `names`).
- [x] Settings use frozen dataclasses. No default values.
- [x] Migrations: one creates the `postgis` extension, the next creates `dataset_runs` and the synthetic table. `env.py` takes the URL from `load_settings` and excludes `spatial_ref_sys`.
- [x] One statement per ClickHouse file, with `IF NOT EXISTS` and no database name.
- [x] `create_bucket.py` is idempotent and uses path-style addressing.
- [x] `make migrate` and `make bootstrap`: copy `.env` only when missing, check it against `.env.example`, `uv sync --all-packages`, `pnpm install --frozen-lockfile`, install hooks (skipped when `CI` is set), `up`, create the bucket, `migrate`. Host scripts run with `uv run --env-file .env`.
- [x] Integration tests: `test_migrations_apply_twice`; `test_models_match_migrated_schema` (Alembic `check` finds nothing); `test_postgis_is_installed`; `test_clickhouse_ddl_applies_twice`.
- [x] CI job `integration`: copy `.env.example` to `.env`, `make bootstrap`, `make test`.

**Verify:** `make clean && make bootstrap && make bootstrap && make test` passes; `.env` is unchanged by the second run.

**Commit:** `feat(pipelines): add settings, migrations and bootstrap`

## Task 4: Synthetic Parquet asset and blocking check

**Files:** create `skeleton/parquet.py`, `skeleton/assets.py`, `resources.py`, `definitions.py`, `tests/unit/test_parquet.py`, `tests/integration/test_parquet_asset.py`.

**Produces:**

- `PARTITIONS: tuple[str, ...] = ("2000", "2001")`, `DATASET = "synthetic_round_trip"`.
- `build_table(partition_key: str, rows: int, *, duplicate_row_ids: bool = False) -> pa.Table`, deterministic, with an explicit schema even for zero rows.
- `object_key(partition_key: str) -> str` returning `synthetic/round_trip/partition=<key>/data.parquet`.
- `write_table(s3, bucket, key, table) -> None`, `read_table(s3, bucket, key) -> pa.Table`.
- `PostgresResource`, `ClickHouseResource`, `ObjectStoreResource` as `ConfigurableResource`s built with `dg.EnvVar` in `definitions.py`, each with a method returning a client; resource keys `postgres`, `clickhouse`, `object_store`.
- Asset `synthetic_parquet` with `SyntheticConfig(rows: int = 10, duplicate_row_ids: bool = False)`, row count metadata (`dagster/row_count`) and `AssetCheckSpec("row_ids_unique", blocking=True)` declared on the asset, so that the check has the partition of the run.

- [ ] Unit tests: `test_build_table_is_deterministic`; `test_zero_rows_keeps_schema`; `test_object_key_is_stable_per_partition`.
- [ ] Integration tests: `test_writes_one_object_per_partition` (two runs of one partition leave one key); `test_check_fails_on_duplicate_ids` (run with `raise_on_error=False`, success is false).
- [ ] Importing `definitions` must not require a running stack or set variables.

**Commit:** `feat(pipelines): write the synthetic parquet asset`

## Task 5: Idempotent and concurrent loaders

**Files:** create `skeleton/load_postgres.py`, `skeleton/load_clickhouse.py`, `sql/*.sql`, `tests/integration/test_load_postgres.py`, `tests/integration/test_load_clickhouse.py`; modify `skeleton/assets.py`.

**Produces:**

- `load_postgres.replace_partition(conn, partition_key: str, table: pa.Table) -> int` and `count_partition(conn, partition_key) -> int`.
- `load_clickhouse.replace_partition(client, partition_key: str, table: pa.Table, run_id: str) -> int` and `count_partition(client, partition_key) -> int`.
- Assets `synthetic_postgres` and `synthetic_clickhouse`, with `deps=[synthetic_parquet]`, reading the object from the store and recording `dagster/row_count`.

**Approach:**

- Postgres, one transaction: `pg_advisory_xact_lock` on a hash of table and partition, delete, `COPY`. SQL lives in files.
- ClickHouse: create `synthetic_round_trip__stg_<run id without hyphens>` as the target; insert; `REPLACE PARTITION` from staging, or `DROP PARTITION` when there are no rows (the documentation does not say what replacing from an absent partition does); drop staging in `finally`.
- Both reject a key outside `PARTITIONS` before building any SQL.

**Tests, for each store:**

- `test_replace_twice_keeps_count`
- `test_fewer_rows_leaves_only_new_rows`
- `test_zero_rows_empties_partition`
- `test_other_partition_untouched`
- `test_concurrent_loads_keep_one_writer`: two threads with separate connections load 1,000 and 500 rows of one partition from a barrier, repeated 20 times; both succeed and the partition equals one input exactly.
- `test_unknown_partition_rejected`
- ClickHouse only: `test_leftover_staging_table_does_not_block`.
- Asset level: `test_failed_check_runs_no_load` (neither load asset has a materialization).

**Verify the tests are real:** remove the advisory lock once; the concurrency test must fail. Restore it.

**Commit:** `feat(pipelines): load partitions into postgres and clickhouse`

## Task 6: Control record

**Files:** create `skeleton/record.py`, `tests/unit/test_record.py`, `tests/integration/test_round_trip.py`; modify `assets.py`, `definitions.py`.

**Produces:**

- `ensure_counts_agree(counts: Mapping[str, int]) -> int` for the keys `parquet`, `postgres`, `clickhouse`, raising `CountMismatchError`.
- `record_load(engine, dataset: str, partition_key: str, run_id: str, row_count: int) -> None`, an upsert on the unique key.
- Asset `synthetic_load_record`, `deps` on both loads; it reads the three counts from the stores, not from upstream outputs.
- Job `round_trip_job` over the four assets.

- [ ] Unit: `test_counts_agree_returns_count`; `test_counts_disagree_raises`.
- [ ] Integration: `test_round_trip_counts_per_partition` (both partitions, three stores, one row each); `test_second_run_adds_one_row_and_keeps_counts`; `test_same_run_id_upserts`; `test_failed_clickhouse_load_leaves_no_row` (point the resource at a missing database).

**Commit:** `feat(pipelines): record successful loads`

## Task 7: dbt model through Dagster

**Files:** create `dbt/dbt_project.yml`, `dbt/profiles.yml`, `dbt/models/sources.yml`, `dbt/models/synthetic_partition_counts.sql` and `.yml`, `dbt_assets.py`, `tests/integration/test_dbt.py`; modify `definitions.py`, `Makefile`, `ci.yml` (the `unit` job now needs `.env` from `.env.example`).

**Produces:** dbt model `synthetic_partition_counts` (`partition_key`, `row_count`) with a `unique` test on `partition_key`; asset `dbt_assets_synthetic` in pool `dbt_build`; job `dbt_build_job`; resource `dbt`.

- [ ] `profiles.yml` takes every value from `env_var()` without defaults, HTTP port.
- [ ] The source declares `meta.dagster.asset_key: ["synthetic_clickhouse"]` and takes its schema from `CLICKHOUSE_DB`, so that tests build against the test database.
- [ ] `DbtProject.prepare_if_dev()` locally; `make test-unit` runs `dbt parse` first. Confirm that `parse` needs no running ClickHouse.
- [ ] Row counts: add `fetch_row_counts()` to the dbt event stream (it skips views, so materialize the model as a table) and confirm it works with ClickHouse.
- [ ] Tests: `test_dbt_source_links_to_clickhouse_asset` (the model's parent key is `synthetic_clickhouse`); `test_dbt_test_is_an_asset_check`; `test_model_counts_match_source`.

**Commit:** `feat(pipelines): build the synthetic dbt model through dagster`

## Task 8: Dagster services and materialize

**Files:** create `apps/pipelines/Dockerfile`, `.dockerignore`, `infra/docker/dagster/dagster.yaml`, `infra/docker/dagster/workspace.yaml`, `tools/stack/materialize.py`; modify `compose.yaml`, `Makefile`, `ci.yml`.

**Produces:** services `dagster-code` (gRPC, port 4000, internal), `dagster-webserver` (published on `DAGSTER_WEBSERVER_PORT`), `dagster-daemon`, all from one image; target `materialize`.

- [ ] `.dockerignore` excludes `.env*` (keep `.env.example`), `data`, `.git`, `.venv`, `node_modules`, `tools/spikes`, `.agents`. Check it before the first build: the build context is the repository root.
- [ ] Image: `uv sync --frozen` for the pipelines package without dev dependencies; `dbt parse` at build with placeholder variables given inline to that step only. No asset key may depend on them.
- [ ] `dagster.yaml`: Postgres storage from variables; `concurrency.runs.tag_concurrency_limits` with key `dagster/partition`, `value.applyLimitPerUniqueValue: true`, `limit: 1`; `concurrency.pools.default_limit: 1`; `run_monitoring` with `enabled`, `max_runtime_seconds: 300`, `poll_interval_seconds: 30`, `free_slots_after_run_end_seconds`. Decide telemetry on or off and write it.
- [ ] Healthchecks: `dagster api grpc-health-check -p 4000`, `GET /server_info` with Python (the slim image has no `curl`), `dagster-daemon liveness-check`. Webserver and daemon wait for a healthy code location.
- [ ] `materialize.py` uses `DagsterGraphQLClient`: submit `round_trip_job` once per partition with the tag `dagster/partition`, wait, then submit `dbt_build_job`; exit non-zero on any failed or canceled run, or on timeout. Confirm on the first run that the tag alone sets the partition.
- [ ] CI `integration` adds `make materialize` twice, and prints the service logs on failure.

**Verify on the running stack, and save the evidence for the pull request:**

- The instance page shows the limits and run monitoring.
- Launch one partition twice from the UI: the second stays `QUEUED`.
- Add a temporary sleep in a load, `docker compose kill dagster-code` mid-run, start it again: the run fails within about 330 s, no `dataset_runs` row exists for it, and the partition runs again. Remove the sleep.

**Commit:** `feat(infra): run dagster in the local stack`

## Task 9: Report shell

**Files:** create `apps/web/` (from `create-fumadocs-app`, Next.js, static), `apps/web/src/lib/snapshot.ts`, `apps/web/src/components/synthetic-table.tsx`, one MDX page, `tools/stack/write_report_fixture.py`, `tools/stack/check_report.py`; modify `pnpm-workspace.yaml`, `Makefile`, `ci.yml`, `.gitignore`, `.prettierignore`.

**Produces:** `readSnapshot(path: string): Promise<SyntheticRow[]>`, with integers returned as strings; target `report-build`.

- [ ] The fixture goes to `data/fixtures/report.parquet` (already ignored), snappy, and includes the value `9007199254740993`, which a JavaScript number cannot hold.
- [ ] `output: 'export'`. Math through `remark-math`, `rehype-katex` and the KaTeX stylesheet.
- [ ] `snapshot.ts` and the table component import nothing from Fumadocs.
- [ ] Remove the scaffold's sample pages and anything that needs a server; keep search only if it exports statically without extra work.
- [ ] `check_report.py` reads the exported HTML: every fixture value is present in full, and the formula rendered as KaTeX. Then serve `apps/web/out` with `python -m http.server`, fetch the page and one script it references, both with status 200.
- [ ] `report-build`: fixture, `pnpm --filter web build`, check. CI job `report`.

**Stop rule:** if the export fails because of Fumadocs, follow the fallback in [ADR-0012](../adr/0012-nextjs-static-report-with-fumadocs.md) instead of working around it.

**Commit:** `feat(web): export a static report shell`

## Task 10: Terraform shell

**Files:** create `infra/terraform/versions.tf`, `providers.tf`, `backend.tf`, `main.tf`, `modules/static_site/{main,variables,outputs}.tf`, `.terraform.lock.hcl`; modify `Makefile`, `ci.yml`, `infra/terraform/README.md`.

- [ ] Pin `required_version` and the AWS provider; local backend; the module is empty.
- [ ] `terraform providers lock -platform=darwin_arm64 -platform=linux_amd64`, or CI rejects the lock file.
- [ ] `tf-validate`: `fmt -check -recursive`, `init -backend=false`, `validate`. CI job `terraform` with no cloud credentials.

**Verify:** `make tf-validate` passes with no AWS variables set.

**Commit:** `build(infra): add the terraform shell`

## Task 11: Close the phase

- [ ] Update `architecture.md` (what is real now), `CONTRIBUTING.md` (prerequisites, setup, targets), the READMEs of the filled folders, and `README.md` status.
- [ ] Follow `CONTRIBUTING.md` on a fresh clone in another folder, with the first stack stopped.
- [ ] Run the acceptance block of the spec, in order. Record the output summary.
- [ ] Repeat the queue and kill checks of task 8 on the final code.
- [ ] Open the pull request with the template and the evidence. CI green.
- [ ] After the merge: CI green on `main`; set the phase to `done`; update `roadmap.md`; write the phase 02 spec.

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
