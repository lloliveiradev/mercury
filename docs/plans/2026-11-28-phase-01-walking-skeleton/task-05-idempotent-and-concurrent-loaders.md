# Task 05: Idempotent and concurrent loaders

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `feat(pipelines): load partitions into postgres and clickhouse` (squashed into pull request #3)

## Files

create `skeleton/load_postgres.py`, `skeleton/load_clickhouse.py`, `sql/*.sql`, `tests/integration/test_load_postgres.py`, `tests/integration/test_load_clickhouse.py`; modify `skeleton/assets.py`.

## Produces

- `load_postgres.replace_partition(conn: sqlalchemy.Connection, partition_key: str, table: pa.Table) -> int` and `count_partition(conn: sqlalchemy.Connection, partition_key: str) -> int`.
- `load_clickhouse.replace_partition(client: Client, partition_key: str, table: pa.Table, run_id: str) -> int` and `count_partition(client: Client, partition_key: str) -> int`.
- Assets `synthetic_postgres` and `synthetic_clickhouse`, with `deps=[synthetic_parquet]`, reading the object from the store with `parquet.read_table` and recording `dagster/row_count`.

## Approach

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

## Steps

- [x] `load_postgres.py`: `replace_partition`/`count_partition` take a `Connection`, never commit, and run the lock, delete and copy in the caller's transaction.
- [x] SQL lives in `sql/`, one statement per file (`lock_partition.sql`, `delete_partition.sql`, `copy_partition.sql`, `count_partition.sql`), parameters bound by SQLAlchemy, no file interpolates a value.
- [x] `load_clickhouse.py`: staging table named from the real Dagster `run_id` (`synthetic_round_trip__stg_<run id without hyphens>`), created, truncated, inserted, `REPLACE`/`DROP PARTITION`d, dropped in `finally`. No statement addresses a store with a hardcoded database name: the resource's client already carries the right one.
- [x] Both loaders reject a key outside `PARTITIONS` with `UnknownPartitionError` before building any SQL and before taking the lock.
- [x] `synthetic_postgres` opens `with context.resources.postgres.engine().begin() as conn:` around both the load and the count, so the commit happens on leaving the block. Never a bare `.connect()`/`.close()` without a `.commit()`, and never the resource's `Engine` passed where the loader's signature asks for a `Connection`.
- [x] `synthetic_clickhouse` passes `context.run.run_id` into `load_clickhouse.replace_partition`, so the staging table name is tied to the actual run, never to a value generated inside the loader itself.

## Tests, for each store

- [x] `test_replace_twice_keeps_count`
- [x] `test_fewer_rows_leaves_only_new_rows`
- [x] `test_zero_rows_empties_partition`
- [x] `test_other_partition_untouched`
- [x] `test_concurrent_loads_keep_one_writer`: two threads with separate connections load 1,000 and 500 rows of one partition from a `threading.Barrier`, repeated 20 times; neither raises and the partition count is exactly 1,000 or exactly 500, never a sum and never a mix of both values. Each thread opens its own connection from `pg_engine` and its own transaction: the `pg_session` savepoint fixture cannot be used here, because two threads must commit independently.
- [x] `test_unknown_partition_rejected`: `UnknownPartitionError`, and the partition that does exist is untouched.
- [x] ClickHouse only: `test_leftover_staging_table_does_not_block` — create `synthetic_round_trip__stg_<some run id>` by hand, put a row in it, then load that same run id; the load succeeds and the partition holds only its own rows.
- [x] Asset level: `test_failed_check_runs_no_load` — materialize the three assets together with `duplicate_row_ids=True` and `raise_on_error=False`; neither load asset has a materialization event, and both partitions' counts in the two stores are unchanged.

Gap left open by this list, found in review: every asset-level test here exercises the failure path, where the blocking check stops the run before any loader runs. Nothing exercises `synthetic_postgres`'s success path end to end — write, commit, then read the count back through an independent connection. That gap is why the transaction-ownership bug below survived two review passes. Before relying on this task's green suite as proof the Postgres asset persists data, add such a test.

## Verify the tests are real

remove the advisory lock once; the concurrency test must fail. Restore it.

## Task 5 follow-ups, found reviewing the staged diff, all closed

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
