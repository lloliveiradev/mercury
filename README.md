# Mercury

Mercury aligns heterogeneous open Brazilian datasets on a common municipality-and-time spine and publishes reproducible findings, with every architecture decision documented and measured.

> **Status: walking skeleton (phase 01).** The full toolchain runs end to end on synthetic data, locally and in CI: the local stack, a Dagster pipeline that takes a partitioned dataset through the object store, Postgres, ClickHouse and a dbt model, a static Next.js report shell, and a Terraform shell with no resources. No real dataset is ingested yet; the sources arrive from phase 02 on ([`docs/roadmap.md`](docs/roadmap.md)).

## The question it starts with

> Does rain increase road accidents on federal highways, and by how much, after controlling for hour of day, weekday, holidays and the seasonal pattern of each location?

It is a small question on purpose. Answering it well needs the hard parts of a data platform: sources with different grains and drifting formats, a spatial join from weather stations to municipalities, quality gates, and an analysis that does not fool itself with seasonal correlation.

## How it is built

```
 IBGE ─┐
 PRF  ─┼─► raw ─► staging ─► conformed ─► marts ─► findings ─► snapshot ─► static report
 INMET ┘  Parquet           Postgres      ClickHouse                        (Next.js)
          (S3 API)          + PostGIS     (dbt models)
                        orchestrated by Dagster
```

- **An S3-compatible object store** for raw files (as received, immutable) and staging data (typed Parquet): partitioned and reprocessable.
- **PostgreSQL with PostGIS** for the dimensions and the spatial join.
- **ClickHouse** for hourly facts, marts and findings.
- **Python** for ingestion and statistics, **dbt** for the marts, **Dagster** for orchestration.
- **Next.js** with **Fumadocs** for a static report built from a snapshot; exploration pages come later in the same app.
- **Terraform** for the static site on S3 and CloudFront, published with GitHub OIDC.

The reasons, the alternatives and the revisit triggers for each choice are in the [architecture decision records](docs/adr/).

## What makes the analysis defensible

- Association is never presented as causation.
- Weather effects are estimated with controls for hour, weekday, holidays and each location's seasonal pattern, with uncertainty that accounts for autocorrelation.
- Multiple comparisons are corrected, and the number of hypotheses tried is reported.
- Every analysis has a recovery test: a synthetic dataset with a known effect must be recovered, and unrelated series must not pass as significant.
- Coverage limits (federal highways only, stations only where they exist) are stated in every report.

## Repository layout

```
apps/
  pipelines/   Dagster project, loaders, migrations and the dbt project (Python)
  web/         the static report (Next.js with Fumadocs); later the exploration app
libs/          shared libraries: datasets, geo, quality, findings (from phase 03)
infra/
  docker/      the local stack: Postgres/PostGIS, ClickHouse, SeaweedFS, Dagster
  terraform/   the static site on AWS; a validated shell until phase 08
docs/          brief, architecture, ADRs, specs, plans
data/          local data and generated fixtures, ignored by git
configs/       shared tool configuration
tools/         host scripts of the stack and the report, and the phase 00 spikes
```

The folders under `libs/` appear with the phase that creates them; see [`docs/specs/`](docs/specs/README.md). To run it, start with [`CONTRIBUTING.md`](CONTRIBUTING.md#setup).

## Documentation

| Read                                           | To learn                                        |
| ---------------------------------------------- | ----------------------------------------------- |
| [`docs/design/brief.md`](docs/design/brief.md) | Scope, MVP cut, risks and decisions at a glance |
| [`docs/architecture.md`](docs/architecture.md) | How the system is structured                    |
| [`docs/adr/`](docs/adr/)                       | Why each structural decision was made           |
| [`docs/roadmap.md`](docs/roadmap.md)           | What is done and what comes next                |
| [`CONTRIBUTING.md`](CONTRIBUTING.md)           | Setup, branches, commits and pull requests      |

## Data and terms

Mercury uses open public data only and never stores personal data. Each source's terms and retrieval date are recorded in its manifest. No data is committed to this repository.

## Licence

[MIT](LICENSE)
