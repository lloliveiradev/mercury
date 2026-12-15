# ADR-0013: Read the municipal mesh shapefile with pyogrio

- **Status**: Accepted
- **Date**: 2026-12-15
- **Deciders**: Leo Oliveira (owner)

## Context

Phase 02 needs the municipal boundaries of the 2025 vintage, so that the spine and the boundaries come from the same year. IBGE publishes that mesh as a shapefile on its geoftp (`BR_Municipios_2025.zip`, the year is in the path). Reading a shapefile needs a library, and a new dependency needs an ADR.

IBGE's boundaries API v3 serves only the 2022 mesh, which lacks municipality 5101837. The v4 API serves the 2025 revision since 2026-04-27, according to its release notes, but it does not take the vintage as a parameter, its polygons are strongly simplified, and it carries only `codarea` (see the spec's facts).

Facts checked on 2026-12-15:

- The file has 5,573 features, 15 fields and a `.shp` of 306 MiB. The `.cpg` says UTF-8 and the `.prj` is ESRI WKT, `GCS_SIRGAS_2000`, without an authority code. The Nota Metodológica 01/2026 states SIRGAS 2000, EPSG:4674, geographic coordinates, UTF-8, and the geometry type "Polygon (MultiPolygon)".
- `pyogrio` 0.13.0 is MIT licensed and requires Python 3.10 or newer. Its wheels bundle GDAL and depend on `numpy`. The download of the wheel was 23.5 MiB on macOS arm64.
- Measured with `pyogrio.read_arrow` on the real files (the unzipped `.shp`, `.dbf`, `.prj`, `.cpg`):

| Where                                                                            | GDAL bundled | CRS as reported | Encoding | Geometry type | Features | Read time                       | Peak RSS (whole process) |
| -------------------------------------------------------------------------------- | ------------ | --------------- | -------- | ------------- | -------- | ------------------------------- | ------------------------ |
| macOS arm64, Python 3.13, `numpy` 2.5.5                                          | 3.12.4       | `EPSG:4674`     | UTF-8    | `Polygon`     | 5,573    | 2.2 s                           | 735 MiB                  |
| `python:3.13.18-slim-trixie`, `linux/amd64` (emulated on the same Apple machine) | 3.12.4       | `EPSG:4674`     | UTF-8    | `Polygon`     | 5,573    | 16.1 s (emulation, not CI time) | 735 MiB                  |

The Arrow table holds 321,160,946 bytes. `CD_MUN` is text, has 5,573 distinct values, and contains 5101837, 4300001, 4300002 and 5300108. `AREA_KM2` is a double. The geometry column is named `wkb_geometry`. The shapefile layer reports `Polygon` for every feature, so it does not tell whether a feature is a Polygon or a MultiPolygon.

## Decision

We will:

1. Add **`pyogrio==0.13.0`** to `apps/pipelines`, and read the mesh with `pyogrio.read_arrow`, which returns an Arrow table with the geometry as WKB.
2. Do all geometry work in **PostGIS** (validity, `ST_Multi`, `ST_PointOnSurface`). The pipeline adds no `shapely`, `geopandas` or `geoalchemy2`.
3. Take the reference system from what `pyogrio` reports for the layer (`EPSG:4674`) and reject a file whose reported system differs, instead of assuming one.

## Alternatives considered

- **IBGE boundaries API v4, no new dependency:** it returns the 2025 revision as one GeoJSON of 5,571 features and the bounding boxes agree with the shapefile (0.00005° at the median). It is rejected because its documentation says the polygons are strongly simplified and sends users who need precision to the shapefiles, and later phases assign accidents and stations to municipalities by point in polygon. It also ignores `periodo` (2022, 2025 and no parameter return the same bytes), so its vintage cannot be requested or checked, and it lacks the area field and the two operational areas.
- **`pyshp`:** pure Python and light (3.2.0 on PyPI on 2026-12-15), but it exposes neither Arrow nor WKB, so both would be built by hand from its shape records.
- **`geopandas` with `shapely`:** a second geometry engine next to PostGIS and a heavier install, for work PostGIS already does.
- **`fiona`:** the same GDAL dependency, but it yields one record at a time as Python dictionaries, so the table would be assembled by hand.
- **`ogr2ogr` into PostGIS:** it skips the typed Parquet staging that the spec requires between the raw file and the dimension.

## Consequences

**Positive**

- One reader gives typed columns and WKB in a single call, which fits the Parquet staging.
- The reference system and the encoding are read from the file and checked, not assumed.
- The geometry rules live in SQL, where the dimension is built.

**Negative (accepted)**

- A GDAL build ships inside the wheel, and `numpy` is pulled in. The pipelines image grows by the size of both.
- The read holds the whole mesh in memory: 321 MB of Arrow and a peak of 735 MiB for the process, on a stack whose default limits were set for the skeleton.
- Each `pyogrio` release can bundle a different GDAL, so the pin matters.

## Failure modes and mitigations

| Failure                                          | Detection                                    | Mitigation                                                                 |
| ------------------------------------------------ | -------------------------------------------- | -------------------------------------------------------------------------- |
| A later mesh arrives in another reference system | The reported CRS differs from `EPSG:4674`    | The reader raises and names both values                                    |
| A wheel is missing for the CI platform           | `uv sync` fails on a clean `linux/amd64` run | The pin is checked on the CI platform in the task that adds the dependency |
| The read exceeds the memory of the container     | The container is killed during the read      | The task that adds the reader measures it in the stack, and limits are set |
| A field changes type or name in a later vintage  | The staging contract fails                   | The contract names the fields it needs                                     |

## Observability plan

The staging asset reports the feature count, the reported reference system and the peak memory of the read in its metadata. A drift in any of them shows in the Dagster run.

## Revisit triggers

- The boundaries API lets a request pin the vintage and publishes unsimplified polygons, so the file no longer has to be read.
- The mesh grows enough that its read does not fit the memory of the stack.
- The pipeline needs geometry work that PostGIS does not do, so a Python geometry engine becomes necessary.
