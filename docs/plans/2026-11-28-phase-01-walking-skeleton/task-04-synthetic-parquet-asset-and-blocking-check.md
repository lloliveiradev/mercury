# Task 04: Synthetic Parquet asset and blocking check

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `feat(pipelines): write the synthetic parquet asset` (squashed into pull request #3)

## Files

create `skeleton/parquet.py`, `skeleton/assets.py`, `resources.py`, `definitions.py`, `tests/unit/test_parquet.py`, `tests/integration/test_parquet_asset.py`.

## Produces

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

## Steps

- [x] Unit: `test_build_table_is_deterministic` (two calls give equal tables); `test_zero_rows_keeps_schema` (`rows=0`, `table.schema == SCHEMA`); `test_object_key_is_stable_per_partition`; `test_build_table_rejects_unknown_partition`; `test_duplicate_row_ids_keeps_row_count`.
- [x] Unit: `test_definitions_import_without_env` — with every Mercury variable removed from `os.environ` (`monkeypatch.delenv`), `importlib.import_module("mercury.definitions")` succeeds and `dg.Definitions` validates. This is the test that holds the task 3 follow-up in place.
- [x] Integration, with `s3_client`: `test_writes_one_object_per_partition` — materialize one partition twice through `dg.materialize([synthetic_parquet], partition_key=..., resources=...)`; `list_objects_v2` under the partition prefix returns exactly one key. `test_check_fails_on_duplicate_ids` — materialize with `run_config` setting `duplicate_row_ids=True` and `raise_on_error=False`; the result's check for `row_ids_unique` has `passed is False`.
