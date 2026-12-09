import pytest
from mercury.skeleton.record import COUNT_KEYS, CountMismatchError, ensure_counts_agree


def test_counts_agree_returns_count():
    counts = {"parquet": 10, "postgres": 10, "clickhouse": 10}
    assert ensure_counts_agree(counts) == 10


def test_counts_disagree_raises():
    counts = {"parquet": 10, "postgres": 10, "clickhouse": 11}
    with pytest.raises(CountMismatchError) as e:
        ensure_counts_agree(counts)
    assert all(k in str(e.value) for k in COUNT_KEYS)


def test_missing_store_raises():
    counts = {"parquet": 10, "postgres": 10}
    with pytest.raises(CountMismatchError) as e:
        ensure_counts_agree(counts)
    assert str(e.value) == "Count key clickhouse not found in counts"


def test_zero_everywhere_agrees():
    counts = {"parquet": 0, "postgres": 0, "clickhouse": 0}
    assert ensure_counts_agree(counts) == 0
