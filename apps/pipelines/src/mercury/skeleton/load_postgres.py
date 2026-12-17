import pyarrow as pa
from mercury.skeleton.parquet import PARTITIONS, SCHEMA, UnknownPartitionError
from mercury.sql import load_sql
from pyarrow import csv
from sqlalchemy import Connection, text

COPY_BATCH_ROWS = 10_000


def _lock_partition(conn: Connection, partition_key: str) -> None:
    conn.execute(
        text(load_sql("lock_partition")),
        {"partition_key": partition_key},
    )


def _delete_partition(conn: Connection, partition_key: str) -> None:
    conn.execute(
        text(load_sql("delete_partition")),
        {"partition_key": partition_key},
    )


def _copy_partition(conn: Connection, table: pa.Table) -> None:
    raw = conn.connection.driver_connection
    if raw is None:
        raise RuntimeError("Postgres driver connection is closed")

    # Selecting by name keeps the values aligned with the COPY column list.
    batches = table.select(SCHEMA.names).to_batches(max_chunksize=COPY_BATCH_ROWS)
    options = csv.WriteOptions(include_header=False)
    with raw.cursor() as cur:
        with cur.copy(load_sql("copy_partition")) as cp:
            for batch in batches:
                buffer = pa.BufferOutputStream()
                csv.write_csv(batch, buffer, options)
                cp.write(buffer.getvalue().to_pybytes())


def replace_partition(conn: Connection, partition_key: str, table: pa.Table) -> int:
    if partition_key not in PARTITIONS:
        raise UnknownPartitionError(f"Unknown partition: {partition_key}")

    _lock_partition(conn, partition_key)
    _delete_partition(conn, partition_key)
    _copy_partition(conn, table)

    return table.num_rows


def count_partition(conn: Connection, partition_key: str) -> int:
    result = conn.execute(
        text(load_sql("count_partition")), {"partition_key": partition_key}
    ).scalar()
    return result if result is not None else 0
