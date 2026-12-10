# Task 01: CI image cache

- **Phase:** [02, spine](README.md)
- **Status:** todo
- **Depends on:** none
- **Commit:** `ci: reuse image layers between integration runs`

Spec item 9. On the phase 01 pull request, the `integration` job took 6 min 3 s: `make bootstrap` 183 s, almost all of it image builds, then 62 s for each `make materialize` and 30 s for `make test`. Every later task pushes to this job, so the cache comes first.

## Files

- Modify: `.github/workflows/ci.yml` (job `integration`)

## Produces

- The `integration` job builds the two images, `postgres` and `dagster-code`, through `docker/bake-action` with the GitHub Actions cache. It loads them into the runner's Docker, then runs `make bootstrap`, which finds them already built.
- A record of each step's duration before and after the change.

## Steps

- [ ] Read the docs of `docker/bake-action` v7.5.0 and `docker/setup-buildx-action` v4.4.1 for:
  - reading `infra/docker/compose.yaml` as a bake file;
  - `set: *.cache-from=type=gha` and `*.cache-to=type=gha,mode=max`;
  - `load: true`.

  Record in this file anything that differs from this plan.

- [ ] Set `PIPELINES_IMAGE_TAG` once in the job's `env`, to `${{ github.sha }}`. Bake and `make` must then produce and use the same tag; otherwise `make up` builds again.
- [ ] Add, before `make bootstrap`: `docker/setup-buildx-action`, then `docker/bake-action` with the compose file, the `gha` cache, the targets `postgres` and `dagster-code`, and `load: true`. Compose needs an env file to interpolate, and `.env` is copied from `.env.example` earlier in the job, so keep that order.
- [ ] Keep `BUILDX_NO_DEFAULT_ATTESTATIONS=1` set in the job too (it is exported by the Makefile only for `make` commands).
- [ ] Push twice: the first run fills the cache, and the second uses it. Read the step durations of both runs.

## Verify

- The second run's `make bootstrap` log shows `CACHED` for the image layers, or no build at all.
- The table below is filled in. A change that does not reduce `make bootstrap` is reverted and recorded under "As built", not kept.

| Step                  | PR #3 (before) | First run (cold cache) | Second run (warm cache) |
| --------------------- | -------------- | ---------------------- | ----------------------- |
| bake                  | n/a            |                        |                         |
| `make bootstrap`      | 183 s          |                        |                         |
| `make materialize` ×2 | 62 s + 62 s    |                        |                         |
| `make test`           | 30 s           |                        |                         |
| Job total             | 6 min 3 s      |                        |                         |

The two `make materialize` runs at 62 s are not in scope for this task. If the logs show where the time goes, for example waiting for the daemon's queue poll, note it here for a later decision.

## Evidence

## As built
