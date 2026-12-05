import dagster as dg
from mercury.skeleton.parquet import (
    PARTITIONS_DEF,
    build_table,
    object_key,
    write_table,
)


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
