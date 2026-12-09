import importlib
import os
from unittest.mock import patch

import dagster as dg


def test_skeleton_definition_import_without_env():
    with patch.dict(os.environ, {}, clear=True):
        importlib.import_module("mercury.skeleton.definitions")


def test_round_trip_job_resolves():
    with patch.dict(os.environ, {}, clear=True):
        from mercury.skeleton.definitions import defs

        definitions = dg.Definitions.merge(defs())
        job = definitions.resolve_job_def("round_trip_job")
        assert job.asset_layer.executable_asset_keys == {
            dg.AssetKey(["synthetic_parquet"]),
            dg.AssetKey(["synthetic_postgres"]),
            dg.AssetKey(["synthetic_clickhouse"]),
            dg.AssetKey(["synthetic_load_record"]),
        }


def test_dbt_build_job_resolves():
    with patch.dict(os.environ, {}, clear=True):
        from mercury.skeleton.definitions import defs

        definitions = dg.Definitions.merge(defs())
        job = definitions.resolve_job_def("dbt_build_job")
        assert job.asset_layer.executable_asset_keys == {
            dg.AssetKey(["synthetic_partition_counts"]),
        }
