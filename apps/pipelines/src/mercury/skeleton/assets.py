import dagster as dg
from clickhouse_connect.driver.client import Client
from mercury.skeleton import load_clickhouse as lch
from mercury.skeleton import load_postgres as lpg
from mercury.skeleton.parquet import (
    DATASET,
    PARTITIONS_DEF,
    build_table,
    object_key,
    read_table,
    write_table,
)
from mercury.skeleton.record import ensure_counts_agree, record_load


class SyntheticConfig(dg.Config):
    rows: int = 10
    duplicate_row_ids: bool = False


@dg.asset(
    required_resource_keys={"object_store"},
    partitions_def=PARTITIONS_DEF,
    check_specs=[
        dg.AssetCheckSpec(
            name="row_ids_unique",
            asset="synthetic_parquet",
            description="Check if row IDs are unique for each partition",
            blocking=True,
        )
    ],
)
def synthetic_parquet(
    context: dg.AssetExecutionContext, config: SyntheticConfig
) -> dg.MaterializeResult:
    partition = context.partition_key
    table = build_table(
        partition,
        config.rows,
        duplicate_row_ids=config.duplicate_row_ids,
    )
    key = object_key(partition)
    write_table(
        context.resources.object_store.client(),
        context.resources.object_store.bucket,
        key,
        table,
    )
    row_ids = set(table.column("row_id").to_pylist())
    check_passed = len(row_ids) == int(table.num_rows)
    dup_count = int(table.num_rows) - len(row_ids)
    return dg.MaterializeResult(
        asset_key=dg.AssetKey("synthetic_parquet"),
        metadata={"dagster/row_count": int(table.num_rows)},
        check_results=[
            dg.AssetCheckResult(
                check_name="row_ids_unique",
                passed=check_passed,
                description=(
                    f"Row IDs are unique for partition {partition}"
                    if check_passed
                    else f"Row IDs are not unique for partition {partition}"
                ),
                metadata={"duplicate_count": dup_count} if not check_passed else None,
            ),
        ],
    )


@dg.asset(
    required_resource_keys={"postgres", "object_store"},
    partitions_def=PARTITIONS_DEF,
    deps=[synthetic_parquet],
)
def synthetic_postgres(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    s3 = context.resources.object_store.client()
    key = object_key(context.partition_key)
    table = read_table(s3, context.resources.object_store.bucket, key)
    with context.resources.postgres.engine().begin() as conn:
        lpg.replace_partition(conn, context.partition_key, table)
        count = lpg.count_partition(conn, context.partition_key)
    return dg.MaterializeResult(
        asset_key=dg.AssetKey("synthetic_postgres"),
        metadata={"dagster/row_count": count},
    )


@dg.asset(
    required_resource_keys={"clickhouse", "object_store"},
    partitions_def=PARTITIONS_DEF,
    deps=[synthetic_parquet],
)
def synthetic_clickhouse(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    s3 = context.resources.object_store.client()
    key = object_key(context.partition_key)
    table = read_table(s3, context.resources.object_store.bucket, key)
    client: Client = context.resources.clickhouse.client()
    lch.replace_partition(client, context.partition_key, table, context.run.run_id)
    count = lch.count_partition(client, context.partition_key)
    return dg.MaterializeResult(
        asset_key=dg.AssetKey("synthetic_clickhouse"),
        metadata={"dagster/row_count": count},
    )


@dg.asset(
    required_resource_keys={"postgres", "clickhouse", "object_store"},
    partitions_def=PARTITIONS_DEF,
    deps=[synthetic_postgres, synthetic_clickhouse],
)
def synthetic_load_record(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    pqt = read_table(
        context.resources.object_store.client(),
        context.resources.object_store.bucket,
        object_key(context.partition_key),
    )
    with context.resources.postgres.engine().connect() as conn:
        pg = lpg.count_partition(conn, context.partition_key)
    ch = lch.count_partition(
        context.resources.clickhouse.client(), context.partition_key
    )

    count = ensure_counts_agree(
        {"parquet": int(pqt.num_rows), "postgres": pg, "clickhouse": ch}
    )
    with context.resources.postgres.engine().begin() as conn:
        record_load(
            conn,
            DATASET,
            context.partition_key,
            context.run.run_id,
            count,
        )

    return dg.MaterializeResult(
        asset_key=dg.AssetKey("synthetic_load_record"),
        metadata={"dagster/row_count": count},
    )


ASSET_NAMES = [
    "synthetic_parquet",
    "synthetic_postgres",
    "synthetic_clickhouse",
    "synthetic_load_record",
]

round_trip_job = dg.define_asset_job(
    "round_trip_job",
    selection=ASSET_NAMES,
)
