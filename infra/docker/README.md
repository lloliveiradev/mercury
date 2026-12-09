# Local stack (Docker Compose)

The stack that runs Mercury on the laptop: PostgreSQL with PostGIS, ClickHouse, SeaweedFS (S3-compatible) and Dagster (code location, daemon and webserver). This folder is the single compose definition for local development and for the CI integration job ([spec](../../docs/specs/phase-01-walking-skeleton.md)).

## Layout

| Path                                               | Role                                                                        |
| -------------------------------------------------- | --------------------------------------------------------------------------- |
| [`compose.yaml`](compose.yaml)                     | Service definitions, health checks, named volumes; project name `mercury`   |
| [`postgres/Dockerfile`](postgres/Dockerfile)       | Official PostgreSQL 19 image plus the PGDG PostGIS 3 packages               |
| [`dagster/dagster.yaml`](dagster/dagster.yaml)     | Dagster instance: Postgres storage, run queue limits, pools, run monitoring |
| [`dagster/workspace.yaml`](dagster/workspace.yaml) | Code location `mercury`: the gRPC server of `dagster-code` on port 4000     |

The three Dagster services share one image, built from [`apps/pipelines/Dockerfile`](../../apps/pipelines/Dockerfile) with the repository root as context and tagged with `git describe --always --dirty`.

PostGIS is installed in the image only. The `postgis` extension is enabled by an Alembic migration, not by an `initdb` script.

## Configuration

- `make bootstrap` copies [`.env.example`](../../.env.example) to `.env` at the repository root when it is missing.
- Every target passes `--env-file .env`. Compose interpolates `${VAR:?}`, so a missing variable fails at parse time with its name. No credential has a fallback value.
- `.env` holds the **host** view (`127.0.0.1` and published ports). The Dagster services read the same file and override host and port, so inside the compose network they reach the stores by service name (`postgres:5432`, `clickhouse:8123`, `http://seaweedfs:8333`).

### Published ports (defaults in `.env.example`)

| Service            | Host (loopback) | In container | Notes                                                                     |
| ------------------ | --------------- | ------------ | ------------------------------------------------------------------------- |
| PostgreSQL         | `25432`         | `5432`       | Application DB `mercury`; Dagster's metadata in `DAGSTER_POSTGRES_DB`     |
| ClickHouse HTTP    | `38123`         | `8123`       | `38123` avoids clashing with another stack on `28123` on the same machine |
| SeaweedFS S3       | `28333`         | `8333`       | Path-style endpoint from the host: `http://127.0.0.1:28333`               |
| SeaweedFS filer UI | `28888`         | `8888`       | Browse the objects in the local bucket                                    |
| Dagster webserver  | `23000`         | `3000`       | UI and the GraphQL API that `make materialize` uses                       |

Native ClickHouse (`9000`), the Dagster gRPC server (`4000`) and the daemon publish nothing. If a host port is taken, change it in `.env` (see [`CONTRIBUTING.md`](../../CONTRIBUTING.md#setup)).

## Commands

From the repository root:

```bash
make up       # postgres healthy → Dagster database created if missing → every service healthy
make down     # stop the containers, keep the volumes
make clean    # stop the containers and remove the volumes
make restart  # down, then up
```

`make up` starts only the stack. For a fresh clone use `make bootstrap`, which also installs the dependencies, creates the bucket and applies the migrations.

`make up` needs Docker Compose v2 (`--wait`). It:

1. Builds and starts **postgres** until healthy.
2. Creates `DAGSTER_POSTGRES_DB` through `docker compose exec` with `psql` when `pg_database` does not list it. This runs on every `up`, so it works on existing volumes too, not only on an empty one.
3. Builds and starts **every** service until each health check passes.

## Health checks

| Service             | Probe                                                                                   |
| ------------------- | --------------------------------------------------------------------------------------- |
| PostgreSQL          | `pg_isready` over TCP on `127.0.0.1` (the first-boot server listens on the socket only) |
| ClickHouse          | `GET /ping` on HTTP                                                                     |
| SeaweedFS           | `GET /healthz` on the S3 port                                                           |
| `dagster-code`      | `dagster api grpc-health-check -p 4000`                                                 |
| `dagster-webserver` | `GET /server_info`, with Python (the image has no `curl`)                               |
| `dagster-daemon`    | `dagster-daemon liveness-check`                                                         |

The webserver and the daemon wait for a healthy code location; the code location waits for the three stores.

## Rules

- Published ports bind to `127.0.0.1` only, never to all interfaces. A service that needs no host access publishes none.
- Image tags are pinned to full versions; there is no `latest`.
- Only `.env.example`, with placeholder values for local use, is committed. Never commit a real `.env`.
- The project name is fixed (`mercury`): two clones of the repository share containers and volumes, so run one stack at a time.
- [`tools/spikes`](../../tools/spikes) keeps the phase 00 experiments, with their own compose file. This one is the maintained stack; nothing here comes from the spikes.
