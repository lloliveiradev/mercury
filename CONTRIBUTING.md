# Contributing to Mercury

Mercury is a Python and TypeScript monorepo for a data platform: `apps/` holds the deployable pieces (pipelines, and the web app that publishes the report) and `libs/` holds the shared libraries. The task runner is Make. Day-to-day rules for people and coding agents live in [`AGENTS.md`](AGENTS.md). This guide is the contributor path: setup, branches, commits, pull requests and how to check your work.

The project is in its design phase: the repository holds documentation and tooling, and the code arrives phase by phase ([`docs/specs/README.md`](docs/specs/README.md)).

## Prerequisites

Pinned versions are in [`docs/plans/2026-11-28-phase-01-walking-skeleton.md`](docs/plans/2026-11-28-phase-01-walking-skeleton.md).

**Python (3.13)**

- [uv](https://docs.astral.sh/uv/) (0.13.x)
- Python **3.13** — `uv python install` reads `.python-version` at the repository root

**Node (26)**

- Node.js **26** — `.node-version` at the repository root
- [pnpm](https://pnpm.io/) **12.25.x** — `package.json` declares `packageManager`; use Corepack or install pnpm directly

**Hooks and secrets**

- [lefthook](https://github.com/evilmartians/lefthook) **2.2.x**
- [gitleaks](https://github.com/gitleaks/gitleaks) **8.30.1** — pre-commit scans staged changes; `make scan-secrets` scans the tree and git history (same check as CI)

On macOS, Homebrew is convenient: `brew install lefthook gitleaks`. Install `uv` and `pnpm` from their vendors’ instructions if you do not already have them.

**Later in phase 01:** Docker with Compose, Terraform. Those steps are added when the local stack lands.

## Setup

```bash
uv sync --all-packages
pnpm install
make install-hooks
make help
```

Run `uv sync` again after changing Python dependencies. The `tools/spikes` folder remains its own uv project; run `uv sync` there only when working inside a spike.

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

Same targets as CI uses for hygiene and the pinned Python toolchain:

```bash
make lint typecheck test-unit docs-check scan-secrets
```

Integration tests, the local stack and pipeline targets are added by later tasks in phase 01 and beyond.

## Conduct and security

Everyone follows the [Code of Conduct](CODE_OF_CONDUCT.md). Report vulnerabilities privately, as [`SECURITY.md`](SECURITY.md) describes.

A credential in a commit is an incident: rotate it, then fix the history. CI and hooks run gitleaks; run `make scan-secrets` locally before pushing when you touched configuration or environment files.
