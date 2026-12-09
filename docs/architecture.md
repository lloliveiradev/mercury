# Architecture

This document describes Mercury as designed, and marks each part with the phase that delivers it. Phase 01 made the walking skeleton real: the local stack, the pipelines with a synthetic round trip, the report shell and the Terraform shell. No real dataset is ingested yet. The reasons for each choice are in [`adr/`](adr/); the scope is in [`design/brief.md`](design/brief.md).

## Data flow

```
 public sources                                                              consumers
 ──────────────                                                              ─────────
 IBGE (spine)  ─┐
 PRF accidents ─┼─► raw ─► staging ─► conformed ─► facts + marts ─► findings ─► snapshot ─► Next.js report
 INMET weather ─┘   │        │           │             │               │                    (static export)
                    │        │           │             │               └──► [later] exploration pages and API
   object store ────┘        │           │             └─ ClickHouse (load assets, dbt models)
   (S3 API)                  │           └─ Postgres + PostGIS (dimensions, station mapping)
   files as received         │              and conformed fact files (Parquet)
                             └─ typed and cleaned Parquet
```

Dagster orchestrates every step as a partitioned asset, with quality checks next to the asset they protect.

## Zones and ownership

Each store has one role, and **every table or dataset has exactly one writer**. Other components read through the stores' interfaces and never write into something they do not own.

| Zone                   | Store                              | Holds                                                                                                        | Written by                          | Phase  |
| ---------------------- | ---------------------------------- | ------------------------------------------------------------------------------------------------------------ | ----------------------------------- | ------ |
| raw                    | Object store (S3 API)              | Each source file exactly as received, immutable and checksummed, landed per retrieval date                   | ingestion assets (Python)           | 03–04  |
| staging                | Object store, Parquet              | Typed, cleaned data, one schema per source and year, validated by a contract; partitioned by source and year | staging assets (Python)             | 03–04  |
| conformed (dimensions) | Postgres + PostGIS                 | Municipality and time dimensions, station-to-municipality mapping                                            | conformance assets (Python and SQL) | 02, 05 |
| conformed (facts)      | Object store, Parquet              | Facts keyed by the spine, ready to load                                                                      | conformance assets (Python)         | 05     |
| facts                  | ClickHouse                         | The conformed facts as loaded                                                                                | load assets (Python client)         | 05–06  |
| marts                  | ClickHouse                         | Aggregated, modelled tables for one question each                                                            | dbt models, run by Dagster          | 06     |
| findings               | ClickHouse, and a Parquet snapshot | Effect estimates with intervals, tests and their metadata                                                    | analysis assets (Python)            | 07     |
| control                | Postgres                           | Ingestion runs, dataset catalogue, quality results                                                           | the pipelines (SQLAlchemy, Alembic) | 01     |

Dagster keeps its own metadata in a separate database inside the local Postgres instance. It is not a Mercury zone, and it is not a source of truth: every asset can be rebuilt from raw.

DDL ownership: Alembic owns all Postgres DDL, versioned SQL files own the ClickHouse tables that load assets fill, and dbt owns the models it creates.

## Alignment of sources (open parameters are decided in ADR-0009)

The join of weather to accidents is the core engineering problem, and the one most able to bias a result silently. The design constraints are:

- **Where the weather of an accident comes from.** Preferably the nearest station to the accident's coordinates within a distance limit. Phase 00 confirmed coordinates on every PRF occurrence and on every INMET station file. A municipality reference point is only a fallback. The municipality remains the reporting dimension.
- **One time zone.** INMET labels every hour as UTC. PRF times are local clock times with no offset in the file, and Brazil spans several offsets. Every timestamp is converted by a stated rule before any join, and the conversion has tests. Yearly partitions are by the zone chosen for the analysis, so a local-time year may need data from two INMET files.
- **Municipality keys.** PRF gives the municipality as a name. Names are matched to IBGE codes on normalized name plus UF, never on the name alone, and a quality check reports the unmatched share. In phase 00 that rule matched 99.67% of the rows; the rest need an alias table.
- **Coverage.** Municipalities and hours without a close station are flagged, not guessed, and reports state the coverage. The station set changes by year, and 31.1% of station-hours have no precipitation value: an empty value is missing, not zero.

## Components

