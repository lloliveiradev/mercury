# Task 06: Control record

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `feat(pipelines): record successful loads` (squashed into pull request #3)

## Files

create `skeleton/record.py`, `tests/unit/test_record.py`, `tests/integration/test_round_trip.py`; modify `skeleton/assets.py`.

## Produces

- `ensure_counts_agree(counts: Mapping[str, int]) -> int` for exactly the keys `parquet`, `postgres`, `clickhouse`. It returns the single shared count, raises `CountMismatchError` when they differ — with every store and its count in the message, so the log says which store is behind — and raises it as well when a key is missing. Zero rows in all three is agreement, not a failure.
- `record_load(conn: sqlalchemy.Connection, dataset: str, partition_key: str, run_id: str, row_count: int) -> None`: one `INSERT ... ON CONFLICT (dataset, partition_key, run_id) DO UPDATE SET row_count = excluded.row_count, completed_at = now()`, through the Postgres dialect's `insert(...).on_conflict_do_update(...)`. `completed_at` is refreshed on conflict: the row means "this is what the last attempt of this run loaded". `id` is left to the column default, so a retry keeps the id it already had.
- Asset `synthetic_load_record`, `deps=[synthetic_postgres, synthetic_clickhouse]`. It takes the counts from the stores, never from upstream outputs: it reads the object with `parquet.read_table` for the `parquet` count and calls each `count_partition` for the other two. `run_id` is `context.run.run_id`, `dataset` is the `DATASET` constant, `partition_key` is `context.partition_key`. It records `dagster/row_count` too.
- Job `round_trip_job = dg.define_asset_job("round_trip_job", selection=...)` over the four assets, in `skeleton/assets.py`. Each of the four assets declares `partitions_def=PARTITIONS_DEF`, and the job takes its partitioning from them, so a run always carries one partition.

## Steps

- [x] Unit: `test_counts_agree_returns_count`; `test_counts_disagree_raises` (the message names the disagreeing stores); `test_missing_store_raises`; `test_zero_everywhere_agrees`.
- [x] Integration: `test_round_trip_counts_per_partition` — materialize both partitions, then assert the count in each of the three stores per partition and one `dataset_runs` row per partition. `test_second_run_adds_one_row_and_keeps_counts` — a second materialization of one partition leaves the store counts equal and `dataset_runs` with two rows for that partition, because the run id differs. `test_same_run_id_upserts` — call `record_load` twice with the same triple and different row counts: one row, the later `row_count`, and a `completed_at` that moved. `test_failed_clickhouse_load_leaves_no_row` — materialize with the `clickhouse` resource configured to a database that does not exist, `raise_on_error=False`; the run fails, `synthetic_load_record` has no materialization and `dataset_runs` has no row for that run id.

## As built

- `context.run.run_id`**, not** `context.run_id`**.** `run_id` on the execution context is deprecated in the pinned Dagster. `synthetic_clickhouse` (task 5) and `synthetic_load_record` read the run id from `context.run.run_id`. Wherever this plan writes `context.run_id`, read `context.run.run_id`.
- `round_trip_job` **has no** `partitions_def`**.** That parameter of `define_asset_job` is deprecated: the job takes its partitioning from the selected assets. All four assets therefore declare `partitions_def=PARTITIONS_DEF`, which also records each materialization against its partition.
- `completed_at` **has one clock.** The model had both a Python `default` and a `server_default`, so the insert stored the host time and the upsert stored the database transaction time, and on a retry `completed_at` could move backwards. The Python default was dropped and the server default kept. `test_same_run_id_upserts` runs each `record_load` in its own transaction and asserts that `completed_at` grew.
- `round_trip_job` **is not in** `definitions.py`**.** The plan asked for the job without saying where it is registered or how it is tested. It lives in `skeleton/assets.py`, and `definitions.py`, which is the product code location, does not take skeleton jobs. This is a plan defect, not an implementation gap. Task 8 must decide how the Dagster services load the skeleton (a separate code location or module in `workspace.yaml`) before `materialize.py` can submit `round_trip_job`. Task 8 must also decide which test proves the job resolves in that location.
