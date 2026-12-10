# Task 03: Settings, schema ownership and bootstrap

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `feat(pipelines): add settings, migrations and bootstrap` (squashed into pull request #3)

## Files

create `settings.py`, `db/models.py`, `db/migrations/`, `alembic.ini`, `clickhouse/apply_ddl.py`, `clickhouse/ddl/0001_synthetic_round_trip.sql`, `tools/stack/create_bucket.py`, `tests/unit/test_settings.py`, `tests/integration/conftest.py`, `tests/integration/test_schema.py`; modify `Makefile`, `ci.yml`, `CONTRIBUTING.md`.

## Produces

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

## Steps

- [x] Tests first: `test_load_settings_reads_all_values`; `test_load_settings_lists_every_missing_name` (remove two variables, both are in `names`).
- [x] Settings use frozen dataclasses. No default values.
- [x] Migrations: one creates the `postgis` extension, the next creates `dataset_runs` and the synthetic table. `env.py` takes the URL from `load_settings` and excludes `spatial_ref_sys`.
- [x] One statement per ClickHouse file, with `IF NOT EXISTS` and no database name.
- [x] `create_bucket.py` is idempotent and uses path-style addressing.
- [x] `make migrate` and `make bootstrap`: copy `.env` only when missing, check it against `.env.example`, `uv sync --all-packages`, `pnpm install --frozen-lockfile`, install hooks (skipped when `CI` is set), `up`, create the bucket, `migrate`. Host scripts run with `uv run --env-file .env`.
- [x] Integration tests: `test_migrations_apply_twice`; `test_models_match_migrated_schema` (Alembic `check` finds nothing); `test_postgis_is_installed`; `test_clickhouse_ddl_applies_twice`.
- [x] CI job `integration`: copy `.env.example` to `.env`, `make bootstrap`, `make test`.

## Verify

`make clean && make bootstrap && make bootstrap && make test` passes; `.env` is unchanged by the second run. Also `make test-unit` with no `.env` present and an empty environment, because that is what the `unit` CI job ran at the time. From task 7 on, `make test-unit` runs `dbt parse` first, which needs `.env`, and the `unit` job copies `.env.example`; pytest itself still runs without the environment.

## Task 3 follow-ups, to close before task 4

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
