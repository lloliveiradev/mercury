# pipelines

The Python package `mercury`: Dagster assets, loaders, schema management and the dbt project of the Mercury data platform.

Today it holds the phase 01 walking skeleton: a synthetic, partitioned dataset that makes one round trip through every store of the stack. No real data is read or written. See the [phase 01 spec](../../docs/specs/phase-01-walking-skeleton.md) and [plan](../../docs/plans/2026-11-28-phase-01-walking-skeleton/README.md).

## The round trip

```text
synthetic_parquet ──► synthetic_postgres ───┐
  (S3, Parquet)       (Postgres)            ├──► synthetic_load_record ──► dataset_runs (Postgres)
                  └─► synthetic_clickhouse ─┘
                       (ClickHouse) ──────────► synthetic_partition_counts (dbt, ClickHouse)
```

Every asset is partitioned by a static key, `2000` or `2001`.

| Asset                        | What it does                                                                                                                                                                                        |
| ---------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `synthetic_parquet`          | Builds the partition's rows and writes them to `synthetic/round_trip/partition=<key>/data.parquet` (snappy). A blocking check, `row_ids_unique`, stops the downstream assets when a row id repeats. |
| `synthetic_postgres`         | Replaces the partition in Postgres: advisory transaction lock on the partition, `DELETE`, then `COPY`, in one transaction.                                                                          |
| `synthetic_clickhouse`       | Replaces the partition in ClickHouse: inserts into a staging table named after the run, then `REPLACE PARTITION` (or `DROP PARTITION` when empty).                                                  |
| `synthetic_load_record`      | Checks that Parquet, Postgres and ClickHouse hold the same row count, then upserts one row into `dataset_runs` per dataset, partition and run.                                                      |
| `synthetic_partition_counts` | dbt model over the ClickHouse table: one row per partition with its `row_count`, and a `unique` test on `partition_key` that Dagster shows as an asset check.                                       |

Rematerializing a partition replaces exactly that partition in each store and leaves the other untouched. A `dataset_runs` row records that a load succeeded; it does not prove the current state of the stores (see "Consistency and idempotency" in [`architecture.md`](../../docs/architecture.md#consistency-and-idempotency)).

Every integer is signed 64-bit: Postgres `BIGINT`, ClickHouse `Int64`, Arrow `int64`.

### Jobs

- `round_trip_job`: the four `synthetic_*` assets, run once per partition.
- `dbt_build_job`: `dbt build` of `synthetic_partition_counts`. Its asset is in the pool `dbt_build`, so two builds never run at once.

## Layout

```text
src/mercury/
  settings.py          load_settings(environ): reads and validates the environment, lazily
  resources.py         PostgresResource, ClickHouseResource, ObjectStoreResource (boto3)
  definitions.py       product code location: the three store resources, no assets yet
  dbt_assets.py        dbt project, dbt_assets_synthetic, dbt_build_job
  db/                  SQLAlchemy models and Alembic migrations (Postgres)
  clickhouse/          apply_ddl and the ClickHouse DDL files
  sql/                 Postgres SQL used by the loaders
  skeleton/            synthetic round trip: parquet, loaders, control record, assets,
                       and definitions.py, the code location the local stack serves
dbt/                   dbt project (ClickHouse adapter)
tests/unit/            no services needed
tests/integration/     need the local stack
Dockerfile             image for the Dagster services
```

Loaders are plain functions that take a client (`sqlalchemy.Connection` for Postgres, the `clickhouse_connect` client for ClickHouse). Assets only wire them to resources, so idempotency and concurrency are tested without Dagster.

## Configuration

All configuration comes from environment variables, listed in [`.env.example`](../../.env.example). One `.env` at the repository root holds the host view (ports published on `127.0.0.1`); the compose file overrides host and port for the containers. Importing any `mercury` module needs no environment: settings are read only when a resource or script calls `load_settings`, and a missing or empty variable fails with one error that names every problem.

## Running it

From the repository root:

```bash
make bootstrap         # .env, dependencies, stack, bucket, migrations and DDL
make materialize       # submit round_trip_job per partition, then dbt_build_job
```

`make materialize` submits runs through the Dagster GraphQL API, so they go through the queue, the per-partition limit and the `dbt_build` pool. It exits non-zero if a run fails, is canceled or exceeds 330 s. The Dagster UI is at `http://localhost:${DAGSTER_WEBSERVER_PORT}` (23000 by default).

Other targets: `make up`, `make down`, `make clean` (removes volumes), `make migrate`. `make help` lists them all.

### Dagster in the local stack

Three services share one image built from this directory's `Dockerfile`:

| Service             | Role                                                               |
| ------------------- | ------------------------------------------------------------------ |
| `dagster-code`      | gRPC server on port 4000 that loads `mercury.skeleton.definitions` |
| `dagster-webserver` | UI and GraphQL API                                                 |
| `dagster-daemon`    | Dequeues runs and enforces run monitoring                          |

The instance (`infra/docker/dagster/dagster.yaml`) stores runs in the Postgres database `DAGSTER_POSTGRES_DB` and sets:

- at most one run per `dagster/partition` value at a time;
- pools with limit 1 and run granularity;
- run monitoring with a maximum runtime of 300 s, so a run whose worker dies ends as failed instead of holding its partition;
- telemetry off.

The three processes log JSON (`--log-format json`).

## Tests

```bash
make test-unit         # no services; runs dbt parse first
make test-integration  # needs the stack from make bootstrap
make test              # both
```

Integration tests never touch development data: they create and drop `<POSTGRES_DB>_test`, `<CLICKHOUSE_DB>_test` and a separate bucket. They cover partition replacement, concurrent loads of one partition, a staging table left by a killed run, the blocking check, the control record on step retry and the dbt model.

Every test target runs `dbt parse` first, because `mercury.dbt_assets` reads `dbt/target/manifest.json` at import. The parse reads `.env`; it needs no running ClickHouse.

Tests and scripts that materialize in process bypass the queue and the pools. Do not point them at the development databases.

## Rules

- No real data in this phase: every table and asset here is synthetic, and its name says so.
- Importing a `mercury` module reads no environment and loads no `.env`; entry points get the environment from `uv run --env-file`.
- Alembic owns every Postgres DDL of the Mercury database, the PostGIS extension included, and never touches Dagster's database. The files in `clickhouse/ddl/` own the ClickHouse tables; dbt owns only the models it creates.
- A loader never commits: the asset owns the transaction. ClickHouse SQL never names a database; the client carries it.
- `mercury.definitions` holds product code only; synthetic code stays in `mercury.skeleton`.
- Nothing here imports from `tools/spikes`.
