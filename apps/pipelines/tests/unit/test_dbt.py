import dagster as dg
from mercury.dbt_assets import dbt_assets_synthetic


def test_dbt_source_links_to_clickhouse_asset():
    assert (
        dg.AssetKey(["synthetic_clickhouse"])
        in dbt_assets_synthetic.asset_deps[dg.AssetKey(["synthetic_partition_counts"])]
    )


def test_dbt_test_is_an_asset_check():
    assert (
        dg.AssetCheckKey(
            name="unique_synthetic_partition_counts_partition_key",
            asset_key=dg.AssetKey(["synthetic_partition_counts"]),
        )
        in dbt_assets_synthetic.check_keys
    )
