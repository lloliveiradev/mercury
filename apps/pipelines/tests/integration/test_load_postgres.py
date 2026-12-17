import threading
from concurrent.futures import ThreadPoolExecutor

import pyarrow as pa
import pytest
from mercury.skeleton import load_postgres
from mercury.skeleton.load_postgres import (
    concurr_replace_partition,
    count_partition,
    replace_partition,
)
from mercury.skeleton.parquet import UnknownPartitionError, build_table
from sqlalchemy import Connection, Engine, text
from sqlalchemy.orm import Session

pytestmark = pytest.mark.integration


def _rows(conn: Connection, partition_key: str) -> list[tuple[int, int]]:
    result = conn.execute(
        text(
            "SELECT row_id, value FROM synthetic_round_trip "
            "WHERE partition_key = :partition_key ORDER BY row_id"
        ),
        {"partition_key": partition_key},
    )
    return [(row.row_id, row.value) for row in result]


def test_replace_twice_keeps_count(pg_session: Session):
    conn = pg_session.connection()
    partition_key = "2000"
    table = build_table(partition_key, 100)

    assert replace_partition(conn, partition_key, table) == 100
    fst_count = count_partition(conn, partition_key)
    assert fst_count == 100

    assert replace_partition(conn, partition_key, table) == 100
    snd_count = count_partition(conn, partition_key)
    assert snd_count == 100

    assert fst_count == snd_count


def test_fewer_rows_leaves_only_new_rows(pg_session: Session):
    conn = pg_session.connection()
    partition_key = "2000"

    replace_partition(conn, partition_key, build_table(partition_key, 100))
    assert count_partition(conn, partition_key) == 100

    replace_partition(conn, partition_key, build_table(partition_key, 50))
    assert count_partition(conn, partition_key) == 50


def test_zero_rows_empties_partition(pg_session: Session):
    conn = pg_session.connection()
    partition_key = "2000"

    replace_partition(conn, partition_key, build_table(partition_key, 50))
    assert count_partition(conn, partition_key) == 50

    replace_partition(conn, partition_key, build_table(partition_key, 0))
    assert count_partition(conn, partition_key) == 0


def test_other_partition_untouched(pg_session: Session):
    conn = pg_session.connection()

    replace_partition(conn, "2000", build_table("2000", 50))
    replace_partition(conn, "2001", build_table("2001", 100))

    assert count_partition(conn, "2001") == 100
    assert count_partition(conn, "2000") == 50


def test_unknown_partition_rejected(pg_session: Session):
    conn = pg_session.connection()

    replace_partition(conn, "2000", build_table("2000", 50))
    unkown = "2002"
    table = pa.Table.from_pylist([{"partition_key": unkown, "row_id": 1, "value": 1}])
    with pytest.raises(UnknownPartitionError):
        replace_partition(conn, unkown, table)

    assert count_partition(conn, "2000") == 50


def test_columns_are_loaded_by_name(pg_session: Session):
    conn = pg_session.connection()
    table = build_table("2000", 3).select(["value", "row_id", "partition_key"])

    replace_partition(conn, "2000", table)

    assert _rows(conn, "2000") == [
        (0, 2_000_000_000),
        (1, 2_000_000_001),
        (2, 2_000_000_002),
    ]


def test_every_row_survives_several_batches(
    pg_session: Session, monkeypatch: pytest.MonkeyPatch
):
    conn = pg_session.connection()
    monkeypatch.setattr(load_postgres, "COPY_BATCH_ROWS", 7)

    replace_partition(conn, "2000", build_table("2000", 100))

    assert _rows(conn, "2000") == [(i, 2_000_000_000 + i) for i in range(100)]


def test_concurrent_loads_keep_one_writer(pg_engine: Engine):
    partition_key = "2001"
    barrier = threading.Barrier(2)

    results = []
    for _ in range(20):
        w1 = build_table(partition_key, 1000)
        w2 = build_table(partition_key, 500)

        with ThreadPoolExecutor(max_workers=2) as executor:
            f1 = executor.submit(
                concurr_replace_partition,
                pg_engine,
                partition_key,
                w1,
                barrier,
                0.2,
            )
            f2 = executor.submit(
                concurr_replace_partition,
                pg_engine,
                partition_key,
                w2,
                barrier,
                0.0,
            )
            assert f1.result(timeout=5) == 1000
            assert f2.result(timeout=5) == 500

        with pg_engine.connect() as conn:
            count = count_partition(conn, partition_key)
            results.append(count)
        assert count in (1000, 500)

    assert set(results) == {1000, 500}
