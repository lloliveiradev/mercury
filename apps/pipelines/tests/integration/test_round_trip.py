import dagster as dg
import pytest
from mercury.resources import ClickHouseResource, ObjectStoreResource, PostgresResource
from mercury.settings import Settings
from mercury.skeleton import load_clickhouse as lch
from mercury.skeleton import load_postgres as lpg
from mercury.skeleton.assets import (
    synthetic_clickhouse,
    synthetic_load_record,
    synthetic_parquet,
    synthetic_postgres,
)
from mercury.skeleton.parquet import DATASET, PARTITIONS, object_key, read_table
from mercury.skeleton.record import record_load
from sqlalchemy import text

pytestmark = pytest.mark.integration


@pytest.fixture
def run_config():
    return {
        "ops": {
            "synthetic_parquet": {
                "config": {
                    "rows": 10,
                    "duplicate_row_ids": False,
                }
            }
        }
    }


def test_round_trip_counts_per_partition(
    s3_resource: ObjectStoreResource,
    pg_resource: PostgresResource,
    ch_resource: ClickHouseResource,
    run_config: dict,
):
    for partition_key in PARTITIONS:
        result = dg.materialize(
            [
                synthetic_parquet,
                synthetic_postgres,
                synthetic_clickhouse,
                synthetic_load_record,
            ],
            partition_key=partition_key,
            resources={
                "object_store": s3_resource,
                "postgres": pg_resource,
                "clickhouse": ch_resource,
            },
            run_config=run_config,
            raise_on_error=False,
        )
        assert result.success is True

        pqt = read_table(
            s3_resource.client(), s3_resource.bucket, object_key(partition_key)
        )
        assert pqt.num_rows == 10

        with pg_resource.engine().connect() as conn:
            row = (
                conn.execute(
                    text("""
                        SELECT partition_key, row_count
                        FROM dataset_runs
                        WHERE partition_key = :partition_key
                        AND run_id = :run_id
                    """),
                    {"partition_key": partition_key, "run_id": result.run_id},
                )
                .mappings()
                .one()
            )
            assert row is not None
            assert row["partition_key"] == partition_key
            assert row["row_count"] == 10

            pg = lpg.count_partition(conn, partition_key)
            assert pg == 10

        ch = lch.count_partition(ch_resource.client(), partition_key)
        assert ch == 10


def test_second_run_adds_one_row_and_keeps_counts(
    s3_resource: ObjectStoreResource,
    pg_resource: PostgresResource,
    ch_resource: ClickHouseResource,
    run_config: dict,
):
    partition_key = PARTITIONS[0]
    results: list[dict] = []
    for _i in range(2):
        result = dg.materialize(
            [
                synthetic_parquet,
                synthetic_postgres,
                synthetic_clickhouse,
                synthetic_load_record,
            ],
            partition_key=partition_key,
            resources={
                "object_store": s3_resource,
                "postgres": pg_resource,
                "clickhouse": ch_resource,
            },
            run_config=run_config,
            raise_on_error=False,
        )
        assert result.success is True

        with pg_resource.engine().connect() as conn:
            rows = (
                conn.execute(
                    text("""
                        SELECT partition_key, run_id, row_count
                        FROM dataset_runs
                        WHERE partition_key = :partition_key
                    """),
                    {"partition_key": partition_key},
                )
                .mappings()
                .all()
            )
            results.append(
                {
                    "run_id": result.run_id,
                    "rows": rows,
                }
            )

    assert len(results) == 2
    assert results[0]["run_id"] != results[1]["run_id"]
    assert len(results[1]["rows"]) == len(results[0]["rows"]) + 1

    pqt = read_table(
        s3_resource.client(), s3_resource.bucket, object_key(partition_key)
    )

    with pg_resource.engine().connect() as conn:
        pg = lpg.count_partition(conn, partition_key)
        assert pg == 10

    assert pqt.num_rows == 10
    ch = lch.count_partition(ch_resource.client(), partition_key)
    assert ch == 10


def test_same_run_id_upserts(pg_resource: PostgresResource):
    partition_key = PARTITIONS[0]
    run_id = "test_same_run_id_upserts"
    with pg_resource.engine().begin() as conn:
        record_load(conn, DATASET, partition_key, run_id, 10)
        fst = (
            conn.execute(
                text("""
                    SELECT id, row_count, completed_at
                    FROM dataset_runs
                    WHERE run_id = :run_id
                """),
                {"run_id": run_id},
            )
            .mappings()
            .one()
        )
        assert fst is not None
        assert fst["row_count"] == 10

    with pg_resource.engine().begin() as conn:
        record_load(conn, DATASET, partition_key, run_id, 11)
        snd = (
            conn.execute(
                text("""
                    SELECT id, row_count, completed_at
                    FROM dataset_runs
                    WHERE run_id = :run_id
                """),
                {"run_id": run_id},
            )
            .mappings()
            .one()
        )
        assert snd is not None
        assert snd["row_count"] == 11

    assert snd["id"] == fst["id"]
    assert snd["completed_at"] > fst["completed_at"]


def test_failed_clickhouse_load_leaves_no_row(
    s3_resource: ObjectStoreResource,
    pg_resource: PostgresResource,
    settings: Settings,
    run_config: dict,
):
    partition_key = PARTITIONS[1]
    ch_resource = ClickHouseResource(
        host=settings.clickhouse.host,
        port=settings.clickhouse.port,
        user=settings.clickhouse.user,
        password=settings.clickhouse.password,
        db="random_db",
    )
    result = dg.materialize(
        [
            synthetic_parquet,
            synthetic_postgres,
            synthetic_clickhouse,
            synthetic_load_record,
        ],
        partition_key=partition_key,
        resources={
            "object_store": s3_resource,
            "postgres": pg_resource,
            "clickhouse": ch_resource,
        },
        run_config=run_config,
        raise_on_error=False,
    )
    assert result.success is False
    events = result.get_asset_materialization_events()
    assert (
        next(
            (
                e
                for e in events
                if e.step_key in ("synthetic_clickhouse", "synthetic_load_record")
            ),
            None,
        )
        is None
    )
    with pg_resource.engine().connect() as conn:
        rows = (
            conn.execute(
                text("""
                    SELECT *
                    FROM dataset_runs
                    WHERE partition_key = :partition_key
                    AND run_id = :run_id
                """),
                {"partition_key": partition_key, "run_id": result.run_id},
            )
            .mappings()
            .all()
        )
        assert len(rows) == 0
