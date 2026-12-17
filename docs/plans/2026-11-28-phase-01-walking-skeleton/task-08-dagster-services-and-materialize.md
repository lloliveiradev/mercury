# Task 08: Dagster services and materialize

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `feat(infra): run dagster in the local stack` (squashed into pull request #3)

## Files

create `apps/pipelines/Dockerfile`, `.dockerignore`, `infra/docker/dagster/dagster.yaml`, `infra/docker/dagster/workspace.yaml`, `apps/pipelines/src/mercury/skeleton/definitions.py`, `tests/unit/test_skeleton_location.py`, `tools/stack/materialize.py`; modify `compose.yaml`, `.env.example`, `apps/pipelines/pyproject.toml`, `tests/unit/test_package.py`, `tools/stack/create_bucket.py`, `Makefile`, `ci.yml`.

## Produces

services `dagster-code` (gRPC, port 4000, internal), `dagster-webserver` (published on `DAGSTER_WEBSERVER_PORT`), `dagster-daemon`, all from one image; the code location module `mercury.skeleton.definitions`; target `materialize`.

**Decisions, taken by the owner on 2026-12-08.** The Dagster instance and workspace files live in `infra/docker/dagster/`, next to the compose file that mounts them. Pools use `granularity: run`, so a second dbt build waits in the queue, the same evidence as the per-partition limit. One code location, the module `mercury.skeleton.definitions`. It merges the product definitions (the three store resources from `mercury.definitions`, not copied) with the four skeleton assets, `dbt_assets_synthetic`, `round_trip_job`, `dbt_build_job` and the `dbt` resource. `mercury.definitions` stays as it is, free of synthetic code. One location keeps one gRPC server, one service and no `repository_location_name` in `materialize.py`. The phase 02 spec decides whether this location stays as a smoke test (spec, "What the phase removes").

## Steps

- [x] Dependencies (`uuid_utils` is written `uuid-utils`, its distribution name, wherever a pin names it): add `dagster-webserver==1.13.32` and `dagster-postgres==0.29.32` to the pipelines runtime dependencies. The webserver needs the first; the Postgres storage in `dagster.yaml` needs the second, and neither is installed today. Add both to `PINNED` and `IMPORTS` in `test_package.py`, and to the version table.
- [x] `.env.example` gains `DAGSTER_WEBSERVER_PORT=23000`. An existing `.env` then fails the `bootstrap` check until the variable is added; that is the expected behaviour (pre-mortem).
- [x] Container view of the variables, deferred from task 2: each Dagster service gets the variables from `.env` and overrides `POSTGRES_HOST=postgres`, `POSTGRES_PORT=5432`, `CLICKHOUSE_HOST=clickhouse`, `CLICKHOUSE_PORT=8123`, `S3_ENDPOINT_URL=http://seaweedfs:8333`. Credentials keep `${VAR:?}`.
- [x] `.dockerignore` excludes `.env*` (keep `.env.example`), `data`, `.git`, `.venv`, `node_modules`, `tools/spikes`, `.agents`, `apps/web`, `apps/pipelines/dbt/target`, `apps/pipelines/dbt/logs`, `**/__pycache__`, `.pytest_cache`, `.ruff_cache`. Check it before the first build: the build context is the repository root, and a local `target/` holds a manifest parsed against the development database.
- [x] Image: `uv sync --frozen` for the pipelines package without dev dependencies; `dbt parse` at build with placeholder variables given inline to that step only. No asset key may depend on them: the model key comes from its name and the source key from `meta.dagster.asset_key`, so none does today.
- [x] `dagster.yaml`: Postgres storage from variables; `concurrency.runs.tag_concurrency_limits` with key `dagster/partition`, `value.applyLimitPerUniqueValue: true`, `limit: 1`; `concurrency.pools.default_limit: 1` and `concurrency.pools.granularity: run`, written explicitly because its default depends on other settings; `run_monitoring` with `enabled`, `max_runtime_seconds: 300`, `poll_interval_seconds: 30`, `free_slots_after_run_end_seconds`. Decide telemetry on or off and write it. The run coordinator needs no entry: the installed Dagster defaults to `QueuedRunCoordinator`.
- [x] The three processes start with `--log-format json` (spec item 7, "Logs are structured"). `dagster api grpc` and `dagster-daemon run` accept it; check `dagster-webserver` once it is installed.
- [x] Healthchecks: `dagster api grpc-health-check -p 4000`, `GET /server_info` with Python (the slim image has no `curl`), `dagster-daemon liveness-check`. Webserver and daemon wait for a healthy code location.
- [x] `test_skeleton_location.py` (unit): with every Mercury variable removed, as in `test_definitions_import_without_env`, import `mercury.skeleton.definitions`, resolve both jobs and assert their selected asset keys: the four skeleton assets for `round_trip_job`, `synthetic_partition_counts` alone for `dbt_build_job`. This is the job test tasks 6 and 7 lacked; the tag that selected nothing in task 7 would have failed it.
- [x] `materialize.py` uses `DagsterGraphQLClient`: submit `round_trip_job` once per partition with the tag `dagster/partition`, wait, then submit `dbt_build_job`; exit non-zero on any failed or canceled run, or on timeout. The timeout per run is `max_runtime_seconds` plus one poll interval, 330 s. Confirm on the first run that the tag alone sets the partition.
- [x] CI `integration` adds `make materialize` twice, and prints the service logs on failure. `max_runtime_seconds` applies to every run, in CI too; a slow runner that hits it fails the job instead of hanging.

## Verify on the running stack

- The instance page shows the limits and run monitoring.
- With a temporary sleep in a load (a synthetic run takes seconds, too short to see the queue), launch one partition twice from the UI: the second stays `QUEUED` until the first ends.
- Launch `dbt_build_job` twice together: the second stays `QUEUED` until the first ends, held by the `dbt_build` pool at run granularity. This is the spec's "two builds of the dbt model" race.
- With the sleep still in, `docker compose kill dagster-code` mid-run, start it again: the run ends as failed or canceled within about 330 s, no `dataset_runs` row exists for it, and the partition runs again. `DefaultRunLauncher` has no worker health check, so only the maximum runtime catches the dead worker: expect `CANCELING` and then `FAILURE`. Record the states you see. Remove the sleep.

## Evidence, recorded 2026-12-09

A temporary `time.sleep(120)` in
`synthetic_parquet` held each partition run long enough to see the queue. It was removed
afterwards. The three Dagster services were rebuilt from that source, and the code server no
longer contains the sleep. Every time below is UTC, on 2026-12-09.

Deployment, Configuration (read-only), Dagster 1.13.32. The page shows `QueuedRunCoordinator`,
`DefaultRunLauncher`, `run_monitoring` with `enabled: true`, `max_runtime_seconds: 300`,
`poll_interval_seconds: 30` and `free_slots_after_run_end_seconds: 300`, the tag limit
`dagster/partition` with `limit: 1` and `applyLimitPerUniqueValue: true`, and pools with
`default_limit: 1` and `granularity: run`. Deployment, Concurrency, Run tag concurrency shows the
same tag limit and max concurrent runs 10. The Pools tab says "No pool limits": no named pool
override is stored. The default still holds a second `dbt_build` run, recorded below.

One partition, launched twice from the UI (tag `dagster/from_ui`), partition `2001`:

| Run                                    | What was seen                                                                               | Start (UTC)   | End (UTC)     |
| -------------------------------------- | ------------------------------------------------------------------------------------------- | ------------- | ------------- |
| `b6154880-e306-4159-89ee-5686327b9c6b` | `STARTED`, then `SUCCESS`                                                                   | 03:17:03.567Z | 03:19:10.125Z |
| `04c5a405-0378-4c82-86c7-a7d541536b54` | `QUEUED` while the first was `STARTED`, then `STARTED` 5.3 s after that end, then `SUCCESS` | 03:19:15.397Z | 03:21:21.897Z |

Both runs have a `dataset_runs` row. The coordinator launched one run at 03:17:02Z and the next at
03:19:14Z. Between those times it only logged that it was checking tag concurrency limits.

`dbt_build_job`, launched twice from the UI:

| Run                                    | What was seen                                                | Start (UTC)   | End (UTC)     |
| -------------------------------------- | ------------------------------------------------------------ | ------------- | ------------- |
| `dbc29dda-08e1-4def-a4a2-433d87b5e61a` | `STARTED`, then `SUCCESS`                                    | 03:20:37.053Z | 03:20:44.413Z |
| `22add48e-ef1b-432a-b639-1587d1036860` | `QUEUED`, then `SUCCESS`; start is 2.6 s after the first end | 03:20:46.997Z | 03:20:53.822Z |

Daemon log at 03:20:40.388395Z: run `22add48e-ef1b-432a-b639-1587d1036860` is blocked by
global concurrency limits for pool `dbt_build`, granularity `run`, `slot_count` 1,
`in_progress_count` 1.

Worker killed mid-run. Partition `2000`, run `9bf6807d-3f80-4d95-9f68-62d35715d852`, submitted with
`launchRun` on the webserver. `RUN_START` at 03:21:37Z. `docker compose kill dagster-code` at
03:21:48Z, and the container was started again by 03:21:50Z. Polls at 03:21:59Z, 03:25:28Z and
03:26:07Z still read `STARTED`. At 03:26:39Z the run page shows `RUN_CANCELING` ("Canceling due to
exceeding maximum runtime of 300 seconds."), `RUN_CANCELING` ("Sending run termination request.")
and `RUN_FAILURE` ("This job is being forcibly marked as failed. The computational resources
created by the run may not have been fully cleaned up."). The runs query did not catch a lasting
`CANCELING` status: the three events are 88 ms apart, and the next poll read `FAILURE`. The end is
03:26:39.149Z, 301 s after the start. `dataset_runs` has no row for this run id. The same
partition, launched again as `a6dcdb2d-e828-4b2a-ad0c-1ba072bcea63`, finished `SUCCESS` (start
03:27:21.573Z, end 03:29:28.358Z) and wrote `dataset_runs` at 03:29:27.812Z.

## As built

- `tools/stack/create_bucket.py` **changed, though it was not in the file list.** `create_bucket()` returns an exit code: 0 when the bucket exists or was created, 1 when `head_bucket` fails with an error other than `404`, which it now logs with the traceback instead of raising. Logging is configured only under `__main__`, so importing the module no longer configures the root logger.
- **The dependency** `uuid_utils` **is written** `uuid-utils`**,** its normalized distribution name, as `uv.lock` lists it, in `pyproject.toml` and in `PINNED` in `test_package.py`. The import name stays `uuid_utils`.
