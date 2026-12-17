# Task 01: CI image cache

- **Phase:** [02, spine](README.md)
- **Status:** done (reverted)
- **Depends on:** none
- **Commit:** `ci: reuse image layers between integration runs`

Spec item 9. On the phase 01 pull request, the `integration` job took 6 min 3 s: `make bootstrap` 183 s, almost all of it image builds, then 62 s for each `make materialize` and 30 s for `make test`. Every later task pushes to this job, so the cache comes first.

## Files

- Modify: `.github/workflows/ci.yml` (job `integration`)
- Create: `infra/docker/docker-bake.hcl`

## Produces

- The `integration` job builds the two images, `postgres` and `dagster-code`, through `docker/bake-action` with the GitHub Actions cache. It loads them into the runner's Docker, then runs `make bootstrap`, which finds them already built.
- A record of each step's duration before and after the change.

## Steps

- [x] Read the docs of `docker/bake-action` v7.5.0 and `docker/setup-buildx-action` v4.4.1 for:
  - reading `infra/docker/compose.yaml` as a bake file;
  - `set: *.cache-from=type=gha` and `*.cache-to=type=gha,mode=max`;
  - `load: true`.

  Record in this file anything that differs from this plan.

- [x] Set `PIPELINES_IMAGE_TAG` once in the job's `env`, to `${{ github.sha }}`. Bake and `make` must then produce and use the same tag; otherwise `make up` builds again.
- [x] Add, before `make bootstrap`: `docker/setup-buildx-action`, then `docker/bake-action` with the compose file, the `gha` cache, the targets `postgres` and `dagster-code`, and `load: true`. Compose needs an env file to interpolate, and `.env` is copied from `.env.example` earlier in the job, so keep that order.
- [x] Keep `BUILDX_NO_DEFAULT_ATTESTATIONS=1` set in the job too (it is exported by the Makefile only for `make` commands).
- [ ] Push twice: the first run fills the cache, and the second uses it. Read the step durations of both runs.

## Verify

- The second run's `make bootstrap` log shows `CACHED` for the image layers, or no build at all.
- The table below is filled in. A change that does not reduce `make bootstrap` is reverted and recorded under "As built", not kept.

| Step                  | PR #3 (before) | First run (cold cache) | Second run (warm cache) |
| --------------------- | -------------- | ---------------------- | ----------------------- |
| bake                  | n/a            | 159 s                  | 177 s                   |
| `make bootstrap`      | 183 s          | 61 s                   | 61 s                    |
| `make materialize` ×2 | 62 s + 62 s    | 78 s + 62 s            | 70 s + 77 s             |
| `make test`           | 30 s           | 35 s                   | 33 s                    |
| Job total             | 6 min 3 s      | 7 min 14 s             | 7 min 50 s              |

The two `make materialize` runs at 62 s are not in scope for this task. If the logs show where the time goes, for example waiting for the daemon's queue poll, note it here for a later decision.

## Evidence

Runs of PR #4 on 2026-12-15, `integration` job: [run 49618522300](https://github.com/lloliveiradev/mercury/actions/runs/49618522300) (cold) and [run 49622131656](https://github.com/lloliveiradev/mercury/actions/runs/49622131656) (warm).

- The cache works for `dagster-code`: in the warm run all 12 layers say `CACHED`, including `uv sync` and `dbt parse`. It does not pay: restoring the 542 MB layer of the virtual environment from the GitHub Actions cache took 154 s (about 3.5 MB/s), and loading the images into Docker took 16 s more. Building that image from scratch costs about 25 s of compute (`uv sync` 14 s, `dbt parse` 6 s).
- `make bootstrap` does find the layers: 61 s in both runs, down from 183 s. The builder that `setup-buildx-action` makes current serves `up --build`. But bake plus bootstrap takes 220 s cold and 238 s warm, against 183 s before, and the job is 1 to 2 minutes slower than on PR #3.
- `postgres` is not cached in the warm run (`apt-get install`, 41 s). Both targets export to the same default `gha` scope, so the second export replaces the first. A scope per target would fix that, for a layer that costs 16 to 41 s.
- The two `make materialize` runs vary from 62 s to 78 s between runs. Nothing in these logs says why.

## As built

What differs from the plan, checked in `docker/bake-action` v7.5.0's `action.yml` and with `docker buildx bake` v0.23 on 2026-12-15:

- The action has no `context`, `file`, `cache-from` or `cache-to` inputs (those belong to `build-push-action`). It takes `files`, `targets`, `load` and `set`, so the cache goes in `set: *.cache-from=type=gha` and `*.cache-to=type=gha,mode=max`.
- `docker buildx bake -f infra/docker/compose.yaml` fails from the repository root: it resolves `env_file: ../../.env` from the working directory, and from `infra/docker` it wants every required variable (`POSTGRES_USER` and the rest) in the process environment, because it does not read `--env-file`. A new `infra/docker/docker-bake.hcl` therefore declares the two builds, with the same contexts and the tag `mercury_pipelines:${PIPELINES_IMAGE_TAG}`. Keep it in step with `compose.yaml`.
- `PIPELINES_IMAGE_TAG` and `BUILDX_NO_DEFAULT_ATTESTATIONS` are in the job's `env`, not appended to `.env`: the Makefile exports `git describe` for the tag, which wins over `.env` for compose, and bake does not read `.env`.
- Result: reverted, as the Verify section requires. `ci.yml` is back to what `main` has and `docker-bake.hcl` is removed, so the commit of this task is a revert of the cache and carries the record in this file. The cause is in Evidence: moving the layers through the GitHub Actions cache costs more than building them.
- Not tried: a cache scope per target (it would fix `postgres`, worth 16 to 41 s), a registry cache, and a smaller image. None changes the cost of moving a 542 MB layer.
- Follow-up in the same task, after the revert: the `integration` job (470 s, about 80% of the CI) no longer runs on a draft pull request, nor on one whose whole diff against `main` is `docs/` or Markdown. It runs on `main`, on `workflow_dispatch` and when the PR leaves draft (`ready_for_review` is added to the `pull_request` types). A `changes` job decides, with `git diff` and no third-party action. The ruleset requires only `gitleaks`, so a skipped job blocks nothing. This does not measure a faster job: it removes runs.
