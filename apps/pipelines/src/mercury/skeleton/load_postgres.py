import threading
import time

import pyarrow as pa
from mercury.skeleton.parquet import PARTITIONS, UnknownPartitionError
from mercury.sql import load_sql
from sqlalchemy import Connection, Engine, text


def _lock_partition(conn: Connection, partition_key: str):
    conn.execute(
        text(load_sql("lock_partition")),
        {"partition_key": partition_key},
    )


def _delete_partition(conn: Connection, partition_key: str):
    conn.execute(
        text(load_sql("delete_partition")),
        {"partition_key": partition_key},
    )


def _copy_partition(conn: Connection, table: pa.Table):
    raw = conn.connection.driver_connection
    if raw is None:
        raise RuntimeError("Postgres driver connection is closed")

    columns = table.schema.names
    with raw.cursor() as cur:
        with cur.copy(load_sql("copy_partition")) as cp:
            for row in table.to_pylist():
                cp.write_row(tuple(row[c] for c in columns))


def replace_partition(conn: Connection, partition_key: str, table: pa.Table) -> int:
    if partition_key not in PARTITIONS:
        raise UnknownPartitionError(f"Unknown partition: {partition_key}")

    _lock_partition(conn, partition_key)
    _delete_partition(conn, partition_key)
    _copy_partition(conn, table)

    return table.num_rows


def concurr_replace_partition(
    engine: Engine,
    partition_key: str,
    table: pa.Table,
    barrier: threading.Barrier,
    delay: float = 0.0,
):
    if partition_key not in PARTITIONS:
        raise UnknownPartitionError(f"Unknown partition: {partition_key}")

    barrier.wait()
    with engine.begin() as conn:
        _lock_partition(conn, partition_key)
        time.sleep(delay)
        _delete_partition(conn, partition_key)
        _copy_partition(conn, table)

    return table.num_rows


def count_partition(conn: Connection, partition_key: str) -> int:
    result = conn.execute(
        text(load_sql("count_partition")), {"partition_key": partition_key}
    ).scalar()
    return result if result is not None else 0
