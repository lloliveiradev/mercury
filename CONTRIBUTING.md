# Contributing to Mercury

Mercury is a Python and TypeScript monorepo for a data platform: `apps/` holds the deployable pieces (pipelines, and the web app that publishes the report) and `libs/` holds the shared libraries. The task runner is Make. Day-to-day rules for people and coding agents live in [`AGENTS.md`](AGENTS.md). This guide is the contributor path: setup, branches, commits, pull requests and how to check your work.

The code arrives phase by phase ([`docs/specs/README.md`](docs/specs/README.md)). Today the repository runs the phase 01 walking skeleton: a local stack, a synthetic pipeline through every store, a static report shell and a Terraform shell. No real data is involved.

## Prerequisites

Pinned versions are in the [phase 01 plan](docs/plans/2026-11-28-phase-01-walking-skeleton/README.md#versions). A version file at the repository root is the single source wherever one exists; tools and CI read it.

**Python (3.13)**

- [uv](https://docs.astral.sh/uv/) **0.13.x**
- Python **3.13**: `uv python install` reads `.python-version`

**Node (26)**

- Node.js **26**: `.node-version`
- [pnpm](https://pnpm.io/) **12.25.x**: `package.json` declares `packageManager`. Node 25 and later do not ship Corepack, so install pnpm directly from its instructions.

**Local stack**

- [Docker](https://docs.docker.com/get-started/get-docker/) with **Compose v2**. `make up` uses `docker compose up --wait`, which needs Compose v2.
- Free host ports for the stack, listed in `.env.example` (see [Setup](#setup)).

**Terraform**

- [Terraform](https://developer.hashicorp.com/terraform/install) **1.17.2**: `.terraform-version` is the single source of the version. `infra/terraform/terraform.tf` repeats it in `required_version`, and CI installs the version the file names, so a different binary fails `make tf-validate`. Version managers such as `tenv` read the file.

**Hooks and secrets**

- [lefthook](https://github.com/evilmartians/lefthook) **2.2.x**: `make bootstrap` stops without it.
- [gitleaks](https://github.com/gitleaks/gitleaks) **8.30.1**: the pre-commit hook scans staged changes, and `make scan-secrets` scans the tree and the git history (the same check as CI).

On macOS, Homebrew is convenient: `brew install lefthook gitleaks`. Install `uv`, `pnpm`, Docker and Terraform from their vendors' instructions if you do not already have them.

## Setup

From a fresh clone to a green test run:

```bash
make bootstrap       # .env, dependencies, hooks, images, stack, bucket, migrations
make materialize     # every partition, then the dbt model, through the running Dagster
make test            # unit and integration tests
make report-build    # static report export and its check
make tf-validate     # Terraform fmt, init and validate, without credentials
```

**What `make bootstrap` does.** It copies `.env.example` to `.env` when `.env` is missing and never overwrites it. It then checks that `.env` has every variable of `.env.example` and stops naming the first one missing, which happens when a later change adds a variable: copy the new line from `.env.example`. Then it runs `uv sync --all-packages` and `pnpm install --frozen-lockfile`, installs the git hooks, builds the images and starts the stack (`make up` returns when every health check passes), creates the bucket and applies the Postgres migrations and the ClickHouse DDL. Running it again changes nothing.

**Ports.** The stack publishes its ports on `127.0.0.1` only, with the values in `.env`:

| Variable                 | Default | Service              |
| ------------------------ | ------- | -------------------- |
| `POSTGRES_PORT`          | 25432   | PostgreSQL           |
| `CLICKHOUSE_PORT`        | 38123   | ClickHouse HTTP      |
| `S3_PORT`                | 28333   | SeaweedFS S3 API     |
| `S3_FILER_PORT`          | 28888   | SeaweedFS filer UI   |
| `DAGSTER_WEBSERVER_PORT` | 23000   | Dagster UI (GraphQL) |

If one is taken on your machine, `make up` fails with a bind error. Change the value in `.env`, never in `.env.example`; when you change `S3_PORT`, change the port in `S3_ENDPOINT_URL` too. Then run `make up` again. The compose file fixes the project name, `mercury`, so two clones of the repository share the same containers and volumes: run one stack at a time.

**Tests and the stack.** `make test` and `make test-integration` need the stack up (`make up`, or `make bootstrap` the first time). Integration tests create their own databases (`<POSTGRES_DB>_test`, `<CLICKHOUSE_DB>_test`) and their own bucket, and never touch the development data. `make test-unit` needs no service; it reads `.env` only for `dbt parse`.

The Dagster UI is at `http://localhost:23000` (or your `DAGSTER_WEBSERVER_PORT`). `make down` stops the stack and keeps the data; `make clean` removes the volumes, so the next `make bootstrap` starts from empty stores.

Run `uv sync --all-packages` again after changing Python dependencies. The `tools/spikes` folder remains its own uv project; run `uv sync` there only when working inside a spike.

### Make targets

`make help` prints the same list.

| Target             | What it does                                                                               |
| ------------------ | ------------------------------------------------------------------------------------------ |
| `help`             | Show the targets                                                                           |
| `bootstrap`        | First-time local setup: `.env`, dependencies, hooks, stack, bucket, migrations             |
| `install-hooks`    | Install the git hooks (lefthook)                                                           |
| `uninstall-hooks`  | Remove the git hooks                                                                       |
| `scan-secrets`     | Scan the tree and the history for secrets (gitleaks)                                       |
| `docs-check`       | Check Markdown, YAML and JSON formatting (Prettier)                                        |
| `docs-fmt`         | Format Markdown, YAML and JSON (Prettier)                                                  |
| `lint`             | Ruff check and format check                                                                |
| `typecheck`        | Pyright                                                                                    |
| `validate`         | `lint`, `typecheck`, `test-unit`, `docs-check` and `scan-secrets`                          |
| `test-unit`        | Unit tests; no service needed                                                              |
| `test-integration` | Integration tests; needs the stack                                                         |
| `test`             | All tests; needs the stack                                                                 |
| `up`               | Start the stack and wait until every service is healthy                                    |
| `down`             | Stop the stack, keeping the volumes                                                        |
| `restart`          | `down`, then `up`                                                                          |
| `clean`            | Stop the stack and remove its volumes                                                      |
| `migrate`          | Apply the Postgres migrations and the ClickHouse DDL                                       |
| `materialize`      | Run every partition, then the dbt model, through the running Dagster; fails if a run fails |
| `report-build`     | Write the report fixture, build the static export and check it                             |
| `tf-validate`      | Terraform `fmt -check`, `init` with the committed lock file, and `validate`                |

## Branch naming

Branch from `main`. Never commit on `main`.

- Phase work uses `phase/<NN>-<slug>`, one pull request per phase, as [`docs/specs/README.md`](docs/specs/README.md) describes.
- Every other branch is `<type>/<short-description>` in lowercase kebab-case, where `<type>` is a [Conventional Commits](https://www.conventionalcommits.org/) type: `docs/adr-numbering`, `fix/station-join`.

## Commits

Commit subjects are English and follow Conventional Commits. Lefthook rejects anything else:

```text
type(scope): subject
```

`type` is one of `feat`, `fix`, `chore`, `docs`, `refactor`, `test`, `build`, `ci`, `perf`, `style`, `revert`. `scope` is optional (`pipelines`, `geo`, `report`, `repo`). A breaking change may use `type(scope)!: subject`. The subject is at least three characters.

On every commit, Lefthook runs Ruff (check and format on staged Python), Pyright on the project, Prettier on staged Markdown, YAML, JSON and web files, gitleaks on staged changes, and the Conventional Commits check. Install the prerequisites above before your first commit; hooks fail instead of skipping when a tool is missing. Do not skip hooks with `--no-verify` unless the owner asks.

Check the commit author before the first commit: the address in `git config user.email` becomes public history. Use an address you are willing to publish, for example the GitHub no-reply address. The pre-commit hook refuses a commit when no repository-local author is set, so a global address is never used by accident.

## Pull requests

Open the pull request against `main` with the template in [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md), fill every section, and keep it English. Never force-push and never merge your own pull request: the owner reviews and merges.

## Verify before you finish

CI runs the same make targets. Run what applies to what you changed:

```bash
make validate        # lint, typecheck, test-unit, docs-check, scan-secrets
make test            # with the stack up
make report-build    # when you touched apps/web or the report fixture
make tf-validate     # when you touched infra/terraform
```

The `integration` job builds the images and runs the stack, which takes about 8 minutes, so it does not run on every push. On a pull request it is skipped while the PR is a draft and when the whole PR changes only `docs/` or Markdown files. It runs when the PR leaves draft, on every push to a ready PR that changes anything else, on `main`, and by hand from the Actions tab (`workflow_dispatch`). Run `make test` locally before you mark a PR ready.

## Conduct and security

Everyone follows the [Code of Conduct](CODE_OF_CONDUCT.md). Report vulnerabilities privately, as [`SECURITY.md`](SECURITY.md) describes.

A credential in a commit is an incident: rotate it, then fix the history. CI and hooks run gitleaks; run `make scan-secrets` locally before pushing when you touched configuration or environment files.
