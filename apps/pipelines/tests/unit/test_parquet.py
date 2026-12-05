import importlib
import os
from unittest.mock import patch

import pytest
from mercury.skeleton.parquet import (
    PARTITIONS,
    SCHEMA,
    UnknownPartitionError,
    build_table,
    object_key,
)


def test_build_table_is_deterministic():
    fst = build_table("2000", 100)
    snd = build_table("2000", 100)
    assert fst.equals(snd)


def test_zero_rows_keeps_schema():
    table = build_table("2000", 0)
    assert table.schema == SCHEMA


def test_object_key_is_stable_per_partition():
    for partition in PARTITIONS:
        key = object_key(partition)
        assert key == f"synthetic/round_trip/partition={partition}/data.parquet"


def test_build_table_rejects_unknown_partition():
    with pytest.raises(UnknownPartitionError):
        build_table("2020", 100)


def test_duplicate_works_only_with_two_or_more_rows():
    with pytest.raises(ValueError):
        build_table("2001", 1, duplicate_row_ids=True)


def test_duplicate_row_ids_keeps_row_count():
    table = build_table("2001", 100, duplicate_row_ids=True)
    assert table.num_rows == 100


def test_duplicate_row_ids_repeats_id_on_last_row():
    table = build_table("2001", 10, duplicate_row_ids=True)
    row_ids = table.column("row_id").to_pylist()
    assert row_ids[0] == row_ids[-1]


def test_duplicate_row_ids_differs_from_last_value():
    table = build_table("2000", 10, duplicate_row_ids=True)
    values = table.column("value").to_pylist()
    assert values[0] != values[-1]


def test_definitions_import_without_env():
    with patch.dict(os.environ, {}, clear=True):
        importlib.import_module("mercury.definitions")
