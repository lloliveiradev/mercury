# web

The Mercury report: a Next.js application with [Fumadocs](https://fumadocs.dev), exported as static files (`output: 'export'`), as [ADR-0012](../../docs/adr/0012-nextjs-static-report-with-fumadocs.md) decides.

Today it is the phase 01 shell: one synthetic MDX page, `/docs/synthetic/`, with a KaTeX formula and a table read at build time from a Parquet file that Python writes. It proves that the build reads data written by the pipelines' language and exports files that any static server can serve. Phase 08 adds the real content and the publication.

## Layout

| Path                                 | Role                                                                             |
| ------------------------------------ | -------------------------------------------------------------------------------- |
| `content/docs/synthetic.mdx`         | The synthetic page: the formula and `<SyntheticTable>`                           |
| `src/lib/snapshot.ts`                | `readSnapshot`: reads the Parquet file with `hyparquet`, every integer as string |
| `src/components/synthetic-table.tsx` | Server component that renders the snapshot as `#synthetic-table`                 |
| `src/components/mdx.tsx`             | Registers the MDX components                                                     |
| `src/lib/source.ts`                  | Fumadocs content adapter, with `remark-math` and `rehype-katex`                  |
| `src/app/`                           | Fumadocs layouts and the docs route                                              |
| `next.config.mjs`                    | `output: 'export'`, `trailingSlash: true`                                        |

The page reads `data/fixtures/report.parquet`, written by [`tools/stack/write_report_fixture.py`](../../tools/stack/write_report_fixture.py). Integers are signed 64-bit and reach the page as strings, so values above 2^53 keep every digit.

## Running it

From the repository root:

```bash
make report-build            # write the fixture, build the export to apps/web/out, check it
pnpm --filter web dev        # development server; run make report-build once first for the fixture
pnpm --filter web start      # serve apps/web/out after a build
```

`make report-build` needs neither the local stack nor real data. [`tools/stack/check_report.py`](../../tools/stack/check_report.py) then checks the exported page: the table equals the fixture's sidecar, no integer lost digits, the formula rendered, and the page and its assets answer 200 from a plain static file server.

## Rules

- `snapshot.ts` and `synthetic-table.tsx` import nothing from Fumadocs, so the data layer survives a change of the documentation framework.
- No server feature: no route handler, no search, no `redirects()` in `next.config`. Every page must export as a static file.
- No JavaScript linter in this phase; the Next.js build type-checks the application.
- `pnpm` runs from the root workspace: this folder has no lock file or workspace file of its own.
- The build never reads real data, and its output (`out/`, `.next/`, `.source/`) is never committed.
