import dagster as dg
from mercury import definitions as mdf
from mercury.dbt_assets import dbt_assets_synthetic, dbt_build_job, dbt_resource
from mercury.skeleton.assets import (
    round_trip_job,
    synthetic_clickhouse,
    synthetic_load_record,
    synthetic_parquet,
    synthetic_postgres,
)


@dg.definitions
def defs() -> dg.Definitions:
    return dg.Definitions.merge(
        dg.Definitions(
            resources={
                "dbt": dbt_resource,
            },
            assets=[
                synthetic_clickhouse,
                synthetic_load_record,
                synthetic_parquet,
                synthetic_postgres,
                dbt_assets_synthetic,
            ],
            jobs=[
                dbt_build_job,
                round_trip_job,
            ],
        ),
        mdf.defs(),
    )
