# Local data stores (Docker Compose)

Phase 01 runs PostgreSQL (with PostGIS), ClickHouse and SeaweedFS (S3-compatible) on the laptop. This folder is the single compose definition for local development and for CI integration tests ([spec](../../docs/specs/phase-01-walking-skeleton.md)).

## Layout

| Path                                         | Role                                                      |
| -------------------------------------------- | --------------------------------------------------------- |
| [`compose.yaml`](compose.yaml)               | Service definitions, health checks, named volumes         |
| [`postgres/Dockerfile`](postgres/Dockerfile) | Official PostgreSQL 19 image plus PGDG PostGIS 3 packages |

PostGIS is installed in the image only. The `postgis` extension is enabled by Alembic migrations, not by an `initdb` script.

## Configuration

- Copy [`.env.example`](../../.env.example) to `.env` at the repository root.
- Every target passes `--env-file .env`. Compose interpolates `${VAR:?}`; a missing variable fails at parse time with the variable name.
- `.env` holds the **host** view (`127.0.0.1` and published ports). Inside the compose network, services reach each other by service name (`postgres`, `clickhouse`, `seaweedfs`).

### Published ports (defaults in `.env.example`)

| Service            | Host (loopback) | In container | Notes                                                                     |
| ------------------ | --------------- | ------------ | ------------------------------------------------------------------------- |
| PostgreSQL         | `25432`         | `5432`       | Application DB `mercury`; Dagster uses `DAGSTER_POSTGRES_DB`              |
| ClickHouse HTTP    | `38123`         | `8123`       | `38123` avoids clashing with another stack on `28123` on the same machine |
| SeaweedFS S3       | `28333`         | `8333`       | Path-style endpoint from the host: `http://127.0.0.1:28333`               |
| SeaweedFS filer UI | `28888`         | `8888`       | Browse objects stored in the local bucket                                 |

Native ClickHouse (`9000`) and Dagster are not published in this task; they arrive in later phase-01 work.

## Commands

From the repository root:

```bash
make up      # postgres healthy → ensure Dagster DB exists → full stack healthy
make down    # stop containers; keep volumes
make clean   # stop and remove volumes
make restart # down then up
```

`make up` does not install application dependencies. Use `make bootstrap` (Task 3) for a first-time clone.

`make up` expects Docker Compose v2 with health-check waiting (`--wait`). It:

1. Builds and starts **postgres** until healthy.
2. Runs `CREATE DATABASE … IF NOT EXISTS` for `DAGSTER_POSTGRES_DB` via `docker compose exec`.
3. Builds and starts **all** services until every health check passes.

## Security and operations

- Published ports bind to `127.0.0.1` only, never `0.0.0.0`.
- Image tags are pinned; there is no `latest`.
- Placeholder credentials in `.env.example` are for local use only. Do not commit a real `.env`.

## Health checks

| Service    | Probe                                                                        |
| ---------- | ---------------------------------------------------------------------------- |
| PostgreSQL | TCP `pg_isready` against `127.0.0.1` (init uses socket-only listens briefly) |
| ClickHouse | `GET /ping` on HTTP                                                          |
| SeaweedFS  | `GET /healthz` on the S3 port                                                |

## Spikes

[`tools/spikes`](../../tools/spikes) keeps earlier experiments. Product code does not import from spikes; this compose file is the maintained stack.
