import dagster as dg
import pytest
from mercury.skeleton.assets import (
    synthetic_clickhouse,
    synthetic_parquet,
    synthetic_postgres,
)
from mercury.skeleton.parquet import object_key, read_table

pytestmark = pytest.mark.integration


def test_writes_one_object_per_partition(s3_resource):
    for _ in range(2):
        dg.materialize(
            [synthetic_parquet],
            partition_key="2000",
            resources={"object_store": s3_resource},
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
        )
    key = object_key("2000")
    client = s3_resource.client()
    objects = client.list_objects_v2(Bucket=s3_resource.bucket)["Contents"]
    part_contents = [obj["Key"] for obj in objects if obj["Key"] == key]
    assert len(part_contents) == 1

    table = read_table(client, s3_resource.bucket, key)
    assert table.num_rows == 10


def test_check_fails_on_duplicate_ids(s3_resource):
    result = dg.materialize(
        [synthetic_parquet],
        partition_key="2001",
        resources={"object_store": s3_resource},
        run_config={
            "ops": {
                "synthetic_parquet": {
                    "config": {
                        "rows": 10,
                        "duplicate_row_ids": True,
                    }
                }
            }
        },
        raise_on_error=False,
    )
    check_evals = result.get_asset_check_evaluations()
    assert len(check_evals) == 1
    assert check_evals[0].check_name == "row_ids_unique"
    assert check_evals[0].passed is False
    assert check_evals[0].description == "Row IDs are not unique for partition 2001"
    assert check_evals[0].metadata["duplicate_count"].value == 1


def test_failed_check_runs_no_load(s3_resource, pg_resource, ch_resource):
    result = dg.materialize(
        [synthetic_parquet, synthetic_postgres, synthetic_clickhouse],
        partition_key="2001",
        resources={
            "object_store": s3_resource,
            "postgres": pg_resource,
            "clickhouse": ch_resource,
        },
        run_config={
            "ops": {
                "synthetic_parquet": {
                    "config": {
                        "rows": 10,
                        "duplicate_row_ids": True,
                    }
                }
            }
        },
        raise_on_error=False,
    )
    assert result.success is False
