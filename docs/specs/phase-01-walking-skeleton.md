# Phase 01: Walking skeleton

- **Status:** done (2026-12-09, pull request #3). Evidence in the [plan](../plans/2026-11-28-phase-01-walking-skeleton/task-11-close-the-phase.md)
- **Depends on:** 00
- **Briefs and ADRs:** [ADR-0002](../adr/0002-layered-storage.md), [ADR-0004](../adr/0004-python-and-hybrid-transformation.md), [ADR-0005](../adr/0005-dagster-orchestrator.md), [ADR-0007](../adr/0007-monorepo-layout-testing-ci.md), [ADR-0008](../adr/0008-aws-static-publication-and-local-emulator.md), [ADR-0010](../adr/0010-seaweedfs-local-object-store.md), [ADR-0011](../adr/0011-ruff-and-pyright.md), [ADR-0012](../adr/0012-nextjs-static-report-with-fumadocs.md)

## Goal

An empty pipeline runs end to end through the real tooling, locally and in CI, before any dataset exists. Infrastructure problems surface now, when they are cheap.

## Scope

### 1. Toolchain

- Python with `uv` and Node with `pnpm`. Versions are pinned after checking the vendors' documentation, recorded in the repository, and used the same way on the host, in the images and in CI.
- Python is 3.13 and Node is 26 (see [Facts checked](#facts-checked)).
- Prettier becomes a pinned dependency. Make, the hooks and CI use that one, not `npx --yes`.
- Ruff lints and formats, and Pyright checks types ([ADR-0011](../adr/0011-ruff-and-pyright.md)).
- Ruff, Pyright and pytest are configured once. `tools/spikes` and `.agents` are excluded.
- `uv sync` works at the repository root and still works in `tools/spikes`.
- `CONTRIBUTING.md` lists every prerequisite, Docker and Terraform included.

### 2. Local stack

- `make up`, `make down` and `make clean`. `down` keeps the volumes, `clean` removes them.
- Services: PostgreSQL 19 with PostGIS, ClickHouse on a supported LTS release, SeaweedFS as the S3-compatible store ([ADR-0010](../adr/0010-seaweedfs-local-object-store.md)), and Dagster (webserver, daemon, code location).
- PostgreSQL holds two databases: Mercury's, and Dagster's metadata.
- The PostGIS and Dagster images are built from this repository. Every image used runs on both `arm64` and `amd64`.
- Every long-running service has a health check, and `make up` returns only when all are healthy.
- These service definitions are the single source for local development and CI.
- Endpoints come from configuration: the host reaches the stores on loopback, containers reach them by service name.

### 3. Bootstrap and schema ownership

- `make bootstrap` takes a clean clone to a healthy stack: it creates `.env` from `.env.example` when missing and never overwrites it, installs dependencies and hooks, builds the images, starts the stack, creates the bucket, applies the Postgres migrations and applies the ClickHouse DDL.
- It succeeds on empty volumes and on existing ones, and a second run changes nothing. Database creation therefore cannot depend only on scripts that run on an empty volume.
- Alembic owns all DDL of the Mercury database, the PostGIS extension included. Dagster manages its own database, and Alembic never touches it.
- Versioned SQL files own the ClickHouse tables. A make target applies them in order, and applying them twice changes nothing.

### 4. One trivial round trip

- Synthetic data only, in assets with the same static partition set of at least two partitions.
- Asset 1 writes a small Parquet file to the S3-compatible store.
- Asset 2 loads that file into Postgres. Asset 3 loads it into ClickHouse with the Python client.
- Asset 4 runs only after both loads and records the outcome in the control table.
- A dbt model reads the ClickHouse table, declared as a source so that the lineage is one graph.
- An integration test queries the three stores and checks the counts per partition.
- Names make clear that these tables and assets are synthetic.

### 5. Idempotency and concurrency

- **Object store:** one deterministic key per partition, overwritten on rerun.
- **Postgres:** the partition is replaced in one transaction. Two concurrent loads of one partition end with the rows of one of them, never duplicates, even without the Dagster limit.
- **ClickHouse:** the partition is replaced atomically, never appended, and concurrent runs share no staging state.
- Re-materializing a partition with fewer rows, or with none, leaves exactly the new rows, and other partitions are untouched.
- **Dagster:** at most one run in progress per partition, set as a run queue limit on the `dagster/partition` tag, one limit per tag value. Runs over a range of partitions do not carry that tag, so this phase launches one run per partition.
- **Stuck runs:** run monitoring is enabled with a maximum runtime, so a run whose worker died stops holding its partition.

### 6. Control table

- One SQLAlchemy model, `DatasetRun`, mapped to the table `dataset_runs`. The table name is plural because it is a set of rows; the model name is singular because it is one row. Alembic migrates that table and the trivial asset's table.
- A row holds at least the dataset, the partition, the Dagster run id, the row count and the completion time in UTC. It is unique per dataset, partition and run.
- A row means a successful load: it is written last, only when both loads succeeded and their counts agree with the file. A failed run leaves no row; its history stays in Dagster.
- A test applies the migrations to a clean database, twice, and checks that the models and the migrated schema agree.

### 7. Checks and observability

- One blocking asset check on the Parquet asset. A test shows that when it fails, neither load runs.
- One dbt test on the dbt model, run through Dagster and visible as an asset check.
- The dbt manifest is generated before Dagster loads the definitions: locally, in the image and in CI.
- Each materialization records the row count as asset metadata. Logs are structured.

### 8. CI

- Jobs: lint and format check (Ruff), type check, unit tests, integration tests on the same `docker compose` services (round trip and dbt included), report build, Terraform checks, gitleaks and Prettier.
- CI calls the same make targets used locally, and starts from `.env.example`.
- Actions and tool versions are pinned.
- The workflow is green on the pull request and on `main` after the merge.

### 9. Terraform shell

- `infra/terraform` has a provider, a local backend (a remote backend arrives in phase 08) and an empty module layout.
- `terraform fmt -check`, `init` and `validate` pass without cloud credentials. The lock file is committed. No apply.

### 10. Hooks

- lefthook gains Ruff and Pyright.

### 11. Report shell

- `apps/web` is a Next.js application with Fumadocs and `output: 'export'`, in the `pnpm` workspace ([ADR-0012](../adr/0012-nextjs-static-report-with-fumadocs.md)).
- One synthetic MDX page renders a formula and a table of values read at build time from a Parquet file that Python code writes. The build needs neither the local stack nor real data.
- A check confirms that the exported page holds those values, and the exported files work from a plain static file server.
- The component that reads the data and renders the table imports nothing from Fumadocs.
- The Next.js build type-checks the application. A JavaScript linter is not part of this phase.
- If Fumadocs cannot meet these points, stop and follow the fallback in ADR-0012.

### Make targets

`bootstrap`, `up`, `down`, `clean`, `migrate`, `materialize`, `lint`, `typecheck`, `test`, `test-unit`, `test-integration`, `report-build` and `tf-validate`. `materialize` runs every partition and then the dbt model through the running Dagster, so through the daemon and the run queue, and fails if any run fails. `test` runs on the host and needs the stack up. Tests that reach the stores directly use their own databases and bucket, never the development data.

## Out of scope

- Any real dataset, geography or statistics.
- A real Terraform apply and any cloud resource.
- Report content, charts, visual design, search and publication (phase 08), and the exploration web app.
- Libraries under `libs/`. Each is created when it has something to hold ([`libs/README.md`](../../libs/README.md)).
- Recording failed runs in the control table.
- Changing a ClickHouse table that already holds data.

## Rules

- Secrets: only `.env.example` with placeholder values is committed; real values come from the local environment. No credential has a fallback value in a compose file or in code.
- Every published container port is bound to `127.0.0.1`, never to all interfaces. A service that needs no host access publishes none.
- No `latest` image tags; pin full version tags after checking the vendors' documentation. The AWS Emulator is not part of this stack (ADR-0010). If a later phase adds it, it is the one exception: AWS publishes no image and serves the package only from `LTS/latest` (a versioned URL answered HTTP 403 on 2026-11-26), so its version cannot be pinned. Build it from its documented Dockerfile, keep the package signature check, and record the installed version with any result that depends on it.
- Product code imports nothing from `tools/spikes`.
- Every Makefile target has a `## comment` and appears in `make help`.
- Update `architecture.md` for what became real, `CONTRIBUTING.md` for the new setup, and the READMEs of the folders this phase fills.

## Acceptance criteria

```bash
make bootstrap                 # from a clean clone: installs, starts, healthy
make bootstrap                 # second run changes nothing
make lint typecheck
make test                      # unit and integration tests pass
make materialize               # every partition, through the daemon
make materialize               # same data counts
make down && make up           # volumes kept
make materialize               # reruns cleanly after the restart
make clean && make bootstrap   # works again from empty volumes
make report-build              # static export holds the synthetic values
make tf-validate
make docs-check
make scan-secrets
```

- The round trip passes in CI and locally with the same counts.
- Materializing twice leaves the same data counts. `dataset_runs` gains one row per successful run and partition.
- With two runs of one partition launched together, the second stays queued until the first ends. Checked on the running stack and recorded in the pull request.
- With the code location container killed in the middle of a run, the run ends as failed or canceled within the configured limit, no `dataset_runs` row exists for it, and the partition runs again. Checked on the running stack and recorded in the pull request.
- A failed ClickHouse load leaves no `dataset_runs` row. A test covers it.
- A new contributor can follow `CONTRIBUTING.md` and reach a green `make test` without asking.

## Pre-mortem

The plan answers each item and adds its own.

- **Repeats:** bootstrap, migrations, ClickHouse DDL and materialization run twice; `up` on existing volumes; `clean` followed by `bootstrap`.
- **Interrupted runs:** a worker killed between the two loads leaves one store loaded and no `dataset_runs` row; the rerun repairs it.
- **Concurrency:** two materializations of one partition, through the queue and around it (tests that materialize in process do not pass through the queue); two builds of the dbt model, which has no partition and so no per-partition limit.
- **Config defaults:** read every default from the images and tools actually used (ports, credentials, retention, run coordinator, run monitoring, concurrency); do not assume them. Host ports may collide with the spike stack.
- **Side effects before and after load:** a failed ClickHouse load must not leave `dataset_runs` claiming success; the control row is written last.
- **Differences between local and CI:** same compose definitions, different CPU architecture and resources; flag any timing assumption.
- **Python to JavaScript:** a Parquet file written by Python may use types or a compression the JavaScript reader does not support; integers and timestamps may not keep their value. The report check compares values, not only that the build succeeds.
- **What the phase removes:** the hygiene-only CI and the unpinned `npx` Prettier are replaced. Nothing else is removed. The phase 02 spec decides whether the synthetic round trip stays as a smoke test.

## Facts checked

Checked on 2026-11-28. Check again before pinning.

| Fact                                                                                                                                                                      | Source                              |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------- |
| `dagster-dbt` 0.29.31 declares Python `<3.14`. `uv` resolved it for 3.14 without complaint, so `requires-python` must stop at 3.13.                                       | PyPI                                |
| `dagster` 1.13.31, `dagster-dbt` 0.29.31, `dbt-core` 1.12.7 and `dbt-clickhouse` 1.10.4 resolve together on 3.13. Resolved, not run.                                      | `uv pip compile`                    |
| The `dbt-core` extra of `dagster-dbt` selects dbt 1.x; its `dbt` extra selects dbt 2.x.                                                                                   | PyPI metadata                       |
| ClickHouse lists 26.3 and 26.8 to 26.11 as supported, and 24.x and 25.x as unsupported. Phase 00 ran 24.8, so dbt and the client are proven again here.                   | ClickHouse `SECURITY.md`            |
| PostgreSQL 19.0 was released on 2026-11-19. Phase 00 loaded GeoJSON into PostGIS on 19; Alembic and Dagster's metadata storage have not run on it. The owner chose 19.    | postgresql.org, phase 00            |
| The PGDG `trixie` repository has PostGIS 3 packages for PostgreSQL 19 on `amd64` and `arm64`, so the image is built on the official `postgres` one, as in phase 00.       | apt.postgresql.org                  |
| Node 26 is the LTS line since 2026-10-28. Fumadocs requires `^22.18.0` or `>=24.11.0`, Next.js 16 and React 19.2 or later. Documented, not built.                         | Node.js release schedule, npm       |
| Dagster 1.13.31 defaults to `QueuedRunCoordinator` and `DefaultRunLauncher`, with run monitoring off.                                                                     | Installed package                   |
| `DefaultRunLauncher` does not detect a crashed run worker. A [maximum runtime](https://dagster.io/docs/deployment/execution/run-monitoring) needs run monitoring enabled. | Dagster documentation               |
| A run queue limit can apply [per tag value](https://dagster.io/docs/guides/operate/managing-concurrency/run-tag-limits). Range runs carry range tags only.                | Dagster documentation and `dagster` |
