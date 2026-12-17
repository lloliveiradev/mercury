# Task 11: Close the phase

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done; the after-merge items were closed on `phase/02-spine`
- **Commit:** `fix(report): build the report without a .env file`, `docs(repo): close phase 01` and `docs(plans): record the phase 01 fresh clone check` (squashed into pull request #3); after the merge, on `phase/02-spine`, `fix(infra): stop needless container recreation and the ruff hook race` and `docs(specs): close phase 01 and draft the phase 02 spec`

**Where the evidence goes.** Add a section `Evidence, recorded <date>` to this task, in the format task 8 used: one table per check with the command or action, what was seen and the UTC time. The pull request body repeats it; the spec asks for the queue and kill checks "recorded in the pull request".

**Documents.** Content is decided here; the owner writes the words.

- [x] `architecture.md`.
  - Components table: mark the rows this phase made real (pipelines, report, local stack, the Terraform shell) and what each holds today, as against what phases 03–08 add.
  - "Consistency and idempotency": add the mechanisms that now exist: the advisory transaction lock and delete-then-copy in Postgres, `REPLACE PARTITION` through a staging table in ClickHouse, the tag limit on `dagster/partition`, the `dbt_build` pool, and the control row written last. Carry over the pre-mortem caveat that an older `dataset_runs` success row is history, not proof of the current state of the stores, and that phase 05 must not read "latest success" as "current".
  - "Observability": structured logs, `dagster/row_count` on every materialization, run monitoring with its 300 s limit.
  - Leave "Failure modes" pointing at the brief.
- [x] `CONTRIBUTING.md`, today written for a repository with no code ("design phase", "Later in phase 01: Docker with Compose, Terraform"). Prerequisites: Docker with Compose and Terraform, with the version file and its role (`.terraform-version`), and the removal of the "later" paragraph. Setup: the full sequence from a clone to a green `make test` (`.env` creation by `make bootstrap`, the ports in `.env.example` and how to change them when they collide, the order of `bootstrap`, `materialize`, `test`, `report-build`, `tf-validate`). A table of the Make targets from `make help`. A line on tests that need the stack up.
- [x] READMEs of the folders this phase filled, each stating what the folder holds, how to run it and what it must not do: `apps/pipelines/README.md`, `apps/web/README.md`, `infra/docker/README.md`, `infra/terraform/README.md` (replace "a validated shell arrives in phase 01"), `tools/README.md` (the `tools/stack` scripts), `data/README.md` (`data/fixtures/` and that it is regenerated, never committed).
- [x] `README.md` status: replace "design phase … nothing described below is implemented yet" with what runs now, and update the folder map for the `apps/` and `infra/` folders that exist.
- [x] [ADR-0012](../../adr/0012-nextjs-static-report-with-fumadocs.md): its status line says the build "is still to be proven in phase 01". Record the proof, or, if the fallback was used, write the new ADR the ADR asks for. Changing a status note is not changing the decision; tell the owner either way.
- [x] Read this plan once against the code, since the code wins: fold the "As built" notes that contradict the plan text (for example `context.run_id` against `context.run.run_id`) into the text, and refresh the "Checked on" dates and the versions of the table that changed.

**Fresh clone.**

- [x] Push the branch, remove the first stack with `make clean`, and clone the branch into a new folder. `compose.yaml` fixes `name: mercury`, so a clone in another folder does **not** get another project name: it shares the containers and the volumes of the first clone. `make down` would leave the old volumes for the new clone to reuse, and the run would not start from empty stores as a new contributor's does. Follow `CONTRIBUTING.md` from the first line and nothing else, to a green `make test`.
- [x] Record every point where you needed something the document does not say. Each is a defect of `CONTRIBUTING.md`, to fix and then repeat from that point. Record the time to green and the final summary line of `make test`.

**Acceptance block.** Run the block of the spec, in order, on the main clone. Record, for each line, the exit status, the summary line and the duration.

- [x] `make clean && make bootstrap` destroys the development volumes. That is expected here; say so in the evidence.
- [x] Both `make materialize` runs and the one after `make down && make up`: record, per partition, the row count in Parquet, Postgres and ClickHouse, and the number of `dataset_runs` rows. The counts do not move between runs; the `dataset_runs` rows grow by one per partition and run. Write down the commands you used to read them (`docker compose exec` with `psql` and `clickhouse-client`, or the output of `materialize.py` if it prints them), so the reviewer can repeat them.
- [x] `make bootstrap` the second time prints no change and leaves `.env` as it was (`diff` against a copy taken before). _Closed after the merge:_ every `make up` recreated the `postgres` and Dagster containers with nothing changed; fixed on `phase/02-spine` (finding 2 of the evidence).
- [x] `make help` lists every target the spec names, each with its comment, and the hooks installed by `make install-hooks` run Ruff and Pyright on a staged Python file. _A race found doing it, for the owner:_ see the evidence.

**Queue and kill checks.**

- [x] Task 8 recorded three checks on the running stack: one partition launched twice, `dbt_build_job` launched twice, and `dagster-code` killed mid-run. Repeat all three **if** `git diff --stat <commit of task 8> HEAD -- apps/pipelines infra/docker tools/stack/materialize.py` is not empty. If it is empty, the evidence of task 8 describes the final code: cite that commit and the section, and skip the repeat.
- [x] If repeated (not repeated: the diff is empty): put the temporary sleep back as task 8 did, record the same states with UTC times, remove the sleep, rebuild the three Dagster services and confirm with `git diff` that the sleep is gone. The kill check takes about six minutes.

**Audit against the spec's Rules**, with the commands:

- [x] `grep -rn ':latest' infra apps tools --include='*.yaml' --include='Dockerfile'` finds nothing; no published port in `compose.yaml` lacks `127.0.0.1`; `grep -rn 'tools.spikes\|tools/spikes' apps` finds no import; no credential has a fallback value (`${VAR:-...}` on a credential in `compose.yaml`); `make scan-secrets` and `make docs-check` pass; the fixture under `data/fixtures/` and the files `git status` shows hold only synthetic rows.

## Evidence, recorded 2026-12-09

On the main clone (macOS arm64, Docker Desktop with Compose v2.35.1 and the containerd image store), branch `phase/01-walking-skeleton` at `97258ee` plus the task 10 changes, which were committed as `ea646c4` while the block ran. Every time is UTC, on 2026-12-09.

**Acceptance block**, run in the order of the spec. `make clean && make bootstrap` (line 09) destroyed the development volumes, which is expected: the stores were empty after it.

| #   | Command                        | Exit | Duration | Start–end (UTC)   | Summary line                                         |
| --- | ------------------------------ | ---- | -------- | ----------------- | ---------------------------------------------------- |
| 01  | `make bootstrap`               | 0    | 129.5 s  | 23:22:29–23:24:38 | `✅ Applied migrations` (images rebuilt)             |
| 02  | `make bootstrap`               | 0    | 52.3 s   | 23:24:38–23:25:31 | `✅ Applied migrations`; `diff` of `.env`: no change |
| 03  | `make lint typecheck`          | 0    | 3.3 s    | 23:25:31–23:25:34 | `0 errors, 0 warnings, 0 informations`               |
| 04  | `make test`                    | 0    | 26.5 s   | 23:25:34–23:26:00 | `48 passed, 3 warnings in 23.50s`                    |
| 05  | `make materialize`             | 0    | 31.7 s   | 23:26:02–23:26:33 | `INFO Materialization complete`                      |
| 06  | `make materialize`             | 0    | 46.7 s   | 23:26:34–23:27:21 | `INFO Materialization complete`                      |
| 07  | `make down && make up`         | 0    | 46.4 s   | 23:27:22–23:28:09 | `Container mercury-dagster-webserver-1 Healthy`      |
| 08  | `make materialize`             | 0    | 36.7 s   | 23:28:10–23:28:47 | `INFO Materialization complete`                      |
| 09  | `make clean && make bootstrap` | 0    | 48.5 s   | 23:28:48–23:29:36 | `✅ Applied migrations`                              |
| 10  | `make report-build`            | 0    | 5.3 s    | 23:29:37–23:29:42 | `INFO - All report checks passed`                    |
| 11  | `make tf-validate`             | 0    | 3.0 s    | 23:29:42–23:29:45 | `Success! The configuration is valid.`               |
| 12  | `make docs-check`              | 0    | 0.9 s    | 23:29:45–23:29:46 | `All matched files use Prettier code style!`         |
| 13  | `make scan-secrets`            | 0    | 0.6 s    | 23:29:46–23:29:47 | `no leaks found`                                     |

**Counts per partition**, read after each line. The volumes held the runs of earlier tasks, so `dataset_runs` starts at 9.

| After                   | Parquet 2000 / 2001 | Postgres 2000 / 2001 | ClickHouse 2000 / 2001 | `dataset_runs` 2000 / 2001 |
| ----------------------- | ------------------- | -------------------- | ---------------------- | -------------------------- |
| 04 `make test`          | 10 / 10             | 10 / 10              | 10 / 10                | 9 / 9                      |
| 05 `make materialize`   | 10 / 10             | 10 / 10              | 10 / 10                | 10 / 10                    |
| 06 `make materialize`   | 10 / 10             | 10 / 10              | 10 / 10                | 11 / 11                    |
| 07 `make down && up`    | 10 / 10             | 10 / 10              | 10 / 10                | 11 / 11                    |
| 08 `make materialize`   | 10 / 10             | 10 / 10              | 10 / 10                | 12 / 12                    |
| 09 `clean && bootstrap` | no object           | no row               | no row                 | no row                     |

The store counts do not move; `dataset_runs` grows by one row per partition and run, and `down` and `up` keep the data. The counts were read from the repository root with:

```bash
export PIPELINES_IMAGE_TAG=$(git describe --always --dirty)
C="docker compose --env-file .env -f infra/docker/compose.yaml"
$C exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -c "SELECT partition_key, count(*) FROM synthetic_round_trip GROUP BY 1 ORDER BY 1"'
$C exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -c "SELECT partition_key, count(*) FROM dataset_runs GROUP BY 1 ORDER BY 1"'
$C exec -T clickhouse sh -c 'clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" --database "$CLICKHOUSE_DB" -q "SELECT partition_key, count() FROM synthetic_round_trip GROUP BY partition_key ORDER BY partition_key"'
uv run --env-file .env python -c '
import io, os, boto3, pyarrow.parquet as pq
s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT_URL"], aws_access_key_id=os.environ["S3_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["S3_SECRET_ACCESS_KEY"], region_name="us-east-1")
for k in ("2000", "2001"):
    body = s3.get_object(Bucket=os.environ["S3_BUCKET"], Key=f"synthetic/round_trip/partition={k}/data.parquet")["Body"].read()
    print(k, pq.read_table(io.BytesIO(body)).num_rows)'
```

**`make help` and the hooks.** `make help` lists the 13 targets the spec names, each with its comment. A Python file staged with an unused import, bad formatting and a type error, then `lefthook run pre-commit`: `ruff-check` fixed the import, `ruff-format` reported `1 file reformatted`, and `pyright` failed the hook with `reportAssignmentType`. The file was then unstaged and deleted.

**Findings.** The first was fixed in this task at the owner's request; the other three are open, for the owner.

1. **Fixed: the `report` CI job had no `.env`, and `make report-build` needed one.** The target ran the two scripts through `$(PYTHON)`, which is `uv run --env-file .env`, and uv exits with `No environment file found` when the file is missing (checked with uv 0.13.12). The job copies no `.env.example`, so it would have failed before the build, against task 9's "needs neither the stack nor `.env`". The target now runs them with `$(UV) python`. Verified with `.env` moved away and `env -i PATH="$PATH" HOME="$HOME" make report-build`: `All report checks passed`; `.env` restored and unchanged.
2. **Every `make up` recreates containers with nothing changed.** Two `make up` in a row on a healthy stack each printed `Recreate` for `mercury-postgres-1` twice (once per `up` step) and for the three Dagster containers. The volumes are kept and no data changes, but the second `make bootstrap` is not free of changes as the spec wants: it restarts the stores. Likely the containerd image store of Docker Desktop with `up --build`; not confirmed on the Linux runner.
3. **The Ruff hooks race.** `pre-commit` has `parallel: true`, and `ruff-check --fix` and `ruff-format` both rewrite the same staged files. In the hook run above the file ended up **unformatted**: the check's fix was written after the format and overwrote it. A commit can therefore carry unformatted Python, which the `lint` CI job then rejects. Running both in one command (`ruff check --fix` then `ruff format`), or ordering them, removes the race.
4. **Pulls of `mercury_pipelines`.** After a tag change, `make up` prints `pull access denied for mercury_pipelines` for `dagster-daemon` and `dagster-webserver`, which name the image without a `build`; Compose then builds it through `dagster-code` and goes on. Noise only; `pull_policy: build` or `never` on the two services silences it.

**Findings 2 to 4, fixed after the merge on `phase/02-spine`, at the owner's request.**

- **2, the cause:** the layers came from the cache, but buildx attaches a provenance attestation with a timestamp to every build. On the containerd image store the image id is the digest of the manifest list, which includes that attestation, so each build produced a new id (`a282fb779c72`, then `c5a59925e392`, from the same Dockerfile) and Compose recreated the container. The Makefile now exports `BUILDX_NO_DEFAULT_ATTESTATIONS=1` for the stack targets. The `provenance: false` build key would be narrower, but Compose v2.35.1 rejects it (`Additional property provenance is not allowed`). Verified: two builds give the same ids; two `make up` in a row, the second recreates nothing; a new image tag recreates only the three Dagster containers. The second `make bootstrap` now leaves the containers as they are.
- **3:** one `ruff` command runs `check --fix`, then `format`, then stages. The same probe file now leaves the hook fixed and formatted, and Pyright still fails it.
- **4:** `dagster-daemon` and `dagster-webserver` have `pull_policy: never`. With a new tag, `make up` printed no pull error.

**Fresh clone**, after the branch was pushed at `426d85a`. `make clean` on the main clone (23:36:13–23:36:27), then `git clone --branch phase/01-walking-skeleton` into a new folder, and only the commands of `CONTRIBUTING.md`, "Setup":

| Command            | Exit | Duration | Start–end (UTC)   | Summary line                      |
| ------------------ | ---- | -------- | ----------------- | --------------------------------- |
| `git clone`        | 0    | 1.2 s    | 23:36:27–23:36:28 |                                   |
| `make bootstrap`   | 0    | 52.0 s   | 23:36:28–23:37:20 | `✅ Applied migrations`           |
| `make materialize` | 0    | 46.9 s   | 23:37:20–23:38:07 | `INFO Materialization complete`   |
| `make test`        | 0    | 65.5 s   | 23:38:07–23:39:13 | `48 passed, 3 warnings in 32.09s` |

Time to green, from `make clean` to the end of `make test`: 179.2 s. Nothing outside `CONTRIBUTING.md` was needed. The machine already had the prerequisites, the uv and pnpm caches and the Docker base images, so a first machine takes longer; the document does not promise a time.

**Queue and kill checks** were not repeated: `git diff --stat 2a5f053 HEAD -- apps/pipelines infra/docker tools/stack/materialize.py` is empty, so the evidence of task 8 (commit `2a5f053`, section "Evidence, recorded 2026-12-09 on the running stack") describes the final code.

**Audit against the Rules:** `grep -rn ':latest'` finds nothing; the five published ports in `compose.yaml` all bind `127.0.0.1`; `grep -rn 'tools.spikes\|tools/spikes' apps` finds nothing; no `${VAR:-...}` in `compose.yaml`, and every credential uses `${VAR:?}`; `make scan-secrets` and `make docs-check` pass (lines 12 and 13); `data/fixtures/` holds the five synthetic rows of `write_report_fixture.py` and is ignored by git, and `git status` lists only documentation.

**Pull request.**

- [x] Open it with `.github/PULL_REQUEST_TEMPLATE.md`, section by section: "Data and analysis impact": none, synthetic data only; "Risks and impact": local ports, no cloud resource and no `apply`; "Out of scope": the spec's list; "Links": the spec, this plan, ADR-0012. "How to verify": the acceptance block. Paste the evidence tables. CI green on the branch.

**After the merge.** On `main`, then a branch for the changes, never a commit on `main`:

- [x] CI is green on `main` (`17dd679`, the squash merge of pull request #3).
- [x] Set the phase to `done` in `docs/specs/README.md` (the table) and in the header of the spec, which now says "ready".
- [x] Update `roadmap.md`, whose first line still says "No product code yet".
- [x] Write the phase 02 spec, deciding in it what happens to the `mercury.skeleton` code location (spec, "What the phase removes"). Draft in [`phase-02-spine.md`](../../specs/phase-02-spine.md): the skeleton stays until phase 05.
