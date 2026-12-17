import time
from concurrent.futures import Future, ThreadPoolExecutor

import pyarrow as pa
import pytest
from mercury.skeleton import load_postgres
from mercury.skeleton.load_postgres import count_partition, replace_partition
from mercury.skeleton.parquet import UnknownPartitionError, build_table
from sqlalchemy import Connection, Engine, text
from sqlalchemy.orm import Session

pytestmark = pytest.mark.integration

LOCK_TIMEOUT_S = 10


def _rows(conn: Connection, partition_key: str) -> list[tuple[int, int]]:
    result = conn.execute(
        text(
            "SELECT row_id, value FROM synthetic_round_trip "
            "WHERE partition_key = :partition_key ORDER BY row_id"
        ),
        {"partition_key": partition_key},
    )
    return [(row.row_id, row.value) for row in result]


def _replace_and_commit(conn: Connection, partition_key: str, table: pa.Table) -> int:
    with conn.begin():
        return replace_partition(conn, partition_key, table)


def _wait_for_advisory_lock(engine: Engine, pid: int, writer: Future[int]) -> None:
    query = text(
        "SELECT count(*) FROM pg_locks "
        "WHERE pid = :pid AND locktype = 'advisory' AND NOT granted"
    )
    deadline = time.monotonic() + LOCK_TIMEOUT_S
    with engine.connect() as conn:
        while time.monotonic() < deadline:
            if conn.execute(query, {"pid": pid}).scalar_one():
                return
            if writer.done():
                writer.result()
                pytest.fail("second writer finished without waiting for the first")
            time.sleep(0.01)
    pytest.fail("second writer never waited for the partition lock")


def test_replace_twice_keeps_count(pg_session: Session):
    conn = pg_session.connection()
    partition_key = "2000"
    table = build_table(partition_key, 100)

    assert replace_partition(conn, partition_key, table) == 100
    first_count = count_partition(conn, partition_key)
    assert first_count == 100

    assert replace_partition(conn, partition_key, table) == 100
    second_count = count_partition(conn, partition_key)
    assert second_count == 100

    assert first_count == second_count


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
    unknown = "2002"
    table = pa.Table.from_pylist([{"partition_key": unknown, "row_id": 1, "value": 1}])
    with pytest.raises(UnknownPartitionError):
        replace_partition(conn, unknown, table)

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


@pytest.mark.parametrize(("first_rows", "second_rows"), [(1000, 500), (500, 1000)])
def test_concurrent_load_waits_for_the_first_writer(
    pg_engine: Engine, first_rows: int, second_rows: int
):
    partition_key = "2001"
    first_table = build_table(partition_key, first_rows)
    second_table = build_table(partition_key, second_rows)

    # The executor exits first, so no connection closes under a running thread.
    with (
        pg_engine.connect() as first,
        pg_engine.connect() as second,
        ThreadPoolExecutor(max_workers=1) as executor,
    ):
        second_pid = second.execute(text("SELECT pg_backend_pid()")).scalar_one()
        second.commit()

        with first.begin():
            replace_partition(first, partition_key, first_table)
            writer = executor.submit(
                _replace_and_commit, second, partition_key, second_table
            )
            _wait_for_advisory_lock(pg_engine, second_pid, writer)

        assert writer.result(timeout=LOCK_TIMEOUT_S) == second_rows

    with pg_engine.connect() as conn:
        assert count_partition(conn, partition_key) == second_rows
