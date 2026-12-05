import threading
import time

import pyarrow as pa
from clickhouse_connect.driver.client import Client
from mercury.skeleton.parquet import PARTITIONS, UnknownPartitionError


def gen_stg_name(run_id: str) -> str:
    return f"synthetic_round_trip__stg_{run_id.replace('-', '')}"


def _create_and_clean_stg(client: Client, stg_name: str) -> None:
    client.command(f"CREATE TABLE IF NOT EXISTS {stg_name} AS synthetic_round_trip")
    client.command(f"TRUNCATE TABLE {stg_name}")


def _insert_arrow(client: Client, stg_name: str, table: pa.Table) -> None:
    client.insert_arrow(stg_name, table)


def _replace_or_drop_partition(
    client: Client, partition_key: str, stg_name: str, num_rows: int
) -> None:
    if num_rows > 0:
        client.command(f"""
            ALTER TABLE synthetic_round_trip 
            REPLACE PARTITION '{partition_key}'
            FROM {stg_name}
        """)
    else:
        client.command(f"""
            ALTER TABLE synthetic_round_trip
            DROP PARTITION '{partition_key}'
        """)


def _drop_stg(client: Client, stg_name: str) -> None:
    client.command(f"DROP TABLE IF EXISTS {stg_name}")


def replace_partition(
    client: Client,
    partition_key: str,
    table: pa.Table,
    run_id: str,
) -> int:
    if partition_key not in PARTITIONS:
        raise UnknownPartitionError(f"Unknown partition: {partition_key}")

    stg_name = gen_stg_name(run_id)

    try:
        _create_and_clean_stg(client, stg_name)
        _insert_arrow(client, stg_name, table)
        _replace_or_drop_partition(client, partition_key, stg_name, table.num_rows)
    finally:
        _drop_stg(client, stg_name)

    return table.num_rows


def concurr_replace_partition(
    client: Client,
    partition_key: str,
    table: pa.Table,
    run_id: str,
    barrier: threading.Barrier,
    delay: float = 0.0,
):
    if partition_key not in PARTITIONS:
        raise UnknownPartitionError(f"Unknown partition: {partition_key}")

    barrier.wait()
    stg_name = gen_stg_name(run_id)
    try:
        _create_and_clean_stg(client, stg_name)
        time.sleep(delay)
        _insert_arrow(client, stg_name, table)
        _replace_or_drop_partition(client, partition_key, stg_name, table.num_rows)
    finally:
        _drop_stg(client, stg_name)

    return table.num_rows


def count_partition(client: Client, partition_key: str) -> int:
    result = client.query(
        """
        SELECT COUNT(*) 
        FROM synthetic_round_trip 
        PREWHERE partition_key = %(partition_key)s
        """,
        parameters={"partition_key": partition_key},
    )
    return result.result_rows[0][0]
