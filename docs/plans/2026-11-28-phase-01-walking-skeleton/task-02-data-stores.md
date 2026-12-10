# Task 02: Data stores

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `build(infra): add the local data stores` (squashed into pull request #3)

## Files

create `infra/docker/compose.yaml`, `infra/docker/postgres/Dockerfile`, `.env.example`; modify `Makefile`, `infra/docker/README.md`.

## Produces

services `postgres`, `clickhouse`, `seaweedfs`; targets `up`, `down`, `restart`, `clean`; the variables below.

The "inside containers" column is what a **container** must see. This task has no container that reads these variables, so it only has to leave the host column right; the per-service overrides are written in task 8, when the Dagster services arrive. Do not add them to `compose.yaml` now.

| Variable                                                                            | Host value in `.env.example`   | Inside containers       |
| ----------------------------------------------------------------------------------- | ------------------------------ | ----------------------- |
| `POSTGRES_HOST`, `POSTGRES_PORT`                                                    | `127.0.0.1`, `25432`           | `postgres`, `5432`      |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DAGSTER_POSTGRES_DB`          | placeholders                   | same                    |
| `CLICKHOUSE_HOST`, `CLICKHOUSE_PORT`                                                | `127.0.0.1`, `38123`           | `clickhouse`, `8123`    |
| `CLICKHOUSE_USER`, `CLICKHOUSE_PASSWORD`, `CLICKHOUSE_DB`                           | placeholders                   | same                    |
| `S3_ENDPOINT_URL`                                                                   | `http://127.0.0.1:28333`       | `http://seaweedfs:8333` |
| `S3_PORT`, `S3_FILER_PORT`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET` | `28333`, `28888`, placeholders | same                    |

## Steps

- [x] Postgres image: official base plus the PGDG PostGIS 3 packages, as in the spike Dockerfile. No `initdb` extension script: a migration owns the extension.
- [x] Healthchecks: Postgres over TCP (the first-boot server listens only on the socket), ClickHouse `/ping`, SeaweedFS `/healthz`. Start from the spike definitions.
- [x] Publish only Postgres, ClickHouse HTTP, S3 and the filer, all on `127.0.0.1`. Credentials use `${VAR:?}` so that Compose fails when unset.
- [x] `make up`: start Postgres and wait, create `DAGSTER_POSTGRES_DB` if missing with `psql` through `docker compose exec`, then `up --build --wait`.

## Verify

`make up` ends healthy twice in a row; `docker compose ps` shows only `127.0.0.1` bindings; with a variable removed from `.env`, `make up` fails naming it; `make down && make up` keeps the databases; `make clean` removes the volumes.
