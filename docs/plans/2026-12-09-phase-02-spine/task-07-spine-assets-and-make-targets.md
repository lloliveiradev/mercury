# Task 07: Spine assets and make targets

- **Phase:** [02, spine](README.md)
- **Status:** todo
- **Depends on:** tasks 03 to 06
- **Commit:** `feat(pipelines): orchestrate the spine in dagster`

Spec items 5, 6 and 8, and the Make targets. Retrieval, staging and each dimension are separate assets in the served code location, next to the skeleton.

## Files

- Create: `apps/pipelines/src/mercury/spine/assets.py`, `spine/definitions.py`, `apps/pipelines/src/mercury/code_location.py`
- Modify: `apps/pipelines/src/mercury/definitions.py` (resources built once, plus `http`), `apps/pipelines/Dockerfile` (`CMD … -m mercury.code_location`)
- Create: `tools/stack/dagster_runs.py`, `tools/stack/spine.py`. Modify: `tools/stack/materialize.py` (use `dagster_runs`)
- Modify: `Makefile` (`spine`, `spine-rebuild`)
- Create: `apps/pipelines/tests/unit/test_code_location.py`, `tests/integration/test_spine_assets.py`

## Produces

| Asset                     | Deps                                                        | Writes                              | Checks (blocking unless noted)                                                                                          |
| ------------------------- | ----------------------------------------------------------- | ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `ibge_localities_raw`     | none                                                        | raw object, `source_retrievals` row | `raw_in_manifest` (not blocking): the latest checksum is listed in the manifest's retrievals                            |
| `ibge_mesh_raw`           | none                                                        | same                                | same                                                                                                                    |
| `ibge_localities_staging` | `ibge_localities_raw`                                       | staging Parquet                     | `contract`: `localities_violations` is empty                                                                            |
| `ibge_mesh_staging`       | `ibge_mesh_raw`, `ibge_localities_staging`                  | staging Parquet                     | `codes_match_list`: `CodeReport.codes_match`; metadata `operational_areas`, `name_differences` (count and the first 20) |
| `dim_state`               | `ibge_localities_staging`                                   | `dim_state`                         | none; 27 rows reported as `dagster/row_count`                                                                           |
| `dim_municipality`        | `ibge_localities_staging`, `ibge_mesh_staging`, `dim_state` | `dim_municipality`                  | `boundaries_valid`, `state_matches_code`                                                                                |
| `dim_time`                | none                                                        | `dim_time`                          | `hours_complete`                                                                                                        |

- Every asset is in the pool `spine` and records `dagster/row_count`.
- The raw assets also record `source`, `vintage`, `retrieved_on`, `sha256`, `object_key`, `unchanged` and `drift`.
- Staging assets read the raw object of `latest_retrieval`, and fail with "no retrieval recorded for `<source>`" when there is none.

Jobs, both with the tag `dagster/max_runtime: "1800"`:

- `spine_job`: all seven assets.
- `spine_rebuild_job`: every asset except the two raw ones.

```python
# tools/stack/dagster_runs.py: moved from materialize.py, behaviour unchanged
def client() -> DagsterGraphQLClient: ...
def submit_and_wait(client: DagsterGraphQLClient, job_name: str, tags: dict[str, str] | None = None,
                    timeout_seconds: float = ...) -> str: ...   # returns the run id; raises RunFailed
```

`make spine` runs `python -m tools.stack.spine`, and `make spine-rebuild` runs `python -m tools.stack.spine --rebuild`. Each fails, with a non-zero exit, when the run fails.

## Steps

- [ ] Move the resource construction in `mercury/definitions.py` to module level (`RESOURCES`), add `"http": HttpFetcher()`, and keep `defs()` returning `Definitions(resources=RESOURCES)` (README, decision 11).
- [ ] Write `test_code_location.py`; run it and see it fail.
- [ ] Write the assets with the checks in the table above. Use `context.log` for every message. Import from `mercury.spine` and `mercury.sources` only.
- [ ] Write `spine/definitions.py` and `code_location.py`. The latter is `Definitions.merge(skeleton defs(), spine defs())`. Switch the Dockerfile `CMD` to `-m mercury.code_location`.
- [ ] Write the integration tests: in process, with `dg.materialize`, the test resources, and `LocalFileFetcher` pointing at synthetic files written to `tmp_path`.
- [ ] Extract `tools/stack/dagster_runs.py` from `materialize.py`, and check that `make materialize` still passes. Then write `spine.py`. Its timeout is the job's `dagster/max_runtime` plus one daemon poll: 1,830 s.
- [ ] Add the Make targets, each with a `## comment`, under "Pipelines".
- [ ] Run `make up`, which rebuilds the image. Then run `make spine-rebuild` on an empty raw zone: it fails with the "no retrieval recorded" message. Then run `make materialize`: the skeleton still passes through the new served module.

## Tests

Unit (`test_code_location.py`, empty environment):

- [ ] `test_code_location_imports_without_env`.
- [ ] `test_spine_and_skeleton_jobs_resolve`: `spine_job`, `spine_rebuild_job`, `round_trip_job` and `dbt_build_job` all resolve from `mercury.code_location.defs`.
- [ ] `test_rebuild_job_has_no_raw_assets_and_needs_no_http`: the executable asset keys of `spine_rebuild_job` exclude both raw assets, and `http` is not in the required resource keys of its assets.
- [ ] `test_spine_jobs_carry_max_runtime_tag` and `test_spine_assets_are_in_pool_spine`.

Integration (`test_spine_assets.py`):

- [ ] `test_full_chain_from_synthetic_files`: `spine_job` succeeds; `dim_municipality` has the list's count; `dim_state` has its count; `dim_time` has 35,112 rows. The time dimension runs here too: it is fast.
- [ ] `test_second_run_is_unchanged`: the raw metadata says `unchanged: true`, and the dimension rows are equal.
- [ ] `test_changed_file_reports_drift_and_rebuilds`: swap in a list with one municipality fewer. `drift: true`, and the dimension loses that code.
- [ ] `test_rebuild_job_without_http_resource`: with no `http` resource bound, `spine_rebuild_job` succeeds from stored raw.
- [ ] `test_contract_failure_blocks_dimensions`: a list with a duplicate code. The `contract` check fails, `dim_municipality` is not materialized, and the previous rows remain.
- [ ] `test_code_mismatch_blocks_municipality`: a mesh with an undeclared extra code. `codes_match_list` fails, and `dim_municipality` is not materialized.
- [ ] `test_staging_without_retrieval_fails_with_message`.
- [ ] `test_skeleton_and_spine_tables_are_apart`: after both run, `synthetic_round_trip` and the `dim_*` tables hold only their own rows.

## Verify

```bash
make lint typecheck test
make up
make materialize           # the skeleton through mercury.code_location
make spine-rebuild         # fails: no retrieval recorded (raw zone still empty)
```

Concurrency through the stack: submit `spine_rebuild_job` twice from the web UI. The second waits in the queue for the pool `spine` until the first ends.

## Evidence

## As built
