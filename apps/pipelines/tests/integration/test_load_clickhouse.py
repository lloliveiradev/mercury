import uuid

import pyarrow as pa
import pytest
from clickhouse_connect.driver.client import Client
from mercury.skeleton.load_clickhouse import (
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
    first_count = count_partition(ch_client, partition_key)
    assert first_count == 100

    assert replace_partition(ch_client, partition_key, table, run_id) == 100
    second_count = count_partition(ch_client, partition_key)
    assert second_count == 100

    assert first_count == second_count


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


@pytest.mark.parametrize(("first_rows", "second_rows"), [(1000, 500), (500, 1000)])
def test_overlapping_loads_share_no_staging_state(
    ch_client: Client,
    monkeypatch: pytest.MonkeyPatch,
    first_rows: int,
    second_rows: int,
):
    """Run a second load between the first one's staging insert and its swap."""
    partition_key = "2001"
    insert_arrow = ch_client.insert_arrow
    counts_in_between = []

    def insert_then_overlap(*args, **kwargs):
        summary = insert_arrow(*args, **kwargs)
        monkeypatch.setattr(ch_client, "insert_arrow", insert_arrow)
        table = build_table(partition_key, second_rows)
        replace_partition(ch_client, partition_key, table, str(uuid.uuid4()))
        counts_in_between.append(count_partition(ch_client, partition_key))
        return summary

    monkeypatch.setattr(ch_client, "insert_arrow", insert_then_overlap)
    table = build_table(partition_key, first_rows)
    replace_partition(ch_client, partition_key, table, str(uuid.uuid4()))

    assert counts_in_between == [second_rows]
    assert count_partition(ch_client, partition_key) == first_rows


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
