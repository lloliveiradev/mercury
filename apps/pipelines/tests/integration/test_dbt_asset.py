import dagster as dg
import pytest
from mercury.dbt_assets import dbt_assets_synthetic, dbt_resource
from mercury.resources import ClickHouseResource, ObjectStoreResource, PostgresResource
from mercury.skeleton.assets import (
    synthetic_clickhouse,
    synthetic_load_record,
    synthetic_parquet,
    synthetic_postgres,
)
from mercury.skeleton.load_clickhouse import count_partition

pytestmark = pytest.mark.integration


def test_model_counts_match_source(
    s3_resource: ObjectStoreResource,
    pg_resource: PostgresResource,
    ch_resource: ClickHouseResource,
    monkeypatch: pytest.MonkeyPatch,
):
    partition_key = "2000"
    # The manifest was parsed against the development database. `dbt build`
    # parses again and re-reads env_var(), so pointing CLICKHOUSE_DB at the
    # test database makes both the profile and the source resolve to it.
    monkeypatch.setenv("CLICKHOUSE_DB", ch_resource.db)
    result = dg.materialize(
        assets=[
            synthetic_parquet,
            synthetic_postgres,
            synthetic_clickhouse,
            synthetic_load_record,
            dbt_assets_synthetic,
        ],
        partition_key=partition_key,
        resources={
            "object_store": s3_resource,
            "postgres": pg_resource,
            "clickhouse": ch_resource,
            "dbt": dbt_resource,
        },
        run_config={
            "ops": {
                "synthetic_parquet": {
                    "config": {
                        "rows": 10,
                        "duplicate_row_ids": False,
                    }
                }
            }
        },
        raise_on_error=False,
    )
    assert result.success

    evals = result.get_asset_check_evaluations()
    dbt_check = next(
        (
            e
            for e in evals
            if e.check_name == "unique_synthetic_partition_counts_partition_key"
        ),
        None,
    )
    assert dbt_check is not None
    assert dbt_check.passed

    events = result.get_asset_materialization_events()
    dbt_event = next(
        (e for e in events if e.step_key == "dbt_assets_synthetic"),
        None,
    )
    assert dbt_event is not None
    row_count = dbt_event.materialization.metadata["dagster/row_count"].value
    assert isinstance(row_count, int)
    assert row_count > 0

    ch_count = count_partition(ch_resource.client(), partition_key)
    assert ch_count == 10
    result_rows = (
        ch_resource.client()
        .query(
            """
                SELECT row_count
                FROM synthetic_partition_counts
                WHERE partition_key = %(partition_key)s
            """,
            parameters={"partition_key": partition_key},
        )
        .result_rows
    )
    assert len(result_rows) == 1
    assert result_rows[0][0] == ch_count
