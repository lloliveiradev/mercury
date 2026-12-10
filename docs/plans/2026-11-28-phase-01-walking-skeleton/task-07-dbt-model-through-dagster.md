# Task 07: dbt model through Dagster

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `feat(pipelines): build the synthetic dbt model through dagster` (squashed into pull request #3)

## Files

create `dbt/dbt_project.yml`, `dbt/profiles.yml`, `dbt/models/sources.yml`, `dbt/models/synthetic_partition_counts.sql` and `.yml`, `dbt_assets.py`, `tests/unit/test_dbt.py`, `tests/integration/test_dbt_asset.py`; modify `Makefile`, `ci.yml` (the `unit` job now needs `.env` from `.env.example`). `definitions.py` does not change: task 8 decides where the dbt asset and job are loaded.

## Produces

dbt model `synthetic_partition_counts` (`partition_key`, `row_count`) with a `unique` test on `partition_key`; asset `dbt_assets_synthetic` in pool `dbt_build`; job `dbt_build_job`; resource `dbt`.

## Steps

- [x] `profiles.yml` takes every value from `env_var()` without defaults, HTTP port.
- [x] The source declares `meta.dagster.asset_key: ["synthetic_clickhouse"]` and takes its schema from `CLICKHOUSE_DB`, so that tests build against the test database.
- [x] `DbtProject.prepare_if_dev()` locally; every test target (`test-unit`, `test-integration`, `test`) runs `dbt parse` first, with `--env-file`. Confirm that `parse` needs no running ClickHouse.
- [x] Row counts: add `fetch_row_counts()` to the dbt event stream (it skips views, so materialize the model as a table) and confirm it works with ClickHouse.
- [x] Tests: `test_dbt_source_links_to_clickhouse_asset` (the model's parent key is `synthetic_clickhouse`) and `test_dbt_test_is_an_asset_check` in `tests/unit/test_dbt.py`, which need only the manifest; `test_model_counts_match_source` in `tests/integration/test_dbt_asset.py`.

## As built

- **Every test target runs** `dbt parse` **first, not only** `test-unit`**.** `@dbt_assets` reads `manifest.json` when `mercury.dbt_assets` is imported, and `prepare_if_dev()` parses only under `dagster dev`, never under pytest. Any test that imports the module therefore needs the manifest. With the parse only in `test-unit`, the `integration` CI job, which runs `make test` on a fresh checkout, failed at collection with `DagsterDbtManifestNotFoundError`. `test-unit`, `test-integration` and `test` now parse first.
- **The parse needs** `.env`**; the unit tests do not.** `profiles.yml` and `sources.yml` read `env_var()` without defaults, so the parse step runs with `--env-file`, and the `unit` CI job copies `.env.example`. pytest in `test-unit` still runs without `--env-file`, so a unit test that silently depends on the environment still fails. `make test-unit` with no `.env` present, a check task 3 asked for, now stops at the parse step; that is expected.
- **The tests are split by what they need.** `tests/unit/test_dbt.py` holds `test_dbt_source_links_to_clickhouse_asset` and `test_dbt_test_is_an_asset_check`, which need only the manifest. `tests/integration/test_dbt_asset.py` holds `test_model_counts_match_source`, which also asserts that the dbt `unique` check passed and that the model's materialization carries an `int` `dagster/row_count`. That assertion holds the "confirm it works with ClickHouse" item above in place.
- **The test points dbt at the test database through the environment.** `test_model_counts_match_source` sets `CLICKHOUSE_DB` to the test database with `monkeypatch`. The manifest was parsed against the development database, but `dbt build` parses again and re-reads `env_var()`, so the profile and the source both resolve to the test database at run time.
- `definitions.py` **is unchanged.** `dbt_assets_synthetic`, `dbt_build_job` and the `dbt` resource stay out of it, for the same reason as `round_trip_job` (task 6, "As built"): the model reads only synthetic data. Task 8 decides where they are loaded.
- `dbt_build_job` **selects the asset directly,** `selection=[dbt_assets_synthetic]`. The first version filtered on `tag:synthetic_partition_counts`, a tag no model declares, so the job resolved to zero assets; it was found in review, not by a test, because this task asked for none. Task 8 owns the test that resolves the job.
- `row_count` **is** `toInt64(count(row_id))`**.** ClickHouse `count()` returns `UInt64`, which breaks the signed 64-bit decision above.
- **dbt telemetry is off:** `flags.send_anonymous_usage_stats: false` in `dbt_project.yml`, and `.user.yml` is ignored.
- `parse` **needs no ClickHouse:** it passed with `CLICKHOUSE_HOST` set to an unresolvable name.
- **Dagster went from 1.13.31 to 1.13.32 and the integrations from 0.29.31 to 0.29.32,** a patch bump made to clear a deprecation warning from a dependency of the previous release. It dropped `gitpython`, `gitdb`, `smmap` and `sqlglotrs` from the lock. `dbt-core` and `dbt-clickhouse` did not change. One `DeprecationWarning` remains, `AssetExecutionContext.op is deprecated`, raised inside `dagster_dbt/asset_utils.py`, not by Mercury code. 0.29.32 was the latest release on 2026-12-08, so no pinned version fixes it. It is not filtered; check again at the next bump.
