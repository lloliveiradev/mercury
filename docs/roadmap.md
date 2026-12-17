# Roadmap

Status as of 2026-12-09: phase 00 closed, with its results in [`design/source-findings.md`](design/source-findings.md). Phase 01 closed: the local stack, a synthetic pipeline through every store, the report shell and the Terraform shell run locally and in CI, on synthetic data only. The phase 02 spec is a draft. The detail of each phase is in [`specs/`](specs/README.md).

## Now

| Phase | Name                              | State      |
| ----- | --------------------------------- | ---------- |
| 00    | Source spike and assumption check | done       |
| 01    | Walking skeleton                  | done       |
| 02    | Spine: IBGE dimensions            | spec draft |

## Then, in order

| Phase | Name                                  | Outcome                                                                         |
| ----- | ------------------------------------- | ------------------------------------------------------------------------------- |
| 03    | INMET ingestion                       | Raw and staging for weather, with contracts                                     |
| 04    | PRF ingestion                         | Raw and staging for accidents, with contracts                                   |
| 05    | Conformance and quality gates         | Station-to-municipality mapping, hourly alignment, quality checks               |
| 06    | ClickHouse marts and engine benchmark | dbt marts; reproducible benchmark across Postgres, DuckDB and ClickHouse        |
| 07    | Findings and recovery test            | Analysis with controls and correction; recovery test; pre-registered hypotheses |
| 08    | Report and publication                | Static Next.js report on S3 and CloudFront through Terraform                    |

Phases 03 and 04 can run in parallel after 02. Specs for phases 02 to 08 are written when the previous phase closes, so they use what that phase learned. ADR-0009 (analysis design) is due before the phase 05 spec.

## Later, without a spec yet

- ANTT toll-plaza traffic volume as the exposure denominator (also proves dataset onboarding).
- Exploration pages in the same Next.js app, right after the MVP, with a thin API over the marts and findings.
- The scheduled pipeline running on AWS.
- Parked topics listed in [`design/brief.md`](design/brief.md#8-open-questions-for-the-owner).
