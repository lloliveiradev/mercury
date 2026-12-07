from collections.abc import Mapping

from mercury.db.models import DatasetRun
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection


class CountMismatchError(Exception):
    pass


COUNT_KEYS = ("parquet", "postgres", "clickhouse")


def ensure_counts_agree(counts: Mapping[str, int]) -> int:
    for key in COUNT_KEYS:
        if key not in counts:
            raise CountMismatchError(f"Count key {key} not found in counts")
    for key in counts.keys():
        if key not in COUNT_KEYS:
            raise CountMismatchError(f"Count key {key} not recognized")

    pqt = counts["parquet"]
    pg = counts["postgres"]
    ch = counts["clickhouse"]
    if pqt != pg or pqt != ch or pg != ch:
        raise CountMismatchError(
            f"Counts do not agree: parquet={pqt}, postgres={pg}, clickhouse={ch}"
        )

    return pqt


def record_load(
    conn: Connection,
    dataset: str,
    partition_key: str,
    run_id: str,
    row_count: int,
) -> None:
    conn.execute(
        insert(DatasetRun)
        .values(
            [
                {
                    "dataset": dataset,
                    "partition_key": partition_key,
                    "run_id": run_id,
                    "row_count": row_count,
                }
            ]
        )
        .on_conflict_do_update(
            index_elements=[
                DatasetRun.dataset,
                DatasetRun.partition_key,
                DatasetRun.run_id,
            ],
            set_={
                DatasetRun.row_count: row_count,
                DatasetRun.completed_at: func.now(),
            },
        )
    )
