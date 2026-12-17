# Task 08: Close the phase

- **Phase:** [02, spine](README.md)
- **Status:** todo
- **Depends on:** tasks 00 to 07
- **Commit:** `docs(repo): close phase 02`

The first real retrieval, the acceptance block of the spec, the documents, and the pull request.

## Files

- Modify: `sources/manifests/ibge_localities.toml`, `ibge_municipal_mesh.toml` (`[[retrievals]]`)
- Modify: `docs/architecture.md`, `CONTRIBUTING.md` (only if a prerequisite changed), `apps/pipelines/README.md`, `data/README.md` (raw and staging keys), `docs/specs/phase-02-spine.md` (status), `docs/specs/README.md`, `docs/roadmap.md`, this plan (statuses, As built folded in)

## Steps

### Real retrieval

- [ ] `make spine`. Record:
  - each raw asset's `sha256`, `object_key` and duration;
  - the mesh staging duration and the peak memory of `dagster-code` (`docker stats --no-stream` during the run);
  - the row counts: `dim_municipality` 5,571, `dim_state` 27, `dim_time` 35,112;
  - `name_differences`, and the operational areas.
- [ ] Every blocking check passes on the real data. If `boundaries_valid` fails, stop: record the codes and decide with the owner. Do not add `ST_MakeValid` silently.
- [ ] Append the two `[[retrievals]]` entries to the manifests, with the date, the file, the SHA-256 and the size. Then `make spine-rebuild` shows `raw_in_manifest` passing.
- [ ] `make spine` again: `unchanged: true` on both raw assets, no new object (`aws s3 ls` or the filer UI), and the same dimension counts.
- [ ] With the network off (Wi-Fi off, or `docker network disconnect` for `dagster-code`), run `make spine-rebuild`. It succeeds, with the same counts and the same `md5(string_agg(... ORDER BY municipality_code))` over `dim_municipality` as before.
- [ ] `make clean`, `make bootstrap`, `make spine`: everything is built again from a fresh download.

### Acceptance block

- [ ] Run the spec's block in order, and record each exit code:

```bash
make bootstrap
make lint typecheck
make test
make spine
make spine
make materialize
make docs-check
make scan-secrets
```

- [ ] Check that no real data is staged: `git status --porcelain` shows nothing under `data/` and no `.zip`, `.json`, `.parquet` or `.shp`. Check the manifests for real rows: they hold checksums only.

### Documents

- [ ] `architecture.md`:
  - the raw and staging zones and the dimensions are now real;
  - the `source_retrievals` table;
  - the served module `mercury.code_location`;
  - the pool `spine`.
- [ ] `apps/pipelines/README.md`: the `sources/` and `spine/` packages, and the rule that URLs live in manifests.
- [ ] `data/README.md`: the raw and staging key layouts.
- [ ] Spec status `done`, the specs index, and the roadmap. Fold each "As built" into its task text, keeping the lessons.

### Pull request

- [ ] Push. The pull request body has the acceptance results, and the `integration` job durations of task 1, before and after the cache. CI is green.
- [ ] After the merge: CI is green on `main`.

## Verify

The acceptance block exits 0 at every step. The dimensions hold every municipality of the list, each with a valid boundary and an interior point, 27 states, and every hour of the range. The manifests list the checksums of the raw objects. CI does not download from IBGE: `grep -rn "ibge.gov.br" .github` finds nothing.

## Evidence

## As built
