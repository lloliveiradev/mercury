import io

import dagster as dg
import pyarrow as pa
import pyarrow.parquet as pq

PARTITIONS: tuple[str, ...] = ("2000", "2001")
DATASET = "synthetic_round_trip"
PARTITIONS_DEF = dg.StaticPartitionsDefinition(list(PARTITIONS))
SCHEMA = pa.schema(
    [
        ("partition_key", pa.string()),
        ("row_id", pa.int64()),
        ("value", pa.int64()),
    ]
)


class UnknownPartitionError(Exception):
    pass


def build_table(
    partition_key: str, rows: int, *, duplicate_row_ids: bool = False
) -> pa.Table:
    if partition_key not in PARTITIONS:
        raise UnknownPartitionError(f"Unknown partition: {partition_key}")
    if duplicate_row_ids and rows < 2:
        raise ValueError("Duplicate row IDs requires at least 2 rows")

    records = []
    for row_id in range(rows):
        records.append(
            {
                "partition_key": partition_key,
                "row_id": (
                    range(rows)[0]
                    if duplicate_row_ids and rows >= 2 and row_id == rows - 1
                    else row_id
                ),
                "value": int(partition_key) * 1_000_000 + row_id,
            }
        )
    return pa.Table.from_pylist(records, schema=SCHEMA)


def object_key(partition_key: str) -> str:
    if partition_key not in PARTITIONS:
        raise UnknownPartitionError(f"Unknown partition: {partition_key}")
    return f"synthetic/round_trip/partition={partition_key}/data.parquet"


def write_table(s3, bucket: str, key: str, table: pa.Table) -> None:
    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="snappy")
    buffer.seek(0)
    s3.put_object(Bucket=bucket, Key=key, Body=buffer.getvalue())


def read_table(s3, bucket: str, key: str) -> pa.Table:
    response = s3.get_object(Bucket=bucket, Key=key)
    buffer = io.BytesIO(response["Body"].read())
    return pq.read_table(buffer)
