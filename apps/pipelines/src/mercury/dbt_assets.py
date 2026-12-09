from pathlib import Path

import dagster as dg
from dagster_dbt import (
    DbtCliResource,
    DbtProject,
    dbt_assets,
)

dbt_project = DbtProject(
    project_dir=Path(__file__).joinpath("..", "..", "..", "dbt").resolve(),
)

dbt_project.prepare_if_dev()


@dbt_assets(
    manifest=dbt_project.manifest_path,
    pool="dbt_build",
)
def dbt_assets_synthetic(context: dg.AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream().fetch_row_counts()


dbt_build_job = dg.define_asset_job(
    "dbt_build_job",
    selection=[dbt_assets_synthetic],
)

dbt_resource = DbtCliResource(project_dir=dbt_project)
