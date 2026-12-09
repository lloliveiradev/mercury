# tools/

Repository-level scripts that are not part of any app.

## `tools/stack/`

Host scripts that the Make targets run with `uv run` from the repository root. They are not imported by product code.

| Script                    | Run by              | What it does                                                                                                                                                         |
| ------------------------- | ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `create_bucket.py`        | `make bootstrap`    | Creates the `S3_BUCKET` bucket with path-style addressing when it is missing. Idempotent; exits 1 on any error other than "not found"                                |
| `materialize.py`          | `make materialize`  | Submits `round_trip_job` once per partition, then `dbt_build_job`, through the Dagster GraphQL API, and waits; exits non-zero on a failed, canceled or timed-out run |
| `write_report_fixture.py` | `make report-build` | Writes `data/fixtures/report.parquet` and its sidecar `report.expected.json` from a constant set of synthetic rows                                                   |
| `check_report.py`         | `make report-build` | Checks the static export: the table against the sidecar, no integer that lost digits, the formula, and the page served by a plain static server                      |

`create_bucket.py` and `materialize.py` need `.env` and the running stack. The two report scripts need neither: `check_report.py` uses the standard library only.

Rules: run them through Make, which passes `.env` with `uv run --env-file` to the two scripts that need it; no script loads a `.env` of its own. They write only synthetic data.

## `tools/spikes/`

The throwaway scripts of phase 00. They document how a fact was measured, keep their own uv project and compose file, and must not be imported by product code.
