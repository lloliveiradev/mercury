# ADR-0012: Publish the report as a static Next.js export, with Fumadocs for the content

- **Status**: Accepted; the build was proven in phase 01 on 2026-12-09, without the fallback. Fumadocs 16.19.7 on Next.js 16.4.6 exports an MDX page that renders a KaTeX formula and a table read at build time with hyparquet 1.33.2 from a snappy Parquet file written by `pyarrow` with its defaults, every 64-bit integer intact, and the exported files work from a plain static file server. The `report` CI job and `make report-build` hold that proof ([phase 01 plan, task 9](../plans/2026-11-28-phase-01-walking-skeleton/task-09-report-shell.md))
- **Date**: 2026-11-28
- **Deciders**: Leo Oliveira (owner)
- **Supersedes**: [ADR-0006](0006-evidence-publication-web-app-deferred.md), and the `apps/report` item of the layout in [ADR-0007](0007-monorepo-layout-testing-ci.md)

## Context

ADR-0006 chose Evidence on the premise that it builds a static site from SQL and Markdown. Checked on 2026-11-28, that premise no longer holds:

- The current Evidence CLI (0.12.2) has no build command. Its [self-hosting](https://docs.evidence.dev/cli/commands) path is `evidence serve`, a server that needs a direct database connection, and no Parquet or DuckDB direct connector is listed.
- The [migration guide](https://docs.evidence.dev/migration-guide) describes the static generator as legacy Evidence. The repository's `legacy` branch last changed on 2026-02-18.
- The hosted plan is listed at [US$ 2,500 per month](https://evidence.dev/pricing).
- Phase 00 validated the queries and never built a site.

The requirements stand: the published report opens without any server or database, it is written in Markdown with charts and formulas, and it costs nothing beyond static hosting. The owner intends to build the exploration web app right after the MVP and does not want to write the report twice.

Facts checked on 2026-11-28 in the vendors' documentation and repositories. **No site was built.**

- Next.js (16.4.6, MIT) can [export a static site](https://nextjs.org/docs/app/guides/static-exports). The export has no Server Actions, incremental regeneration or request-dependent route handlers, among other server features.
- Fumadocs (16.19.7, MIT, released 2026-11-22) requires Next.js 16 and React 19.2 or later. It documents [static export](https://fumadocs.dev/docs/next/deploying/static) with search computed in the browser, and formulas through KaTeX. Its component list has no chart component. One contributor made most commits (5,482 contributions; the next has 285).
- Quarto (1.11.9, MIT) produces static sites and dashboards from Python.
- Observable Framework's latest release is from 2026-03-02 and its latest commit from 2026-05-15.

## Decision

We will:

1. Publish a **static export** (`output: 'export'`) of a **Next.js** application in `apps/web`, hosted as [ADR-0008](0008-aws-static-publication-and-local-emulator.md) describes. No server and no database exist at view time.
2. Write the report in **MDX**, with **Fumadocs** as the content layer (navigation, table of contents, formulas).
3. Keep the contract of ADR-0006: the report reads only the exported **Parquet snapshot** of the findings and of the aggregated marts, at build time. Statistics are computed in the Python pipeline. The snapshot is read with **hyparquet** (1.33.2, MIT, checked on 2026-11-28), which reads uncompressed and snappy files by default and needs `hyparquet-compressors` for other codecs.
4. Keep the chart components and the data reading free of Fumadocs imports, so that the content layer can be replaced without rewriting them.
5. Grow the later exploration app inside the same application. Its server, API and authentication get their own ADR.
6. Choose the chart library in the phase 08 spec.
7. Prove the build in **phase 01** with an empty shell that reads a Parquet file written by Python and exports static files. If Fumadocs fails that proof, use plain Next.js MDX and record it in a new ADR.

## Alternatives considered

- **Quarto:** less work, and built for statistical reports in Python. Rejected because the report would be rewritten when the web app starts.
- **Plain Next.js with MDX:** one dependency fewer, but navigation, table of contents and search become our code. It is the fallback.
- **Observable Framework:** no release since March 2026.
- **Legacy Evidence:** matches ADR-0006, on a branch that stopped in February 2026.
- **Evidence self-hosted or hosted:** needs a running database; the hosted plan also has a price the project will not pay.

## Consequences

**Positive**

- One front-end codebase for the report and the later app.
- Static hosting stays as designed, and the public report depends on no running service.
- Content stays in Markdown files.

**Negative (accepted)**

- Charts, layout and data reading are our code, which is more front-end work in the MVP than a report tool needs.
- Fumadocs is made for documentation and depends mostly on one maintainer.
- `output: 'export'` applies to the whole application. When the web app needs a server, the application leaves the static export and the hosting changes, or the app is split.

## Failure modes and mitigations

| Failure                                                  | Detection                       | Mitigation                                                       |
| -------------------------------------------------------- | ------------------------------- | ---------------------------------------------------------------- |
| The shell cannot export with MDX and a Parquet read      | Report build job in phase 01    | Plain Next.js MDX; new ADR                                       |
| The JavaScript reader cannot read the files Python wrote | Report build checks the values  | Change the writer options or the reader                          |
| Fumadocs stops releasing or breaks on a major version    | Pinned versions; upgrade checks | Upgrade on purpose, or move the content to plain MDX             |
| The snapshot makes the site too large                    | Output size check in CI         | Aggregate more before exporting; split files                     |
| The report shows stale data                              | Retrieval date on every page    | Rebuild; the date and the commit are part of the page            |
| A web app feature needs a server                         | The static export build fails   | Decide the hosting in a new ADR before adding the server feature |

## Observability plan

The report build is a CI job. Every published page shows the data retrieval date and the git commit.

## Revisit triggers

- The phase 01 shell fails.
- The web app work starts: write its ADR and decide whether the report and the app stay in one application.
- The front-end effort delays the findings beyond what the owner accepts: reconsider Quarto.
