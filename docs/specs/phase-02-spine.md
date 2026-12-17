# Phase 02: Spine, IBGE dimensions

- **Status:** draft, waiting for the owner's approval
- **Depends on:** 01
- **Briefs and ADRs:** [brief §3–§4](../design/brief.md#4-data-sources), [source findings](../design/source-findings.md#ibge), [ADR-0001](../adr/0001-mvp-scope-and-datasets.md), [ADR-0002](../adr/0002-layered-storage.md), [ADR-0004](../adr/0004-python-and-hybrid-transformation.md), [ADR-0005](../adr/0005-dagster-orchestrator.md), [ADR-0010](../adr/0010-seaweedfs-local-object-store.md)

## Goal

The first real dataset runs through the platform: the IBGE municipality list and municipal boundaries land in the raw zone as received, are typed and checked in staging, and become the municipality and time dimensions in Postgres with PostGIS. Every later source is conformed to this spine, so its keys, its vintage and its gaps are stated here, not discovered in phase 05.

## Scope

### 1. Sources and manifest

- Two IBGE sources: the municipality list from the [localities API](https://servicodados.ibge.gov.br/api/docs/localidades) and the **Malha Municipal 2025** boundaries from IBGE's geoftp, `BR_Municipios_2025.zip` (see [Facts checked](#facts-checked) for why not the boundaries API).
- One manifest per source, versioned in git: URL, terms of use, vintage, and, per retrieval, the date and the SHA-256 of each file. Product code takes the URLs from the manifest, not from literals. The manifest format is the one PRF and INMET reuse in phases 03 and 04.
- **Terms first.** The mesh's `LEIA-ME.txt` says that using the files means accepting the conditions of the Nota Metodológica of the current Malha Municipal. The plan reads that note and the terms of the localities API before any product code downloads them, and records the conditions in the manifest. A condition that forbids this use stops the phase.

### 2. Raw zone

- Each file lands in the object store **exactly as received**, under a key that names the source, the vintage and the retrieval date, with its checksum recorded. Raw is never rewritten.
- A retrieval whose files match the last recorded checksums adds nothing. A file that differs lands as a new dated version, and the run reports the drift instead of failing silently or overwriting.
- A failed or interrupted download leaves no object that looks complete.
- The real retrieval runs on demand on the host, never in CI, and never on a schedule in this phase.

### 3. Staging

- Typed Parquet per source and vintage, validated by a contract: the municipality code has seven digits and its first two are the state code; codes are unique; names are not empty; every municipality has a state and a region.
- The UF is derived without depending on fields that can be null: the newest municipality, 5101837, has `microrregiao: null` in the API.
- Geometries are stored with their reference system stated (SIRGAS 2000, EPSG:4674, as the `.prj` declares). No reprojection in this phase.
- The two "Área Operacional" records of the mesh (Lagoa dos Patos and Lagoa Mirim) are not municipalities. They are kept in staging, marked, and excluded from the dimension, and their count is reported.

### 4. Dimensions in Postgres with PostGIS

- **Municipality dimension:** one row per municipality of the list, keyed by the 7-digit IBGE code. It holds at least the name, the state (code and abbreviation), the region, the immediate and intermediate geographic regions, the boundary as a multipolygon in EPSG:4674 with a spatial index, the area, and an interior reference point guaranteed to fall inside the boundary (the fallback location the design allows for weather).
- **State dimension:** the 27 states with code, abbreviation, name and region.
- **Time dimension:** one row per UTC hour from 2021-12-31T00:00Z to 2026-01-01T23:00Z, so every local hour of 2022–2025 in any Brazilian offset falls inside it. It holds the UTC hour and its UTC date parts. Local date, weekday and holidays are not part of this phase: they depend on the time-zone rule and the holiday calendar of ADR-0009.
- Alembic owns the DDL. Dimensions are not partitioned: each build replaces the whole dimension in one transaction, so a reader sees the old or the new version, never a mix, and a failed build leaves the previous version in place.
- The name comes from the list. Where the mesh's name differs (one code on 2026-12-09), the difference is reported by a check, not resolved silently. Renames feed the alias table that PRF matching needs (ADR-0009).
- Dimensions can be rebuilt from raw with no network access.

### 5. Checks

Dagster asset checks, blocking where a wrong result would reach a later layer:

- The list and the mesh hold the same set of municipality codes once the operational areas are removed (blocking).
- Every boundary is valid, non-empty and in EPSG:4674; the interior point falls inside its boundary (blocking).
- The state from the code prefix equals the state in the record (blocking).
- The time dimension has exactly the expected number of hours and no gap (blocking).
- Name differences between the list and the mesh, the count of operational areas, and the row counts are recorded as metadata (not blocking).

### 6. Orchestration

- Retrieval, staging and each dimension are separate Dagster assets in the product code location, so the dimensions can be rebuilt from raw without downloading again.
- Two builds of the same dimension never run at the same time.
- Every materialization records its row count, and the retrieval records the vintage, the retrieval date and the checksums as metadata.

### 7. Tests

- Unit tests for the parsing, the contract and the code-to-state rule, on synthetic inputs built by code: a small municipality list, a mesh with a few simple polygons (one invalid, one operational area, one code missing from the list).
- Integration tests on the test databases and bucket of phase 01: the full chain from synthetic raw files to the dimensions, a rebuild that changes nothing, a rebuild with one municipality fewer, a failed build that leaves the previous dimension in place, and a retrieval that finds a changed checksum.
- No test downloads from IBGE. No real file is committed, not even a sample.

### 8. The synthetic round trip

- `mercury.skeleton` stays, as a smoke test of the paths this phase does not exercise: the ClickHouse load, the control row and the dbt model. It is removed in the first phase that loads a real dataset into ClickHouse (05), which proves the same paths on real data.
- The served code location loads the spine assets next to the skeleton; the skeleton's synthetic tables and the product dimensions stay apart.

### 9. CI time

- The `integration` job took 6 min 3 s on the phase 01 pull request: `make bootstrap` 183 s, almost all image builds, and two `make materialize` at 62 s each. Image layers are reused between runs, so an unchanged image is not rebuilt. Record the duration of each step before and after.

### Make targets

`make spine` retrieves the IBGE sources and builds the dimensions through the running Dagster, and fails if a run fails. Rebuilding the dimensions from the raw files already stored needs no network. `make materialize` keeps running the skeleton. Every target has a `## comment`.

## Out of scope

- PRF, INMET and any other source.
- Local time, weekday and holidays in the time dimension, the municipality time zone, the station-to-municipality mapping and the PRF name aliases: ADR-0009 and phases 04 and 05.
- A copy of the dimensions in ClickHouse: the phase that first needs them in a mart adds it.
- Boundaries of other vintages, and tracking boundary changes over time.
- Reprojection, simplification of geometries, and map tiles.
- `libs/geo` and the spatial join rules (phase 05).

## Rules

- No real data in git; fixtures are synthetic and generated by code.
- Do not state a URL, a field, a count or a term from memory: read the source. The counts in this spec were read on 2026-12-09 and are checked again when the plan is written.
- A new dependency, for example a library to read shapefiles, needs an ADR, written in the plan's first task.
- Product code imports nothing from `tools/spikes`. The phase 00 downloader is a reference, not a base.
- Update `architecture.md` (zones and components that became real), `CONTRIBUTING.md` for any new prerequisite, and the READMEs of the folders this phase fills.

## Acceptance criteria

```bash
make bootstrap
make lint typecheck
make test                 # unit and integration, no download
make spine                # retrieves and builds the dimensions
make spine                # same checksums: no new raw object, dimensions unchanged
make materialize          # the skeleton still passes
make docs-check
make scan-secrets
```

- The municipality dimension holds every municipality of the list, each with a valid boundary and an interior point; the state dimension holds 27 rows; the time dimension holds every hour of its range.
- The manifest records the URL, terms, vintage, retrieval date and checksums of both sources, and the raw objects match those checksums.
- With the network off, the dimensions rebuild from raw to the same result.
- Every blocking check passes on the real data, and each has a test where it fails on synthetic data.
- CI does not download from IBGE and is green on the pull request and on `main`.
- The `integration` job's duration before and after the image cache is recorded in the pull request.

## Pre-mortem

The plan answers each item and adds its own.

- **Repeats:** a retrieval with unchanged files; a retrieval after IBGE republished a file; a dimension rebuilt twice; a rebuild from raw with the network off; `make clean` followed by `make spine`.
- **Interrupted runs:** a download cut in the middle; a dimension build that fails after the delete and before the insert must leave the old rows.
- **Transient errors:** phase 00 saw HTTP 500 and 522 from the IBGE API, and HTTP 500 on every attempt for one code. Retries are bounded, and a failure names the URL and the status.
- **Concurrency:** two `make spine` at once; a dimension rebuilt while a test or a later asset reads it.
- **Config defaults:** the shapefile encoding (the `.cpg` says UTF-8; the API is JSON), the reference system of each source, the PostGIS SRID and the default of any reader for both.
- **Source changes:** new municipalities and renames between the list and the mesh; the list is current while the mesh is a vintage; the operational areas.
- **Side effects before and after commit:** the raw object is written before staging and the dimensions; a dimension is replaced in one transaction; the retrieval metadata is recorded only after the object is complete.
- **Size:** the mesh zip is 226 MiB and the `.shp` 306 MiB unpacked. Measure memory and time of the staging step on the host and in the stack.
- **What the phase removes:** nothing. The skeleton stays until phase 05 (item 8); the spike downloader stays in `tools/spikes` as the record of phase 00.

## Facts checked

Checked on 2026-12-09. Check again before the plan pins anything.

| Fact                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | Source                                                      |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| `GET /api/v1/localidades/municipios` returns 5,571 municipalities (2.4 MiB JSON). Each has `id`, `nome`, `microrregiao` (with mesoregion, UF and region) and `regiao-imediata` (with intermediate region, UF and region).                                                                                                                                                                                                                                                                                                                                                                                                                                                         | IBGE localities API                                         |
| Municipality 5101837, Boa Esperança do Norte (MT), has `microrregiao: null`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | IBGE localities API                                         |
| `GET /api/v3/malhas/paises/BR?intrarregiao=municipio&formato=application/vnd.geo+json` returns all municipal boundaries in one GeoJSON of 53.5 MiB in about 1 s, 5,570 features with only `codarea`, no `crs` member.                                                                                                                                                                                                                                                                                                                                                                                                                                                             | IBGE boundaries API                                         |
| That v3 response is byte-identical to `periodo=2022`. `periodo=2023`, `2024`, `2025` and `2026` answer HTTP 500. The v3 API therefore serves the 2022 mesh, which lacks 5101837: the 5,570 of phase 00.                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | IBGE boundaries API v3                                      |
| Checked on 2026-12-15: the v4 boundaries API (`/api/v4/malhas/paises/BR?intrarregiao=municipio`) returns 5,571 features with only `codarea`, including 5101837, and its release notes say that on 2026-04-27 the meshes were updated with the 2025 revision. It ignores `periodo` (2022, 2025 and no parameter return the same 65,739,181 bytes), so the vintage cannot be requested or checked. Its documentation says the polygons are strongly simplified and recommends the original shapefiles when location precision matters. Against the 2025 shapefile the bounding boxes differ by 0.00005° at the median, and the shapefile has the two operational areas in addition. | IBGE boundaries API v4 and its documentation                |
| The localities API documentation page has frequently asked questions and release notes (2017 to 2020), and no terms of use or licence.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | IBGE localities API documentation                           |
| geoftp publishes `municipio_2000/` to `municipio_2025/`. `municipio_2025/Brasil/BR_Municipios_2025.zip` is 226 MiB, last modified 2026-02-26, SHA-256 `840bbe6f73726ef9d1460ce49fdfe01a278935c41180d3c893e25ca21db083bd`.                                                                                                                                                                                                                                                                                                                                                                                                                                                         | geoftp.ibge.gov.br                                          |
| The zip is a shapefile, `.cpg` UTF-8, `.prj` `GCS_SIRGAS_2000`, with 5,573 records: the 5,571 codes of the list and two operational areas, 4300001 (Lagoa Mirim) and 4300002 (Lagoa dos Patos).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | The downloaded file                                         |
| Fields: `CD_MUN`, `NM_MUN`, `CD_RGI`, `NM_RGI`, `CD_RGINT`, `NM_RGINT`, `CD_UF`, `NM_UF`, `SIGLA_UF`, `CD_REGIAO`, `NM_REGIAO`, `SIGLA_RG`, `CD_CONCURB`, `NM_CONCURB`, `AREA_KM2`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | The downloaded file                                         |
| One name differs between the list and the 2025 mesh: 2104552 is "Ribeirãozinho do Maranhão" in the API and "Governador Edison Lobão" in the mesh.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | Both sources                                                |
| The mesh's `LEIA-ME.txt` makes use conditional on the Nota Metodológica of the Malha Municipal. Read on 2026-12-15 (edition "Notas metodológicas 01/2026", for the 2025 mesh): IBGE publishes the mesh and everything derived from it under a licence compatible with Creative Commons BY 4.0, which allows distributing, remixing and adapting, commercial use included, with credit to the original. The mesh is not an official delimitation, and its boundaries are approximate.                                                                                                                                                                                              | Nota Metodológica 01/2026, downloaded from IBGE's mesh page |
| Re-checked on 2026-12-15: the localities API still returns 5,571 municipalities with the same SHA-256 as on 2026-12-09; the zip still has `Content-Length: 237062431` and `Last-Modified: Thu, 26 Feb 2026 20:02:48 GMT`. The note counts 5,573 geocodes: 5,569 municipalities, the Federal District, Fernando de Noronha and the two operational areas.                                                                                                                                                                                                                                                                                                                          | Both sources                                                |
| `pyogrio` 0.13.0 reads the unzipped mesh as `EPSG:4674`, UTF-8, `Polygon`, 5,573 features, in 2.2 s with a peak of 735 MiB on the host, and the same in `python:3.13.18-slim-trixie` on `linux/amd64` (16.1 s under emulation).                                                                                                                                                                                                                                                                                                                                                                                                                                                   | [ADR-0013](../adr/0013-pyogrio-shapefile-reader.md)         |
