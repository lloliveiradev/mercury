import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import clickhouse_connect as chn
import pyarrow as pa
import pytest
from clickhouse_connect.driver.client import Client
from mercury.settings import Settings
from mercury.skeleton.load_clickhouse import (
    concurr_replace_partition,
    count_partition,
    gen_stg_name,
    replace_partition,
)
from mercury.skeleton.parquet import UnknownPartitionError, build_table

pytestmark = pytest.mark.integration


def test_replace_twice_keeps_count(ch_client: Client):
    partition_key = "2000"
    table = build_table(partition_key, 100)
    run_id = str(uuid.uuid4())

    assert replace_partition(ch_client, partition_key, table, run_id) == 100
    fst_count = count_partition(ch_client, partition_key)
    assert fst_count == 100

    assert replace_partition(ch_client, partition_key, table, run_id) == 100
    snd_count = count_partition(ch_client, partition_key)
    assert snd_count == 100

    assert fst_count == snd_count


def test_fewer_rows_leaves_only_new_rows(ch_client: Client):
    partition_key = "2000"
    run_id = str(uuid.uuid4())
    replace_partition(ch_client, partition_key, build_table(partition_key, 100), run_id)
    assert count_partition(ch_client, partition_key) == 100
    replace_partition(ch_client, partition_key, build_table(partition_key, 50), run_id)
    assert count_partition(ch_client, partition_key) == 50


def test_zero_rows_empties_partition(ch_client: Client):
    partition_key = "2000"
    run_id = str(uuid.uuid4())
    replace_partition(ch_client, partition_key, build_table(partition_key, 50), run_id)
    assert count_partition(ch_client, partition_key) == 50
    replace_partition(ch_client, partition_key, build_table(partition_key, 0), run_id)
    assert count_partition(ch_client, partition_key) == 0


def test_other_partition_untouched(ch_client: Client):
    run_id = str(uuid.uuid4())
    replace_partition(ch_client, "2000", build_table("2000", 50), run_id)
    replace_partition(ch_client, "2001", build_table("2001", 100), run_id)
    assert count_partition(ch_client, "2001") == 100
    assert count_partition(ch_client, "2000") == 50


def test_unknown_partition_rejected(ch_client: Client):
    run_id = str(uuid.uuid4())
    replace_partition(ch_client, "2000", build_table("2000", 50), run_id)
    table = pa.Table.from_pylist([{"partition_key": "2002", "row_id": 1, "value": 1}])
    with pytest.raises(UnknownPartitionError):
        replace_partition(ch_client, "2002", table, run_id)
    assert count_partition(ch_client, "2000") == 50


def test_concurrent_loads_keep_one_writer(settings: Settings):
    partition_key = "2001"
    barrier = threading.Barrier(2)

    for _ in range(20):
        r1 = str(uuid.uuid4())
        w1 = build_table(partition_key, 1000)
        c1 = chn.get_client(
            host=settings.clickhouse.host,
            port=settings.clickhouse.port,
            username=settings.clickhouse.user,
            password=str(settings.clickhouse.password),
            database=settings.clickhouse.db,
        )
        r2 = str(uuid.uuid4())
        w2 = build_table(partition_key, 500)
        c2 = chn.get_client(
            host=settings.clickhouse.host,
            port=settings.clickhouse.port,
            username=settings.clickhouse.user,
            password=str(settings.clickhouse.password),
            database=settings.clickhouse.db,
        )

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(
                concurr_replace_partition,
                c1,
                partition_key,
                w1,
                r1,
                barrier,
                0.2,
            )
            f2 = executor.submit(
                concurr_replace_partition,
                c2,
                partition_key,
                w2,
                r2,
                barrier,
                0.0,
            )
            assert f1.result(timeout=5) == 1000
            assert f2.result(timeout=5) == 500

        count = count_partition(c1, partition_key)
        assert count in (1000, 500)


def test_leftover_staging_table_does_not_block(ch_client: Client):
    run_id = str(uuid.uuid4())
    stg_name = gen_stg_name(run_id)
    ch_client.command(f"CREATE TABLE IF NOT EXISTS {stg_name} AS synthetic_round_trip")
    ch_client.command(
        f"INSERT INTO {stg_name} (partition_key, row_id, value) "
        "VALUES ('2000', 999, 999)"
    )

    assert replace_partition(ch_client, "2000", build_table("2000", 1), run_id) == 1
    assert count_partition(ch_client, "2000") == 1
