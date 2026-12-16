# Phase 02: Spine, IBGE dimensions, implementation plan

This folder is the plan: this file holds what every task shares, and each task has its own file, listed in [Tasks](#tasks).

- **Spec:** [`phase-02-spine.md`](../../specs/phase-02-spine.md). Read both; when they disagree, the spec wins and this plan is fixed.
- **Executor:** the owner, by hand. Review is requested per task or per group of tasks.
- **Branch:** `phase/02-spine`, one pull request for the phase.

## Goal and approach

The IBGE municipality list and the 2025 municipal mesh land in the raw zone as received, are typed and checked in staging, and become the state, municipality and time dimensions in Postgres with PostGIS.

The order follows the data: terms and the reader first (task 0), because a condition that forbids the use stops the phase before any code exists. Then the CI cache (task 1), so every later push is cheaper. Then manifest, raw, staging, dimensions and orchestration, each a plain Python function with its own tests before Dagster wires it, as in phase 01. The real retrieval runs once, at the end (task 8).

Geometry work stays in one place: PostGIS validates, converts to multipolygon and computes the interior point. Python only reads the shapefile and moves WKB bytes. That keeps one geometry engine and one new dependency.

## Global constraints

- Everything in the repository is English. Commits follow Conventional Commits.
- No real data in git, not even a sample. Fixtures are synthetic and built by code. No test downloads from IBGE.
- Product code takes URLs from the manifest, never from literals. Product code imports nothing from `tools/spikes` or from `mercury.skeleton`.
- A new dependency needs an ADR (task 0). Nothing else is added: no `shapely`, `geopandas`, `geoalchemy2`, `requests` or YAML library in product code.
- Every timestamp is UTC and written as such; SQL never relies on the session time zone.
- Every Makefile target has a `## comment`. Tests first for pure logic.

## Versions

Checked on 2026-12-09 against PyPI and the GitHub releases API. Everything pinned in phase 01 stays as its [versions table](../2026-11-28-phase-01-walking-skeleton/README.md#versions) records. Check again before pinning.

| Item                         | Version             | Note                                                                                            |
| ---------------------------- | ------------------- | ----------------------------------------------------------------------------------------------- |
| `pyogrio`                    | 0.13.0              | MIT; wheels `cp311-abi3` for macOS arm64 and x86_64, manylinux aarch64 and x86_64; bundles GDAL |
| `numpy`                      | as resolved by `uv` | Pulled by `pyogrio`; not imported by product code                                               |
| `docker/setup-buildx-action` | v4.4.1              | Released 2026-09-16                                                                             |
| `docker/bake-action`         | v7.5.0              | Released 2026-10-14                                                                             |

The GDAL version inside the `pyogrio` wheel is recorded in task 0 (`pyogrio.__gdal_version_string__`).

## Decisions this plan makes

Change any of them before starting the task that uses it.

1. **Shapefile reader: `pyogrio`** (ADR-0013, task 0). `pyogrio.read_arrow` reads the zip straight to an Arrow table with the geometry as WKB. No `shapely` or `geopandas`: validity, `ST_Multi` and `ST_PointOnSurface` run in PostGIS. Tests build WKB with a small helper.
2. **Manifests are TOML** in `apps/pipelines/src/mercury/sources/manifests/`, read with the standard library `tomllib` through `importlib.resources`, as `mercury.sql` reads its SQL. The static part (URL, terms, vintage, expected CRS and encoding, operational areas) is written by hand. The `[[retrievals]]` list (date, file, SHA-256) is appended by hand after a real retrieval (task 8). At run time the system of record is the `source_retrievals` table. A check reports any raw object whose checksum the manifest does not list.
3. **HTTP: standard library `urllib.request`.** Three attempts with 2 s and 4 s waits, a 60 s timeout per read, and the User-Agent `mercury-pipelines`. A failure names the URL and the status. Downloads stream to a temporary file and hash while streaming. The whole file is never held in memory.
4. **Raw key:** `raw/ibge/<source>/<vintage>/<YYYY-MM-DD>-<sha256[:12]>/<file name as received>`. The checksum in the key means a republished file never overwrites the old one, even on the same day. The object is uploaded only after the download is complete and its size matches `Content-Length`. The `source_retrievals` row is written only after the upload succeeds.
5. **An unchanged retrieval writes nothing:** no object and no row. The materialization still reports `unchanged: true`, the checksum and the key of the matching object.
6. **Staging key:** `staging/ibge/<source>/<vintage>/<raw sha256[:12]>.parquet`, derived from the raw object it was built from. It is rewritten on rebuild with the same content. The CRS goes in the Parquet schema metadata as `mercury.crs`.
7. **Code types:** the municipality code is `int32` in Arrow and `INTEGER` in Postgres. The state and region codes are `int16` and `SMALLINT`. The mesh stores codes as text: they are converted once, in staging.
8. **Dimension replacement:** each build takes `pg_advisory_xact_lock(hashtext('<table>'))` and rebuilds in one transaction.
   - `dim_municipality` and `dim_time`: `DELETE`, then `INSERT … SELECT` from a temporary table filled with `COPY`.
   - `dim_state` is referenced by a foreign key, so it is upserted, and the states not in the new set are deleted.
   - No `TRUNCATE`: it takes an `ACCESS EXCLUSIVE` lock that blocks readers.
9. **Geometry guard in the transaction:** before commit, `build_municipality_dimension` counts the rows that are invalid, empty, not SRID 4674, or whose interior point is not inside the boundary. If any exist, it raises `DimensionValidationError` with the codes, and the transaction rolls back. The blocking asset checks query again after commit and report what the dimension holds.
10. **Geometry column type:** a small `sqlalchemy.types.UserDefinedType` named `Geometry(geometry_type, srid)` in `mercury/db/models.py`, so Alembic owns the DDL without `geoalchemy2`.
11. **Code location:** a new module, `mercury.code_location`, merges `mercury.skeleton.definitions` and `mercury.spine.definitions`, and the image serves it.
    - `mercury.definitions` builds its resources once, at module level. `Definitions.merge` compares resources by identity (`dagster/_core/definitions/definitions_class.py`, read on 2026-12-09), so two calls that each build new resources would conflict.
12. **Retrieval resource:** `HttpFetcher` (a `ConfigurableResource` with `fetch(url, dest) -> FetchResult`) under the key `http`. Tests replace it with `LocalFileFetcher(root)`. The rebuild job does not require it, which proves the rebuild needs no network.
13. **Concurrency:** every spine asset is in the pool `spine`. The instance has `pools.default_limit: 1` and `granularity: run`, so two spine runs never overlap. The advisory lock is the backstop for in-process runs, which bypass the pools.
14. **Run time:** both spine jobs carry the tag `dagster/max_runtime: 1800`. The instance limit of 300 s stays for the skeleton. The tag is read in `dagster/_daemon/monitoring/run_monitoring.py` (1.13.32).
15. **Time range:** `TIME_START = 2021-12-31T00:00Z` and `TIME_END = 2026-01-01T23:00Z`, both inclusive. That is 1,463 days × 24 = **35,112 hours**, built with `generate_series` and explicit `AT TIME ZONE 'UTC'`.
16. **Operational areas** are declared in the mesh manifest: `operational_areas = [4300001, 4300002]`. A mesh code that is neither in the list nor declared fails the blocking check.
17. **CRS:** the mesh manifest declares `crs = "EPSG:4674"`, and the reader compares it with what `pyogrio` reports for the `.prj`. The `.prj` is ESRI WKT with no authority code (`GCS_SIRGAS_2000`), so task 5 first records what `pyogrio` reports for the real file. If GDAL does not identify it as EPSG:4674, the manifest records the reported string as `crs_as_read`, and the reader compares against that.
18. **Make:** `make spine` retrieves and builds. `make spine-rebuild` builds from stored raw and needs no network. Both submit through GraphQL like `make materialize`; the shared client code moves to `tools/stack/dagster_runs.py`.
19. **Regions:** the immediate and intermediate regions come from the list's `regiao-imediata`. The columns are nullable, because the contract requires only the state and the region. The state comes from the code prefix, and its attributes come from `regiao-imediata`, or from `microrregiao` when that path is null.

## Layout after the phase

```text
apps/pipelines/src/mercury/
  code_location.py               served by the image: skeleton + spine
  definitions.py                 resources built once (changed)
  resources.py                   + HttpFetcher
  db/models.py                   + Geometry type, SourceRetrieval, dim_state, dim_municipality, dim_time
  db/migrations/versions/0003_source_retrievals.py  0004_dimensions.py
  sources/
    manifest.py                  SourceManifest, load_manifest
    manifests/ibge_localities.toml  ibge_municipal_mesh.toml
    fetch.py                     download with retries, FetchResult
    raw.py                       raw_key, land_raw, latest_retrieval
  spine/
    localities.py                parse_localities, localities_violations
    mesh.py                      read_mesh, mesh_code_report
    staging.py                   staging_key, write_parquet, read_parquet
    dimensions.py                build_state_dimension, build_municipality_dimension, build_time_dimension
    checks.py                    SQL of the post-commit checks
    assets.py  definitions.py
  sql/spine/*.sql
apps/pipelines/tests/fixtures/ibge.py   synthetic list, mesh zip and WKB builders
tools/stack/dagster_runs.py  spine.py
docs/adr/0013-pyogrio-shapefile-reader.md
```

## Pre-mortem

### State transitions and repeats

| Transition                                     | Expected                                                                    | Proven in |
| ---------------------------------------------- | --------------------------------------------------------------------------- | --------- |
| Retrieval with unchanged files                 | No object, no row; metadata `unchanged: true`                               | 3, 8      |
| Retrieval after IBGE republished a file        | New dated object next to the old one; metadata `drift: true`; old untouched | 3         |
| Two retrievals on one day with different bytes | Two keys, differing by checksum                                             | 3         |
| Dimension rebuilt twice from the same raw      | Same rows; second build changes nothing                                     | 6, 8      |
| Rebuild with one municipality fewer            | Exactly the new set; the removed code is gone                               | 6         |
| Rebuild with the network off                   | Same result; the rebuild job has no `http` resource                         | 7, 8      |
| `make clean`, `make bootstrap`, `make spine`   | Raw downloaded again; dimensions built                                      | 8         |
| `make spine-rebuild` with an empty raw zone    | Fails with "no retrieval recorded for `<source>`"                           | 7         |
| Staging run before any retrieval               | Fails with "no retrieval recorded for `<source>`"                           | 4, 5      |

### Interrupted runs and transient errors

| Event                                   | Expected                                                            | Proven in |
| --------------------------------------- | ------------------------------------------------------------------- | --------- |
| Download cut after part of the body     | Temporary file deleted; no object; no row; next run downloads again | 3         |
| Body shorter than `Content-Length`      | Treated as a cut download                                           | 3         |
| HTTP 500 or 522, then 200               | Succeeds on a later attempt                                         | 3         |
| HTTP 500 on every attempt               | Fails after 3 attempts; the error names the URL and the last status | 3         |
| Upload fails after the download         | No row; the next run uploads again                                  | 3         |
| Municipality build fails after `DELETE` | Rollback; the previous rows are still there                         | 6         |
| Worker killed during a spine run        | Run marked failed within 1,800 s; the transaction never committed   | 7         |

### Concurrency

| Race                                           | Protection                                                                             |
| ---------------------------------------------- | -------------------------------------------------------------------------------------- |
| Two `make spine` at once                       | Pool `spine`, limit 1, granularity `run`: the second waits                             |
| Two builds of one dimension in process         | `pg_advisory_xact_lock(hashtext(table))`                                               |
| A reader while a dimension is rebuilt          | MVCC: `DELETE` + `INSERT` in one transaction; no `TRUNCATE`                            |
| Two retrievals racing to upload the same bytes | Same key, same bytes; the unique `object_key` keeps one row (`ON CONFLICT DO NOTHING`) |

### Side effects before and after commit

The raw object is written before its row, so an object can exist without a row (upload succeeded, insert failed). The next retrieval finds no row, uploads the same bytes to the same key, and writes the row: harmless. A row never exists without its object. Staging is rewritten from raw. Each dimension commits alone. If `dim_state` commits and `dim_municipality` fails, the states are new and the municipalities old. Both are correct on their own, and the next run repairs the pair.

### Config defaults, read from code or documentation

| Default                                                                  | Consequence                                                                                        |
| ------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------- |
| Run monitoring kills runs after 300 s (`dagster.yaml`)                   | The 226 MiB download can exceed it; spine jobs set `dagster/max_runtime: 1800`                     |
| Postgres `timestamptz` output and casts follow the session `TimeZone`    | `dim_time` uses `AT TIME ZONE 'UTC'`; a test builds it under `America/Sao_Paulo`                   |
| The `.prj` has no authority code                                         | What `pyogrio` reports is recorded before the CRS check is written (task 5)                        |
| GDAL reads the encoding from `.cpg` (UTF-8 here)                         | The reader passes the manifest's `encoding` explicitly, so a missing `.cpg` cannot change it       |
| Shapefiles mix Polygon and MultiPolygon                                  | The column is `MultiPolygon`; the insert wraps with `ST_Multi`                                     |
| `urllib` follows redirects and raises `HTTPError` only for 4xx and 5xx   | A redirect to an HTML page would land as raw: the fetch checks `Content-Type` against the manifest |
| Alembic reflects an unknown `geometry` type as `NullType` with a warning | `command.check` must still pass; task 6 records whether it compares the type                       |
| `upload_file` switches to multipart above 8 MiB                          | The object appears only when the upload completes, so no partial object is visible                 |

### Size

The zip is 226 MiB, and the `.shp` is 306 MiB unpacked. Task 5 measures the peak memory and the time of `read_mesh` on the host. Task 8 measures them in the `dagster-code` container. If the peak exceeds half the memory of Docker Desktop's VM, read by state with `where` and stop to discuss it.

### What the phase removes

Nothing. The skeleton and `make materialize` stay until phase 05. `tools/spikes` stays as the record of phase 00. The image's served module changes from `mercury.skeleton.definitions` to `mercury.code_location`.

## Review focus

Failure modes the spec implies and its tests would miss. Each has a test in the owning task.

1. A shapefile whose `.prj` is not SIRGAS 2000: rejected before staging (task 5).
2. Accented names (`Ribeirãozinho do Maranhão`, `São Paulo`) from both sources: unchanged in Parquet and Postgres (tasks 4, 5, 6).
3. A download that dies part-way: no raw object and no row, and the next run succeeds (task 3).
4. `dim_time` built in a session whose time zone is not UTC: same 35,112 rows (task 6).
5. A mesh with both Polygon and MultiPolygon features: every row is stored as a MultiPolygon, with an interior point inside it (task 6).

## Tasks

| Task | File                                                                      | Commit                                                               | Status          |
| ---- | ------------------------------------------------------------------------- | -------------------------------------------------------------------- | --------------- |
| 00   | [Terms, facts and the reader ADR](task-00-terms-facts-and-reader-adr.md)  | `docs(adr): choose pyogrio to read the municipal mesh`               | done            |
| 01   | [CI image cache](task-01-ci-image-cache.md)                               | `ci: reuse image layers between integration runs`                    | done (reverted) |
| 02   | [Source manifests](task-02-source-manifests.md)                           | `feat(pipelines): add the IBGE source manifests`                     | done            |
| 03   | [Raw zone retrieval](task-03-raw-zone-retrieval.md)                       | `feat(pipelines): land IBGE files in the raw zone`                   | todo            |
| 04   | [Localities staging](task-04-localities-staging.md)                       | `feat(pipelines): stage the IBGE municipality list`                  | todo            |
| 05   | [Mesh staging](task-05-mesh-staging.md)                                   | `feat(pipelines): stage the 2025 municipal mesh`                     | todo            |
| 06   | [Dimensions in PostGIS](task-06-dimensions-in-postgis.md)                 | `feat(pipelines): build the state, municipality and time dimensions` | todo            |
| 07   | [Spine assets and make targets](task-07-spine-assets-and-make-targets.md) | `feat(pipelines): orchestrate the spine in dagster`                  | todo            |
| 08   | [Close the phase](task-08-close-the-phase.md)                             | `docs(repo): close phase 02`                                         | todo            |

## Spec coverage

| Spec scope item            | Tasks   |
| -------------------------- | ------- |
| 1 Sources and manifest     | 0, 2, 8 |
| 2 Raw zone                 | 3, 8    |
| 3 Staging                  | 4, 5    |
| 4 Dimensions in Postgres   | 6       |
| 5 Checks                   | 4–7     |
| 6 Orchestration            | 7       |
| 7 Tests                    | 3–7     |
| 8 The synthetic round trip | 7, 8    |
| 9 CI time                  | 1, 8    |
| Make targets               | 7       |
| Rules (docs, ADR)          | 0, 8    |