| Component         | Role                                                      | Where             | Phase     | Today                                                                                                                                                                               |
| ----------------- | --------------------------------------------------------- | ----------------- | --------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Pipelines         | Dagster project (Python) and the dbt project of the marts | `apps/pipelines`  | 01, 02–07 | **Real.** Settings, resources, Alembic and ClickHouse DDL, and a synthetic round trip (Parquet, Postgres, ClickHouse, `dataset_runs`, one dbt model). Phases 02–07 add the datasets |
| Dataset libraries | Manifest and connector per source                         | `libs/datasets`   | 03–04     | Not yet                                                                                                                                                                             |
| Geo library       | Spatial join and distance rules                           | `libs/geo`        | 05        | Not yet                                                                                                                                                                             |
| Quality library   | Reusable contracts and checks                             | `libs/quality`    | 03–05     | Not yet                                                                                                                                                                             |
| Findings library  | Statistical analysis as pure Python                       | `libs/findings`   | 07        | Not yet                                                                                                                                                                             |
| Report            | Static Next.js export with Fumadocs, from the snapshot    | `apps/web`        | 01, 08    | **Shell.** One synthetic MDX page with a formula and a table read at build time from a Parquet fixture. Phase 08 adds the content and the publication                               |
| Exploration app   | Interactive pages and a thin API in the same application  | `apps/web`        | later     | Not yet                                                                                                                                                                             |
| Local stack       | Postgres/PostGIS, ClickHouse, SeaweedFS (S3 API), Dagster | `infra/docker`    | 01        | **Real.** All services with health checks, ports on `127.0.0.1`; the same definitions run in CI                                                                                     |
| Cloud             | S3 and CloudFront for the static site, GitHub OIDC        | `infra/terraform` | 01, 08    | **Shell.** Provider, local backend and an empty `static_site` module, validated in CI without credentials. No resource and no apply until phase 08                                  |

## Consistency and idempotency

- **Raw** is never rewritten. A new retrieval lands as a new, dated version; checksums detect when a source republished a file.
- **Staging, conformed facts, facts and marts** are partitioned (by year, and by month where the source allows) and idempotent: re-running a partition replaces it and never appends to it.
- **Dimensions** are not partitioned: they are small and rebuilt whole.
- At most one run per partition at a time.
- Analytics are eventually consistent by construction, because they are rebuilt from raw.

The mechanisms that exist today, built in phase 01 on the synthetic round trip and reused by the real datasets:

- **Object store:** one deterministic key per partition, overwritten on rerun.
- **Postgres:** a partition is replaced in one transaction: a transaction-scoped advisory lock on the table and partition, `DELETE`, then `COPY`. The lock is released by the end of the transaction, so no error path has to unlock, and the primary key is the backstop.
- **ClickHouse:** each run inserts into its own staging table, named after the run id, and swaps it in with `REPLACE PARTITION` (or `DROP PARTITION` when the partition is empty), which is atomic. A staging table left by a killed run is truncated by the next load with the same name and never blocks another run.
- **Dagster:** a run queue limit of one per value of the `dagster/partition` tag, so two runs of one partition never overlap; dbt builds share the pool `dbt_build` with limit 1 at run granularity.
- **Control row last:** `dataset_runs` gets its row only after both loads succeeded and the Parquet, Postgres and ClickHouse counts agree. A retry inside one run updates that row instead of adding one.

The loads commit independently. If one fails, one store holds the new partition and the other the old one, and an **older success row for that partition may still exist**. A `dataset_runs` row is history, not proof of the current state of the stores; the rerun repairs both. Phase 05 must not read "latest success" as "current".

## Failure modes

The risks, their detection and containment are in [`design/brief.md`](design/brief.md#6-risks-and-failure-modes); each ADR lists the failure modes of its own decision.

## Observability

The day-one baseline is in [`design/brief.md`](design/brief.md#7-observability-plan). What runs today:

- **Structured logs:** the three Dagster processes log JSON (`--log-format json`).
- **Row counts:** every materialization records `dagster/row_count` as asset metadata, the dbt model included.
- **Run monitoring:** a run that exceeds 300 s, for example because its worker died, is marked failed by the daemon (poll interval 30 s), so it stops holding its partition; a pool slot a run kept after it ended is freed 300 s later (`free_slots_after_run_end_seconds`).
